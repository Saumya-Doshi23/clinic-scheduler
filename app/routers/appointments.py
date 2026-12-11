from datetime import date, time, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import realtime
from app.access import get_patient, log_access, require
from app.db import get_db
from app.mailer import send_mail
from app.models import Appointment, Doctor, DoctorLeave, Patient, User
from app.scheduling import clinic_now, is_past, slot_times
from app.schemas import (
    AppointmentIn,
    AppointmentOut,
    DoctorOut,
    LeaveIn,
    RescheduleIn,
    SlotOut,
)
from app.security import current_user

router = APIRouter(prefix="/api", tags=["appointments"])

MAX_DAYS_AHEAD = 90
MAX_UPCOMING_PER_PATIENT = 5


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
        doctor_name=appointment.doctor.name,
        patient_id=appointment.patient_id,
        patient_name=appointment.patient.name,
        date=appointment.slot_date,
        time=appointment.start_time.strftime("%H:%M"),
        status=appointment.status,
    )


def own_appointment(db: Session, user: User, appointment_id: int) -> Appointment:
    """The active appointment, locked, if this user is allowed to change it."""
    appointment = db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id, Appointment.status == "booked")
        .with_for_update()
    )
    mine = user.patient and appointment and appointment.patient_id == user.patient.id
    if (
        appointment is None
        or (user.role == "patient" and not mine)
        or (user.role == "doctor" and appointment.doctor_id != user.doctor_id)
    ):
        raise HTTPException(404, "No active appointment with this id")
    if user.role != "reception" and is_past(appointment.slot_date, appointment.start_time):
        raise HTTPException(422, "A past appointment cannot be changed")
    return appointment


@router.get("/doctors", response_model=list[DoctorOut], dependencies=[Depends(current_user)])
def list_doctors(db: Session = Depends(get_db)):
    return db.scalars(select(Doctor).order_by(Doctor.id)).all()


@router.get("/doctors/{doctor_id}/slots", response_model=list[SlotOut])
def day_slots(
    doctor_id: int, date: date, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> list[SlotOut]:
    doctor = find_doctor(db, doctor_id)
    booked = {
        a.start_time: a
        for a in db.scalars(
            select(Appointment)
            .options(joinedload(Appointment.patient))
            .where(
                Appointment.doctor_id == doctor_id,
                Appointment.slot_date == date,
                Appointment.status == "booked",
            )
        )
    }
    leave = on_leave(db, doctor_id, date)
    sees_names = user.role == "reception" or user.doctor_id == doctor_id
    own_id = user.patient.id if user.patient else None
    slots = []
    for start in slot_times(doctor):
        slot = SlotOut(time=start.strftime("%H:%M"), status="free")
        if appointment := booked.get(start):
            slot.status = "booked"
            # Everyone else only learns that the slot is taken.
            if sees_names or appointment.patient_id == own_id:
                slot.appointment_id = appointment.id
                slot.patient_id = appointment.patient_id
                slot.patient_name = appointment.patient.name
        elif is_past(date, start):
            slot.status = "past"
        elif leave:
            slot.status = "off"
        slots.append(slot)
    return slots


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
def book(
    body: AppointmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("patient", "reception")),
) -> AppointmentOut:
    if user.role == "patient":
        # Whatever id is sent, a patient books only for themselves. The row lock
        # makes the limit below hold even for requests sent at the same moment.
        patient = db.scalar(select(Patient).where(Patient.user_id == user.id).with_for_update())
        upcoming = db.scalar(
            select(func.count()).where(
                Appointment.patient_id == patient.id,
                Appointment.status == "booked",
                Appointment.slot_date >= clinic_now().date(),
            )
        )
        if upcoming >= MAX_UPCOMING_PER_PATIENT:
            raise HTTPException(409, f"You can hold {MAX_UPCOMING_PER_PATIENT} upcoming appointments")
    else:
        if body.patient_id is None:
            raise HTTPException(422, "Choose a patient")
        patient = get_patient(db, user, body.patient_id, "reception")
    doctor = open_slot(db, body.doctor_id, body.date, body.time)

    appointment = Appointment(
        doctor=doctor,
        patient=patient,
        slot_date=body.date,
        start_time=body.time,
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


@router.post("/appointments/{appointment_id}/reschedule", response_model=AppointmentOut)
def reschedule(
    appointment_id: int,
    body: RescheduleIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("patient", "reception")),
) -> AppointmentOut:
    appointment = own_appointment(db, user, appointment_id)
    doctor = open_slot(db, body.doctor_id, body.date, body.time)
    old_doctor, old_day = appointment.doctor_id, appointment.slot_date
    appointment.doctor = doctor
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


