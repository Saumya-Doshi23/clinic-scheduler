"""Runs a third server in demo mode against a database of its own."""

import os
import subprocess
import sys

import httpx
import pytest

from conftest import DB_URL, ROOT, start_server

DEMO_DB = DB_URL.rsplit("/", 1)[0] + "/clinic_demo_test"


def run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


@pytest.fixture(scope="module")
def demo():
    import psycopg

    with psycopg.connect(DB_URL, autocommit=True) as connection:
        connection.execute("DROP DATABASE IF EXISTS clinic_demo_test WITH (FORCE)")
        connection.execute("CREATE DATABASE clinic_demo_test")
    before = dict(os.environ)
    os.environ.update(DATABASE_URL=DEMO_DB, DEMO_MODE="true")
    try:
        run("-m", "alembic", "upgrade", "head")
        run("-m", "app.seed")
        process, base = start_server()
    finally:
        os.environ.clear()
        os.environ.update(before)
    yield base
    process.terminate()
    process.wait(timeout=10)


def enter(base: str, role: str) -> httpx.Client:
    data = httpx.post(f"{base}/api/auth/demo", json={"role": role}).json()
    return httpx.Client(base_url=base, headers={"Authorization": f"Bearer {data['access_token']}"})


def reset(base: str):
    return httpx.get(f"{base}/api/cron/demo-reset", headers={"Authorization": "Bearer cron-test-secret"})


def test_every_role_has_sample_data(demo):
    assert httpx.get(f"{demo}/api/config").json() == {"demo": True}
    patient, doctor, admin = (enter(demo, role) for role in ("patient", "doctor", "admin"))
    pid = patient.get("/api/auth/me").json()["patient_id"]
    for part in ("visits", "prescriptions", "reports", "appointments"):
        assert patient.get(f"/api/patients/{pid}/{part}").json(), part
    report = patient.get(f"/api/patients/{pid}/reports").json()[0]["id"]
    assert patient.get(f"/api/reports/{report}/file").content.startswith(b"%PDF")
    assert doctor.get("/api/appointments/upcoming").json()
    assert len(admin.get("/api/patients").json()) == 8
    assert admin.get("/api/access-log").json()


def test_risky_actions_are_off(demo):
    patient, reception = enter(demo, "patient"), enter(demo, "reception")
    pid = patient.get("/api/auth/me").json()["patient_id"]
    upload = patient.post(
        f"/api/patients/{pid}/reports",
        data={"title": "Mine", "report_date": "2026-01-01"},
        files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert upload.status_code == 403
    body = {"name": "Stranger", "email": "stranger@example.com", "password": "password123"}
    assert httpx.post(f"{demo}/api/auth/register", json=body).status_code == 403
    assert httpx.post(f"{demo}/api/auth/forgot-password", json=body).status_code == 403
    assert reception.post("/api/patients", json=body).status_code == 403


def test_nightly_reset_restores_data_and_signs_out(demo):
    reception = enter(demo, "reception")
    assert reception.post("/api/patients", json={"name": "Scribble Test"}).status_code == 201
    assert httpx.get(f"{demo}/api/cron/demo-reset").status_code == 401
    assert reset(demo).json() == {"reset": True}
    assert reception.get("/api/patients").status_code == 401
    assert len(enter(demo, "reception").get("/api/patients").json()) == 8


def test_a_real_account_disables_wipe_and_one_click_login(demo):
    import psycopg

    with psycopg.connect(DEMO_DB, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO users (name, email, password_hash) VALUES ('Real', 'real@example.com', 'x')"
        )
    assert reset(demo).json() == {"reset": False}
    assert httpx.post(f"{demo}/api/auth/demo", json={"role": "admin"}).status_code == 404
    with psycopg.connect(DEMO_DB) as connection:
        assert connection.execute("SELECT count(*) FROM patients").fetchone()[0] == 8


def test_walk_in_patients_alone_stop_the_wipe(demo):
    import psycopg

    with psycopg.connect(DEMO_DB, autocommit=True) as connection:
        connection.execute("DELETE FROM users WHERE email = 'real@example.com'")
        connection.execute("DELETE FROM users WHERE email = 'demo-marker@clinic.demo'")
    assert reset(demo).json() == {"reset": False}
    assert httpx.post(f"{demo}/api/auth/demo", json={"role": "admin"}).status_code == 404
