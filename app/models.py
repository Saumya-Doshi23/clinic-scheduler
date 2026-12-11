from datetime import date, datetime, time

from sqlalchemy import ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    speciality: Mapped[str] = mapped_column(String(80))
    day_start: Mapped[time]
    day_end: Mapped[time]
    slot_minutes: Mapped[int]


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        # The database itself guarantees one active booking per doctor per slot.
        # Cancelled rows are ignored, so a freed slot can be booked again.
        Index(
            "uq_active_slot",
            "doctor_id",
            "slot_date",
            "start_time",
            unique=True,
            postgresql_where=text("status = 'booked'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    slot_date: Mapped[date]
    start_time: Mapped[time]
    patient_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(10), server_default="booked")
    booked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
