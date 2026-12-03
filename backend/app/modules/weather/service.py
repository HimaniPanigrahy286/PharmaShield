from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import NotFoundError, PermissionDenied
from app.core.events import SHIPMENT_CREATED, WEATHER_REFRESHED, publish, subscribe
from app.core.timeutils import ensure_utc, utcnow
from app.db.enums import UserRole
from app.db.session import SessionLocal
from app.integrations.maps_client import decode_polyline
from app.integrations.weather_client import get_current
from app.modules.shipments.models import Shipment
from app.modules.tracking.models import RouteUpdate
from app.modules.users.models import User
from app.modules.weather.models import WeatherLog
from app.modules.weather.schemas import WeatherSummary


def _ensure_weather_access(shipment: Shipment, user: User | None) -> None:
    if user is not None and user.role == UserRole.logistics and shipment.created_by != user.id:
        raise PermissionDenied("Logistics users can only access their own shipments")


def _midpoint_from_polyline(db: Session, shipment: Shipment) -> tuple[float, float]:
    planned = (
        db.query(RouteUpdate)
        .filter(RouteUpdate.shipment_id == shipment.id, RouteUpdate.kind == "planned")
        .order_by(RouteUpdate.id.asc())
        .first()
    )
    if planned and planned.polyline:
        pts = decode_polyline(planned.polyline)
        if pts:
            return pts[len(pts) // 2]
    return ((shipment.source_lat + shipment.dest_lat) / 2.0, (shipment.source_lng + shipment.dest_lng) / 2.0)


def _find_cached_weather(db: Session, lat: float, lng: float) -> WeatherLog | None:
    cutoff = utcnow() - timedelta(minutes=settings.WEATHER_CACHE_MINUTES)
    rounded_lat = round(lat, 2)
    rounded_lng = round(lng, 2)
    candidates = (
        db.query(WeatherLog)
        .order_by(WeatherLog.fetched_at.desc())
        .limit(100)
        .all()
    )
    for row in candidates:
        if ensure_utc(row.fetched_at) >= cutoff and round(row.lat, 2) == rounded_lat and round(row.lng, 2) == rounded_lng:
            return row
    return None


def refresh_weather(db: Session, shipment_id: int, user: User | None = None) -> list[WeatherLog]:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    _ensure_weather_access(shipment, user)

    mid_lat, mid_lng = _midpoint_from_polyline(db, shipment)
    sample_points = [
        ("source", shipment.source_lat, shipment.source_lng),
        ("midpoint", mid_lat, mid_lng),
        ("destination", shipment.dest_lat, shipment.dest_lng),
    ]

    created: list[WeatherLog] = []
    for label, lat, lng in sample_points:
        cached = _find_cached_weather(db, lat, lng)
        if cached is not None:
            data = {
                "ext_temp_c": cached.ext_temp_c,
                "humidity_pct": cached.humidity_pct,
                "rainfall_mm": cached.rainfall_mm,
                "condition": cached.condition,
                "is_estimated": cached.is_estimated,
            }
        else:
            data = get_current(lat, lng)

        log = WeatherLog(
            shipment_id=shipment_id,
            lat=round(lat, 4),
            lng=round(lng, 4),
            point_label=label,
            ext_temp_c=data.get("ext_temp_c"),
            humidity_pct=data.get("humidity_pct"),
            rainfall_mm=data.get("rainfall_mm"),
            condition=data.get("condition"),
            is_forecast=False,
            is_estimated=bool(data.get("is_estimated", False)),
        )
        db.add(log)
        created.append(log)

    db.commit()
    for log in created:
        db.refresh(log)

    publish(WEATHER_REFRESHED, {"shipment_id": shipment_id})
    return created


def list_weather(db: Session, shipment_id: int, user: User | None = None) -> list[WeatherLog]:
    shipment = db.get(Shipment, shipment_id)
    if shipment is None:
        raise NotFoundError(f"Shipment {shipment_id} not found")
    _ensure_weather_access(shipment, user)
    return (
        db.query(WeatherLog)
        .filter(WeatherLog.shipment_id == shipment_id)
        .order_by(WeatherLog.fetched_at.desc(), WeatherLog.id.desc())
        .all()
    )


def get_weather_summary(db: Session, shipment_id: int) -> WeatherSummary:
    logs = list_weather(db, shipment_id)
    if not logs or all(w.is_estimated for w in logs):
        return WeatherSummary(
            ext_temp_max=None,
            ext_humidity_mean=None,
            rainfall_total_mm=None,
            weather_missing=True,
        )

    real_logs = [w for w in logs if not w.is_estimated]
    temps = [w.ext_temp_c for w in real_logs if w.ext_temp_c is not None]
    humidities = [w.humidity_pct for w in real_logs if w.humidity_pct is not None]
    rains = [w.rainfall_mm for w in real_logs if w.rainfall_mm is not None]

    return WeatherSummary(
        ext_temp_max=max(temps) if temps else None,
        ext_humidity_mean=round(sum(humidities) / len(humidities), 2) if humidities else None,
        rainfall_total_mm=round(sum(rains), 2) if rains else None,
        weather_missing=False,
    )


def _on_shipment_created(payload: dict) -> None:
    shipment_id = payload.get("shipment_id")
    if shipment_id is None:
        return
    db = SessionLocal()
    try:
        refresh_weather(db, int(shipment_id))
    finally:
        db.close()


def register_subscribers() -> None:
    subscribe(SHIPMENT_CREATED, _on_shipment_created)
