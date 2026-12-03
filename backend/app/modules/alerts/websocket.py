import asyncio
from dataclasses import dataclass
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from jose import JWTError

from app.core.security import decode_token
from app.db.enums import UserRole
import app.db.session as db_session
from app.modules.shipments.models import Shipment
from app.modules.users.models import User

logger = logging.getLogger(__name__)

ws_router = APIRouter()


@dataclass
class _WSClient:
    websocket: WebSocket
    user_id: int
    role: UserRole


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[_WSClient] = []
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, websocket: WebSocket, user_id: int, role: UserRole) -> None:
        await websocket.accept()
        self._connections.append(_WSClient(websocket=websocket, user_id=user_id, role=role))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections = [c for c in self._connections if c.websocket is not websocket]

    def _get_shipment_owner_id(self, shipment_id: int | None) -> int | None:
        if shipment_id is None:
            return None
        db = db_session.SessionLocal()
        try:
            shp = db.get(Shipment, int(shipment_id))
            return shp.created_by if shp is not None else None
        finally:
            db.close()

    async def broadcast(self, alert_dict: dict) -> None:
        if not self._connections:
            return

        owner_id: int | None = None
        has_logistics = any(c.role == UserRole.logistics for c in self._connections)
        if has_logistics:
            owner_id = self._get_shipment_owner_id(alert_dict.get("shipment_id"))

        dead: list[WebSocket] = []
        for client in list(self._connections):
            if client.role == UserRole.hospital:
                continue
            if client.role == UserRole.logistics and owner_id != client.user_id:
                continue
            try:
                await client.websocket.send_json(alert_dict)
            except Exception:
                dead.append(client.websocket)
        for ws in dead:
            self.disconnect(ws)

    def broadcast_sync(self, alert_dict: dict) -> None:
        if not self._connections:
            return
        try:
            running_loop = asyncio.get_running_loop()
            running_loop.create_task(self.broadcast(alert_dict))
            return
        except RuntimeError:
            pass

        if self.loop is not None and not self.loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.broadcast(alert_dict), self.loop)
        else:
            logger.warning("Cannot broadcast WebSocket alert: server event loop is not set or is closed")


manager = ConnectionManager()


@ws_router.websocket("/ws/alerts")
async def alerts_websocket(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        payload = decode_token(token)
        sub = payload.get("sub")
        if not sub:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user_id = int(sub)
    except (JWTError, ValueError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    db = db_session.SessionLocal()
    try:
        user = db.get(User, user_id)
        if user is None or not user.is_active or user.role == UserRole.hospital:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        role = user.role
    finally:
        db.close()

    await manager.connect(websocket, user_id=user_id, role=role)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
