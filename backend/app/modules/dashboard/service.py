import logging
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.enums import RiskCategory, ShipmentStatus, UserRole
from app.modules.alerts.models import Alert
from app.modules.alerts.schemas import AlertOut
from app.modules.dashboard.schemas import DashboardSummary, LatestTemperatureItem
from app.modules.shipments.models import Shipment
from app.modules.users.models import User

logger = logging.getLogger(__name__)


def get_summary(db: Session, user: User | None = None) -> DashboardSummary:
    base_shipment_q = db.query(Shipment)
    if user is not None and user.role == UserRole.logistics:
        base_shipment_q = base_shipment_q.filter(Shipment.created_by == user.id)

    status_q = db.query(Shipment.status, func.count(Shipment.id))
    if user is not None and user.role == UserRole.logistics:
        status_q = status_q.filter(Shipment.created_by == user.id)
    status_rows = status_q.group_by(Shipment.status).all()
    status_counts = {s: c for s, c in status_rows}

    total_shipments = sum(status_counts.values())
    active_shipments = (
        status_counts.get(ShipmentStatus.created, 0)
        + status_counts.get(ShipmentStatus.in_transit, 0)
        + status_counts.get(ShipmentStatus.delayed, 0)
    )
    delivered_shipments = status_counts.get(ShipmentStatus.delivered, 0)
    delayed_shipments = status_counts.get(ShipmentStatus.delayed, 0)

    risk_q = db.query(Shipment.latest_risk_category, func.count(Shipment.id)).filter(
        Shipment.latest_risk_category.is_not(None)
    )
    if user is not None and user.role == UserRole.logistics:
        risk_q = risk_q.filter(Shipment.created_by == user.id)
    risk_rows = risk_q.group_by(Shipment.latest_risk_category).all()
    risk_dist = {cat.value: 0 for cat in RiskCategory}
    for cat, count in risk_rows:
        if cat is not None:
            risk_dist[cat.value] = count
    high_risk_shipments = risk_dist.get(RiskCategory.high.value, 0)

    active_list = (
        base_shipment_q.filter(
            Shipment.status.in_(
                [ShipmentStatus.created, ShipmentStatus.in_transit, ShipmentStatus.delayed]
            )
        )
        .order_by(Shipment.id.desc())
        .limit(20)
        .all()
    )

    latest_temperatures: list[LatestTemperatureItem] = []
    recent_excursions: list[dict[str, Any]] = []

    try:
        from app.modules.temperature.service import get_analysis_summary

        for shp in active_list:
            summary = get_analysis_summary(db, shp.id)
            latest_temperatures.append(
                LatestTemperatureItem(
                    shipment_id=shp.id,
                    shipment_code=shp.shipment_code,
                    temp_c=getattr(summary, "latest_temp_c", None),
                    recorded_at=getattr(summary, "latest_recorded_at", None),
                )
            )
    except ImportError:
        pass
    except Exception:
        logger.exception("Failed to load latest temperatures for dashboard")
        latest_temperatures = []

    try:
        from app.modules.temperature.models import Excursion

        exc_q = db.query(Excursion)
        if user is not None and user.role == UserRole.logistics:
            exc_q = exc_q.join(Shipment, Excursion.shipment_id == Shipment.id).filter(
                Shipment.created_by == user.id
            )
        exc_rows = exc_q.order_by(Excursion.id.desc()).limit(10).all()
        for exc in exc_rows:
            exc_type = getattr(exc, "type", None) or getattr(exc, "excursion_type", "")
            recent_excursions.append(
                {
                    "id": exc.id,
                    "shipment_id": exc.shipment_id,
                    "type": exc_type.value if hasattr(exc_type, "value") else str(exc_type),
                    "peak_temp_c": getattr(exc, "peak_temp_c", None),
                    "duration_minutes": getattr(exc, "duration_minutes", None),
                }
            )
    except ImportError:
        pass
    except Exception:
        logger.exception("Failed to load recent excursions for dashboard")
        recent_excursions = []

    alert_q = db.query(Alert)
    if user is not None and user.role == UserRole.logistics:
        alert_q = alert_q.join(Shipment, Alert.shipment_id == Shipment.id).filter(
            Shipment.created_by == user.id
        )
    alert_rows = alert_q.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(10).all()
    recent_alerts = [AlertOut.model_validate(a).model_dump(mode="json") for a in alert_rows]

    return DashboardSummary(
        total_shipments=total_shipments,
        active_shipments=active_shipments,
        delivered_shipments=delivered_shipments,
        delayed_shipments=delayed_shipments,
        high_risk_shipments=high_risk_shipments,
        risk_distribution=risk_dist,
        latest_temperatures=latest_temperatures,
        recent_excursions=recent_excursions,
        recent_alerts=recent_alerts,
    )
