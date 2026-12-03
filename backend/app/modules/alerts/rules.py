from typing import Any

from app.core.timeutils import ensure_utc
from app.db.enums import AlertType


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def excursion_alert(excursion: Any, shipment_id: int | None = None) -> dict[str, Any]:
    sid = shipment_id if shipment_id is not None else _get(excursion, "shipment_id", 0)
    exc_type = _get(excursion, "type") or _get(excursion, "excursion_type") or "high"
    exc_str = exc_type.value if hasattr(exc_type, "value") else str(exc_type)
    alert_type = AlertType.low_temp if exc_str == "low" else AlertType.high_temp

    peak = _get(excursion, "peak_temp_c")
    duration = _get(excursion, "duration_minutes")
    started_at = _get(excursion, "started_at")

    if started_at is not None:
        started_key = ensure_utc(started_at).isoformat() if hasattr(started_at, "isoformat") else str(started_at)
    else:
        started_key = str(_get(excursion, "id", "latest"))

    if duration is None:
        duration_text = "ongoing"
        severity = "critical"
    else:
        duration_text = f"{duration} min"
        severity = "critical" if duration >= 60 else "high"

    return {
        "type": alert_type,
        "severity": severity,
        "message": f"Temperature {exc_str} excursion detected (peak={peak} °C, duration={duration_text}).",
        "dedupe_key": f"excursion:{sid}:{exc_str}:{started_key}",
    }


def high_risk_alert(risk: Any, shipment_id: int | None = None) -> dict[str, Any]:
    sid = shipment_id if shipment_id is not None else _get(risk, "shipment_id", 0)
    score = _get(risk, "score", 0)
    return {
        "type": AlertType.high_risk,
        "severity": "critical",
        "message": f"Shipment predicted as High Risk (score={round(float(score), 1)}/100).",
        "dedupe_key": f"high_risk:{sid}:{round(float(score), 1)}",
    }


def delay_alert(delay_info: Any, shipment_id: int | None = None) -> dict[str, Any]:
    sid = shipment_id if shipment_id is not None else 0
    delay_min = _get(delay_info, "delay_minutes", 0)
    return {
        "type": AlertType.delay,
        "severity": "medium" if delay_min < 120 else "high",
        "message": f"Shipment delayed by {delay_min} minutes beyond original ETA.",
        "dedupe_key": f"delay:{sid}:{delay_min // 60}",
    }


def missing_data_alert(gap_count: int, shipment_id: int = 0) -> dict[str, Any]:
    return {
        "type": AlertType.missing_data,
        "severity": "medium",
        "message": f"Detected {gap_count} missing temperature data gap(s) during transit.",
        "dedupe_key": f"missing_data:{shipment_id}:{gap_count}",
    }


def quality_review_alert(shipment_id: int = 0) -> dict[str, Any]:
    return {
        "type": AlertType.quality_review,
        "severity": "high",
        "message": "Quality officer review is required before batch release.",
        "dedupe_key": f"quality_review:{shipment_id}",
    }
