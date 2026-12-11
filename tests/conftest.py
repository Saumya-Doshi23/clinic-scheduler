import os
import socket
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/clinic_test")
os.environ.update(
    DATABASE_URL=DB_URL,
    DATABASE_URL_UNPOOLED="",
    JWT_SECRET="test-only-secret-that-is-long-enough-123",
    CLINIC_TIMEZONE="Asia/Kolkata",
    APP_URL="http://clinic.test",
    SMTP_HOST="127.0.0.1",
    SMTP_PORT="8625",
    SMTP_STARTTLS="false",
    SMTP_USER="",
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def database():
    for args in (["-m", "alembic", "upgrade", "head"], ["-m", "app.seed"]):
        subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def start_server() -> tuple[subprocess.Popen, str]:
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(f"{base}/api/health").raise_for_status()
            return process, base
        except httpx.HTTPError:
            time.sleep(0.1)
    process.kill()
    raise RuntimeError("Server did not start")


@pytest.fixture(scope="session")
def servers(database):
    """Two separate processes, like two instances in production."""
    running = [start_server(), start_server()]
    yield [base for _, base in running]
    for process, _ in running:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def token(servers) -> str:
    response = httpx.post(
        f"{servers[0]}/api/auth/register",
        json={"name": "Test Staff", "email": f"{uuid4().hex}@example.com", "password": "password123"},
    )
    return response.json()["access_token"]


@pytest.fixture
def api(servers, token):
    with httpx.Client(base_url=servers[0], headers={"Authorization": f"Bearer {token}"}) as client:
        yield client


@pytest.fixture
def day() -> str:
    """A future date; the table is emptied between tests."""
    from app.scheduling import clinic_now

    return (clinic_now().date() + timedelta(days=7)).isoformat()


@pytest.fixture(autouse=True)
def clean_appointments(database):
    from sqlalchemy import text

    from app.db import engine

    with engine.begin() as connection:
        connection.execute(text("TRUNCATE appointments, password_resets, doctor_leaves"))
