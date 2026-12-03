from datetime import timedelta
import secrets

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, PermissionDenied, ValidationFailed
from app.core.events import SHIPMENT_CREATED, publish
from app.core.timeutils import ensure_utc, utcnow
from app.db.enums import ShipmentStatus, UserRole
from app.integrations.maps_client import get_route
from app.modules.audit.service import log_action
from app.modules.catalog.models import Batch
from app.modules.shipments.models import Shipment
from app.modules.shipments.schemas import (
    ShipmentCreate,
    ShipmentDetail,
    ShipmentFilter,
    ShipmentUpdate,
)
from app.modules.tracking.models import RouteUpdate
from app.modules.tracking.service import get_route_history
from app.modules.users.models import User
from app.modules.weather.service import get_weather_summary


def _generate_shipment_code() -> str:
    stamp = utcnow().strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"SHP-{stamp}-{suffix}"


def _ensure_access(shipment: Shipment, user: User) -> None:
    if user.role == UserRole.logistics and shipment.created_by != user.id:
        raise PermissionDenied("Logistics users can only access their own shipments")


def create_shipment(db: Session, data: ShipmentCreate, user: User) -> Shipment:
    batch = db.get(Batch, data.batch_id)
    if batch is None:
        raise NotFoundError(f"Batch {data.batch_id} not found")

    route_info = get_route(
        (data.source_lat, data.source_lng),
        (data.dest_lat, data.dest_lng),
    )

    departure = ensure_utc(data.departure_time) if data.departure_time else utcnow()
    planned_eta = (
        ensure_utc(data.original_eta)
        if data.original_eta
        else (departure + timedelta(minutes=route_info["duration_min"]))
    )
    if planned_eta <= departure:
        raise ValidationFailed("original_eta must be after departure_time")

    shipment = None
    for _attempt in range(3):
        candidate = Shipment(
            shipment_code=_generate_shipment_code(),
            batch_id=data.batch_id,
            created_by=user.id,
            source_name=data.source_name,
            source_lat=data.source_lat,
            source_lng=data.source_lng,
            dest_name=data.dest_name,
            dest_lat=data.dest_lat,
            dest_lng=data.dest_lng,
            vehicle_number=data.vehicle_number,
            driver_name=data.driver_name,
            departure_time=departure,
            original_eta=planned_eta,
            current_eta=planned_eta,
            distance_km=route_info["distance_km"],
            planned_duration_min=route_info["duration_min"],
            status=ShipmentStatus.created,
        )
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            shipment = candidate
            break
        except IntegrityError:
            continue
    if shipment is None:
        raise ValidationFailed("Could not allocate a unique shipment_code")

    planned_route = RouteUpdate(
        shipment_id=shipment.id,
        kind="planned",
        polyline=route_info.get("polyline"),
        eta=planned_eta,
        delay_minutes=0,
    )
    db.add(planned_route)

    log_action(
        db,
        user_id=user.id,
        action="shipment.create",
        entity_type="shipment",
        entity_id=shipment.id,
        detail={"shipment_code": shipment.shipment_code, "batch_id": shipment.batch_id},
        commit=False,
    )
    db.commit()
    db.refresh(shipment)

    publish(SHIPMENT_CREATED, {"shipment_id": shipment.id})
    db.refresh(shipment)
    return shipment


def list_shipments(db: Session, filters: ShipmentFilter, user: User) -> list[Shipment]:
    query = db.query(Shipment)
    if user.role == UserRole.logistics:
        query = query.filter(Shipment.created_by == user.id)

    if filters.status is not None:
        query = query.filter(Shipment.status == filters.status)
    if filters.risk_category is not None:
        query = query.filter(Shipment.latest_risk_category == filters.risk_category)
    if filters.date_from is not None:
        query = query.filter(Shipment.created_at >= filters.date_from)
    if filters.date_to is not None:
        query = query.filter(Shipment.created_at <= filters.date_to)
    if filters.q:
        escaped = filters.q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(
            or_(
                Shipment.shipment_code.ilike(pattern, escape="\\"),
                Shipment.source_name.ilike(pattern, escape="\\"),
                Shipment.dest_name.ilike(pattern, escape="\\"),
                Shipment.vehicle_number.ilike(pattern, escape="\\"),
            )
        )

    return (
        query.order_by(Shipment.created_at.desc(), Shipment.id.desc())
        .offset(filters.offset)
        .limit(filters.limit)
        .all()
    )


