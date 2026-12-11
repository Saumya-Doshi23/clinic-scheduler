from datetime import date, time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


def check_password_length(value: str) -> str:
    # bcrypt only reads the first 72 bytes.
    if len(value) < 8 or len(value.encode()) > 72:
        raise ValueError("Password must be 8 to 72 characters")
    return value


NewPassword = Annotated[str, AfterValidator(check_password_length)]


class RegisterIn(BaseModel):
    name: Name
    email: Email
    password: NewPassword


class LoginIn(BaseModel):
    email: Email
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    name: str


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: str
    password: NewPassword


class MessageOut(BaseModel):
    message: str


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    speciality: str


class AppointmentIn(BaseModel):
    doctor_id: int
    date: date
    time: time
    patient_name: Name


class RescheduleIn(BaseModel):
    doctor_id: int
    date: date
    time: time


class LeaveIn(BaseModel):
    date: date


class AppointmentOut(BaseModel):
    id: int
    doctor_id: int
    date: date
    time: str
    patient_name: str


class SlotOut(BaseModel):
    time: str
    status: str  # free | booked | past | off
    appointment_id: int | None = None
    patient_name: str | None = None
