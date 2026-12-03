import logging
import math
from typing import Any

from app.core.config import settings
from app.integrations.http_base import get_json_with_retry

logger = logging.getLogger(__name__)
GOOGLE_DIRECTIONS_URL = "https://maps.googleapis.com/maps/api/directions/json"


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _encode_polyline(points: list[tuple[float, float]]) -> str:
    """Encode a list of (lat, lng) tuples using Google's polyline algorithm."""
    result: list[str] = []
    prev_lat = 0
    prev_lng = 0
    for lat, lng in points:
        ilat = round(lat * 1e5)
        ilng = round(lng * 1e5)
        for val in (ilat - prev_lat, ilng - prev_lng):
            v = ~(val << 1) if val < 0 else (val << 1)
            while v >= 0x20:
                result.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            result.append(chr(v + 63))
        prev_lat, prev_lng = ilat, ilng
    return "".join(result)


def decode_polyline(polyline_str: str) -> list[tuple[float, float]]:
    """Decode a Google encoded polyline into a list of (lat, lng) tuples."""
    if not polyline_str:
        return []
    points: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(polyline_str)
    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while index < length:
                b = ord(polyline_str[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        points.append((lat / 1e5, lng / 1e5))
    return points


def _fallback_route(origin: tuple[float, float], destination: tuple[float, float]) -> dict[str, Any]:
    logger.warning("Using estimated straight-line fallback route for %s -> %s", origin, destination)
    straight_km = _haversine_km(origin[0], origin[1], destination[0], destination[1])
    road_km = round(max(straight_km * 1.25, 1.0), 2)
    duration_min = max(int(round((road_km / 45.0) * 60)), 15)
    mid = ((origin[0] + destination[0]) / 2.0, (origin[1] + destination[1]) / 2.0)
    polyline = _encode_polyline([origin, mid, destination])
    return {
        "distance_km": road_km,
        "duration_min": duration_min,
        "polyline": polyline,
        "is_estimated": True,
    }


def get_route(origin: tuple[float, float], destination: tuple[float, float]) -> dict[str, Any]:
    """Fetch route distance, duration, and polyline from Google Directions, with straight-line fallback."""
    if not settings.GOOGLE_MAPS_API_KEY:
        return _fallback_route(origin, destination)

    data = get_json_with_retry(
        GOOGLE_DIRECTIONS_URL,
        params={
            "origin": f"{origin[0]},{origin[1]}",
            "destination": f"{destination[0]},{destination[1]}",
            "key": settings.GOOGLE_MAPS_API_KEY,
        },
    )
    if not data or data.get("status") != "OK" or not data.get("routes"):
        return _fallback_route(origin, destination)

    route = data["routes"][0]
    leg = route["legs"][0]
    distance_km = round(leg["distance"]["value"] / 1000.0, 2)
    duration_min = max(int(round(leg["duration"]["value"] / 60.0)), 1)
    polyline = route.get("overview_polyline", {}).get("points") or _fallback_route(origin, destination)["polyline"]
    return {
        "distance_km": distance_km,
        "duration_min": duration_min,
        "polyline": polyline,
    }
