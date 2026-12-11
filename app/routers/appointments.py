from datetime import date, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import realtime
from app.db import get_db
from app.models import Appointment, Doctor, DoctorLeave, User
from app.scheduling import clinic_now, is_past, slot_times
from app.schemas import AppointmentIn, AppointmentOut, DoctorOut, LeaveIn, RescheduleIn, SlotOut
from app.security import current_user

router = APIRouter(prefix="/api", tags=["appointments"], dependencies=[Depends(current_user)])

MAX_DAYS_AHEAD = 90


def find_doctor(db: Session, doctor_id: int, lock: str | None = None) -> Doctor:
    """lock="share" for bookings and lock="update" for leave changes.

    Bookings can run side by side, but a leave change waits for them (and they
    wait for it), so a booking can never slip into a day being marked as leave.
    """
    query = select(Doctor).where(Doctor.id == doctor_id)
    if lock:
        query = query.with_for_update(read=lock == "share")
    doctor = db.scalar(query)
    if doctor is None:
        raise HTTPException(404, "Doctor not found")
    return doctor


def on_leave(db: Session, doctor_id: int, day: date) -> bool:
    return db.get(DoctorLeave, (doctor_id, day)) is not None


def open_slot(db: Session, doctor_id: int, day: date, start: time) -> Doctor:
    """Every rule a slot must pass before an appointment can be put in it."""
    doctor = find_doctor(db, doctor_id, lock="share")
    if start not in slot_times(doctor):
        raise HTTPException(422, "That is not a valid slot for this doctor")
    if is_past(day, start):
        raise HTTPException(422, "That slot is already over")
    if day > clinic_now().date() + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(422, f"Book at most {MAX_DAYS_AHEAD} days ahead")
    if on_leave(db, doctor_id, day):
        raise HTTPException(422, f"{doctor.name} is on leave that day")
    return doctor


def as_out(appointment: Appointment) -> AppointmentOut:
    return AppointmentOut(
        id=appointment.id,
        doctor_id=appointment.doctor_id,
        date=appointment.slot_date,
        time=appointment.start_time.strftime("%H:%M"),
        patient_name=appointment.patient_name,
    )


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
    leave = on_leave(db, doctor_id, date)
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
            status = "past" if is_past(date, start) else "off" if leave else "free"
            slots.append(SlotOut(time=label, status=status))
    return slots


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def book(
    body: AppointmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> AppointmentOut:
    doctor = open_slot(db, body.doctor_id, body.date, body.time)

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
    return as_out(appointment)


@router.get("/appointments", response_model=list[AppointmentOut])
def search(search: str = Query(min_length=2, max_length=80), db: Session = Depends(get_db)):
    """Upcoming appointments for a patient name."""
    found = db.scalars(
        select(Appointment)
        .where(
            Appointment.status == "booked",
            Appointment.slot_date >= clinic_now().date(),
            Appointment.patient_name.icontains(search.strip(), autoescape=True),
        )
        .order_by(Appointment.slot_date, Appointment.start_time)
        .limit(20)
    )
    return [as_out(a) for a in found]


@router.post("/appointments/{appointment_id}/reschedule", response_model=AppointmentOut)
def reschedule(appointment_id: int, body: RescheduleIn, db: Session = Depends(get_db)) -> AppointmentOut:
    open_slot(db, body.doctor_id, body.date, body.time)
    appointment = db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id, Appointment.status == "booked")
        .with_for_update()
    )
    if appointment is None:
        raise HTTPException(404, "No active appointment with this id")
    old_doctor, old_day = appointment.doctor_id, appointment.slot_date
    appointment.doctor_id = body.doctor_id
    appointment.slot_date = body.date
    appointment.start_time = body.time
    # One UPDATE of one row: if the new slot is taken, the old booking stays as it was.
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Someone just booked this slot") from None
    realtime.publish(db, old_doctor, old_day.isoformat())
    realtime.publish(db, body.doctor_id, body.date.isoformat())
    db.commit()
    return as_out(appointment)


@router.post("/doctors/{doctor_id}/leave", status_code=204)
def add_leave(doctor_id: int, body: LeaveIn, db: Session = Depends(get_db)) -> None:
    find_doctor(db, doctor_id, lock="update")
    if body.date < clinic_now().date():
        raise HTTPException(422, "That day is already over")
    booked = db.scalar(
        select(func.count()).where(
            Appointment.doctor_id == doctor_id,
            Appointment.slot_date == body.date,
            Appointment.status == "booked",
        )
    )
    if booked:
        raise HTTPException(409, f"Move or cancel the {booked} booked appointment(s) on this day first")
    if not on_leave(db, doctor_id, body.date):
        db.add(DoctorLeave(doctor_id=doctor_id, day=body.date))
        realtime.publish(db, doctor_id, body.date.isoformat())
    db.commit()


@router.delete("/doctors/{doctor_id}/leave", status_code=204)
def remove_leave(doctor_id: int, date: date, db: Session = Depends(get_db)) -> None:
    find_doctor(db, doctor_id, lock="update")
    db.execute(delete(DoctorLeave).where(DoctorLeave.doctor_id == doctor_id, DoctorLeave.day == date))
    realtime.publish(db, doctor_id, date.isoformat())
    db.commit()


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
