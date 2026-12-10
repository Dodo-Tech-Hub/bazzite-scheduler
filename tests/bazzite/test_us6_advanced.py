"""Verify Advanced validation against the installed systemd calendar parser."""

from datetime import UTC, datetime

import pytest

from bazzite_scheduler.triggers.systemd import analyze_calendar

pytestmark = pytest.mark.bazzite


def test_advanced_accepts_weekday_schedule() -> None:
    result = analyze_calendar("Mon..Fri 08:00", 5, datetime(2026, 12, 1, tzinfo=UTC))
    assert result.valid
    assert result.normalized == "Mon..Fri *-*-* 08:00:00"
    assert result.reason is None
    assert len(result.next_times) == 5
    assert all(value.tzinfo is UTC for value in result.next_times)
    assert result.next_times == tuple(sorted(set(result.next_times)))


def test_advanced_rejects_invalid_expression() -> None:
    result = analyze_calendar("bogus", 5)
    assert not result.valid
    assert result.reason
    assert result.normalized is None
    assert not result.next_times


def test_advanced_can_accept_syntax_with_no_future_run() -> None:
    result = analyze_calendar("*-02-30 08:00", 5)
    assert result.valid
    assert result.normalized == "*-02-30 08:00:00"
    assert not result.next_times
