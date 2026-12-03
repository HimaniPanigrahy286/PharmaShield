from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.timeutils import ensure_utc
from app.db.enums import ShipmentStatus, UserRole
from app.modules.shipments.models import Shipment
from app.modules.tracking.delay import calculate_delay
from app.modules.users.models import User


def _apply_shipment_scope(query, user: User | None):
    if user is not None and user.role == UserRole.logistics:
        query = query.filter(Shipment.created_by == user.id)
    return query


def query_shipment_history(
    db: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    user: User | None = None,
) -> list[dict[str, Any]]:
    query = _apply_shipment_scope(db.query(Shipment), user)
    if date_from is not None:
        query = query.filter(Shipment.created_at >= ensure_utc(date_from))
    if date_to is not None:
        query = query.filter(Shipment.created_at <= ensure_utc(date_to))

    rows = query.order_by(Shipment.created_at.desc()).all()
    return [
        {
            "shipment_code": s.shipment_code,
            "batch_id": s.batch_id,
            "source_name": s.source_name,
            "dest_name": s.dest_name,
            "status": s.status.value,
            "distance_km": s.distance_km,
            "latest_risk_score": s.latest_risk_score,
            "latest_risk_category": s.latest_risk_category.value if s.latest_risk_category else "",
            "created_at": ensure_utc(s.created_at).isoformat(),
        }
        for s in rows
    ]


def query_delays(
    db: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    user: User | None = None,
) -> list[dict[str, Any]]:
    query = _apply_shipment_scope(db.query(Shipment).filter(Shipment.status == ShipmentStatus.delayed), user)
    if date_from is not None:
        query = query.filter(Shipment.created_at >= ensure_utc(date_from))
    if date_to is not None:
        query = query.filter(Shipment.created_at <= ensure_utc(date_to))

    rows = query.order_by(Shipment.created_at.desc()).all()
    return [
        {
            "shipment_code": s.shipment_code,
            "source_name": s.source_name,
            "dest_name": s.dest_name,
            "original_eta": ensure_utc(s.original_eta).isoformat(),
            "current_eta": ensure_utc(s.current_eta).isoformat(),
            "delay_minutes": calculate_delay(s.original_eta, s.current_eta),
        }
        for s in rows
    ]


def query_excursions(
    db: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    user: User | None = None,
) -> list[dict[str, Any]]:
    try:
        from app.modules.temperature.models import Excursion
    except ImportError:
        return []

    query = db.query(Excursion)
    if user is not None and user.role == UserRole.logistics:
        query = query.join(Shipment, Excursion.shipment_id == Shipment.id).filter(Shipment.created_by == user.id)
    if date_from is not None and hasattr(Excursion, "started_at"):
        query = query.filter(Excursion.started_at >= ensure_utc(date_from))
    if date_to is not None and hasattr(Excursion, "started_at"):
        query = query.filter(Excursion.started_at <= ensure_utc(date_to))

    rows = query.order_by(Excursion.id.desc()).all()
    return [
        {
            "id": e.id,
            "shipment_id": e.shipment_id,
            "type": e.type.value if hasattr(getattr(e, "type", None), "value") else str(getattr(e, "type", "")),
            "peak_temp_c": getattr(e, "peak_temp_c", None),
            "duration_minutes": getattr(e, "duration_minutes", None),
        }
        for e in rows
    ]
