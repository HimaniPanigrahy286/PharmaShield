from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, PermissionDenied
from app.core.timeutils import utcnow
from app.db.enums import AlertType, UserRole
from app.modules.alerts.models import Alert
from app.modules.alerts.schemas import AlertOut
from app.modules.alerts.websocket import manager
from app.modules.audit.service import log_action
from app.modules.shipments.models import Shipment
from app.modules.users.models import User


def create_alert(
    db: Session,
    shipment_id: int,
    type: AlertType,
    severity: str,
    message: str,
    dedupe_key: str,
) -> Alert:
    """Create and persist an alert if (shipment_id, dedupe_key) does not already exist; broadcast via WS."""
    existing = (
        db.query(Alert)
        .filter(Alert.shipment_id == shipment_id, Alert.dedupe_key == dedupe_key)
        .first()
    )
    if existing is not None:
        return existing

    alert = Alert(
        shipment_id=shipment_id,
        type=type,
        severity=severity,
        message=message,
        dedupe_key=dedupe_key,
    )
    try:
        with db.begin_nested():
            db.add(alert)
            db.flush()
    except IntegrityError:
        existing = (
            db.query(Alert)
            .filter(Alert.shipment_id == shipment_id, Alert.dedupe_key == dedupe_key)
            .first()
        )
        if existing is not None:
            return existing
        raise

    db.commit()
    db.refresh(alert)

    payload = AlertOut.model_validate(alert).model_dump(mode="json")
    manager.broadcast_sync(payload)
    return alert


def list_alerts(
    db: Session,
    unread_only: bool = False,
    limit: int = 100,
    user: User | None = None,
) -> list[Alert]:
    query = db.query(Alert)
    if user is not None and user.role == UserRole.logistics:
        query = query.join(Shipment, Alert.shipment_id == Shipment.id).filter(
            Shipment.created_by == user.id
        )
    if unread_only:
        query = query.filter(Alert.is_acknowledged.is_(False))
    return query.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(limit).all()


def acknowledge_alert(
    db: Session, alert_id: int, user_id: int, user: User | None = None
) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise NotFoundError(f"Alert {alert_id} not found")
    if user is not None and user.role == UserRole.logistics:
        shipment = db.get(Shipment, alert.shipment_id)
        if shipment is None or shipment.created_by != user.id:
            raise PermissionDenied("Logistics users can only acknowledge alerts for their own shipments")
    alert.is_acknowledged = True
    alert.acknowledged_by = user_id
    alert.acknowledged_at = utcnow()
    log_action(
        db,
        user_id=user_id,
        action="alert.ack",
        entity_type="alert",
        entity_id=alert.id,
        detail={"shipment_id": alert.shipment_id},
        commit=False,
    )
    db.commit()
    db.refresh(alert)
    return alert
