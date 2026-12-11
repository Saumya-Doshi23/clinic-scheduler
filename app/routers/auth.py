import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.demo import ACCOUNTS, demo_is_safe, not_in_demo
from app.limits import client_ip, forget, short_hash, take
from app.mailer import send_reset_link
from app.models import PasswordReset, Patient, User
from app.schemas import (
    DemoLoginIn,
    ForgotPasswordIn,
    LoginIn,
    MeOut,
    MessageOut,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
)
from app.security import create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Checked when the email is unknown, so that answer takes as long as a wrong password.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def me_of(user: User) -> MeOut:
    return MeOut(
        name=user.name,
        role=user.role,
        patient_id=user.patient.id if user.patient else None,
        doctor_id=user.doctor_id,
        demo=get_settings().demo_mode,
    )


def signed_in(user: User) -> TokenOut:
    return TokenOut(access_token=create_token(user), **me_of(user).model_dump())


@router.post("/register", response_model=TokenOut, status_code=201, dependencies=[Depends(not_in_demo)])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    """Public sign-up always creates a patient. Staff accounts come from app.seed."""
    take(db, f"register:{client_ip(request)}", 10)
    user = User(
        name=body.name,
        email=body.email,
        password_hash=hash_password(body.password),
        role="patient",
        patient=Patient(name=body.name),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "This email is already registered") from None
    return signed_in(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    ip, who = client_ip(request), short_hash(body.email)
    # Tight for one person on one account, looser across accounts or addresses.
    pair = f"login:{who}:{ip}"
    take(db, pair, 5)
    by_ip = take(db, f"login-ip:{ip}", 20)
    by_email = take(db, f"login-email:{who}", 50)
    user = db.scalar(select(User).where(User.email == body.email))
    correct = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not correct:
        raise HTTPException(401, "Wrong email or password")
    # Only failures should count.
    forget(db, by_ip, by_email, key=pair)
    return signed_in(user)


@router.post("/demo", response_model=TokenOut)
def demo_login(body: DemoLoginIn, db: Session = Depends(get_db)) -> TokenOut:
    """One-click login for the public demo. Does not exist anywhere else."""
    if not demo_is_safe(db):
        raise HTTPException(404, "Not found")
    user = db.scalar(select(User).where(User.email == ACCOUNTS[body.role]))
    if user is None:
        raise HTTPException(404, "The demo data is not loaded")
    return signed_in(user)


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(current_user)) -> MeOut:
    return me_of(user)


RESET_MINUTES = 30
RESEND_SECONDS = 60


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post(
    "/forgot-password", response_model=MessageOut, status_code=202, dependencies=[Depends(not_in_demo)]
)
def forgot_password(
    body: ForgotPasswordIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> MessageOut:
    take(db, f"forgot:{client_ip(request)}", 5)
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


@router.post("/reset-password", response_model=MessageOut, dependencies=[Depends(not_in_demo)])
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
