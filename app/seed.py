"""Sample doctors, medicines and staff logins. Safe to run more than once.

Staff accounts are created only when STAFF_PASSWORD is set, so a deployment never
ends up with a password that is written in the code.
"""

import os
from datetime import time

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.db import SessionLocal
from app.models import Doctor, Medicine, User
from app.security import hash_password, verify_password

DOCTORS = [
    ("Dr. Asha Mehta", "General Physician", time(9), time(17), 30, "asha@clinic.demo"),
    ("Dr. Rohan Shah", "Dentist", time(10), time(18), 30, "rohan@clinic.demo"),
    ("Dr. Neha Iyer", "Dermatologist", time(11), time(19), 20, "neha@clinic.demo"),
]
MEDICINES = [
    ("Paracetamol 500 mg", 400),
    ("Amoxicillin 500 mg", 150),
    ("Cetirizine 10 mg", 200),
    ("Pantoprazole 40 mg", 120),
    ("Ibuprofen 400 mg", 15),
    ("Vitamin D3", 80),
]


def upsert_account(db, name, email, role, password, doctor_id=None) -> None:
    """Create a staff login, or change its password if the setting changed.

    These addresses cannot receive email, so redeploying with a new value is how
    a staff password is replaced. Doing so signs out the old sessions.
    """
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        db.add(
            User(name=name, email=email, role=role, doctor_id=doctor_id, password_hash=hash_password(password))
        )
    elif not verify_password(password, user.password_hash):
        user.password_hash = hash_password(password)
        user.token_version += 1


def add_catalogue(db) -> None:
    columns = ("name", "speciality", "day_start", "day_end", "slot_minutes")
    rows = [dict(zip(columns, row[:5])) for row in DOCTORS]
    db.execute(insert(Doctor).values(rows).on_conflict_do_nothing(index_elements=["name"]))
    medicines = [{"name": name, "stock": stock} for name, stock in MEDICINES]
    db.execute(insert(Medicine).values(medicines).on_conflict_do_nothing(index_elements=["name"]))


def seed() -> None:
    if get_settings().demo_mode:
        from app.demo import reset

        with SessionLocal() as db:
            if not reset(db):
                print("DEMO_MODE: this database is in use, so no demo data was loaded. Use an empty one.")
        return

    password = os.environ.get("STAFF_PASSWORD", "")
    admin_password = os.environ.get("ADMIN_PASSWORD", "")
    with SessionLocal() as db:
        # Once used normally, a former demo database must never be wiped again.
        db.execute(delete(User).where(User.email == "demo-marker@clinic.demo"))
        add_catalogue(db)
        if len(password) >= 8:
            upsert_account(db, "Reception Desk", "reception@clinic.demo", "reception", password)
            for name, *_, email in DOCTORS:
                doctor_id = db.scalar(select(Doctor.id).where(Doctor.name == name))
                upsert_account(db, name, email, "doctor", password, doctor_id)
        # The admin can read every patient's record, so it needs its own password.
        if len(admin_password) >= 12 and admin_password != password:
            upsert_account(db, "Admin", "admin@clinic.demo", "admin", admin_password)
        db.commit()


if __name__ == "__main__":
    seed()
