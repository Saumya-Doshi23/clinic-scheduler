"""Who may see what. Every permission rule lives here."""

from fastapi import Depends, HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.models import Appointment, Patient, User, Visit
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
