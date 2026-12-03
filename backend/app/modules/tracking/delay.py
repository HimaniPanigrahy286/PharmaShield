from datetime import datetime

from app.core.timeutils import ensure_utc


def calculate_delay(original_eta: datetime, current_eta: datetime) -> int:
    """Return delay in whole minutes (never negative)."""
    diff_seconds = (ensure_utc(current_eta) - ensure_utc(original_eta)).total_seconds()
    return max(0, int(diff_seconds // 60))


def is_delayed(delay_minutes: int, threshold: int) -> bool:
    """Return True when delay_minutes strictly meets or exceeds the threshold."""
    return delay_minutes >= threshold
