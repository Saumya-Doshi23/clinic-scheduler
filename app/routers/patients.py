import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.access import get_patient, log_access, require, treated_by
from app.config import get_settings
from app.db import get_db
from app.models import Patient, User
from app.schemas import PatientIn, PatientOut, ProfileIn
from app.security import current_user, hash_password

router = APIRouter(prefix="/api/patients", tags=["patients"])


def as_out(patient: Patient) -> PatientOut:
    out = PatientOut.model_validate(patient)
    out.email = patient.user.email if patient.user else ""
    return out


@router.get("", response_model=list[PatientOut])
def directory(
    search: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(require("reception", "doctor", "admin")),
):
    query = select(Patient).options(joinedload(Patient.user)).order_by(Patient.name).limit(50)
    if user.role == "doctor":
        query = query.where(treated_by(user.doctor_id))
    if text := search.strip()[:80]:
        query = query.where(
            or_(
                Patient.name.icontains(text, autoescape=True),
                Patient.phone.icontains(text, autoescape=True),
            )
        )
    return [as_out(p) for p in db.scalars(query)]


@router.post("", response_model=PatientOut, status_code=201)
def create(
    body: PatientIn, db: Session = Depends(get_db), user: User = Depends(require("reception"))
) -> PatientOut:
    """A walk-in profile. With an email, the patient can use "Forgot password" to log in."""
    if body.email and get_settings().demo_mode:
        raise HTTPException(403, "The public demo does not store email addresses")
    patient = Patient(**body.model_dump(exclude={"email"}))
    if body.email:
        # An unguessable password: only the owner of the mailbox can replace it.
        patient.user = User(
            name=body.name,
            email=body.email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="patient",
        )
    db.add(patient)
    try:
        db.flush()
        log_access(db, user, patient.id, "Created the profile")
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "This email already has an account. Search for the patient.") from None
    return as_out(patient)


@router.get("/{patient_id}", response_model=PatientOut)
def profile(patient_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    patient = get_patient(db, user, patient_id, "patient", "doctor", "reception", "admin")
    log_access(db, user, patient_id, "Viewed profile")
    db.commit()
    return as_out(patient)


@router.put("/{patient_id}", response_model=PatientOut)
def update_profile(
    patient_id: int,
    body: ProfileIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    patient = get_patient(db, user, patient_id, "patient", "reception")
    values = body.model_dump()
    # Reminder emails are the patient's own choice.
    if user.role != "patient":
        values.pop("reminders")
    for key, value in values.items():
        setattr(patient, key, value)
    if patient.user:
        patient.user.name = patient.name
    log_access(db, user, patient_id, "Edited profile")
    db.commit()
    return as_out(patient)
