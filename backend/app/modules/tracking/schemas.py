from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.timeutils import ensure_utc


class DelayInfo(BaseModel):
    original_eta: datetime
    current_eta: datetime
    delay_minutes: int
    is_delayed: bool


class TrackingUpdateCreate(BaseModel):
    current_lat: float | None = Field(default=None, ge=-90, le=90)
    current_lng: float | None = Field(default=None, ge=-180, le=180)
    location_name: str | None = Field(default=None, max_length=200)
    eta: datetime
    notes: str | None = None

    @field_validator("eta")
    @classmethod
    def normalize_eta(cls, v: datetime) -> datetime:
        return ensure_utc(v)

    @model_validator(mode="after")
    def validate_coord_pair(self) -> "TrackingUpdateCreate":
        if (self.current_lat is None) != (self.current_lng is None):
            raise ValueError("current_lat and current_lng must both be provided together")
        return self


class RouteUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_id: int
    kind: str
    polyline: str | None
    current_lat: float | None
    current_lng: float | None
    location_name: str | None
    eta: datetime | None
    delay_minutes: int
    notes: str | None
    recorded_at: datetime


class RouteOut(BaseModel):
    shipment_id: int
    planned_polyline: str | None
    distance_km: float | None
    planned_duration_min: int | None
    delay_info: DelayInfo
    updates: list[RouteUpdateOut]
