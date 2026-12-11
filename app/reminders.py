"""A once-a-day email listing the medicines to take today."""

import hmac
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db import get_db
from app.demo import reset
from app.mailer import send_mail
from app.models import Patient, Prescription, ReminderSent, Visit
from app.scheduling import clinic_now

router = APIRouter(prefix="/api/cron", tags=["cron"])


def send_due_reminders(db: Session) -> int:
    today = clinic_now().date()
    rows = db.scalars(
        select(Prescription)
        .join(Prescription.visit)
        .join(Patient, Patient.id == Visit.patient_id)
        .options(selectinload(Prescription.medicine), selectinload(Prescription.visit))
        .where(
            Patient.reminders,
            Patient.user_id.is_not(None),
            Visit.visit_date <= today,
            Visit.visit_date >= today - timedelta(days=90),
        )
        .order_by(Prescription.id)
    )
    due: dict[int, list[str]] = {}
    for p in rows:
        if today <= p.visit.visit_date + timedelta(days=p.days - 1):
            line = f"- {p.medicine.name}: {p.per_dose} in the {', '.join(p.times)}"
            due.setdefault(p.visit.patient_id, []).append(line)

    sent = 0
    for patient_id, lines in due.items():
        # Record first: if the job runs twice, the second run finds the row and skips.
        new = db.scalar(
            insert(ReminderSent)
            .values(patient_id=patient_id, day=today)
            .on_conflict_do_nothing()
            .returning(ReminderSent.patient_id)
        )
        if new is None:
            continue
        patient = db.get(Patient, patient_id)
        body = f"Hello {patient.name},\n\nYour medicines for today:\n" + "\n".join(lines)
        body += "\n\nYou can turn these emails off in your profile."
        if send_mail(patient.user.email, "Your medicines for today", body):
            db.commit()
            sent += 1
        else:
            db.rollback()  # try again on the next run
    return sent


def from_scheduler(authorization: str = Header(default="")) -> None:
    secret = get_settings().cron_secret
    if not secret or not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Not allowed")


@router.get("/medicine-reminders", dependencies=[Depends(from_scheduler)])
def run(db: Session = Depends(get_db)) -> dict[str, int]:
    return {"sent": send_due_reminders(db)}


@router.get("/demo-reset", dependencies=[Depends(from_scheduler)])
def demo_reset(db: Session = Depends(get_db)) -> dict[str, bool]:
    """Does nothing unless this is the public demo."""
    return {"reset": reset(db)}
