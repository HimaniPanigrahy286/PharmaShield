from datetime import datetime
from typing import Any

from pydantic import BaseModel


class LatestTemperatureItem(BaseModel):
    shipment_id: int
    shipment_code: str
    temp_c: float | None
    recorded_at: datetime | None


class DashboardSummary(BaseModel):
    total_shipments: int
    active_shipments: int
    delivered_shipments: int
    delayed_shipments: int
    high_risk_shipments: int
    risk_distribution: dict[str, int]
    latest_temperatures: list[LatestTemperatureItem]
    recent_excursions: list[dict[str, Any]]
    recent_alerts: list[dict[str, Any]]