@router.post("/appointments/{appointment_id}/cancel", status_code=204)
def cancel(
    appointment_id: int,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require("patient", "doctor", "reception")),
) -> None:
    appointment = own_appointment(db, user, appointment_id)
    changed = db.execute(
        update(Appointment)
        .where(Appointment.id == appointment.id, Appointment.status == "booked")
        .values(status="cancelled")
    )
    if changed.rowcount:
        realtime.publish(db, appointment.doctor_id, appointment.slot_date.isoformat())
    # Tell the patient when the clinic cancels, so they do not turn up for nothing.
    login = db.get(User, appointment.patient.user_id) if appointment.patient.user_id else None
    notice = None
    if changed.rowcount and user.role != "patient" and login:
        notice = (
            login.email,
            "Your appointment was cancelled",
            f"Your appointment with {appointment.doctor.name} on {appointment.slot_date:%d %B %Y} "
            f"at {appointment.start_time:%H:%M} was cancelled by the clinic. "
            "Please book another time.",
        )
    db.commit()
    if notice:
        tasks.add_task(send_mail, *notice)


@router.get("/appointments/upcoming", response_model=list[AppointmentOut])
def upcoming_for_doctor(db: Session = Depends(get_db), user: User = Depends(require("doctor"))):
    rows = db.scalars(
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.doctor))
        .where(
            Appointment.doctor_id == user.doctor_id,
            Appointment.status == "booked",
            Appointment.slot_date >= clinic_now().date(),
        )
        .order_by(Appointment.slot_date, Appointment.start_time)
        .limit(200)
    )
    return [as_out(a) for a in rows]


@router.get("/patients/{patient_id}/appointments", response_model=list[AppointmentOut])
def patient_appointments(patient_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_patient(db, user, patient_id, "patient", "doctor", "reception", "admin")
    log_access(db, user, patient_id, "Viewed appointments")
    db.commit()
    rows = db.scalars(
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.doctor))
        .where(Appointment.patient_id == patient_id)
        .order_by(Appointment.slot_date.desc(), Appointment.start_time.desc())
        .limit(100)
    )
    return [as_out(a) for a in rows]


def leave_doctor(db: Session, user: User, doctor_id: int) -> None:
    if user.role == "doctor" and user.doctor_id != doctor_id:
        raise HTTPException(403, "Doctors can only change their own leave")
    find_doctor(db, doctor_id, lock="update")


@router.post("/doctors/{doctor_id}/leave", status_code=204)
def add_leave(
    doctor_id: int,
    body: LeaveIn,
    db: Session = Depends(get_db),
    user: User = Depends(require("doctor", "reception")),
) -> None:
    leave_doctor(db, user, doctor_id)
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
def remove_leave(
    doctor_id: int,
    date: date,
    db: Session = Depends(get_db),
    user: User = Depends(require("doctor", "reception")),
) -> None:
    leave_doctor(db, user, doctor_id)
    db.execute(delete(DoctorLeave).where(DoctorLeave.doctor_id == doctor_id, DoctorLeave.day == date))
    realtime.publish(db, doctor_id, date.isoformat())
    db.commit()
