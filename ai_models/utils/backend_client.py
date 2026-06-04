# ai_models/utils/backend_client.py
"""
AI 모델 → 백엔드 API 연동 클라이언트

실시간 운동 데이터를 백엔드로 전송하고,
네트워크 오류 시 로컬 스토리지에 저장 후 재시도합니다.

Usage:
    from utils.backend_client import BackendClient

    client = BackendClient(base_url="http://localhost:8000")

    # 세션 시작
    session_id = await client.start_session(user_id=1, sports_id=1)

    # 실시간 데이터 전송 (0.5초 주기)
    await client.send_realtime_data(
        user_id=1,
        session_id=session_id,
        sports_id=1,
        left_emg=75,
        right_emg=80,
        accuracy=95,
        rep_count=5
    )

    # 세션 종료
    summary = await client.end_session(user_id=1, session_id=session_id)
"""

import asyncio
import aiohttp
import json
import os
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict
import logging

logger = logging.getLogger(__name__)


@dataclass
class RealtimeData:
    """실시간 운동 데이터"""
    user_id: int
    session_id: str
    sports_id: int
    left_emg: int = 0
    right_emg: int = 0
    accuracy: int = 100
    rep_count: int = 0
    set_count: int = 1
    is_valid_rep: bool = False


class BackendClient:
    """백엔드 API 클라이언트"""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        timeout: int = 5,
        retry_count: int = 3,
        local_storage_path: str = "./pending_data"
    ):
        """
        Args:
            base_url: 백엔드 서버 URL
            timeout: 요청 타임아웃 (초)
            retry_count: 재시도 횟수
            local_storage_path: 실패 시 로컬 저장 경로
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.retry_count = retry_count
        self.local_storage_path = local_storage_path

        # 로컬 스토리지 디렉토리 생성
        os.makedirs(local_storage_path, exist_ok=True)

    # ========== 세션 관리 ==========
    async def start_session(
        self,
        user_id: int,
        sports_id: int,
        boss_id: Optional[int] = None
    ) -> Optional[str]:
        """
        운동 세션 시작

        Returns:
            session_id: 발급된 세션 ID (실패 시 None)
        """
        url = f"{self.base_url}/api/v1/realtime/session/start"
        payload = {
            "user_id": user_id,
            "sports_id": sports_id,
        }
        if boss_id:
            payload["boss_id"] = boss_id

        result = await self._post(url, payload)

        if result and result.get("success"):
            session_id = result.get("session_id")
            logger.info(f"[BackendClient] Session started: {session_id}")
            return session_id

        logger.error(f"[BackendClient] Failed to start session: {result}")
        return None

    async def end_session(
        self,
        user_id: int,
        session_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        운동 세션 종료 및 요약 데이터 수신

        Returns:
            세션 요약 데이터 (avg_emg, avg_accuracy, total_damage 등)
        """
        url = f"{self.base_url}/api/v1/realtime/session/end"
        payload = {
            "user_id": user_id,
            "session_id": session_id
        }

        result = await self._post(url, payload)

        if result and result.get("success"):
            logger.info(f"[BackendClient] Session ended: {session_id}")
            return result

        logger.error(f"[BackendClient] Failed to end session: {result}")
        return None

    # ========== 실시간 데이터 전송 ==========
    async def send_realtime_data(
        self,
        user_id: int,
        session_id: str,
        sports_id: int,
        left_emg: int = 0,
        right_emg: int = 0,
        accuracy: int = 100,
        rep_count: int = 0,
        set_count: int = 1,
        is_valid_rep: bool = False
    ) -> bool:
        """
        실시간 운동 데이터 전송 (0.5초 주기 호출)

        Returns:
            성공 여부
        """
        url = f"{self.base_url}/api/v1/realtime/data"
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "sports_id": sports_id,
            "left_emg": left_emg,
            "right_emg": right_emg,
            "accuracy": accuracy,
            "rep_count": rep_count,
            "set_count": set_count,
            "is_valid_rep": is_valid_rep
        }

        result = await self._post(url, payload, save_on_fail=True)
        return result is not None and result.get("success", False)

    # ========== 세션 종료 후 단일 저장 API ==========
    async def save_muscle_activity(
        self,
        user_id: int,
        sports_id: int,
        muscle_activity: int,
        accuracy_score: Optional[int] = None,
        set_count: int = 1,
        count: int = 1,
        jwt_token: Optional[str] = None
    ) -> Optional[int]:
        """
        근활성도 데이터 저장 (세션 종료 시 1회 호출용)

        Args:
            jwt_token: JWT 토큰 (있으면 인증 API 사용)

        Returns:
            health_log_id: 생성된 로그 ID
        """
        if jwt_token:
            url = f"{self.base_url}/api/v1/llm/exercise/muscle-activity/auth"
            headers = {"Authorization": f"Bearer {jwt_token}"}
        else:
            url = f"{self.base_url}/api/v1/llm/exercise/muscle-activity"
            headers = None

        payload = {
            "sports_id": sports_id,
            "muscle_activity": muscle_activity,
            "set_count": set_count,
            "count": count
        }

        if accuracy_score is not None:
            payload["accuracy_score"] = accuracy_score

        if not jwt_token:
            payload["user_id"] = user_id

        result = await self._post(url, payload, headers=headers, save_on_fail=True)

        if result and result.get("success"):
            return result.get("health_log_id")

        return None

    # ========== 로컬 스토리지 재시도 ==========
    async def retry_pending_data(self) -> int:
        """
        로컬 스토리지에 저장된 실패 데이터 재전송

        Returns:
            성공적으로 전송된 데이터 개수
        """
        success_count = 0
        pending_files = [
            f for f in os.listdir(self.local_storage_path)
            if f.endswith('.json')
        ]

        for filename in pending_files:
            filepath = os.path.join(self.local_storage_path, filename)

            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                url = data.get('url')
                payload = data.get('payload')
                headers = data.get('headers')

                result = await self._post(url, payload, headers=headers, save_on_fail=False)

                if result and result.get("success"):
                    os.remove(filepath)
                    success_count += 1
                    logger.info(f"[BackendClient] Retry success: {filename}")

            except Exception as e:
                logger.error(f"[BackendClient] Retry failed: {filename}, error: {e}")

        return success_count

    # ========== Internal ==========
    async def _post(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
        save_on_fail: bool = False
    ) -> Optional[Dict[str, Any]]:
        """HTTP POST 요청 (재시도 포함)"""

        default_headers = {"Content-Type": "application/json"}
        if headers:
            default_headers.update(headers)

        for attempt in range(self.retry_count):
            try:
                async with aiohttp.ClientSession(timeout=self.timeout) as session:
                    async with session.post(
                        url,
                        json=payload,
                        headers=default_headers
                    ) as response:
                        if response.status in (200, 201):
                            return await response.json()
                        else:
                            text = await response.text()
                            logger.warning(
                                f"[BackendClient] Request failed: {response.status}, {text}"
                            )

            except asyncio.TimeoutError:
                logger.warning(f"[BackendClient] Timeout (attempt {attempt + 1})")
            except aiohttp.ClientError as e:
                logger.warning(f"[BackendClient] Connection error: {e}")
            except Exception as e:
                logger.error(f"[BackendClient] Unexpected error: {e}")

            # 재시도 전 대기
            if attempt < self.retry_count - 1:
                await asyncio.sleep(0.5 * (attempt + 1))

        # 모든 재시도 실패 시 로컬 저장
        if save_on_fail:
            self._save_to_local(url, payload, headers)

        return None

    def _save_to_local(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None
    ):
        """실패한 요청을 로컬 파일로 저장"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"pending_{timestamp}.json"
        filepath = os.path.join(self.local_storage_path, filename)

        data = {
            "url": url,
            "payload": payload,
            "headers": headers,
            "created_at": datetime.now().isoformat()
        }

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"[BackendClient] Saved to local: {filename}")
        except Exception as e:
            logger.error(f"[BackendClient] Failed to save locally: {e}")


# ========== 동기 버전 (테스트용) ==========
class BackendClientSync:
    """동기 버전 백엔드 클라이언트 (테스트/간단한 사용용)"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url.rstrip('/')

    def send_realtime_data(self, **kwargs) -> bool:
        """동기 버전 실시간 데이터 전송"""
        import requests

        url = f"{self.base_url}/api/v1/realtime/data"
        try:
            response = requests.post(url, json=kwargs, timeout=5)
            return response.status_code in (200, 201)
        except Exception as e:
            logger.error(f"[BackendClientSync] Error: {e}")
            return False


# ========== 사용 예시 ==========
async def example_usage():
    """사용 예시"""
    client = BackendClient(base_url="http://localhost:8000")

    # 1. 세션 시작
    session_id = await client.start_session(user_id=1, sports_id=1)

    if not session_id:
        print("세션 시작 실패")
        return

    print(f"세션 시작됨: {session_id}")

    # 2. 실시간 데이터 전송 (시뮬레이션)
    for i in range(10):
        success = await client.send_realtime_data(
            user_id=1,
            session_id=session_id,
            sports_id=1,
            left_emg=50 + i * 5,
            right_emg=55 + i * 5,
            accuracy=90 + i,
            rep_count=i + 1
        )
        print(f"데이터 전송 {i+1}: {'성공' if success else '실패'}")
        await asyncio.sleep(0.5)

    # 3. 세션 종료
    summary = await client.end_session(user_id=1, session_id=session_id)
    print(f"세션 종료: {summary}")

    # 4. 실패한 데이터 재시도
    retry_count = await client.retry_pending_data()
    print(f"재시도 성공: {retry_count}건")


if __name__ == "__main__":
    asyncio.run(example_usage())
