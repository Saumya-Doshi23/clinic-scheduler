from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access import log_access, require
from app.db import get_db
from app.models import Medicine, Prescription, User
from app.schemas import MedicineIn, MedicineOut, StockIn

router = APIRouter(prefix="/api", tags=["medicines"])


@router.get(
    "/medicines",
    response_model=list[MedicineOut],
    dependencies=[Depends(require("reception", "doctor"))],
)
def stock_list(db: Session = Depends(get_db)):
    return db.scalars(select(Medicine).order_by(Medicine.name)).all()


@router.post(
    "/medicines",
    response_model=MedicineOut,
    status_code=201,
    dependencies=[Depends(require("reception"))],
)
def add_medicine(body: MedicineIn, db: Session = Depends(get_db)):
    medicine = Medicine(**body.model_dump())
    db.add(medicine)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "This medicine is already in the list") from None
    return medicine


@router.post(
    "/medicines/{medicine_id}/stock",
    response_model=MedicineOut,
    dependencies=[Depends(require("reception"))],
)
def add_stock(medicine_id: int, body: StockIn, db: Session = Depends(get_db)):
    # The database does the addition, so two deliveries entered at once both count.
    medicine = db.scalar(
        update(Medicine)
        .where(Medicine.id == medicine_id)
        .values(stock=Medicine.stock + body.add)
        .returning(Medicine)
    )
    if medicine is None:
        raise HTTPException(404, "Medicine not found")
    db.commit()
    return medicine


@router.post(
    "/prescriptions/{prescription_id}/dispense",
    status_code=204,
)
def dispense(
    prescription_id: int, db: Session = Depends(get_db), user: User = Depends(require("reception"))
) -> None:
    # Claim the prescription first, so it cannot be handed out twice.
    claimed = db.execute(
        update(Prescription)
        .where(Prescription.id == prescription_id, Prescription.dispensed_at.is_(None))
        .values(dispensed_at=func.now())
    )
    if not claimed.rowcount:
        raise HTTPException(409, "Already given, or no such prescription")
    item = db.get(Prescription, prescription_id)
    # Subtract only if enough is left: stock can never go below zero.
    taken = db.execute(
        update(Medicine)
        .where(Medicine.id == item.medicine_id, Medicine.stock >= item.quantity)
        .values(stock=Medicine.stock - item.quantity)
    )
    if not taken.rowcount:
        db.rollback()
        raise HTTPException(409, "Not enough stock for this prescription")
    log_access(db, user, item.visit.patient_id, f"Gave medicine: {item.medicine.name}")
    db.commit()
