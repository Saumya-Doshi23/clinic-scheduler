from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
from helpers import book, slot


def test_patient_books_and_reception_sees_it(new_patient, reception, day):
    patient = new_patient()
    assert slot(patient, day)["status"] == "free"
    assert book(patient, day).status_code == 201
    assert slot(reception, day)["patient_name"] == "Ravi Patel"


def test_twenty_requests_at_once_give_exactly_one_booking(servers, reception, new_patient, day):
    target = new_patient().patient_id
    barrier = Barrier(20)

    def attempt(number: int) -> int:
        headers = {"Authorization": f"Bearer {reception.token}"}
        with httpx.Client(base_url=servers[number % 2], headers=headers, timeout=30) as client:
            barrier.wait()
            return book(client, day, patient_id=target).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        assert sorted(pool.map(attempt, range(20))) == [201] + [409] * 19


def test_cancelled_slot_can_be_booked_again(new_patient, day):
    patient = new_patient()
    number = book(patient, day).json()["id"]
    assert patient.post(f"/api/appointments/{number}/cancel").status_code == 204
    assert patient.post(f"/api/appointments/{number}/cancel").status_code == 404
    assert book(patient, day).status_code == 201


def test_invalid_bookings_are_rejected(reception, new_patient, day):
    who = new_patient().patient_id
    for kwargs, code in [
        ({"day": day, "time": "10:07"}, 422),
        ({"day": day, "time": "08:00"}, 422),
        ({"day": "2020-01-01"}, 422),
        ({"day": "2999-01-01"}, 422),
        ({"day": day, "doctor_id": 999}, 404),
    ]:
        assert book(reception, patient_id=who, **kwargs).status_code == code, kwargs
    assert book(reception, day).status_code == 422  # no patient chosen


def test_patient_holds_at_most_five_upcoming_appointments(new_patient, day):
    patient = new_patient()
    times = ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]
    assert [book(patient, day, t).status_code for t in times] == [201] * 5 + [409]


def test_reschedule(new_patient, day):
    patient = new_patient()
    number = book(patient, day).json()["id"]
    body = {"doctor_id": 2, "date": day, "time": "12:00"}
    moved = patient.post(f"/api/appointments/{number}/reschedule", json=body)
    assert (moved.status_code, moved.json()["id"]) == (200, number)
    assert slot(patient, day)["status"] == "free"

    book(new_patient(), day, "11:00")
    body = {"doctor_id": 1, "date": day, "time": "11:00"}
    assert patient.post(f"/api/appointments/{number}/reschedule", json=body).status_code == 409
    assert slot(patient, day, "12:00", doctor_id=2)["appointment_id"] == number


def test_leave(doctor, other_doctor, new_patient, day):
    assert other_doctor.post("/api/doctors/1/leave", json={"date": day}).status_code == 403
    assert doctor.post("/api/doctors/1/leave", json={"date": day}).status_code == 204
    patient = new_patient()
    assert slot(patient, day)["status"] == "off"
    assert book(patient, day).status_code == 422
    assert doctor.delete("/api/doctors/1/leave", params={"date": day}).status_code == 204
    assert book(patient, day).status_code == 201
    assert doctor.post("/api/doctors/1/leave", json={"date": day}).status_code == 409
