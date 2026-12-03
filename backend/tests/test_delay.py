from datetime import datetime, timedelta, timezone

from app.modules.tracking.delay import calculate_delay, is_delayed


def test_calculate_delay_never_negative() -> None:
    orig = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    early = orig - timedelta(minutes=25)
    assert calculate_delay(orig, early) == 0


def test_calculate_delay_positive_and_threshold() -> None:
    orig = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    late = orig + timedelta(minutes=45)
    delay = calculate_delay(orig, late)
    assert delay == 45
    assert is_delayed(delay, 30) is True
    assert is_delayed(29, 30) is False
    assert is_delayed(30, 30) is True


def test_calculate_delay_mixed_naive_and_aware() -> None:
    naive_orig = datetime(2026, 12, 3, 12, 0)
    aware_late = datetime(2026, 12, 3, 12, 50, tzinfo=timezone.utc)
    assert calculate_delay(naive_orig, aware_late) == 50
