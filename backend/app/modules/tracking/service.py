from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, PermissionDenied
from app.core.events import TRACKING_UPDATED, publish
from app.core.timeutils import ensure_utc
from app.db.enums import ShipmentStatus, UserRole
from app.modules.audit.service import log_action
from app.modules.shipments.models import Shipment
from app.modules.tracking.delay import calculate_delay, is_delayed
from app.modules.tracking.models import RouteUpdate
from app.modules.tracking.schemas import DelayInfo, RouteOut, TrackingUpdateCreate
from app.modules.users.models import User


def _ensure_tracking_access(shipment: Shipment, user: User | None) -> None:
    if user is not None and user.role == UserRole.logistics and shipment.created_by != user.id:
        raise PermissionDenied("Logistics users can only access their own shipments")


def get_delay_info(db: Session, shipment_id: int) -> DelayInfo:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    delay_minutes = calculate_delay(shipment.original_eta, shipment.current_eta)
    delayed = is_delayed(delay_minutes, settings.DELAY_THRESHOLD_MINUTES)
    return DelayInfo(
        original_eta=shipment.original_eta,
        current_eta=shipment.current_eta,
        delay_minutes=delay_minutes,
        is_delayed=delayed,
    )


def add_tracking_update(
    db: Session,
    shipment_id: int,
    data: TrackingUpdateCreate,
    user: User | None = None,
) -> RouteUpdate:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    _ensure_tracking_access(shipment, user)

    if shipment.status in (ShipmentStatus.delivered, ShipmentStatus.cancelled):
        raise ConflictError(
            f"Cannot add tracking updates to a '{shipment.status.value}' shipment"
        )

    eta_utc = ensure_utc(data.eta)
    delay_minutes = calculate_delay(shipment.original_eta, eta_utc)
    delayed = is_delayed(delay_minutes, settings.DELAY_THRESHOLD_MINUTES)

    update = RouteUpdate(
        shipment_id=shipment_id,
        kind="tracking",
        current_lat=data.current_lat,
        current_lng=data.current_lng,
        location_name=data.location_name,
        eta=eta_utc,
        delay_minutes=delay_minutes,
        notes=data.notes,
    )
    db.add(update)

    shipment.current_eta = eta_utc
    if shipment.status == ShipmentStatus.created:
        shipment.status = ShipmentStatus.in_transit
    if delayed:
        shipment.status = ShipmentStatus.delayed
    elif shipment.status == ShipmentStatus.delayed:
        shipment.status = ShipmentStatus.in_transit

    log_action(
        db,
        user_id=user.id if user is not None else None,
        action="tracking.update",
        entity_type="shipment",
        entity_id=shipment_id,
        detail={"delay_minutes": delay_minutes, "status": shipment.status.value},
        commit=False,
    )
    db.commit()
    db.refresh(update)

    publish(TRACKING_UPDATED, {"shipment_id": shipment_id})
    return update


def get_route_history(db: Session, shipment_id: int, user: User | None = None) -> RouteOut:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    _ensure_tracking_access(shipment, user)

    updates = (
        db.query(RouteUpdate)
        .filter(RouteUpdate.shipment_id == shipment_id)
        .order_by(RouteUpdate.recorded_at.asc(), RouteUpdate.id.asc())
        .all()
    )
    planned_polyline = next((u.polyline for u in updates if u.kind == "planned" and u.polyline), None)
    return RouteOut(
        shipment_id=shipment_id,
        planned_polyline=planned_polyline,
        distance_km=shipment.distance_km,
        planned_duration_min=shipment.planned_duration_min,
        delay_info=get_delay_info(db, shipment_id),
        updates=updates,
    )
