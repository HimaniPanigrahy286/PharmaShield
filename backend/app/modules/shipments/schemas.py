from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.timeutils import ensure_utc
from app.db.enums import RiskCategory, ShipmentStatus


class ShipmentCreate(BaseModel):
    batch_id: int
    source_name: str = Field(..., min_length=1, max_length=200)
    source_lat: float = Field(..., ge=-90, le=90)
    source_lng: float = Field(..., ge=-180, le=180)
    dest_name: str = Field(..., min_length=1, max_length=200)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lng: float = Field(..., ge=-180, le=180)
    vehicle_number: str | None = Field(default=None, max_length=100)
    driver_name: str | None = Field(default=None, max_length=150)
    departure_time: datetime | None = None
    original_eta: datetime | None = None

    @field_validator("departure_time", "original_eta")
    @classmethod
    def normalize_dt(cls, v: datetime | None) -> datetime | None:
        return ensure_utc(v) if v is not None else None

    @model_validator(mode="after")
    def validate_dates(self) -> "ShipmentCreate":
        if self.departure_time is not None and self.original_eta is not None:
            if ensure_utc(self.original_eta) <= ensure_utc(self.departure_time):
                raise ValueError("original_eta must be after departure_time")
        return self


class ShipmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle_number: str | None = Field(default=None, max_length=100)
    driver_name: str | None = Field(default=None, max_length=150)
    departure_time: datetime | None = None
    current_eta: datetime | None = None

    @field_validator("departure_time", "current_eta")
    @classmethod
    def normalize_dt(cls, v: datetime | None) -> datetime | None:
        return ensure_utc(v) if v is not None else None


class ShipmentStatusUpdate(BaseModel):
    status: ShipmentStatus


class ShipmentFilter(BaseModel):
    status: ShipmentStatus | None = None
    risk_category: RiskCategory | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    q: str | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class ShipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_code: str
    batch_id: int
    created_by: int | None
    source_name: str
    source_lat: float
    source_lng: float
    dest_name: str
    dest_lat: float
    dest_lng: float
    vehicle_number: str | None
    driver_name: str | None
    departure_time: datetime | None
    original_eta: datetime
    current_eta: datetime
    delivered_at: datetime | None
    distance_km: float | None
    planned_duration_min: int | None
    status: ShipmentStatus
    latest_risk_score: float | None
    latest_risk_category: RiskCategory | None
    created_at: datetime
    updated_at: datetime


class ShipmentDetail(ShipmentOut):
    temperature_summary: dict[str, Any] | None = None
    latest_risk: dict[str, Any] | None = None
    weather_summary: dict[str, Any] | None = None
    route: dict[str, Any] | None = None
