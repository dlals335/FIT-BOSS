"""
어댑터 핫 리로드 매니저

학습 완료 후 새로운 어댑터 가중치를 실시간으로 로드
- 파일 변경 감지 (polling 방식)
- 스레드 안전한 모델 교체
- 로드 실패 시 이전 상태 유지

사용법:
    from adapter_hot_reload import AdapterHotReloadManager

    manager = AdapterHotReloadManager(user_id=1)
    manager.start()

    # 추론 시
    model = manager.get_model()
    output = model(input_tensor)

    # 종료 시
    manager.stop()
"""
import os
import time
import threading
import logging
from typing import Optional, Callable
from datetime import datetime

import torch

logger = logging.getLogger(__name__)

# 기본 경로 설정
DATA_DIR = os.path.dirname(os.path.abspath(__file__))
ADAPTERS_DIR = os.path.join(DATA_DIR, 'adapters')
BACKEND_ADAPTERS_DIR = os.path.join(DATA_DIR, '..', '..', '..', 'backend', 'adapters')


class AdapterHotReloadManager:
    """
    어댑터 핫 리로드 매니저

    백그라운드에서 어댑터 파일 변경을 감지하고
    새로운 가중치를 자동으로 로드합니다.
    """

    def __init__(
        self,
        user_id: int,
        check_interval: float = 2.0,
        on_reload_callback: Optional[Callable] = None
    ):
        """
        Args:
            user_id: 사용자 ID
            check_interval: 파일 변경 체크 간격 (초)
            on_reload_callback: 리로드 성공 시 콜백 함수
        """
        self.user_id = user_id
        self.check_interval = check_interval
        self.on_reload_callback = on_reload_callback

        # 모델 관련
        self._model = None
        self._model_lock = threading.RLock()
        self._last_modified_time: Optional[float] = None

        # 스레드 관련
        self._running = False
        self._thread: Optional[threading.Thread] = None

        # 상태
        self.reload_count = 0
        self.last_reload_time: Optional[datetime] = None
        self.last_error: Optional[str] = None

    def _get_adapter_paths(self) -> list:
        """
        어댑터 파일 경로 목록 반환 (우선순위 순)

        1. 로컬 어댑터 (ai_models/.../adapters/)
        2. 백엔드 어댑터 (backend/adapters/)
        """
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

        return paths

    def _get_latest_adapter_path(self) -> Optional[str]:
        """가장 최신 어댑터 파일 경로 반환"""
        paths = self._get_adapter_paths()

        if not paths:
            return None

        # 수정 시간 기준 가장 최신 파일
        latest = max(paths, key=lambda p: os.path.getmtime(p))
        return latest

    def _get_file_modified_time(self) -> Optional[float]:
        """어댑터 파일의 수정 시간 반환"""
        path = self._get_latest_adapter_path()
        if path and os.path.exists(path):
            return os.path.getmtime(path)
        return None

    def _load_model(self) -> bool:
        """
        모델 로드/리로드

        Returns:
            성공 여부
        """
        try:
            # PersonalizedBicepModel 임포트 (순환 참조 방지)
            from adapter_model import PersonalizedBicepModel

            with self._model_lock:
                # 새 모델 생성 (어댑터 자동 로드)
                new_model = PersonalizedBicepModel(user_id=self.user_id)
                new_model.eval_mode()

                # 기존 모델 교체
                self._model = new_model
                self._last_modified_time = self._get_file_modified_time()

                self.reload_count += 1
                self.last_reload_time = datetime.now()
                self.last_error = None

                logger.info(f"[HotReload] 어댑터 로드 성공: user_id={self.user_id}, "
                           f"reload_count={self.reload_count}")

                # 콜백 호출
                if self.on_reload_callback:
                    try:
                        self.on_reload_callback(self._model)
                    except Exception as e:
                        logger.warning(f"[HotReload] 콜백 실행 실패: {e}")

                return True

        except Exception as e:
            self.last_error = str(e)
            logger.error(f"[HotReload] 어댑터 로드 실패: {e}")
            return False

    def _check_and_reload(self):
        """파일 변경 확인 및 리로드"""
        current_mtime = self._get_file_modified_time()

        # 파일이 없거나 변경되지 않음
        if current_mtime is None:
            return

        # 처음 로드 또는 파일 변경됨
        if self._last_modified_time is None or current_mtime > self._last_modified_time:
            logger.info(f"[HotReload] 어댑터 파일 변경 감지: user_id={self.user_id}")

            # 파일 쓰기 완료 대기 (동기화 문제 해결)
            time.sleep(0.5)

            # 파일 크기 안정화 확인
            if self._wait_for_file_stable():
                self._load_model()

    def _wait_for_file_stable(self, timeout: float = 5.0, interval: float = 0.3) -> bool:
        """
        파일 쓰기 완료 대기

        파일 크기가 일정 시간 동안 변하지 않으면 완료로 판단
        """
        path = self._get_latest_adapter_path()
        if not path:
            return False

        start_time = time.time()
        prev_size = -1
        stable_count = 0

        while time.time() - start_time < timeout:
            try:
                current_size = os.path.getsize(path)

                if current_size == prev_size and current_size > 0:
                    stable_count += 1
                    if stable_count >= 2:  # 2회 연속 동일 크기
                        return True
                else:
                    stable_count = 0

                prev_size = current_size
                time.sleep(interval)

            except OSError:
                time.sleep(interval)

        logger.warning(f"[HotReload] 파일 안정화 타임아웃: {path}")
        return False

    def _monitor_loop(self):
        """백그라운드 모니터링 루프"""
        logger.info(f"[HotReload] 모니터링 시작: user_id={self.user_id}, "
                   f"interval={self.check_interval}s")

        while self._running:
            try:
                self._check_and_reload()
            except Exception as e:
                logger.error(f"[HotReload] 모니터링 오류: {e}")

            time.sleep(self.check_interval)

        logger.info(f"[HotReload] 모니터링 종료: user_id={self.user_id}")

    def start(self):
        """핫 리로드 모니터링 시작"""
        if self._running:
            logger.warning("[HotReload] 이미 실행 중입니다")
            return

        # 초기 모델 로드
        self._load_model()

        # 모니터링 스레드 시작
        self._running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """핫 리로드 모니터링 중지"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None

    def get_model(self):
        """
        현재 모델 반환 (스레드 안전)

        Returns:
            PersonalizedBicepModel 또는 None
        """
        with self._model_lock:
            return self._model

    def force_reload(self) -> bool:
        """
        강제 리로드

        Returns:
            성공 여부
        """
        logger.info(f"[HotReload] 강제 리로드 요청: user_id={self.user_id}")
        return self._load_model()

    def get_status(self) -> dict:
        """현재 상태 반환"""
        return {
            'user_id': self.user_id,
            'running': self._running,
            'model_loaded': self._model is not None,
            'adapter_loaded': self._model.adapter_loaded if self._model else False,
            'reload_count': self.reload_count,
            'last_reload_time': self.last_reload_time.isoformat() if self.last_reload_time else None,
            'last_error': self.last_error,
            'adapter_path': self._get_latest_adapter_path()
        }


# ========== 싱글톤 인스턴스 관리 ==========
_manager_instances: dict = {}
_manager_lock = threading.Lock()


def get_hot_reload_manager(user_id: int, **kwargs) -> AdapterHotReloadManager:
    """
    핫 리로드 매니저 싱글톤 인스턴스 반환

    동일 user_id에 대해 하나의 매니저만 생성됩니다.
    """
    with _manager_lock:
        if user_id not in _manager_instances:
            manager = AdapterHotReloadManager(user_id=user_id, **kwargs)
            _manager_instances[user_id] = manager
        return _manager_instances[user_id]


def stop_all_managers():
    """모든 매니저 중지"""
    with _manager_lock:
        for manager in _manager_instances.values():
            manager.stop()
        _manager_instances.clear()


# ========== 테스트 ==========
if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s'
    )

    parser = argparse.ArgumentParser(description='어댑터 핫 리로드 테스트')
    parser.add_argument('--user_id', type=int, default=1, help='사용자 ID')
    args = parser.parse_args()

    print("=" * 60)
    print(f"어댑터 핫 리로드 매니저 테스트 - User {args.user_id}")
    print("=" * 60)

    def on_reload(model):
        print(f"[콜백] 모델 리로드됨! adapter_loaded={model.adapter_loaded}")

    manager = AdapterHotReloadManager(
        user_id=args.user_id,
        check_interval=2.0,
        on_reload_callback=on_reload
    )

    manager.start()

    print("\n모니터링 중... (Ctrl+C로 종료)")
    print("어댑터 파일을 수정하면 자동으로 리로드됩니다.\n")

    try:
        while True:
            status = manager.get_status()
            model = manager.get_model()

            print(f"[상태] loaded={status['model_loaded']}, "
                  f"adapter={status['adapter_loaded']}, "
                  f"reloads={status['reload_count']}")

            if model:
                # 테스트 추론
                dummy_input = torch.randn(1, 30, 45)
                with torch.no_grad():
                    output = model(dummy_input)
                print(f"[추론] L={output[0, -1, 0]:.4f}, R={output[0, -1, 1]:.4f}")

            time.sleep(5)

    except KeyboardInterrupt:
        print("\n종료 중...")
        manager.stop()
        print("완료!")
