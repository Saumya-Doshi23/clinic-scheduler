from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
from helpers import book


def medicine(reception, stock: int) -> dict:
    return reception.post("/api/medicines", json={"name": f"Med {uuid4().hex[:8]}", "stock": stock}).json()


def check_up(doctor, patient, day, medicine_id: int, days: int = 5):
    book(patient, day)
    item = {"medicine_id": medicine_id, "per_dose": 1, "morning": True, "night": True, "days": days}
    body = {"complaint": "Fever", "diagnosis": "Viral fever", "prescriptions": [item]}
    return doctor.post(f"/api/patients/{patient.patient_id}/visits", json=body)


def stock_of(reception, medicine_id: int) -> int:
    return next(m["stock"] for m in reception.get("/api/medicines").json() if m["id"] == medicine_id)


def test_check_up_appears_in_history_and_prescriptions(doctor, reception, new_patient, day):
    patient, med = new_patient(), medicine(reception, 100)
    assert check_up(doctor, patient, day, med["id"]).status_code == 201
    [visit] = patient.get(f"/api/patients/{patient.patient_id}/visits").json()
    assert visit["diagnosis"] == "Viral fever"
    [item] = reception.get(f"/api/patients/{patient.patient_id}/prescriptions").json()
    assert (item["quantity"], item["active"], item["dispensed"]) == (10, True, False)


def test_dispensing_reduces_stock_once(doctor, reception, new_patient, day):
    patient, med = new_patient(), medicine(reception, 25)
    item = check_up(doctor, patient, day, med["id"]).json()["prescriptions"][0]["id"]
    url = f"/api/prescriptions/{item}/dispense"
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(lambda _: reception.post(url).status_code, range(5)))
    assert codes == [204] + [409] * 4
    assert stock_of(reception, med["id"]) == 15


def test_stock_never_goes_below_zero(doctor, reception, new_patient, day):
    patient, med = new_patient(), medicine(reception, 3)
    item = check_up(doctor, patient, day, med["id"]).json()["prescriptions"][0]["id"]
    assert reception.post(f"/api/prescriptions/{item}/dispense").status_code == 409
    assert stock_of(reception, med["id"]) == 3
    assert reception.post(f"/api/medicines/{med['id']}/stock", json={"add": 20}).json()["stock"] == 23
    assert reception.post(f"/api/prescriptions/{item}/dispense").status_code == 204


def test_daily_reminder_goes_once_and_only_to_those_who_asked(
    servers, doctor, reception, new_patient, day, inbox
):
    med = medicine(reception, 50)
    wants, silent = new_patient("Wants Mail"), new_patient("No Mail")
    wants.put(f"/api/patients/{wants.patient_id}", json={"name": "Wants Mail", "reminders": True})
    check_up(doctor, wants, day, med["id"])
    book(silent, day, "11:00")
    item = {"medicine_id": med["id"], "per_dose": 1, "morning": True, "days": 3}
    body = {"complaint": "Cough", "diagnosis": "Cold", "prescriptions": [item]}
    doctor.post(f"/api/patients/{silent.patient_id}/visits", json=body)

    url = f"{servers[0]}/api/cron/medicine-reminders"
    assert httpx.get(url).status_code == 401
    headers = {"Authorization": "Bearer cron-test-secret"}
    assert httpx.get(url, headers=headers).json() == {"sent": 1}
    assert httpx.get(url, headers=headers).json() == {"sent": 0}
    [mail] = inbox.to(wants.email)
    assert med["name"] in mail
    assert inbox.to(silent.email, wait=0.3) == []


def test_walk_in_profile_can_claim_a_login(servers, reception, inbox):
    email = f"{uuid4().hex}@example.com"
    created = reception.post("/api/patients", json={"name": "Walk In", "email": email})
    assert created.status_code == 201
    assert reception.post("/api/patients", json={"name": "Again", "email": email}).status_code == 409
    httpx.post(f"{servers[0]}/api/auth/forgot-password", json={"email": email})
    token = inbox.to(email)[0].split("#reset=")[1].split()[0]
    body = {"token": token, "password": "my-own-password"}
    assert httpx.post(f"{servers[0]}/api/auth/reset-password", json=body).status_code == 200
    login = httpx.post(f"{servers[0]}/api/auth/login", json={"email": email, "password": "my-own-password"})
    assert login.json()["patient_id"] == created.json()["id"]
