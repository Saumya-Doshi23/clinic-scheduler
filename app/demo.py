"""The public showcase: made-up patients, one-click logins, a nightly reset."""

import secrets
from datetime import UTC, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AccessLog,
    Appointment,
    Doctor,
    Medicine,
    Patient,
    Prescription,
    Report,
    User,
    Visit,
)
from app.scheduling import clinic_now, slot_times
from app.security import hash_password

ACCOUNTS = {
    "patient": "ravi@clinic.demo",
    "doctor": "asha@clinic.demo",
    "reception": "reception@clinic.demo",
    "admin": "admin@clinic.demo",
}


def not_in_demo() -> None:
    if get_settings().demo_mode:
        raise HTTPException(403, "This is switched off in the public demo")


# A login nobody uses. Its presence says this database was filled by the demo.
MARKER = "demo-marker@clinic.demo"


def demo_is_safe(db: Session) -> bool:
    """Demo mode is on and the database is empty or was filled by the demo.

    Both the one-click logins and the nightly wipe depend on this, so switching
    DEMO_MODE on over a database that is in real use neither opens nor erases it.
    """
    if not get_settings().demo_mode:
        return False
    if db.scalar(select(exists().where(User.email.not_like("%@clinic.demo")))):
        return False
    if db.scalar(select(exists().where(User.email == MARKER))):
        return True
    # Walk-in patients have no login, so patients are checked as well as users.
    return not db.scalar(select(exists().where(User.id.is_not(None)))) and not db.scalar(
        select(exists().where(Patient.id.is_not(None)))
    )


def sample_pdf(lines: list[str]) -> bytes:
    """A small valid one-page PDF, so demo reports really open."""
    shown = ["SAMPLE REPORT - made-up data, not a real person", "", *lines]
    body = "BT /F1 13 Tf 50 780 Td 18 TL " + " ".join(
        "({}) Tj T*".format(line.replace("(", "[").replace(")", "]")) for line in shown
    )
    stream = (body + " ET").encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
    return out


# name, gender, age, blood group, allergies, phone
PEOPLE = [
    ("Ravi Patel", "Male", 31, "B+", "Penicillin", "90000 00001"),
    ("Meera Joshi", "Female", 27, "O+", "", "90000 00002"),
    ("Kunal Desai", "Male", 45, "A+", "Dust", "90000 00003"),
    ("Farida Sheikh", "Female", 52, "AB+", "", "90000 00004"),
    ("Harsh Trivedi", "Male", 19, "O-", "", "90000 00005"),
    ("Anjali Nair", "Female", 36, "B-", "Sulfa drugs", "90000 00006"),
    ("Imran Qureshi", "Male", 60, "A-", "", "90000 00007"),
    ("Pooja Rana", "Female", 24, "O+", "", "90000 00008"),
]

# patient, doctor, days ago, complaint, diagnosis, notes, follow-up in days,
# medicines as (name, per dose, morning, afternoon, night, days)
VISITS = [
    (0, 0, 2, "Fever and body ache", "Viral fever", "Rest and fluids.", 5,
     [("Paracetamol 500 mg", 1, True, False, True, 5), ("Vitamin D3", 1, True, False, False, 30)]),
    (0, 1, 40, "Tooth pain while chewing", "Cavity, lower molar", "Filling done.", None,
     [("Ibuprofen 400 mg", 1, True, False, True, 3)]),
    (0, 0, 120, "Acidity at night", "Gastritis", "Avoid late dinners.", None,
     [("Pantoprazole 40 mg", 1, True, False, False, 14)]),
    (1, 2, 10, "Itchy rash on arms", "Allergic dermatitis", "Use mild soap.", 14,
     [("Cetirizine 10 mg", 1, False, False, True, 10)]),
    (2, 0, 4, "Cough and blocked nose", "Allergic rhinitis", "Avoid dust.", None,
     [("Cetirizine 10 mg", 1, False, False, True, 7)]),
    (3, 0, 20, "Tiredness", "Low vitamin D", "Repeat test in two months.", 40,
     [("Vitamin D3", 1, True, False, False, 60)]),
    (5, 1, 7, "Bleeding gums", "Gingivitis", "Cleaning done.", 30, []),
]

# patient, title, days ago, lines
REPORTS = [
    (0, "Blood test (CBC)", 2, ["Haemoglobin: 14.1 g/dL", "WBC: 7,800 /uL", "Platelets: 2.4 lakh /uL"]),
    (0, "Blood sugar", 120, ["Fasting: 92 mg/dL", "After food: 128 mg/dL"]),
    (3, "Vitamin D", 20, ["25-OH Vitamin D: 14 ng/mL (low)"]),
    (6, "Lipid profile", 30, ["Total cholesterol: 214 mg/dL", "HDL: 42 mg/dL"]),
]

