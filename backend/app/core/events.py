from collections import defaultdict
from collections.abc import Callable
import logging

logger = logging.getLogger(__name__)

SHIPMENT_CREATED = "SHIPMENT_CREATED"
READINGS_INGESTED = "READINGS_INGESTED"
TEMPERATURE_ANALYSED = "TEMPERATURE_ANALYSED"
TRACKING_UPDATED = "TRACKING_UPDATED"
WEATHER_REFRESHED = "WEATHER_REFRESHED"
RISK_PREDICTED = "RISK_PREDICTED"
QUALITY_REVIEW_REQUIRED = "QUALITY_REVIEW_REQUIRED"

_subscribers: dict[str, list[Callable[[dict], None]]] = defaultdict(list)


def subscribe(event: str, handler: Callable[[dict], None]) -> None:
    """Register a synchronous handler for an in-process domain event."""
    if handler not in _subscribers[event]:
        _subscribers[event].append(handler)


def publish(event: str, payload: dict) -> None:
    """Publish an event to all registered handlers."""
    for handler in list(_subscribers.get(event, [])):
        try:
            handler(payload)
        except Exception:
            logger.exception("Error handling event %s in %s", event, getattr(handler, "__name__", handler))


def clear_subscribers() -> None:
    """Clear all registered subscribers (useful in tests)."""
    _subscribers.clear()
