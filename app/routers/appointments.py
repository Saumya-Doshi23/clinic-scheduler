from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import realtime
from app.db import get_db
from app.models import Appointment, Doctor, User
from app.scheduling import clinic_now, is_past, slot_times
from app.schemas import AppointmentIn, AppointmentOut, DoctorOut, SlotOut
from app.security import current_user

router = APIRouter(prefix="/api", tags=["appointments"], dependencies=[Depends(current_user)])

MAX_DAYS_AHEAD = 90


def find_doctor(db: Session, doctor_id: int) -> Doctor:
    doctor = db.get(Doctor, doctor_id)
    if doctor is None:
        raise HTTPException(404, "Doctor not found")
    return doctor


@router.get("/doctors", response_model=list[DoctorOut])
def list_doctors(db: Session = Depends(get_db)):
    return db.scalars(select(Doctor).order_by(Doctor.id)).all()


@router.get("/doctors/{doctor_id}/slots", response_model=list[SlotOut])
def day_slots(doctor_id: int, date: date, db: Session = Depends(get_db)) -> list[SlotOut]:
    doctor = find_doctor(db, doctor_id)
    booked = {
        a.start_time: a
        for a in db.scalars(
            select(Appointment).where(
                Appointment.doctor_id == doctor_id,
                Appointment.slot_date == date,
                Appointment.status == "booked",
            )
        )
    }
    slots = []
    for start in slot_times(doctor):
        label = start.strftime("%H:%M")
        if appointment := booked.get(start):
            slots.append(
                SlotOut(
                    time=label,
                    status="booked",
                    appointment_id=appointment.id,
                    patient_name=appointment.patient_name,
                )
            )
        else:
            slots.append(SlotOut(time=label, status="past" if is_past(date, start) else "free"))
    return slots


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def book(
    body: AppointmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> AppointmentOut:
    doctor = find_doctor(db, body.doctor_id)
    if body.time not in slot_times(doctor):
        raise HTTPException(422, "That is not a valid slot for this doctor")
    if is_past(body.date, body.time):
        raise HTTPException(422, "That slot is already over")
    if body.date > clinic_now().date() + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(422, f"Book at most {MAX_DAYS_AHEAD} days ahead")

    appointment = Appointment(
        doctor_id=doctor.id,
        slot_date=body.date,
        start_time=body.time,
        patient_name=body.patient_name,
        booked_by=user.id,
    )
    db.add(appointment)
    # No "is it free?" query first: two requests could both pass that check.
    # We insert and let the unique index reject the loser.
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Someone just booked this slot") from None
    realtime.publish(db, doctor.id, body.date.isoformat())
    db.commit()
    return AppointmentOut(
        id=appointment.id,
        doctor_id=doctor.id,
        date=body.date,
        time=body.time.strftime("%H:%M"),
        patient_name=appointment.patient_name,
    )


@router.post("/appointments/{appointment_id}/cancel", status_code=204)
def cancel(appointment_id: int, db: Session = Depends(get_db)) -> None:
    # A single conditional UPDATE, so cancelling twice cannot both succeed.
    row = db.execute(
        update(Appointment)
        .where(Appointment.id == appointment_id, Appointment.status == "booked")
        .values(status="cancelled")
        .returning(Appointment.doctor_id, Appointment.slot_date)
    ).first()
    if row is None:
        raise HTTPException(404, "No active appointment with this id")
    realtime.publish(db, row.doctor_id, row.slot_date.isoformat())
    db.commit()
