def book(client, day: str, time: str = "10:00", doctor_id: int = 1, patient_id: int | None = None):
    body = {"doctor_id": doctor_id, "date": day, "time": time, "patient_id": patient_id}
    return client.post("/api/appointments", json=body)


def slot(client, day: str, time: str = "10:00", doctor_id: int = 1) -> dict:
    slots = client.get(f"/api/doctors/{doctor_id}/slots", params={"date": day}).json()
    return next(s for s in slots if s["time"] == time)
