from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode()
    return len(encoded) <= 72 and bcrypt.checkpw(encoded, password_hash.encode())


def create_token(user: User) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(minutes=settings.token_minutes)
    payload = {"sub": str(user.id), "ver": user.token_version, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def user_from_token(db: Session, token: str) -> User | None:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "ver", "exp"]},
        )
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        return None
    return user if user and user.token_version == payload["ver"] else None


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    user = user_from_token(db, credentials.credentials) if credentials else None
    if user is None:
        raise HTTPException(401, "Please log in again")
    return user
