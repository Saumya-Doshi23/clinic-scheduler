"""Sample doctors, medicines and staff logins. Safe to run more than once.

Staff accounts are created only when STAFF_PASSWORD is set, so a deployment never
ends up with a password that is written in the code.
"""

import os
from datetime import time

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.models import Doctor, Medicine, User
from app.security import hash_password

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


def seed() -> None:
    password = os.environ.get("STAFF_PASSWORD", "")
    columns = ("name", "speciality", "day_start", "day_end", "slot_minutes")
    with SessionLocal() as db:
        rows = [dict(zip(columns, row[:5])) for row in DOCTORS]
        db.execute(insert(Doctor).values(rows).on_conflict_do_nothing(index_elements=["name"]))
        medicines = [{"name": name, "stock": stock} for name, stock in MEDICINES]
        db.execute(insert(Medicine).values(medicines).on_conflict_do_nothing(index_elements=["name"]))
        if len(password) >= 8:
            staff = [("Reception Desk", "reception@clinic.demo", "reception", None)]
            for name, *_, email in DOCTORS:
                doctor_id = db.scalar(select(Doctor.id).where(Doctor.name == name))
                staff.append((name, email, "doctor", doctor_id))
            for name, email, role, doctor_id in staff:
                if not db.scalar(select(User.id).where(User.email == email)):
                    db.add(
                        User(
                            name=name,
                            email=email,
                            role=role,
                            doctor_id=doctor_id,
                            password_hash=hash_password(password),
                        )
                    )
        # The admin can read every patient's record, so it has its own password.
        admin_password = os.environ.get("ADMIN_PASSWORD", "")
        email = "admin@clinic.demo"
        if len(admin_password) >= 12 and not db.scalar(select(User.id).where(User.email == email)):
            db.add(User(name="Admin", email=email, role="admin", password_hash=hash_password(admin_password)))
        db.commit()


if __name__ == "__main__":
    seed()
