from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.tracking import service
from app.modules.tracking.schemas import RouteOut, RouteUpdateOut, TrackingUpdateCreate
from app.modules.users.models import User

shipments_tracking_router = APIRouter(tags=["tracking"])
routes_router = APIRouter(tags=["routes"])
router = APIRouter()


@shipments_tracking_router.post("/{shipment_id}/tracking", response_model=RouteUpdateOut, status_code=status.HTTP_201_CREATED)
def add_tracking_update(
    shipment_id: int,
    payload: TrackingUpdateCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> RouteUpdateOut:
    return service.add_tracking_update(db, shipment_id, payload, user=user)


@routes_router.get("/{shipment_id}", response_model=RouteOut)
def get_route(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> RouteOut:
    return service.get_route_history(db, shipment_id, user=user)
