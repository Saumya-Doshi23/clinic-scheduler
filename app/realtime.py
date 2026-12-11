"""Live updates through PostgreSQL LISTEN/NOTIFY.

A booking may be handled by one server instance while a browser is connected to
another, so an in-memory list of sockets is not enough. The write sends a NOTIFY,
every instance that has connected browsers is LISTENing, and each one forwards
the event to its own sockets. No Redis or extra service is needed.
"""

import asyncio
import json
import logging

import psycopg
from fastapi import WebSocket
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings

CHANNEL = "appointments"
log = logging.getLogger(__name__)


def publish(db: Session, doctor_id: int, day: str) -> None:
    """Call before commit: PostgreSQL delivers the event only if the commit succeeds.

    The payload carries no patient data. Browsers refetch through the API.
    """
    payload = json.dumps({"type": "changed", "doctor_id": doctor_id, "date": day})
    db.execute(text("SELECT pg_notify(:channel, :payload)"), {"channel": CHANNEL, "payload": payload})


class Hub:
    def __init__(self) -> None:
        self.sockets: set[WebSocket] = set()
        self.listener: asyncio.Task | None = None
        self.listening = asyncio.Event()

    async def join(self, socket: WebSocket) -> None:
        if self.listener is None or self.listener.done():
            self.listening = asyncio.Event()
            self.listener = asyncio.create_task(self._listen())
        # Register before waiting, so another browser leaving cannot stop the
        # listener this one is still waiting for.
        self.sockets.add(socket)
        await asyncio.wait_for(self.listening.wait(), timeout=10)

    def leave(self, socket: WebSocket) -> None:
        self.sockets.discard(socket)
        # With nobody watching, release the database connection.
        if not self.sockets and self.listener:
            self.listener.cancel()
            self.listener = None

    async def broadcast(self, message: str) -> None:
        for socket in list(self.sockets):
            try:
                await asyncio.wait_for(socket.send_text(message), timeout=5)
            except Exception:
                self.sockets.discard(socket)

    async def _listen(self) -> None:
        delay = 1
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(
                    get_settings().listen_url, autocommit=True
                ) as connection:
                    await connection.execute(f"LISTEN {CHANNEL}")
                    self.listening.set()
                    # Events may have been missed while disconnected.
                    await self.broadcast(json.dumps({"type": "resync"}))
                    delay = 1
                    async for notification in connection.notifies():
                        await self.broadcast(notification.payload)
            except psycopg.Error:
                log.exception("Listener lost the database, retrying in %ss", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)


hub = Hub()
