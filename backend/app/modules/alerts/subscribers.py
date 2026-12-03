from app.core.events import (
    QUALITY_REVIEW_REQUIRED,
    RISK_PREDICTED,
    TEMPERATURE_ANALYSED,
    TRACKING_UPDATED,
    subscribe,
)
from app.db.enums import RiskCategory
from app.db.session import SessionLocal
from app.modules.alerts.rules import (
    delay_alert,
    excursion_alert,
    high_risk_alert,
    missing_data_alert,
    quality_review_alert,
)
from app.modules.alerts.service import create_alert
from app.modules.tracking.service import get_delay_info


def _on_temperature_analysed(payload: dict) -> None:
    shipment_id = payload.get("shipment_id")
    if shipment_id is None:
        return
    sid = int(shipment_id)
    db = SessionLocal()
    try:
        try:
            from app.modules.temperature.service import get_analysis_summary, get_excursions

            excursions = get_excursions(db, sid)
            for exc in excursions:
                spec = excursion_alert(exc, shipment_id=sid)
                create_alert(
                    db,
                    shipment_id=sid,
                    type=spec["type"],
                    severity=spec["severity"],
                    message=spec["message"],
                    dedupe_key=spec["dedupe_key"],
                )

            summary = get_analysis_summary(db, sid)
            gap_count = getattr(summary, "gap_count", 0) if summary is not None else 0
            if gap_count and gap_count > 0:
                spec = missing_data_alert(gap_count, shipment_id=sid)
                create_alert(
                    db,
                    shipment_id=sid,
                    type=spec["type"],
                    severity=spec["severity"],
                    message=spec["message"],
                    dedupe_key=spec["dedupe_key"],
                )
        except ImportError:
            pass
    finally:
        db.close()


def _on_risk_predicted(payload: dict) -> None:
    shipment_id = payload.get("shipment_id")
    if shipment_id is None:
        return
    sid = int(shipment_id)
    db = SessionLocal()
    try:
        try:
            from app.modules.risk.service import get_latest_risk

            risk = get_latest_risk(db, sid)
            if risk is None:
                return
            category = getattr(risk, "category", None)
            cat_val = category.value if hasattr(category, "value") else str(category)
            if cat_val == RiskCategory.high.value:
                spec = high_risk_alert(risk, shipment_id=sid)
                create_alert(
                    db,
                    shipment_id=sid,
                    type=spec["type"],
                    severity=spec["severity"],
                    message=spec["message"],
                    dedupe_key=spec["dedupe_key"],
                )
        except ImportError:
            pass
    finally:
        db.close()


def _on_tracking_updated(payload: dict) -> None:
    shipment_id = payload.get("shipment_id")
    if shipment_id is None:
        return
    sid = int(shipment_id)
    db = SessionLocal()
    try:
        delay_info = get_delay_info(db, sid)
        if delay_info.is_delayed:
            spec = delay_alert(delay_info, shipment_id=sid)
            create_alert(
                db,
                shipment_id=sid,
                type=spec["type"],
                severity=spec["severity"],
                message=spec["message"],
                dedupe_key=spec["dedupe_key"],
            )
    finally:
        db.close()


def _on_quality_review_required(payload: dict) -> None:
    shipment_id = payload.get("shipment_id")
    if shipment_id is None:
        return
    sid = int(shipment_id)
    db = SessionLocal()
    try:
        spec = quality_review_alert(shipment_id=sid)
        create_alert(
            db,
            shipment_id=sid,
            type=spec["type"],
            severity=spec["severity"],
            message=spec["message"],
            dedupe_key=spec["dedupe_key"],
        )
    finally:
        db.close()


def register() -> None:
    subscribe(TEMPERATURE_ANALYSED, _on_temperature_analysed)
    subscribe(RISK_PREDICTED, _on_risk_predicted)
    subscribe(TRACKING_UPDATED, _on_tracking_updated)
    subscribe(QUALITY_REVIEW_REQUIRED, _on_quality_review_required)
