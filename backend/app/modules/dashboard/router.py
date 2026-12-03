from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DashboardSummary
from app.modules.users.models import User

router = APIRouter(tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def get_dashboard_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> DashboardSummary:
    return service.get_summary(db, user=user)
