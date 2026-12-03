from datetime import datetime
import enum

from pydantic import BaseModel


class ReportType(str, enum.Enum):
    shipments = "shipments"
    delays = "delays"
    excursions = "excursions"


class ReportFormat(str, enum.Enum):
    csv = "csv"


class ReportQuery(BaseModel):
    report_type: ReportType
    date_from: datetime | None = None
    date_to: datetime | None = None
    fmt: ReportFormat = ReportFormat.csv
