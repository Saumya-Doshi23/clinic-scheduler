import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.db import SessionLocal
from app.realtime import hub
from app.security import user_from_token

router = APIRouter()


def is_valid(token: str) -> bool:
    with SessionLocal() as db:
        return user_from_token(db, token) is not None


@router.websocket("/api/ws")
async def live(socket: WebSocket) -> None:
    await socket.accept()
    try:
        # The token arrives as the first message so it never shows up in URL logs.
        first = await asyncio.wait_for(socket.receive_json(), timeout=5)
        token = str(first.get("token", ""))
    except (TimeoutError, ValueError, KeyError, AttributeError):
        token = ""
    except WebSocketDisconnect:
        return
    if not await asyncio.to_thread(is_valid, token):
        await socket.close(code=4401)
        return

    try:
        await hub.join(socket)
        await socket.send_json({"type": "ready"})
        while True:
            await socket.receive_text()  # only used to notice disconnects
    except WebSocketDisconnect:
        pass
    except TimeoutError:
        await socket.close(code=1011)
    finally:
        hub.leave(socket)
