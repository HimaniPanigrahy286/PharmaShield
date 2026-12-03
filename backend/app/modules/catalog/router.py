from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.db.enums import UserRole
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    BatchCreate,
    BatchOut,
    BatchUpdate,
    MedicineCreate,
    MedicineOut,
    MedicineUpdate,
)
from app.modules.users.models import User

medicines_router = APIRouter(tags=["medicines"])
batches_router = APIRouter(tags=["batches"])
router = APIRouter()


@medicines_router.post("", response_model=MedicineOut, status_code=status.HTTP_201_CREATED)
def create_medicine(
    payload: MedicineCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> MedicineOut:
    return service.create_medicine(db, payload, actor_id=user.id)


@medicines_router.get("", response_model=list[MedicineOut])
def list_medicines(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[MedicineOut]:
    return service.list_medicines(db, q=q)


@medicines_router.get("/{medicine_id}", response_model=MedicineOut)
def get_medicine(
    medicine_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> MedicineOut:
    return service.get_medicine(db, medicine_id)


@medicines_router.patch("/{medicine_id}", response_model=MedicineOut)
def update_medicine(
    medicine_id: int,
    payload: MedicineUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> MedicineOut:
    return service.update_medicine(db, medicine_id, payload, actor_id=user.id)


@medicines_router.delete("/{medicine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_medicine(
    medicine_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> None:
    service.delete_medicine(db, medicine_id, actor_id=user.id)


@batches_router.post("", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: BatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> BatchOut:
    return service.create_batch(db, payload, actor_id=user.id)


@batches_router.get("", response_model=list[BatchOut])
def list_batches(
    q: str | None = Query(default=None),
    medicine_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[BatchOut]:
    return service.list_batches(db, q=q, medicine_id=medicine_id)


@batches_router.get("/{batch_id}", response_model=BatchOut)
def get_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> BatchOut:
    return service.get_batch(db, batch_id)


@batches_router.patch("/{batch_id}", response_model=BatchOut)
def update_batch(
    batch_id: int,
    payload: BatchUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> BatchOut:
    return service.update_batch(db, batch_id, payload, actor_id=user.id)


@batches_router.delete("/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> None:
    service.delete_batch(db, batch_id, actor_id=user.id)
