import logging

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.modules.audit.service import log_action
from app.modules.catalog.models import Batch, Medicine
from app.modules.catalog.schemas import BatchCreate, BatchUpdate, MedicineCreate, MedicineUpdate

logger = logging.getLogger(__name__)


def create_medicine(db: Session, data: MedicineCreate, actor_id: int | None = None) -> Medicine:
    if data.min_temp_c >= data.max_temp_c:
        raise ValidationFailed("min_temp_c must be less than max_temp_c")
    medicine = Medicine(**data.model_dump())
    db.add(medicine)
    db.flush()
    log_action(db, actor_id, "medicine.create", "medicine", medicine.id, {"name": medicine.name}, commit=False)
    db.commit()
    db.refresh(medicine)
    return medicine


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_medicines(db: Session, q: str | None = None) -> list[Medicine]:
    query = db.query(Medicine)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        query = query.filter(
            or_(
                Medicine.name.ilike(pattern, escape="\\"),
                Medicine.manufacturer.ilike(pattern, escape="\\"),
            )
        )
    return query.order_by(Medicine.id.desc()).all()


def get_medicine(db: Session, medicine_id: int) -> Medicine:
    medicine = db.get(Medicine, medicine_id)
    if medicine is None:
        raise NotFoundError(f"Medicine {medicine_id} not found")
    return medicine


def update_medicine(db: Session, medicine_id: int, data: MedicineUpdate, actor_id: int | None = None) -> Medicine:
    medicine = get_medicine(db, medicine_id)
    updates = data.model_dump(exclude_unset=True)
    for required_field in ("name", "min_temp_c", "max_temp_c", "max_excursion_minutes"):
        if required_field in updates and updates[required_field] is None:
            raise ValidationFailed(f"{required_field} cannot be null")
    new_min = updates.get("min_temp_c", medicine.min_temp_c)
    new_max = updates.get("max_temp_c", medicine.max_temp_c)
    if new_min >= new_max:
        raise ValidationFailed("min_temp_c must be less than max_temp_c")
    for k, v in updates.items():
        setattr(medicine, k, v)
    log_action(db, actor_id, "medicine.update", "medicine", medicine.id, updates, commit=False)
    db.commit()
    db.refresh(medicine)
    return medicine


def delete_medicine(db: Session, medicine_id: int, actor_id: int | None = None) -> None:
    medicine = get_medicine(db, medicine_id)
    has_batches = db.query(Batch.id).filter(Batch.medicine_id == medicine_id).first() is not None
    if has_batches:
        raise ConflictError("Cannot delete medicine with existing batches")
    try:
        db.delete(medicine)
        log_action(db, actor_id, "medicine.delete", "medicine", medicine_id, None, commit=False)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Cannot delete medicine because dependent records exist")


def create_batch(db: Session, data: BatchCreate, actor_id: int | None = None) -> Batch:
    get_medicine(db, data.medicine_id)
    if data.expires_on <= data.manufactured_on:
        raise ValidationFailed("expires_on must be after manufactured_on")
    if db.query(Batch).filter(Batch.batch_code == data.batch_code).first() is not None:
        raise ValidationFailed(f"Batch code '{data.batch_code}' already exists")

    batch = Batch(**data.model_dump())
    try:
        db.add(batch)
        db.flush()
        from app.modules.traceability.service import create_qr

        create_qr(db, batch.id, commit=False)
        log_action(db, actor_id, "batch.create", "batch", batch.id, {"batch_code": batch.batch_code}, commit=False)
        db.commit()
        db.refresh(batch)
    except Exception:
        db.rollback()
        raise

    return batch


def list_batches(db: Session, q: str | None = None, medicine_id: int | None = None) -> list[Batch]:
    query = db.query(Batch)
    if medicine_id is not None:
        query = query.filter(Batch.medicine_id == medicine_id)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        query = query.join(Medicine, Batch.medicine_id == Medicine.id).filter(
            or_(
                Batch.batch_code.ilike(pattern, escape="\\"),
                Medicine.name.ilike(pattern, escape="\\"),
            )
        )
    return query.order_by(Batch.id.desc()).all()


def get_batch(db: Session, batch_id: int) -> Batch:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Batch {batch_id} not found")
    return batch


def update_batch(db: Session, batch_id: int, data: BatchUpdate, actor_id: int | None = None) -> Batch:
    batch = get_batch(db, batch_id)
    updates = data.model_dump(exclude_unset=True)
    for required_field in ("quantity", "manufactured_on", "expires_on"):
        if required_field in updates and updates[required_field] is None:
            raise ValidationFailed(f"{required_field} cannot be null")
    mfg = updates.get("manufactured_on", batch.manufactured_on)
    exp = updates.get("expires_on", batch.expires_on)
    if exp <= mfg:
        raise ValidationFailed("expires_on must be after manufactured_on")
    for k, v in updates.items():
        setattr(batch, k, v)
    log_action(
        db,
        actor_id,
        "batch.update",
        "batch",
        batch.id,
        {k: str(v) for k, v in updates.items()},
        commit=False,
    )
    db.commit()
    db.refresh(batch)
    return batch


def delete_batch(db: Session, batch_id: int, actor_id: int | None = None) -> None:
    batch = get_batch(db, batch_id)
    from app.modules.shipments.models import Shipment

    has_shipments = db.query(Shipment.id).filter(Shipment.batch_id == batch_id).first() is not None
    if has_shipments:
        raise ConflictError("Cannot delete batch with existing shipments")
    try:
        db.delete(batch)
        log_action(db, actor_id, "batch.delete", "batch", batch_id, None, commit=False)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("Cannot delete batch because dependent records exist")