def get_shipment(db: Session, shipment_id: int, user: User) -> Shipment:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    _ensure_access(shipment, user)
    return shipment


def get_shipment_detail(db: Session, shipment_id: int, user: User) -> ShipmentDetail:
    shipment = get_shipment(db, shipment_id, user)

    temp_summary = None
    try:
        from app.modules.temperature.service import get_analysis_summary

        res = get_analysis_summary(db, shipment_id)
        temp_summary = res.model_dump() if hasattr(res, "model_dump") else dict(res)
    except ImportError:
        temp_summary = None

    latest_risk = None
    try:
        from app.modules.risk.service import get_latest_risk

        risk_res = get_latest_risk(db, shipment_id)
        if risk_res is not None:
            latest_risk = risk_res.model_dump() if hasattr(risk_res, "model_dump") else dict(risk_res)
    except ImportError:
        latest_risk = None

    weather_summary = get_weather_summary(db, shipment_id).model_dump()
    route = get_route_history(db, shipment_id).model_dump()

    base = ShipmentDetail.model_validate(shipment)
    base.temperature_summary = temp_summary
    base.latest_risk = latest_risk
    base.weather_summary = weather_summary
    base.route = route
    return base


_ALLOWED_TRANSITIONS: dict[ShipmentStatus, set[ShipmentStatus]] = {
    ShipmentStatus.created: {ShipmentStatus.in_transit, ShipmentStatus.cancelled},
    ShipmentStatus.in_transit: {ShipmentStatus.delayed, ShipmentStatus.delivered, ShipmentStatus.cancelled},
    ShipmentStatus.delayed: {ShipmentStatus.in_transit, ShipmentStatus.delivered, ShipmentStatus.cancelled},
    ShipmentStatus.delivered: set(),
    ShipmentStatus.cancelled: set(),
}


def update_shipment(db: Session, shipment_id: int, data: ShipmentUpdate, user: User) -> Shipment:
    shipment = get_shipment(db, shipment_id, user)
    updates = data.model_dump(exclude_unset=True)
    if "current_eta" in updates and updates["current_eta"] is None:
        raise ValidationFailed("current_eta cannot be null")
    new_departure = updates.get("departure_time", shipment.departure_time)
    new_eta = updates.get("current_eta", shipment.current_eta)
    if new_departure is not None and new_eta is not None:
        if ensure_utc(new_eta) <= ensure_utc(new_departure):
            raise ValidationFailed("current_eta must be after departure_time")
    for k, v in updates.items():
        setattr(shipment, k, v)
    log_action(
        db,
        user_id=user.id,
        action="shipment.update",
        entity_type="shipment",
        entity_id=shipment.id,
        detail={k: str(v) for k, v in updates.items()},
        commit=False,
    )
    db.commit()
    db.refresh(shipment)
    return shipment


def change_status(db: Session, shipment_id: int, status: ShipmentStatus, user: User) -> Shipment:
    shipment = get_shipment(db, shipment_id, user)
    old_status = shipment.status
    allowed = _ALLOWED_TRANSITIONS.get(old_status, set())
    if status not in allowed:
        raise ConflictError(
            f"Cannot transition shipment from '{old_status.value}' to '{status.value}'"
        )
    shipment.status = status
    if status == ShipmentStatus.delivered:
        shipment.delivered_at = utcnow()
    log_action(
        db,
        user_id=user.id,
        action="shipment.status_change",
        entity_type="shipment",
        entity_id=shipment.id,
        detail={"old_status": old_status.value, "new_status": status.value},
        commit=False,
    )
    db.commit()
    db.refresh(shipment)
    return shipment
