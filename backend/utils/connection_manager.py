# utils/connection_manager.py
"""
WebSocket 연결 관리자

기능:
- 일반 브로드캐스트
- 사용자별 연결 관리 (user_id 기반)
- 프론트엔드 실시간 데이터 전송
"""

from fastapi import WebSocket
from typing import List, Dict
import json


class ConnectionManager:
    def __init__(self):
        # 활성화된 웹소켓 연결 리스트 (일반용)
        self.active_connections: List[WebSocket] = []

        # 사용자별 연결 관리 (프론트엔드 실시간용)
        self.user_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket):
        """클라이언트 연결 수락 (일반용)"""
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"[WebSocket] Client connected. Total: {len(self.active_connections)}")

    async def connect_user(self, websocket: WebSocket, user_id: int):
        """사용자별 연결 수락 (프론트엔드용)"""
        await websocket.accept()
        if user_id not in self.user_connections:
            self.user_connections[user_id] = []
        self.user_connections[user_id].append(websocket)
        print(f"[WebSocket] User {user_id} connected. User connections: {len(self.user_connections[user_id])}")

    def disconnect(self, websocket: WebSocket):
        """클라이언트 연결 해제 (일반용)"""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            print(f"[WebSocket] Client disconnected. Total: {len(self.active_connections)}")

    def disconnect_user(self, websocket: WebSocket, user_id: int):
        """사용자별 연결 해제"""
        if user_id in self.user_connections:
            if websocket in self.user_connections[user_id]:
                self.user_connections[user_id].remove(websocket)
                print(f"[WebSocket] User {user_id} disconnected. Remaining: {len(self.user_connections[user_id])}")
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]

    async def broadcast(self, message: str):
        """모든 클라이언트에게 메시지 전송"""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                disconnected.append(connection)

        # 연결 끊어진 클라이언트 제거
        for conn in disconnected:
            self.disconnect(conn)

    async def broadcast_to_user(self, user_id: int, data: dict):
        """
        특정 사용자의 모든 연결에 데이터 전송

        Args:
            user_id: 대상 사용자 ID
            data: 전송할 데이터 (dict → JSON 변환)
        """
        if user_id not in self.user_connections:
            return

        message = json.dumps(data, ensure_ascii=False)
        disconnected = []

        for connection in self.user_connections[user_id]:
            try:
                await connection.send_text(message)
            except Exception as e:
                print(f"[WebSocket] Send failed for user {user_id}: {e}")
                disconnected.append(connection)

        # 연결 끊어진 클라이언트 제거
        for conn in disconnected:
            self.disconnect_user(conn, user_id)

    async def send_json_to_user(self, user_id: int, data: dict):
        """broadcast_to_user의 별칭 (호환성)"""
        await self.broadcast_to_user(user_id, data)


# 전역에서 사용할 매니저 인스턴스 생성
manager = ConnectionManager()
