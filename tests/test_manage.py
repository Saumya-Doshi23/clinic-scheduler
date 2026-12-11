from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def book(api, day: str, time: str = "10:00", name: str = "Ravi Patel", doctor_id: int = 1):
    body = {"doctor_id": doctor_id, "date": day, "time": time, "patient_name": name}
    return api.post("/api/appointments", json=body)


def move(api, appointment_id: int, day: str, time: str, doctor_id: int = 1):
    body = {"doctor_id": doctor_id, "date": day, "time": time}
    return api.post(f"/api/appointments/{appointment_id}/reschedule", json=body)


def statuses(api, day: str, doctor_id: int = 1) -> dict:
    slots = api.get(f"/api/doctors/{doctor_id}/slots", params={"date": day}).json()
    return {s["time"]: s["status"] for s in slots}


def test_reschedule_keeps_the_booking_number_and_frees_the_old_slot(api, day):
    number = book(api, day).json()["id"]
    moved = move(api, number, day, "12:00", doctor_id=2)
    assert moved.status_code == 200
    assert moved.json()["id"] == number
    assert statuses(api, day)["10:00"] == "free"
    assert statuses(api, day, doctor_id=2)["12:00"] == "booked"


def test_failed_reschedule_leaves_the_booking_where_it_was(api, day):
    number = book(api, day).json()["id"]
    book(api, day, "11:00", "Meera Joshi")
    assert move(api, number, day, "11:00").status_code == 409
    assert move(api, number, day, "11:07").status_code == 422
    assert move(api, 999999, day, "12:00").status_code == 404
    assert statuses(api, day)["10:00"] == "booked"


def test_two_appointments_moving_into_one_slot_at_once(api, day):
    ids = [book(api, day, t).json()["id"] for t in ("10:00", "11:00")]
    barrier = Barrier(2)

    def attempt(number):
        barrier.wait()
        return move(api, number, day, "12:00").status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, ids)) == [200, 409]


def test_leave_blocks_booking_until_removed(api, day):
    assert api.post("/api/doctors/1/leave", json={"date": day}).status_code == 204
    assert set(statuses(api, day).values()) == {"off"}
    assert book(api, day).status_code == 422
    assert api.delete("/api/doctors/1/leave", params={"date": day}).status_code == 204
    assert book(api, day).status_code == 201


def test_leave_is_refused_while_patients_are_booked(api, day):
    book(api, day)
    response = api.post("/api/doctors/1/leave", json={"date": day})
    assert response.status_code == 409
    assert "1 booked" in response.json()["detail"]


def test_search_finds_upcoming_patients_by_part_of_the_name(api, day):
    book(api, day, name="Ravi Patel")
    cancelled = book(api, day, "11:00", "Ravindra Shah").json()["id"]
    api.post(f"/api/appointments/{cancelled}/cancel")
    names = lambda q: [a["patient_name"] for a in api.get("/api/appointments", params={"search": q}).json()]
    assert names("ravi") == ["Ravi Patel"]
    assert names("%%") == []  # wildcards are treated as plain text
