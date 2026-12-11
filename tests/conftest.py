import os
import socket
import subprocess
import sys
import time
from datetime import timedelta
from email import message_from_bytes
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from aiosmtpd.controller import Controller

ROOT = Path(__file__).resolve().parent.parent
DB_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/clinic_test")
SECRET = "test-only-secret-that-is-long-enough-123"
STAFF_PASSWORD = "staff-password-1"
ADMIN_PASSWORD = "admin-password-for-tests"
os.environ.update(
    DATABASE_URL=DB_URL,
    DATABASE_URL_UNPOOLED="",
    JWT_SECRET=SECRET,
    CLINIC_TIMEZONE="Asia/Kolkata",
    APP_URL="http://clinic.test",
    SMTP_HOST="127.0.0.1",
    SMTP_PORT="8625",
    SMTP_STARTTLS="false",
    SMTP_USER="",
    CRON_SECRET="cron-test-secret",
    STAFF_PASSWORD=STAFF_PASSWORD,
    ADMIN_PASSWORD=ADMIN_PASSWORD,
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


@pytest.fixture(autouse=True)
def clean(database):
    from sqlalchemy import text

    from app.db import engine

    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE appointments, prescriptions, visits, reports, reminders_sent, "
                "password_resets, doctor_leaves, access_log, attempts CASCADE"
            )
        )
        connection.execute(text("UPDATE patients SET reminders = false"))


def client_for(base: str, data: dict) -> httpx.Client:
    client = httpx.Client(
        base_url=base, headers={"Authorization": f"Bearer {data['access_token']}"}, timeout=30
    )
    client.token = data["access_token"]
    client.patient_id = data.get("patient_id")
    return client


def staff(base: str, email: str) -> httpx.Client:
    body = {"email": email, "password": STAFF_PASSWORD}
    return client_for(base, httpx.post(f"{base}/api/auth/login", json=body).json())


@pytest.fixture
def admin(servers):
    body = {"email": "admin@clinic.demo", "password": ADMIN_PASSWORD}
    return client_for(servers[0], httpx.post(f"{servers[0]}/api/auth/login", json=body).json())


@pytest.fixture
def reception(servers):
    return staff(servers[0], "reception@clinic.demo")


@pytest.fixture
def doctor(servers):
    """Dr. Asha Mehta, doctor id 1."""
    return staff(servers[0], "asha@clinic.demo")


@pytest.fixture
def other_doctor(servers):
    return staff(servers[0], "rohan@clinic.demo")


@pytest.fixture
def new_patient(servers):
    def make(name: str = "Ravi Patel") -> httpx.Client:
        body = {"name": name, "email": f"{uuid4().hex}@example.com", "password": "password123"}
        client = client_for(servers[0], httpx.post(f"{servers[0]}/api/auth/register", json=body).json())
        client.email = body["email"]
        return client

    return make


@pytest.fixture
def day() -> str:
    from app.scheduling import clinic_now

    return (clinic_now().date() + timedelta(days=7)).isoformat()


class Inbox:
    def __init__(self):
        self.messages = []

    async def handle_DATA(self, server, session, envelope):
        self.messages.append(message_from_bytes(envelope.content))
        return "250 OK"

    def to(self, email: str, wait: float = 3) -> list[str]:
        deadline = time.time() + wait
        while True:
            found = [m.get_payload(decode=True).decode() for m in self.messages if m["To"] == email]
            if found or time.time() > deadline:
                return found
            time.sleep(0.05)


@pytest.fixture
def inbox():
    box = Inbox()
    controller = Controller(box, hostname="127.0.0.1", port=8625)
    controller.start()
    yield box
    controller.stop()
