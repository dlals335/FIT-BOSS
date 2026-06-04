"""
이벤트 기반 어댑터 리로더 (Redis Pub/Sub)

학습 완료 시 백엔드에서 Redis 신호를 받아 즉시 리로드
- Polling 없이 대기 (리소스 효율적)
- 정확한 타이밍에 리로드 (즉시 반응)
- Redis 연결 실패 시 Polling fallback 지원

사용법:
    from adapter_event_reload import EventBasedReloader

    reloader = EventBasedReloader(user_id=1, on_reload_callback=my_callback)
    reloader.start()

    # 추론 시
    model = reloader.get_model()

    # 종료 시
    reloader.stop()
"""
import os
import json
import time
import threading
import logging
from typing import Optional, Callable
from datetime import datetime

import redis
import torch

logger = logging.getLogger(__name__)

# 기본 경로 설정
DATA_DIR = os.path.dirname(os.path.abspath(__file__))
ADAPTERS_DIR = os.path.join(DATA_DIR, 'adapters')
BACKEND_ADAPTERS_DIR = os.path.join(DATA_DIR, '..', '..', '..', 'backend', 'adapters')

# Redis 설정 (환경변수 또는 기본값)
REDIS_HOST = os.environ.get('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.environ.get('REDIS_PORT', 6379))
REDIS_DB = int(os.environ.get('REDIS_DB', 0))

# Redis 채널
ADAPTER_RELOAD_CHANNEL = "adapter:reload"


class EventBasedReloader:
    """
    이벤트 기반 어댑터 리로더

    Redis Pub/Sub를 통해 학습 완료 신호를 받으면 즉시 리로드
    Redis 연결 실패 시 Polling fallback으로 전환
    """

    def __init__(
        self,
        user_id: int,
        on_reload_callback: Optional[Callable] = None,
        redis_host: str = REDIS_HOST,
        redis_port: int = REDIS_PORT,
        redis_db: int = REDIS_DB,
        fallback_poll_interval: float = 5.0  # Fallback polling 간격
    ):
        """
        Args:
            user_id: 사용자 ID
            on_reload_callback: 리로드 성공 시 콜백 함수
            redis_host: Redis 호스트
            redis_port: Redis 포트
            redis_db: Redis DB 번호
            fallback_poll_interval: Redis 실패 시 Polling 간격
        """
        self.user_id = user_id
        self.on_reload_callback = on_reload_callback
        self.fallback_poll_interval = fallback_poll_interval

        # Redis 설정
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.redis_db = redis_db

        # 모델 관련
        self._model = None
        self._model_lock = threading.RLock()

        # 스레드 관련
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._redis_connected = False
        self._use_fallback = False

        # 상태
        self.reload_count = 0
        self.last_reload_time: Optional[datetime] = None
        self.last_error: Optional[str] = None
        self._last_file_mtime: Optional[float] = None

    def _get_adapter_path(self) -> Optional[str]:
        """최신 어댑터 경로 반환"""
        paths = []

        # 로컬 어댑터
        local_path = os.path.join(ADAPTERS_DIR, f'user_{self.user_id}_adapter.pth')
        if os.path.exists(local_path):
            paths.append(local_path)

        # 백엔드 어댑터
        backend_path = os.path.join(
            BACKEND_ADAPTERS_DIR,
            f'user_{self.user_id}',
            'adapter.pth'
        )
        if os.path.exists(backend_path):
            paths.append(backend_path)

        if not paths:
            return None

        return max(paths, key=lambda p: os.path.getmtime(p))

    def _load_model(self) -> bool:
        """모델 로드"""
        try:
            from adapter_model import PersonalizedBicepModel

            with self._model_lock:
                new_model = PersonalizedBicepModel(user_id=self.user_id)
                new_model.eval_mode()

                self._model = new_model

                # 파일 수정 시간 기록 (fallback용)
                adapter_path = self._get_adapter_path()
                if adapter_path:
                    self._last_file_mtime = os.path.getmtime(adapter_path)

                self.reload_count += 1
                self.last_reload_time = datetime.now()
                self.last_error = None

                logger.info(f"[EventReloader] 어댑터 로드 성공: user_id={self.user_id}")

                if self.on_reload_callback:
                    try:
                        self.on_reload_callback(self._model)
                    except Exception as e:
                        logger.warning(f"[EventReloader] 콜백 실행 실패: {e}")

                return True

        except Exception as e:
            self.last_error = str(e)
            logger.error(f"[EventReloader] 어댑터 로드 실패: {e}")
            return False

    def _redis_subscribe_loop(self):
        """Redis 구독 루프"""
        logger.info(f"[EventReloader] Redis 구독 시작: channel={ADAPTER_RELOAD_CHANNEL}")

        try:
            # Redis 연결
            r = redis.Redis(
                host=self.redis_host,
                port=self.redis_port,
                db=self.redis_db,
                decode_responses=True,
                socket_timeout=5.0,
                socket_connect_timeout=5.0
            )

            # 연결 테스트
            r.ping()
            self._redis_connected = True
            logger.info(f"[EventReloader] Redis 연결 성공: {self.redis_host}:{self.redis_port}")

            # Pub/Sub 구독
            pubsub = r.pubsub()
            pubsub.subscribe(ADAPTER_RELOAD_CHANNEL)

            while self._running:
                try:
                    message = pubsub.get_message(timeout=1.0)

                    if message and message['type'] == 'message':
                        self._handle_reload_message(message['data'])

                except redis.ConnectionError as e:
                    logger.warning(f"[EventReloader] Redis 연결 끊김: {e}")
                    self._redis_connected = False
                    break

        except redis.ConnectionError as e:
            logger.warning(f"[EventReloader] Redis 연결 실패: {e}")
            self._redis_connected = False

        except Exception as e:
            logger.error(f"[EventReloader] Redis 오류: {e}")
            self._redis_connected = False

        # Redis 실패 시 Fallback으로 전환
        if self._running and not self._redis_connected:
            logger.info("[EventReloader] Fallback Polling 모드로 전환")
            self._use_fallback = True
            self._fallback_polling_loop()

    def _handle_reload_message(self, data: str):
        """Redis 메시지 처리"""
        try:
            msg = json.loads(data)
            msg_user_id = msg.get('user_id')
            action = msg.get('action')

            # 본인 어댑터 리로드 신호인지 확인
            if msg_user_id == self.user_id and action == 'reload':
                logger.info(f"[EventReloader] 리로드 신호 수신: user_id={self.user_id}")

                # 파일 쓰기 완료 대기
                time.sleep(0.5)

                # 리로드 실행
                self._load_model()

        except json.JSONDecodeError as e:
            logger.warning(f"[EventReloader] 메시지 파싱 실패: {e}")
        except Exception as e:
            logger.error(f"[EventReloader] 메시지 처리 오류: {e}")

    def _fallback_polling_loop(self):
        """Fallback Polling 루프 (Redis 실패 시)"""
        logger.info(f"[EventReloader] Fallback Polling 시작: interval={self.fallback_poll_interval}s")

        while self._running and self._use_fallback:
            try:
                adapter_path = self._get_adapter_path()

                if adapter_path and os.path.exists(adapter_path):
                    current_mtime = os.path.getmtime(adapter_path)

                    if self._last_file_mtime is None or current_mtime > self._last_file_mtime:
                        logger.info("[EventReloader] Fallback: 파일 변경 감지")
                        time.sleep(0.5)  # 파일 쓰기 완료 대기
                        self._load_model()

            except Exception as e:
                logger.error(f"[EventReloader] Fallback 오류: {e}")

            time.sleep(self.fallback_poll_interval)

    def start(self):
        """리로더 시작"""
        if self._running:
            logger.warning("[EventReloader] 이미 실행 중")
            return

        # 초기 모델 로드
        self._load_model()

        # Redis 구독 스레드 시작
        self._running = True
        self._thread = threading.Thread(target=self._redis_subscribe_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """리로더 중지"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None
        logger.info("[EventReloader] 중지됨")

    def get_model(self):
        """현재 모델 반환 (스레드 안전)"""
        with self._model_lock:
            return self._model

    def force_reload(self) -> bool:
        """강제 리로드"""
        logger.info(f"[EventReloader] 강제 리로드: user_id={self.user_id}")
        return self._load_model()

    def get_status(self) -> dict:
        """상태 반환"""
        return {
            'user_id': self.user_id,
            'running': self._running,
            'model_loaded': self._model is not None,
            'adapter_loaded': self._model.adapter_loaded if self._model else False,
            'redis_connected': self._redis_connected,
            'using_fallback': self._use_fallback,
            'reload_count': self.reload_count,
            'last_reload_time': self.last_reload_time.isoformat() if self.last_reload_time else None,
            'last_error': self.last_error
        }


# ========== 싱글톤 관리 ==========
_reloader_instances: dict = {}
_reloader_lock = threading.Lock()


def get_event_reloader(user_id: int, **kwargs) -> EventBasedReloader:
    """싱글톤 인스턴스 반환"""
    with _reloader_lock:
        if user_id not in _reloader_instances:
            reloader = EventBasedReloader(user_id=user_id, **kwargs)
            _reloader_instances[user_id] = reloader
        return _reloader_instances[user_id]


def stop_all_reloaders():
    """모든 리로더 중지"""
    with _reloader_lock:
        for reloader in _reloader_instances.values():
            reloader.stop()
        _reloader_instances.clear()


# ========== 테스트 ==========
if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s'
    )

    parser = argparse.ArgumentParser(description='이벤트 기반 어댑터 리로더 테스트')
    parser.add_argument('--user_id', type=int, default=1, help='사용자 ID')
    args = parser.parse_args()

    print("=" * 60)
    print(f"이벤트 기반 어댑터 리로더 테스트 - User {args.user_id}")
    print("=" * 60)

    def on_reload(model):
        print(f"[콜백] 리로드됨! adapter_loaded={model.adapter_loaded}")

    reloader = EventBasedReloader(
        user_id=args.user_id,
        on_reload_callback=on_reload
    )

    reloader.start()

    print("\n대기 중... (학습 완료 시 자동 리로드)")
    print("Ctrl+C로 종료\n")

    try:
        while True:
            status = reloader.get_status()
            model = reloader.get_model()

            mode = "Redis" if status['redis_connected'] else "Fallback"
            print(f"[{mode}] loaded={status['model_loaded']}, "
                  f"adapter={status['adapter_loaded']}, reloads={status['reload_count']}")

            if model:
                dummy_input = torch.randn(1, 30, 45)
                with torch.no_grad():
                    output = model(dummy_input)
                print(f"[추론] L={output[0, -1, 0]:.4f}, R={output[0, -1, 1]:.4f}")

            time.sleep(5)

    except KeyboardInterrupt:
        print("\n종료 중...")
        reloader.stop()
        print("완료!")
