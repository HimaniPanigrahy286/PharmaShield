from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.audit import service
from app.modules.audit.schemas import AuditOut
from app.modules.users.models import User

router = APIRouter(tags=["audit"])


@router.get("", response_model=list[AuditOut])
def get_audit_logs(
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles(UserRole.admin)),
) -> list[AuditOut]:
    return service.list_audit_logs(db, action=action, entity_type=entity_type, limit=limit, offset=offset)
