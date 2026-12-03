from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.db.enums import AlertType


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_id: int
    type: AlertType
    severity: str
    message: str
    dedupe_key: str
    is_acknowledged: bool
    acknowledged_by: int | None
    acknowledged_at: datetime | None
    created_at: datetime


class AlertAck(BaseModel):
    is_acknowledged: bool = True
