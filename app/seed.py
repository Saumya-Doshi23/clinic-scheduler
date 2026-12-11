"""Adds sample doctors. Safe to run more than once."""

from datetime import time

from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.models import Doctor

DOCTORS = [
    ("Dr. Asha Mehta", "General Physician", time(9), time(17), 30),
    ("Dr. Rohan Shah", "Dentist", time(10), time(18), 30),
    ("Dr. Neha Iyer", "Dermatologist", time(11), time(19), 20),
]


def seed() -> None:
    columns = ("name", "speciality", "day_start", "day_end", "slot_minutes")
    with SessionLocal() as db:
        rows = [dict(zip(columns, row)) for row in DOCTORS]
        db.execute(insert(Doctor).values(rows).on_conflict_do_nothing(index_elements=["name"]))
        db.commit()


if __name__ == "__main__":
    seed()
