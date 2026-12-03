from datetime import datetime

from pydantic import BaseModel, ConfigDict


class WeatherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_id: int
    lat: float
    lng: float
    point_label: str | None
    ext_temp_c: float | None
    humidity_pct: float | None
    rainfall_mm: float | None
    condition: str | None
    is_forecast: bool
    is_estimated: bool
    fetched_at: datetime


class WeatherSummary(BaseModel):
    ext_temp_max: float | None
    ext_humidity_mean: float | None
    rainfall_total_mm: float | None
    weather_missing: bool
