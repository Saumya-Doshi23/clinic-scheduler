"""Rate limits for the endpoints that can be guessed at or spammed."""

import hashlib
import os
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Attempt

WINDOW = timedelta(minutes=15)


def client_ip(request: Request) -> str:
    # Vercel overwrites this header, so a visitor cannot fake it there. Anywhere
    # else anyone could send it, so it is ignored.
    if os.environ.get("VERCEL"):
        return request.headers.get("x-forwarded-for", "").split(",")[0].strip()[:45]
    return request.client.host if request.client else ""


def short_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:32]


def take(db: Session, key: str, limit: int) -> int:
    """Count this attempt, or answer 429 if `limit` were already made in the window.

    The attempt is saved before it is counted, so many requests sent at the same
    moment cannot all slip under the limit.
    """
    db.execute(delete(Attempt).where(Attempt.at < func.now() - timedelta(days=1)))
    attempt = Attempt(key=key)
    db.add(attempt)
    db.commit()
    recent = db.scalar(select(func.count()).where(Attempt.key == key, Attempt.at > func.now() - WINDOW))
    if recent > limit:
        # Refused attempts are not kept, so waiting always ends the block.
        db.delete(attempt)
        db.commit()
        minutes = int(WINDOW.total_seconds() // 60)
        raise HTTPException(
            429,
            f"Too many attempts. Try again in {minutes} minutes.",
            headers={"Retry-After": str(int(WINDOW.total_seconds()))},
        )
    return attempt.id


def forget(db: Session, *ids: int, key: str | None = None) -> None:
    db.execute(delete(Attempt).where(Attempt.id.in_(ids)))
    if key:
        db.execute(delete(Attempt).where(Attempt.key == key))
    db.commit()
