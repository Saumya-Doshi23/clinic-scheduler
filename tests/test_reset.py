import re
import time
from email import message_from_bytes
from uuid import uuid4

import httpx
import pytest
from aiosmtpd.controller import Controller


class Inbox:
    def __init__(self):
        self.messages = []

    async def handle_DATA(self, server, session, envelope):
        self.messages.append(message_from_bytes(envelope.content))
        return "250 OK"

    def tokens_for(self, email: str, wait: float = 3) -> list[str]:
        deadline = time.time() + wait
        while time.time() < deadline:
            found = [
                re.search(r"#reset=([\w-]+)", m.get_payload(decode=True).decode()).group(1)
                for m in self.messages
                if m["To"] == email
            ]
            if found:
                return found
            time.sleep(0.05)
        return []


@pytest.fixture
def inbox():
    box = Inbox()
    controller = Controller(box, hostname="127.0.0.1", port=8625)
    controller.start()
    yield box
    controller.stop()


@pytest.fixture
def account(servers):
    email = f"{uuid4().hex}@example.com"
    body = {"name": "Meera", "email": email, "password": "old-password"}
    token = httpx.post(f"{servers[0]}/api/auth/register", json=body).json()["access_token"]
    return email, token


def test_reset_changes_password_and_signs_out_old_logins(servers, inbox, account):
    base, (email, old_login) = servers[0], account
    assert httpx.post(f"{base}/api/auth/forgot-password", json={"email": email}).status_code == 202
    token = inbox.tokens_for(email)[0]

    body = {"token": token, "password": "new-password"}
    assert httpx.post(f"{base}/api/auth/reset-password", json=body).status_code == 200
    assert httpx.post(f"{base}/api/auth/reset-password", json=body).status_code == 400  # single use

    def login(password):
        return httpx.post(f"{base}/api/auth/login", json={"email": email, "password": password}).status_code

    assert login("old-password") == 401
    assert login("new-password") == 200
    headers = {"Authorization": f"Bearer {old_login}"}
    assert httpx.get(f"{base}/api/doctors", headers=headers).status_code == 401


def test_unknown_email_gets_the_same_answer_and_no_mail(servers, inbox, account):
    url = f"{servers[0]}/api/auth/forgot-password"
    unknown = f"{uuid4().hex}@example.com"
    assert (
        httpx.post(url, json={"email": unknown}).json() == httpx.post(url, json={"email": account[0]}).json()
    )
    assert inbox.tokens_for(unknown, wait=0.5) == []


def test_repeat_requests_send_one_mail(servers, inbox, account):
    for _ in range(3):
        httpx.post(f"{servers[0]}/api/auth/forgot-password", json={"email": account[0]})
    inbox.tokens_for(account[0])
    time.sleep(0.5)
    assert len(inbox.tokens_for(account[0])) == 1


def test_expired_link_is_refused(servers, inbox, account):
    from sqlalchemy import text

    from app.db import engine

    httpx.post(f"{servers[0]}/api/auth/forgot-password", json={"email": account[0]})
    token = inbox.tokens_for(account[0])[0]
    with engine.begin() as connection:
        connection.execute(text("UPDATE password_resets SET expires_at = now() - interval '1 minute'"))
    body = {"token": token, "password": "new-password"}
    assert httpx.post(f"{servers[0]}/api/auth/reset-password", json=body).status_code == 400
