"""The rules that matter most: nobody reads another person's medical data."""

import time

from helpers import book, slot

PDF = b"%PDF-1.4 test report"


def upload(client, patient_id: int, content: bytes = PDF, name: str = "cbc.pdf"):
    return client.post(
        f"/api/patients/{patient_id}/reports",
        data={"title": "Blood test", "report_date": "2026-01-15"},
        files={"file": (name, content, "application/pdf")},
    )


def test_patient_cannot_reach_another_patient(new_patient, day):
    victim, attacker = new_patient("Meera Joshi"), new_patient("Someone Else")
    number = book(victim, day).json()["id"]
    report = upload(victim, victim.patient_id).json()["id"]
    pid = victim.patient_id

    for path in ("", "/appointments", "/visits", "/prescriptions", "/reports"):
        assert attacker.get(f"/api/patients/{pid}{path}").status_code == 404, path
    assert attacker.get(f"/api/reports/{report}/file").status_code == 404
    assert attacker.delete(f"/api/reports/{report}").status_code == 404
    assert upload(attacker, pid).status_code == 404
    assert attacker.put(f"/api/patients/{pid}", json={"name": "Hacked"}).status_code == 404
    assert attacker.post(f"/api/appointments/{number}/cancel").status_code == 404
    body = {"doctor_id": 1, "date": day, "time": "12:00"}
    assert attacker.post(f"/api/appointments/{number}/reschedule", json=body).status_code == 404

    seen = slot(attacker, day)
    assert seen["status"] == "booked"
    assert seen["patient_name"] is None and seen["appointment_id"] is None
    # Asking to book "for" someone else still books for yourself.
    assert book(attacker, day, "11:00", patient_id=pid).json()["patient_id"] == attacker.patient_id


def test_patient_cannot_use_staff_features(new_patient):
    patient = new_patient()
    assert patient.get("/api/patients").status_code == 403
    assert patient.get("/api/medicines").status_code == 403
    assert patient.post("/api/prescriptions/1/dispense").status_code == 403
    own_visit = {"complaint": "cough", "diagnosis": "cold"}
    assert patient.post(f"/api/patients/{patient.patient_id}/visits", json=own_visit).status_code == 403


def test_reception_does_not_see_medical_records(reception, new_patient):
    patient = new_patient()
    report = upload(patient, patient.patient_id).json()["id"]
    for path in ("visits", "reports"):
        assert reception.get(f"/api/patients/{patient.patient_id}/{path}").status_code == 403
    assert reception.get(f"/api/reports/{report}/file").status_code == 403


def test_doctor_sees_only_their_own_patients(doctor, other_doctor, new_patient, day):
    patient = new_patient()
    pid = patient.patient_id
    assert doctor.get(f"/api/patients/{pid}").status_code == 404
    book(patient, day)
    assert doctor.get(f"/api/patients/{pid}").status_code == 200
    assert other_doctor.get(f"/api/patients/{pid}/visits").status_code == 404
    assert slot(other_doctor, day)["patient_name"] is None


def test_upload_checks_content_size_and_serves_as_attachment(new_patient):
    patient = new_patient()
    pid = patient.patient_id
    assert upload(patient, pid, b"<script>alert(1)</script>", "x.pdf").status_code == 415
    assert upload(patient, pid, PDF + b"0" * (4 * 1024 * 1024)).status_code == 413
    saved = upload(patient, pid, name='../../a"b.pdf').json()
    assert "/" not in saved["filename"] and '"' not in saved["filename"]
    download = patient.get(f"/api/reports/{saved['id']}/file")
    assert download.content == PDF
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["x-content-type-options"] == "nosniff"


def test_doctor_cancels_only_own_appointments(doctor, other_doctor, new_patient, day, inbox):
    patient = new_patient()
    number = book(patient, day).json()["id"]
    assert other_doctor.post(f"/api/appointments/{number}/cancel").status_code == 404
    assert other_doctor.get("/api/appointments/upcoming").json() == []
    assert patient.get("/api/appointments/upcoming").status_code == 403
    assert [a["id"] for a in doctor.get("/api/appointments/upcoming").json()] == [number]

    assert doctor.post(f"/api/appointments/{number}/cancel").status_code == 204
    assert slot(patient, day)["status"] == "free"
    assert doctor.get("/api/appointments/upcoming").json() == []
    for _ in range(50):
        if inbox.messages:
            break
        time.sleep(0.1)
    assert len(inbox.messages) == 1


def test_doctor_sees_history_written_by_another_doctor(doctor, other_doctor, new_patient, day):
    patient = new_patient()
    pid = patient.patient_id
    upload(patient, pid)
    book(patient, day, doctor_id=2)
    visit = {"complaint": "toothache", "diagnosis": "cavity"}
    assert other_doctor.post(f"/api/patients/{pid}/visits", json=visit).status_code == 201
    book(patient, day, "11:00")
    assert [v["diagnosis"] for v in doctor.get(f"/api/patients/{pid}/visits").json()] == ["cavity"]
    assert len(doctor.get(f"/api/patients/{pid}/reports").json()) == 1


def test_admin_reads_every_record_but_changes_nothing(admin, new_patient, day):
    patient = new_patient(f"Admin Check {time.time_ns()}")
    name = patient.get(f"/api/patients/{patient.patient_id}").json()["name"]
    pid = patient.patient_id
    number = book(patient, day).json()["id"]
    report = upload(patient, pid).json()["id"]

    assert pid in [p["id"] for p in admin.get("/api/patients", params={"search": name}).json()]
    for path in ("", "/appointments", "/visits", "/prescriptions", "/reports"):
        assert admin.get(f"/api/patients/{pid}{path}").status_code == 200, path
    assert admin.get(f"/api/reports/{report}/file").content == PDF

    visit = {"complaint": "cough", "diagnosis": "cold"}
    assert admin.post(f"/api/patients/{pid}/visits", json=visit).status_code == 403
    assert upload(admin, pid).status_code == 403
    assert admin.delete(f"/api/reports/{report}").status_code == 403
    assert admin.put(f"/api/patients/{pid}", json={"name": "Changed"}).status_code == 403
    assert admin.post("/api/patients", json={"name": "New Person"}).status_code == 403
    assert admin.post(f"/api/appointments/{number}/cancel").status_code == 403
    assert book(admin, day, "11:00", patient_id=pid).status_code == 403
    assert admin.post("/api/doctors/1/leave", json={"date": day}).status_code == 403
    assert admin.post("/api/prescriptions/1/dispense").status_code == 403
