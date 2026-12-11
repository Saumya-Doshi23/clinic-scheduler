from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt
from conftest import SECRET


def test_register_is_always_a_patient(servers):
    email = f"{uuid4().hex}@example.com"
    user = {"name": "Meera", "email": email, "password": "password123", "role": "reception"}
    base = servers[0]
    assert httpx.post(f"{base}/api/auth/register", json=user).json()["role"] == "patient"
    assert httpx.post(f"{base}/api/auth/register", json=user).status_code == 409
    login = {"email": email.upper(), "password": "password123"}
    assert httpx.post(f"{base}/api/auth/login", json=login).status_code == 200
    login["password"] = "wrong-password"
    assert httpx.post(f"{base}/api/auth/login", json=login).status_code == 401


def test_password_length_limits(servers):
    for password in ("short", "x" * 73):
        body = {"name": "Meera", "email": f"{uuid4().hex}@example.com", "password": password}
        assert httpx.post(f"{servers[0]}/api/auth/register", json=body).status_code == 422


def test_protected_routes_need_a_valid_token(servers):
    def token(secret: str, minutes: int) -> str:
        expires = datetime.now(UTC) + timedelta(minutes=minutes)
        return jwt.encode({"sub": "1", "ver": 0, "exp": expires}, secret, algorithm="HS256")

    for value in ("junk", token(SECRET, -1), token("some-other-secret-that-is-long-enough-45", 60)):
        headers = {"Authorization": f"Bearer {value}"}
        assert httpx.get(f"{servers[0]}/api/doctors", headers=headers).status_code == 401


def test_reset_changes_password_and_signs_out_old_logins(servers, new_patient, inbox):
    base, patient = servers[0], new_patient()
    ask = {"email": patient.email}
    assert httpx.post(f"{base}/api/auth/forgot-password", json=ask).status_code == 202
    httpx.post(f"{base}/api/auth/forgot-password", json=ask)  # too soon: no second mail
    mails = inbox.to(patient.email)
    assert len(mails) == 1
    body = {"token": mails[0].split("#reset=")[1].split()[0], "password": "new-password"}
    assert httpx.post(f"{base}/api/auth/reset-password", json=body).status_code == 200
    assert httpx.post(f"{base}/api/auth/reset-password", json=body).status_code == 400
    assert patient.get("/api/auth/me").status_code == 401


def test_expired_reset_link_is_refused(servers, new_patient, inbox):
    from sqlalchemy import text

    from app.db import engine

    patient = new_patient()
    httpx.post(f"{servers[0]}/api/auth/forgot-password", json={"email": patient.email})
    token = inbox.to(patient.email)[0].split("#reset=")[1].split()[0]
    with engine.begin() as connection:
        connection.execute(text("UPDATE password_resets SET expires_at = now() - interval '1 minute'"))
    body = {"token": token, "password": "new-password"}
    assert httpx.post(f"{servers[0]}/api/auth/reset-password", json=body).status_code == 400
