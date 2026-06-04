"""
AI 모델용 실시간 데이터 Publisher

사용법:
    from utils.realtime_publisher import RealtimePublisher

    publisher = RealtimePublisher(user_id=1, sports_id=3)
    publisher.start_session()

    # 메인 루프에서 0.5초마다 호출
    publisher.publish(left_emg=75, right_emg=80, accuracy=95, rep_count=5)

    # 종료 시
    summary = publisher.end_session()
"""
import requests
import threading
import time
from dataclasses import dataclass
from typing import Optional, Dict, Any
from datetime import datetime


@dataclass
class PublishData:
    """전송할 데이터 구조"""
    left_emg: int = 0
    right_emg: int = 0
    accuracy: int = 100
    rep_count: int = 0
    set_count: int = 1
    is_valid_rep: bool = False


class RealtimePublisher:
    """
    실시간 운동 데이터 Publisher

    AI 모델에서 백엔드로 0.5초 간격으로 데이터 전송
    """

    def __init__(
        self,
        user_id: int,
        sports_id: int,
        backend_url: str = "http://127.0.0.1:8000",
        publish_interval: float = 0.5
    ):
        self.user_id = user_id
        self.sports_id = sports_id
        self.backend_url = backend_url.rstrip("/")
        self.publish_interval = publish_interval

        self.session_id: Optional[str] = None
        self.is_active = False

        # 자동 전송용
        self._publish_thread: Optional[threading.Thread] = None
        self._latest_data = PublishData()
        self._lock = threading.Lock()

        # 통계
        self._publish_count = 0
        self._error_count = 0

    # ========== Session Management ==========
    def start_session(self) -> bool:
        """세션 시작 (백엔드 API 호출)"""
        try:
            response = requests.post(
                f"{self.backend_url}/api/v1/realtime/session/start",
                json={
                    "user_id": self.user_id,
                    "sports_id": self.sports_id
                },
                timeout=5
            )

            if response.status_code == 201:
                data = response.json()
                self.session_id = data.get("session_id")
                self.is_active = True
                print(f"[Publisher] 세션 시작: {self.session_id}")
                return True
            else:
                print(f"[Publisher] 세션 시작 실패: {response.text}")
                return False

        except Exception as e:
            print(f"[Publisher] 세션 시작 에러: {e}")
            return False

    def end_session(self) -> Optional[Dict[str, Any]]:
        """세션 종료 및 요약 데이터 반환"""
        self.stop_auto_publish()

        if not self.session_id:
            print("[Publisher] 활성 세션 없음")
            return None

        try:
            response = requests.post(
                f"{self.backend_url}/api/v1/realtime/session/end",
                json={
                    "user_id": self.user_id,
                    "session_id": self.session_id
                },
                timeout=10
            )

            self.is_active = False
            data = response.json()

            print(f"[Publisher] 세션 종료 - 전송: {self._publish_count}회, 에러: {self._error_count}회")
            if data.get("success"):
                print(f"[Publisher] 평균 EMG: {data.get('avg_emg')}, 평균 정확도: {data.get('avg_accuracy')}")

            self.session_id = None
            self._publish_count = 0
            self._error_count = 0

            return data

        except Exception as e:
            print(f"[Publisher] 세션 종료 에러: {e}")
            return None

    # ========== Data Publishing ==========
    def publish(
        self,
        left_emg: int = 0,
        right_emg: int = 0,
        accuracy: int = 100,
        rep_count: int = 0,
        set_count: int = 1,
        is_valid_rep: bool = False
    ) -> bool:
        """
        실시간 데이터 전송 (동기)

        Args:
            left_emg: 왼쪽 근활성도 (0-100)
            right_emg: 오른쪽 근활성도 (0-100)
            accuracy: 자세 정확도 (0-100)
            rep_count: 현재까지 수행 횟수
            set_count: 현재 세트 수
            is_valid_rep: 유효한 반복 여부

        Returns:
            전송 성공 여부
        """
        if not self.is_active or not self.session_id:
            return False

        try:
            response = requests.post(
                f"{self.backend_url}/api/v1/realtime/data",
                json={
                    "user_id": self.user_id,
                    "session_id": self.session_id,
                    "sports_id": self.sports_id,
                    "left_emg": left_emg,
                    "right_emg": right_emg,
                    "accuracy": accuracy,
                    "rep_count": rep_count,
                    "set_count": set_count,
                    "is_valid_rep": is_valid_rep
                },
                timeout=2
            )

            if response.status_code == 200:
                self._publish_count += 1
                return True
            else:
                self._error_count += 1
                return False

        except Exception as e:
            self._error_count += 1
            return False

    def update_data(
        self,
        left_emg: int = None,
        right_emg: int = None,
        accuracy: int = None,
        rep_count: int = None,
        set_count: int = None,
        is_valid_rep: bool = None
    ):
        """
        자동 전송 모드에서 사용할 데이터 업데이트

        None이 아닌 값만 업데이트됨
        """
        with self._lock:
            if left_emg is not None:
                self._latest_data.left_emg = left_emg
            if right_emg is not None:
                self._latest_data.right_emg = right_emg
            if accuracy is not None:
                self._latest_data.accuracy = accuracy
            if rep_count is not None:
                self._latest_data.rep_count = rep_count
            if set_count is not None:
                self._latest_data.set_count = set_count
            if is_valid_rep is not None:
                self._latest_data.is_valid_rep = is_valid_rep

    # ========== Auto Publishing ==========
    def start_auto_publish(self):
        """
        자동 전송 시작 (별도 스레드)

        update_data()로 데이터를 업데이트하면 0.5초마다 자동 전송
        """
        if self._publish_thread and self._publish_thread.is_alive():
            print("[Publisher] 이미 자동 전송 중")
            return

        self._publish_thread = threading.Thread(target=self._auto_publish_loop, daemon=True)
        self._publish_thread.start()
        print(f"[Publisher] 자동 전송 시작 ({self.publish_interval}초 간격)")

    def stop_auto_publish(self):
        """자동 전송 중지"""
        self.is_active = False
        if self._publish_thread:
            self._publish_thread.join(timeout=1)
            self._publish_thread = None
            print("[Publisher] 자동 전송 중지")

    def _auto_publish_loop(self):
        """자동 전송 루프"""
        while self.is_active:
            with self._lock:
                data = PublishData(
                    left_emg=self._latest_data.left_emg,
                    right_emg=self._latest_data.right_emg,
                    accuracy=self._latest_data.accuracy,
                    rep_count=self._latest_data.rep_count,
                    set_count=self._latest_data.set_count,
                    is_valid_rep=self._latest_data.is_valid_rep
                )

            self.publish(
                left_emg=data.left_emg,
                right_emg=data.right_emg,
                accuracy=data.accuracy,
                rep_count=data.rep_count,
                set_count=data.set_count,
                is_valid_rep=data.is_valid_rep
            )

            time.sleep(self.publish_interval)


# ========== 사용 예시 ==========
if __name__ == "__main__":
    # 테스트
    publisher = RealtimePublisher(user_id=1, sports_id=3)

    if publisher.start_session():
        publisher.start_auto_publish()

        # 5초간 테스트 데이터 전송
        for i in range(10):
            publisher.update_data(
                left_emg=50 + i * 5,
                right_emg=55 + i * 5,
                accuracy=90,
                rep_count=i // 2
            )
            time.sleep(0.5)

        summary = publisher.end_session()
        print(f"Summary: {summary}")