# days from today, doctor, slot number, patient
APPOINTMENTS = [
    (0, 0, 0, 2), (0, 0, 3, 3), (0, 0, 8, 6), (0, 0, 13, 7), (0, 1, 2, 5),
    (1, 0, 1, 1), (1, 0, 4, 4), (1, 0, 9, 2), (1, 2, 5, 1),
    (2, 1, 3, 0), (2, 0, 6, 3), (3, 0, 2, 7), (5, 0, 4, 0), (6, 2, 1, 5),
    (-2, 0, 2, 0), (-4, 0, 5, 2), (-10, 2, 3, 1),
]


def reset(db: Session) -> bool:
    """Replace everything with fresh sample data dated around today."""
    if not demo_is_safe(db):
        return False
    # Doctors stay. Ids keep counting up, so an old login token matches nobody.
    db.execute(
        text(
            "TRUNCATE access_log, attempts, appointments, prescriptions, visits, reports, "
            "reminders_sent, password_resets, doctor_leaves, patients, users, medicines CASCADE"
        )
    )
    from app.seed import DOCTORS, add_catalogue

    add_catalogue(db)
    doctors = [db.scalar(select(Doctor).where(Doctor.name == row[0])) for row in DOCTORS]
    medicines = {m.name: m for m in db.scalars(select(Medicine))}
    today = clinic_now().date()

    # Nobody knows these passwords: the demo is entered through its buttons.
    unusable = hash_password(secrets.token_urlsafe(32))

    def account(name, email, role, doctor_id=None):
        user = User(name=name, email=email, role=role, doctor_id=doctor_id, password_hash=unusable)
        db.add(user)
        return user

    account("Demo marker", MARKER, "patient")
    reception = account("Reception Desk", ACCOUNTS["reception"], "reception")
    account("Admin", ACCOUNTS["admin"], "admin")
    logins = [account(d.name, row[5], "doctor", d.id) for d, row in zip(doctors, DOCTORS)]

    patients = []
    for name, gender, age, blood, allergies, phone in PEOPLE:
        patient = Patient(
            name=name,
            gender=gender,
            date_of_birth=today.replace(year=today.year - age, month=1, day=15),
            blood_group=blood,
            allergies=allergies,
            phone=phone,
        )
        db.add(patient)
        patients.append(patient)
    patients[0].user = account(PEOPLE[0][0], ACCOUNTS["patient"], "patient")
    db.flush()

    for who, doctor, ago, complaint, diagnosis, notes, follow_up, items in VISITS:
        day = today - timedelta(days=ago)
        db.add(
            Visit(
                patient_id=patients[who].id,
                doctor_id=doctors[doctor].id,
                visit_date=day,
                complaint=complaint,
                diagnosis=diagnosis,
                notes=notes,
                follow_up_on=today + timedelta(days=follow_up) if follow_up else None,
                prescriptions=[
                    Prescription(
                        medicine_id=medicines[name].id,
                        per_dose=per,
                        morning=m,
                        afternoon=a,
                        night=n,
                        days=days,
                        # Older courses were collected; recent ones wait at the desk.
                        dispensed_at=datetime.now(UTC) - timedelta(days=ago) if ago > 5 else None,
                    )
                    for name, per, m, a, n, days in items
                ],
            )
        )

    for who, title, ago, lines in REPORTS:
        day = today - timedelta(days=ago)
        data = sample_pdf([f"Patient: {PEOPLE[who][0]}", f"Test: {title}", f"Date: {day:%d %b %Y}", "", *lines])
        db.add(
            Report(
                patient_id=patients[who].id,
                title=title,
                report_date=day,
                filename=f"sample-{len(title)}-{who}.pdf",
                content_type="application/pdf",
                size=len(data),
                data=data,
                uploaded_by=reception.id,
            )
        )

    for offset, doctor, slot, who in APPOINTMENTS:
        times: list[time] = slot_times(doctors[doctor])
        db.add(
            Appointment(
                doctor_id=doctors[doctor].id,
                patient_id=patients[who].id,
                slot_date=today + timedelta(days=offset),
                start_time=times[slot],
                booked_by=reception.id,
            )
        )

    db.flush()
    # A few entries so the admin's log is not empty on first look.
    for user, who, action in (
        (logins[0], 0, "Viewed check-ups"),
        (logins[0], 0, "Added a check-up"),
        (reception, 2, "Viewed appointments"),
        (logins[2], 1, "Viewed profile"),
    ):
        db.add(
            AccessLog(
                user_id=user.id, user_name=user.name, role=user.role, patient_id=patients[who].id, action=action
            )
        )
    db.commit()
    return True
