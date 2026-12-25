import asyncio
import json
import logging

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self.active_connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        async with self._lock:
            self.active_connections.add(websocket)
        logger.info("Client connected. Total: %s", len(self.active_connections))

    async def disconnect(self, websocket: WebSocket):
        async with self._lock:
            self.active_connections.discard(websocket)
        logger.info("Client disconnected. Total: %s", len(self.active_connections))

    async def broadcast(self, data: dict):
        if not self.active_connections:
            return
        message = json.dumps(data, default=str)
        async with self._lock:
            targets = list(self.active_connections)

        async def _send(ws: WebSocket):
            try:
                await asyncio.wait_for(ws.send_text(message), timeout=3.0)
            except Exception:
                await self.disconnect(ws)

        await asyncio.gather(*(_send(ws) for ws in targets), return_exceptions=True)

    async def send_personal(self, websocket: WebSocket, data: dict):
        await websocket.send_text(json.dumps(data, default=str))


manager = ConnectionManager()
