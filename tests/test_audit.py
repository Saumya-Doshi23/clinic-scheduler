from helpers import book
from test_permissions import upload


def entries(admin, patient_id: int) -> list[tuple[str, str]]:
    rows = admin.get("/api/access-log").json()
    return [(r["role"], r["action"]) for r in reversed(rows) if r["patient_id"] == patient_id]


def test_staff_access_is_logged_and_only_admin_reads_it(
    admin, doctor, other_doctor, reception, new_patient, day
):
    patient = new_patient()
    pid = patient.patient_id
    book(patient, day)
    report = upload(patient, pid).json()["id"]
    patient.get(f"/api/patients/{pid}/visits")
    assert entries(admin, pid) == [], "a patient reading their own record is not logged"

    # A refused request opens nothing, so it adds nothing.
    assert other_doctor.get(f"/api/patients/{pid}").status_code == 404
    assert reception.get(f"/api/patients/{pid}/visits").status_code == 403
    assert entries(admin, pid) == []

    doctor.get(f"/api/patients/{pid}/visits")
    doctor.get(f"/api/patients/{pid}/visits")
    doctor.get(f"/api/reports/{report}/file")
    doctor.get(f"/api/reports/{report}/file")
    reception.put(f"/api/patients/{pid}", json={"name": "Ravi Patel"})
    admin.get(f"/api/patients/{pid}")
    assert entries(admin, pid) == [
        ("doctor", "Viewed check-ups"),
        ("doctor", "Downloaded report: Blood test"),
        ("doctor", "Downloaded report: Blood test"),
        ("reception", "Edited profile"),
        ("admin", "Viewed profile"),
    ]

    for client in (patient, doctor, reception):
        assert client.get("/api/access-log").status_code == 403
    assert admin.delete("/api/access-log").status_code in (404, 405)
