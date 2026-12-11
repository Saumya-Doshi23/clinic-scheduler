from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator


def text(low: int, high: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=low, max_length=high)]


Name = text(2, 80)
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r'^[^@\s,;<>"()]+@[^@\s,;<>"()]+\.[^@\s,;<>"()]+$'
    ),
]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(\+?[0-9 -]{7,20})?$")]
Gender = Literal["", "Female", "Male", "Other"]
BloodGroup = Literal["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]


def check_password_length(value: str) -> str:
    # bcrypt only reads the first 72 bytes.
    if len(value) < 8 or len(value.encode()) > 72:
        raise ValueError("Password must be 8 to 72 characters")
    return value


NewPassword = Annotated[str, AfterValidator(check_password_length)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- accounts


class RegisterIn(BaseModel):
    name: Name
    email: Email
    password: NewPassword


class LoginIn(BaseModel):
    email: Email
    password: str


class MeOut(BaseModel):
    name: str
    role: str
    patient_id: int | None = None
    doctor_id: int | None = None
    demo: bool = False


class DemoLoginIn(BaseModel):
    role: Literal["patient", "doctor", "reception", "admin"]


class TokenOut(MeOut):
    access_token: str
    token_type: str = "bearer"


class ForgotPasswordIn(BaseModel):
    email: Email


class ResetPasswordIn(BaseModel):
    token: str
    password: NewPassword


class MessageOut(BaseModel):
    message: str


# --- patients


class ProfileIn(BaseModel):
    name: Name
    phone: Phone = ""
    date_of_birth: date | None = None
    gender: Gender = ""
    blood_group: BloodGroup = ""
    allergies: text(0, 300) = ""
    reminders: bool = False

    @model_validator(mode="after")
    def born_in_the_past(self):
        if self.date_of_birth and not date(1900, 1, 1) <= self.date_of_birth <= date.today():
            raise ValueError("Check the date of birth")
        return self


class PatientIn(ProfileIn):
    # Optional: with an email the patient can later set a password and log in.
    email: Email | Literal[""] = ""


class PatientOut(Out):
    id: int
    name: str
    phone: str
    date_of_birth: date | None
    gender: str
    blood_group: str
    allergies: str
    reminders: bool
    email: str = ""


# --- appointments


class DoctorOut(Out):
    id: int
    name: str
    speciality: str


class AppointmentIn(BaseModel):
    doctor_id: int
    date: date
    time: time
    patient_id: int | None = None  # reception must send it; patients book for themselves


class RescheduleIn(BaseModel):
    doctor_id: int
    date: date
    time: time


class LeaveIn(BaseModel):
    date: date


class AppointmentOut(BaseModel):
    id: int
    doctor_id: int
    doctor_name: str
    patient_id: int
    patient_name: str
    date: date
    time: str
    status: str


class SlotOut(BaseModel):
    time: str
    status: str  # free | booked | past | off
    appointment_id: int | None = None
    patient_id: int | None = None
    patient_name: str | None = None


# --- records


class PrescriptionIn(BaseModel):
    medicine_id: int
    per_dose: int = Field(ge=1, le=10)
    morning: bool = False
    afternoon: bool = False
    night: bool = False
    days: int = Field(ge=1, le=90)

    @model_validator(mode="after")
    def at_some_time(self):
        if not (self.morning or self.afternoon or self.night):
            raise ValueError("Choose when each medicine is to be taken")
        return self


class VisitIn(BaseModel):
    complaint: text(2, 300)
    diagnosis: text(2, 300)
    notes: text(0, 2000) = ""
    follow_up_on: date | None = None
    prescriptions: list[PrescriptionIn] = Field(default=[], max_length=15)


class PrescriptionOut(Out):
    id: int
    medicine: str
    per_dose: int
    times: list[str]
    days: int
    quantity: int
    prescribed_on: date
    until: date
    active: bool
    dispensed: bool


class VisitOut(BaseModel):
    id: int
    visit_date: date
    doctor_name: str
    complaint: str
    diagnosis: str
    notes: str
    follow_up_on: date | None
    prescriptions: list[PrescriptionOut]


class ReportOut(Out):
    id: int
    title: str
    report_date: date
    filename: str
    size: int
    mine: bool


# --- medicines


class MedicineIn(BaseModel):
    name: Name
    stock: int = Field(ge=0, le=100_000)
    low_at: int = Field(default=20, ge=0, le=100_000)


class StockIn(BaseModel):
    add: int = Field(ge=1, le=100_000)


class MedicineOut(Out):
    id: int
    name: str
    stock: int
    low_at: int


class AccessOut(BaseModel):
    id: int
    at: datetime
    user_name: str
    role: str
    patient_id: int
    patient_name: str
    action: str
