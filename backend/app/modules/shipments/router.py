from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.db.enums import RiskCategory, ShipmentStatus, UserRole
from app.modules.shipments import service
from app.modules.shipments.schemas import (
    ShipmentCreate,
    ShipmentDetail,
    ShipmentFilter,
    ShipmentOut,
    ShipmentStatusUpdate,
    ShipmentUpdate,
)
from app.modules.users.models import User

router = APIRouter(tags=["shipments"])


@router.post("", response_model=ShipmentOut, status_code=status.HTTP_201_CREATED)
def create_shipment(
    payload: ShipmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> ShipmentOut:
    return service.create_shipment(db, payload, user)


@router.get("", response_model=list[ShipmentOut])
def list_shipments(
    status_filter: ShipmentStatus | None = Query(default=None, alias="status"),
    risk_category: RiskCategory | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> list[ShipmentOut]:
    filters = ShipmentFilter(
        status=status_filter,
        risk_category=risk_category,
        date_from=date_from,
        date_to=date_to,
        q=q,
        limit=limit,
        offset=offset,
    )
    return service.list_shipments(db, filters, user)


@router.get("/{shipment_id}", response_model=ShipmentDetail)
def get_shipment_detail(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> ShipmentDetail:
    return service.get_shipment_detail(db, shipment_id, user)


@router.patch("/{shipment_id}", response_model=ShipmentOut)
def update_shipment(
    shipment_id: int,
    payload: ShipmentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> ShipmentOut:
    return service.update_shipment(db, shipment_id, payload, user)


@router.post("/{shipment_id}/status", response_model=ShipmentOut)
def change_shipment_status(
    shipment_id: int,
    payload: ShipmentStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> ShipmentOut:
    return service.change_status(db, shipment_id, payload.status, user)
