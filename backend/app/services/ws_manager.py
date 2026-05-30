import asyncio
import json
import logging
from collections import defaultdict
from typing import Dict, Set

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, Dict[str, WebSocket]] = defaultdict(dict)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, user_id: str, device_id: str):
        await websocket.accept()
        async with self._lock:
            self.active_connections[user_id][device_id] = websocket
        logger.info(
            "Device %s connected for user %s. Total devices: %d",
            device_id,
            user_id,
            len(self.active_connections[user_id]),
        )

    async def disconnect(self, user_id: str, device_id: str):
        async with self._lock:
            if user_id in self.active_connections:
                self.active_connections[user_id].pop(device_id, None)
                if not self.active_connections[user_id]:
                    del self.active_connections[user_id]
        logger.info(
            "Device %s disconnected from user %s", device_id, user_id
        )

    async def broadcast_to_user(
        self, user_id: str, message: dict, exclude_device: str = None
    ):
        async with self._lock:
            devices = dict(self.active_connections.get(user_id, {}))

        for device_id, ws in devices.items():
            if device_id == exclude_device:
                continue
            try:
                await ws.send_json(message)
            except Exception as e:
                logger.warning(
                    "Failed to send to device %s: %s", device_id, e
                )
                await self.disconnect(user_id, device_id)

    async def send_heartbeat(self, user_id: str, device_id: str):
        async with self._lock:
            ws = self.active_connections.get(user_id, {}).get(device_id)

        if ws:
            try:
                await ws.send_json({"action": "heartbeat", "status": "ok"})
            except Exception:
                await self.disconnect(user_id, device_id)

    def get_online_count(self, user_id: str) -> int:
        return len(self.active_connections.get(user_id, {}))

    def get_all_online_users(self) -> Set[str]:
        return set(self.active_connections.keys())


manager = ConnectionManager()
