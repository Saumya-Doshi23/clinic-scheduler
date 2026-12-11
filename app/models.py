from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

ROLES = ("patient", "doctor", "reception")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    speciality: Mapped[str] = mapped_column(String(80))
    day_start: Mapped[time]
    day_end: Mapped[time]
    slot_minutes: Mapped[int]


class User(Base):
    """A login. What it may see depends on `role`."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('patient', 'doctor', 'reception', 'admin')", name="ck_user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(10), server_default="patient")
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id"))
    # Raised on password reset, which signs out every older login.
    token_version: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    patient: Mapped["Patient | None"] = relationship(back_populates="user")


class Patient(Base):
    """A medical profile. Walk-in patients may have no login at all."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(20), server_default="")
    date_of_birth: Mapped[date | None]
    gender: Mapped[str] = mapped_column(String(10), server_default="")
    blood_group: Mapped[str] = mapped_column(String(3), server_default="")
    allergies: Mapped[str] = mapped_column(String(300), server_default="")
    reminders: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User | None] = relationship(back_populates="patient")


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
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    slot_date: Mapped[date]
    start_time: Mapped[time]
    status: Mapped[str] = mapped_column(String(10), server_default="booked")
    booked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    patient: Mapped[Patient] = relationship()
    doctor: Mapped[Doctor] = relationship()


class DoctorLeave(Base):
    __tablename__ = "doctor_leaves"

    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)


class Medicine(Base):
    __tablename__ = "medicines"
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_stock_not_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    stock: Mapped[int] = mapped_column(server_default="0")
    low_at: Mapped[int] = mapped_column(server_default="20")


class Visit(Base):
    """One check-up, written by the doctor."""

    __tablename__ = "visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    visit_date: Mapped[date]
    complaint: Mapped[str] = mapped_column(String(300))
    diagnosis: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str] = mapped_column(String(2000), server_default="")
    follow_up_on: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    doctor: Mapped[Doctor] = relationship()
    prescriptions: Mapped[list["Prescription"]] = relationship(
        back_populates="visit", order_by="Prescription.id"
    )


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("visits.id"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    per_dose: Mapped[int]
    morning: Mapped[bool]
    afternoon: Mapped[bool]
    night: Mapped[bool]
    days: Mapped[int]
    dispensed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    visit: Mapped[Visit] = relationship(back_populates="prescriptions")
    medicine: Mapped[Medicine] = relationship()

    @property
    def times(self) -> list[str]:
        chosen = (("morning", self.morning), ("afternoon", self.afternoon), ("night", self.night))
        return [name for name, on in chosen if on]

    @property
    def quantity(self) -> int:
        return self.per_dose * len(self.times) * self.days


class ReminderSent(Base):
    """Stops a patient getting the same day's reminder twice."""

    __tablename__ = "reminders_sent"

    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    title: Mapped[str] = mapped_column(String(80))
    report_date: Mapped[date]
    filename: Mapped[str] = mapped_column(String(120))
    content_type: Mapped[str] = mapped_column(String(40))
    size: Mapped[int]
    # Loaded only on download, so listing reports stays cheap.
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PasswordReset(Base):
    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # Only a hash is stored, so a leaked database cannot be used to reset passwords.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccessLog(Base):
    """Who opened or changed which patient record. The API only adds and reads rows."""

    __tablename__ = "access_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Name and role are copied in, so an entry stays readable if the account changes.
    user_id: Mapped[int] = mapped_column(index=True)
    user_name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    action: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    patient: Mapped[Patient] = relationship()


class Attempt(Base):
    """Recent login and sign-up attempts, kept in the database so every instance sees them."""

    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
