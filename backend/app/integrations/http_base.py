import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def get_json_with_retry(
    url: str,
    params: dict[str, Any] | None = None,
    timeout_seconds: float = 10.0,
    retries: int = 2,
) -> dict[str, Any] | None:
    """Perform a GET request with timeout and retries; return JSON dict or None on failure."""
    transport = httpx.HTTPTransport(retries=retries)
    try:
        with httpx.Client(timeout=timeout_seconds, transport=transport) as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
    except Exception as exc:
        logger.warning("HTTP GET failed for %s: %s", url, exc)
        return None
