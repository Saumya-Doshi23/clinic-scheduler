import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.mailer import send_reset_link
from app.models import PasswordReset, User
from app.schemas import ForgotPasswordIn, LoginIn, MessageOut, RegisterIn, ResetPasswordIn, TokenOut
from app.security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    user = User(name=body.name, email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "This email is already registered") from None
    return TokenOut(access_token=create_token(user), name=user.name)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return TokenOut(access_token=create_token(user), name=user.name)


RESET_MINUTES = 30
RESEND_SECONDS = 60


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/forgot-password", response_model=MessageOut, status_code=202)
def forgot_password(
    body: ForgotPasswordIn, tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> MessageOut:
    user = db.scalar(select(User).where(User.email == body.email))
    if user:
        recent = db.scalar(
            select(PasswordReset.id).where(
                PasswordReset.user_id == user.id,
                PasswordReset.created_at > func.now() - timedelta(seconds=RESEND_SECONDS),
            )
        )
        if not recent:
            token = secrets.token_urlsafe(32)
            expires = datetime.now(UTC) + timedelta(minutes=RESET_MINUTES)
            db.add(PasswordReset(user_id=user.id, token_hash=hash_reset_token(token), expires_at=expires))
            db.commit()
            # The token sits after "#", so browsers never send it to server logs.
            link = f"{get_settings().app_url.rstrip('/')}/#reset={token}"
            tasks.add_task(send_reset_link, user.email, link, RESET_MINUTES)
    # Same answer either way, so nobody can find out which emails have accounts.
    return MessageOut(message="If that email has an account, a reset link is on its way.")


@router.post("/reset-password", response_model=MessageOut)
def reset_password(body: ResetPasswordIn, db: Session = Depends(get_db)) -> MessageOut:
    # Claiming the token in one UPDATE means a link works only once.
    user_id = db.scalar(
        update(PasswordReset)
        .where(
            PasswordReset.token_hash == hash_reset_token(body.token),
            PasswordReset.used_at.is_(None),
            PasswordReset.expires_at > func.now(),
        )
        .values(used_at=func.now())
        .returning(PasswordReset.user_id)
    )
    if user_id is None:
        raise HTTPException(400, "This reset link has expired or was already used")
    db.execute(
        update(User)
        .where(User.id == user_id)
        .values(password_hash=hash_password(body.password), token_version=User.token_version + 1)
    )
    # Any other outstanding links stop working too.
    db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user_id, PasswordReset.used_at.is_(None))
        .values(used_at=func.now())
    )
    db.commit()
    return MessageOut(message="Password changed. Log in with your new password.")
