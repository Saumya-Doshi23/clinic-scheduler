from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx


def booking(day: str, time: str = "10:00", doctor_id: int = 1, name: str = "Ravi Patel") -> dict:
    return {"doctor_id": doctor_id, "date": day, "time": time, "patient_name": name}


def slot(api, day: str, time: str = "10:00") -> dict:
    slots = api.get("/api/doctors/1/slots", params={"date": day}).json()
    return next(s for s in slots if s["time"] == time)


def test_book_then_see_it_in_the_day_view(api, day):
    assert slot(api, day)["status"] == "free"
    response = api.post("/api/appointments", json=booking(day))
    assert response.status_code == 201
    assert slot(api, day) == {
        "time": "10:00",
        "status": "booked",
        "appointment_id": response.json()["id"],
        "patient_name": "Ravi Patel",
    }


def test_same_slot_cannot_be_booked_twice(api, day):
    assert api.post("/api/appointments", json=booking(day)).status_code == 201
    assert api.post("/api/appointments", json=booking(day)).status_code == 409


def test_twenty_requests_at_once_give_exactly_one_booking(servers, token, day):
    barrier = Barrier(20)

    def attempt(number: int) -> int:
        with httpx.Client(
            base_url=servers[number % 2], headers={"Authorization": f"Bearer {token}"}, timeout=30
        ) as client:
            barrier.wait()
            return client.post("/api/appointments", json=booking(day)).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        codes = list(pool.map(attempt, range(20)))
    assert sorted(codes) == [201] + [409] * 19


def test_cancelled_slot_can_be_booked_again(api, day):
    first = api.post("/api/appointments", json=booking(day)).json()
    assert api.post(f"/api/appointments/{first['id']}/cancel").status_code == 204
    assert api.post(f"/api/appointments/{first['id']}/cancel").status_code == 404
    assert slot(api, day)["status"] == "free"
    assert api.post("/api/appointments", json=booking(day)).status_code == 201


def test_invalid_bookings_are_rejected(api, day):
    for body, code in [
        (booking(day, time="10:07"), 422),  # not on a slot boundary
        (booking(day, time="08:00"), 422),  # before working hours
        (booking("2020-01-01"), 422),  # in the past
        (booking("2999-01-01"), 422),  # too far ahead
        (booking(day, name=" "), 422),
        (booking(day, doctor_id=999), 404),
    ]:
        assert api.post("/api/appointments", json=body).status_code == code, body
