from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.access import require
from app.db import get_db
from app.models import AccessLog, Patient
from app.schemas import AccessOut

router = APIRouter(prefix="/api", tags=["audit"])

PAGE = 200


@router.get("/access-log", response_model=list[AccessOut], dependencies=[Depends(require("admin"))])
def access_log(search: str = "", db: Session = Depends(get_db)):
    query = (
        select(AccessLog)
        .join(AccessLog.patient)
        .options(joinedload(AccessLog.patient))
        .order_by(AccessLog.at.desc(), AccessLog.id.desc())
        .limit(PAGE)
    )
    if text := search.strip()[:80]:
        query = query.where(
            or_(
                Patient.name.icontains(text, autoescape=True),
                AccessLog.user_name.icontains(text, autoescape=True),
            )
        )
    return [
        AccessOut(
            id=row.id,
            at=row.at,
            user_name=row.user_name,
            role=row.role,
            patient_id=row.patient_id,
            patient_name=row.patient.name,
            action=row.action,
        )
        for row in db.scalars(query)
    ]
