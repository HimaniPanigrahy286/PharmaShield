from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.modules.reports import csv_builder, queries
from app.modules.reports.schemas import ReportType
from app.modules.users.models import User

REPORT_COLUMNS: dict[ReportType, list[str]] = {
    ReportType.shipments: [
        "shipment_code",
        "batch_id",
        "source_name",
        "dest_name",
        "status",
        "distance_km",
        "latest_risk_score",
        "latest_risk_category",
        "created_at",
    ],
    ReportType.delays: [
        "shipment_code",
        "source_name",
        "dest_name",
        "original_eta",
        "current_eta",
        "delay_minutes",
    ],
    ReportType.excursions: [
        "id",
        "shipment_id",
        "type",
        "peak_temp_c",
        "duration_minutes",
    ],
}


def generate_csv_report(
    db: Session,
    report_type: ReportType,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    user: User | None = None,
) -> str:
    if report_type == ReportType.shipments:
        rows = queries.query_shipment_history(db, date_from, date_to, user=user)
    elif report_type == ReportType.delays:
        rows = queries.query_delays(db, date_from, date_to, user=user)
    elif report_type == ReportType.excursions:
        rows = queries.query_excursions(db, date_from, date_to, user=user)
    else:
        raise ValidationFailed(f"Unsupported report type: {report_type}")
    return csv_builder.build_csv(rows, columns=REPORT_COLUMNS[report_type])
