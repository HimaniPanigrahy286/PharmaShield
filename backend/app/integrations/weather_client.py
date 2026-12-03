import logging
from typing import Any

from app.core.config import settings
from app.integrations.http_base import get_json_with_retry

logger = logging.getLogger(__name__)
OPENWEATHER_CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
OPENWEATHER_FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"


def _fallback_weather(lat: float, lng: float) -> dict[str, Any]:
    logger.warning("Using estimated fallback weather for (%.2f, %.2f)", lat, lng)
    # Deterministic ambient fallback for Eastern India latitudes/longitudes
    base_temp = 31.5 + ((abs(lat) + abs(lng)) % 5.0)
    return {
        "ext_temp_c": round(base_temp, 1),
        "humidity_pct": 68.0,
        "rainfall_mm": 0.0,
        "condition": "Clear (Fallback)",
        "is_estimated": True,
    }


def get_current(lat: float, lng: float) -> dict[str, Any]:
    """Fetch current weather for coordinates, with graceful fallback."""
    if not settings.OPENWEATHER_API_KEY:
        return _fallback_weather(lat, lng)

    data = get_json_with_retry(
        OPENWEATHER_CURRENT_URL,
        params={
            "lat": lat,
            "lon": lng,
            "appid": settings.OPENWEATHER_API_KEY,
            "units": "metric",
        },
    )
    if not data or "main" not in data:
        return _fallback_weather(lat, lng)

    rain = data.get("rain", {})
    rainfall_mm = float(rain.get("1h") or rain.get("3h") or 0.0)
    weather_list = data.get("weather") or [{}]
    return {
        "ext_temp_c": float(data["main"].get("temp", 30.0)),
        "humidity_pct": float(data["main"].get("humidity", 65.0)),
        "rainfall_mm": rainfall_mm,
        "condition": str(weather_list[0].get("main", "Unknown")),
    }


def get_forecast(lat: float, lng: float) -> dict[str, Any]:
    """Fetch near-term forecast for coordinates, with graceful fallback."""
    if not settings.OPENWEATHER_API_KEY:
        return _fallback_weather(lat, lng)

    data = get_json_with_retry(
        OPENWEATHER_FORECAST_URL,
        params={
            "lat": lat,
            "lon": lng,
            "appid": settings.OPENWEATHER_API_KEY,
            "units": "metric",
            "cnt": 4,
        },
    )
    if not data or not data.get("list"):
        return _fallback_weather(lat, lng)

    slot = data["list"][0]
    rain = slot.get("rain", {})
    rainfall_mm = float(rain.get("3h") or 0.0)
    weather_list = slot.get("weather") or [{}]
    return {
        "ext_temp_c": float(slot["main"].get("temp", 30.0)),
        "humidity_pct": float(slot["main"].get("humidity", 65.0)),
        "rainfall_mm": rainfall_mm,
        "condition": str(weather_list[0].get("main", "Unknown")),
    }
