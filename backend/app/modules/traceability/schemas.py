from datetime import date
from typing import Any

from pydantic import BaseModel


class QRStatusOut(BaseModel):
    batch_id: int
    token: str
    is_revoked: bool


class VerifyResponse(BaseModel):
    batch_code: str
    medicine_name: str
    manufacturer: str | None
    required_min_temp_c: float
    required_max_temp_c: float
    manufactured_on: date
    expires_on: date
    shipment_code: str | None
    source_name: str | None
    dest_name: str | None
    delivery_status: str | None
    temperature_summary: dict[str, Any] | None
    excursions: list[dict[str, Any]]
    latest_risk_category: str | None
    review_status: str
    disclaimer: str
