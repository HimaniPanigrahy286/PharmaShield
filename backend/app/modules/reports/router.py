from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.reports import service
from app.modules.reports.schemas import ReportFormat, ReportType
from app.modules.users.models import User

router = APIRouter(tags=["reports"])


@router.get("/{report_type}")
def download_report(
    report_type: ReportType,
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    fmt: ReportFormat = Query(default=ReportFormat.csv, alias="format"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.quality)),
) -> Response:
    csv_text = service.generate_csv_report(db, report_type, date_from=date_from, date_to=date_to, user=user)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{report_type.value}_report.csv"'},
    )
