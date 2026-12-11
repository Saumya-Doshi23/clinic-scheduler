"""Check-ups, prescriptions and uploaded reports."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.access import get_patient, log_access, require
from app.db import get_db
from app.demo import not_in_demo
from app.models import Medicine, Patient, Prescription, Report, User, Visit
from app.scheduling import clinic_now
from app.schemas import PrescriptionOut, ReportOut, VisitIn, VisitOut
from app.security import current_user

router = APIRouter(prefix="/api", tags=["records"])

# Vercel rejects request bodies over 4.5 MB.
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_REPORTS_PER_PATIENT = 20
FILE_TYPES = {b"%PDF-": "application/pdf", b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def prescription_out(p: Prescription) -> PrescriptionOut:
    start = p.visit.visit_date
    until = start + timedelta(days=p.days - 1)
    return PrescriptionOut(
        id=p.id,
        medicine=p.medicine.name,
        per_dose=p.per_dose,
        times=p.times,
        days=p.days,
        quantity=p.quantity,
        prescribed_on=start,
        until=until,
        active=start <= clinic_now().date() <= until,
        dispensed=p.dispensed_at is not None,
    )


def visit_out(v: Visit) -> VisitOut:
    return VisitOut(
        id=v.id,
        visit_date=v.visit_date,
        doctor_name=v.doctor.name,
        complaint=v.complaint,
        diagnosis=v.diagnosis,
        notes=v.notes,
        follow_up_on=v.follow_up_on,
        prescriptions=[prescription_out(p) for p in v.prescriptions],
    )


def visits_of(db: Session, patient_id: int) -> list[Visit]:
    return list(
        db.scalars(
            select(Visit)
            .options(
                selectinload(Visit.doctor),
                selectinload(Visit.prescriptions).selectinload(Prescription.medicine),
            )
            .where(Visit.patient_id == patient_id)
            .order_by(Visit.visit_date.desc(), Visit.id.desc())
        )
    )


@router.get("/patients/{patient_id}/visits", response_model=list[VisitOut])
def check_ups(patient_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    # Reception handles bookings and medicines, not diagnoses.
    get_patient(db, user, patient_id, "patient", "doctor", "admin")
    log_access(db, user, patient_id, "Viewed check-ups")
    db.commit()
    return [visit_out(v) for v in visits_of(db, patient_id)]


@router.post("/patients/{patient_id}/visits", response_model=VisitOut, status_code=201)
def add_check_up(
    patient_id: int,
    body: VisitIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    get_patient(db, user, patient_id, "doctor")
    today = clinic_now().date()
    if body.follow_up_on and body.follow_up_on <= today:
        raise HTTPException(422, "The follow-up date must be in the future")
    ids = {p.medicine_id for p in body.prescriptions}
    if ids and db.scalar(select(func.count()).where(Medicine.id.in_(ids))) != len(ids):
        raise HTTPException(422, "Unknown medicine")
    visit = Visit(
        patient_id=patient_id,
        doctor_id=user.doctor_id,
        visit_date=today,
        prescriptions=[Prescription(**p.model_dump()) for p in body.prescriptions],
        **body.model_dump(exclude={"prescriptions"}),
    )
    db.add(visit)
    log_access(db, user, patient_id, "Added a check-up")
    db.commit()
    return visit_out(next(v for v in visits_of(db, patient_id) if v.id == visit.id))


@router.get("/patients/{patient_id}/prescriptions", response_model=list[PrescriptionOut])
def prescriptions(patient_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_patient(db, user, patient_id, "patient", "doctor", "reception", "admin")
    log_access(db, user, patient_id, "Viewed medicines")
    db.commit()
    return [prescription_out(p) for v in visits_of(db, patient_id) for p in v.prescriptions]


def report_out(report: Report, user: User) -> ReportOut:
    return ReportOut(
        id=report.id,
        title=report.title,
        report_date=report.report_date,
        filename=report.filename,
        size=report.size,
        mine=report.uploaded_by == user.id,
    )


@router.get("/patients/{patient_id}/reports", response_model=list[ReportOut])
def reports(patient_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_patient(db, user, patient_id, "patient", "doctor", "admin")
    log_access(db, user, patient_id, "Viewed report list")
    db.commit()
    rows = db.scalars(
        select(Report)
        .where(Report.patient_id == patient_id)
        .order_by(Report.report_date.desc(), Report.id.desc())
    )
    return [report_out(r, user) for r in rows]


@router.post(
    "/patients/{patient_id}/reports",
    response_model=ReportOut,
    status_code=201,
    # Strangers must not be able to host files on the public demo.
    dependencies=[Depends(not_in_demo)],
)
def upload(
    patient_id: int,
    title: str = Form(min_length=2, max_length=80),
    report_date: date = Form(),
    file: UploadFile = File(),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    get_patient(db, user, patient_id, "patient", "doctor")
    # Locking the patient makes the per-patient limit safe against parallel uploads.
    db.execute(select(Patient.id).where(Patient.id == patient_id).with_for_update())
    count = db.scalar(select(func.count()).where(Report.patient_id == patient_id))
    if count >= MAX_REPORTS_PER_PATIENT:
        raise HTTPException(409, f"A patient can keep {MAX_REPORTS_PER_PATIENT} reports")
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "The file must be 4 MB or smaller")
    # Judge the file by its first bytes, not by its name or the browser's claim.
    content_type = next((t for magic, t in FILE_TYPES.items() if data.startswith(magic)), None)
    if content_type is None:
        raise HTTPException(415, "Upload a PDF, PNG or JPG file")
    name = "".join(c for c in (file.filename or "") if c.isalnum() or c in " ._-")[-120:] or "report"
    report = Report(
        patient_id=patient_id,
        title=title.strip(),
        report_date=report_date,
        filename=name,
        content_type=content_type,
        size=len(data),
        data=data,
        uploaded_by=user.id,
    )
    db.add(report)
    log_access(db, user, patient_id, f"Uploaded report: {report.title}")
    db.commit()
    return report_out(report, user)


def find_report(db: Session, user: User, report_id: int) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    get_patient(db, user, report.patient_id, "patient", "doctor", "admin")
    return report


@router.get("/reports/{report_id}/file")
def download(report_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    report = find_report(db, user, report_id)
    # Saved before the file leaves, so no download goes unrecorded.
    log_access(db, user, report.patient_id, f"Downloaded report: {report.title}")
    db.commit()
    return Response(
        report.data,
        media_type=report.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{report.filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/reports/{report_id}", status_code=204)
def remove(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("patient", "doctor")),
):
    report = find_report(db, user, report_id)
    if report.uploaded_by != user.id:
        raise HTTPException(403, "Only the person who uploaded a report can delete it")
    db.delete(report)
    log_access(db, user, report.patient_id, f"Deleted report: {report.title}")
    db.commit()
