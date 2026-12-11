from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt


def test_register_and_login(servers):
    email = f"{uuid4().hex}@example.com"
    user = {"name": "Meera", "email": email, "password": "password123"}
    base = servers[0]
    assert httpx.post(f"{base}/api/auth/register", json=user).status_code == 201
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
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        "test-only-secret-that-is-long-enough-123",
        algorithm="HS256",
    )
    forged = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "some-other-secret-that-is-long-enough-45",
        algorithm="HS256",
    )
    for headers in ({}, {"Authorization": f"Bearer {expired}"}, {"Authorization": f"Bearer {forged}"}):
        assert httpx.get(f"{servers[0]}/api/doctors", headers=headers).status_code == 401
