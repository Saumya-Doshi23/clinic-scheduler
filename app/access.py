"""Who may see what, and the record of who did. Every permission rule lives here."""

from datetime import timedelta

from fastapi import Depends, HTTPException
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.models import AccessLog, Appointment, Patient, User, Visit
from app.security import current_user


def require(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your account cannot do this")
        return user

    return check


def treated_by(doctor_id: int):
    """SQL condition: the patient has an appointment or a check-up with this doctor."""
    return or_(
        exists().where(
            Appointment.patient_id == Patient.id,
            Appointment.doctor_id == doctor_id,
            Appointment.status == "booked",
        ),
        exists().where(Visit.patient_id == Patient.id, Visit.doctor_id == doctor_id),
    )


def log_access(db: Session, user: User, patient_id: int, action: str) -> None:
    """Add an entry to the caller's transaction; the caller commits.

    A patient using their own record is not logged. One screen asks for the same
    thing more than once, so a repeated view within a minute is one entry.
    """
    if user.role == "patient":
        return
    if action.startswith("Viewed"):
        recent = select(AccessLog.id).where(
            AccessLog.user_id == user.id,
            AccessLog.patient_id == patient_id,
            AccessLog.action == action,
            AccessLog.at > func.now() - timedelta(minutes=1),
        )
        if db.scalar(recent.limit(1)):
            return
    db.add(
        AccessLog(
            user_id=user.id,
            user_name=user.name,
            role=user.role,
            patient_id=patient_id,
            action=action[:120],
        )
    )


def get_patient(db: Session, user: User, patient_id: int, *roles: str) -> Patient:
    """Return the patient only if `user` has one of `roles` and a link to this patient.

    Someone else's record answers 404, the same as a record that does not exist,
    so ids cannot be probed.
    """
    if user.role not in roles:
        raise HTTPException(403, "Your account cannot do this")
    query = select(Patient).where(Patient.id == patient_id)
    if user.role == "patient":
        query = query.where(Patient.user_id == user.id)
    elif user.role == "doctor":
        query = query.where(treated_by(user.doctor_id))
    patient = db.scalar(query)
    if patient is None:
        raise HTTPException(404, "Patient not found")
    return patient
