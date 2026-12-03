from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.alerts import service
from app.modules.alerts.schemas import AlertOut
from app.modules.users.models import User

router = APIRouter(tags=["alerts"])


@router.get("", response_model=list[AlertOut])
def list_alerts(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> list[AlertOut]:
    return service.list_alerts(db, unread_only=unread_only, limit=limit, user=user)


@router.post("/{alert_id}/ack", response_model=AlertOut)
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> AlertOut:
    return service.acknowledge_alert(db, alert_id, user.id, user=user)
