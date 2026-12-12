"""Local day and time window boundaries for spec 007."""

from dataclasses import dataclass
from datetime import datetime, time
from typing import Never
from zoneinfo import ZoneInfo

import pytest

from bazzite_scheduler.triggers.conditions import evaluate
from bazzite_scheduler.triggers.event_model import ConditionKind, ConditionSpec
from bazzite_scheduler.triggers.schedule import Weekday
from tests.unit.triggers.test_conditions_evaluate import Readings

LOCAL = ZoneInfo("America/New_York")


@pytest.mark.parametrize(
    ("start", "end", "local_time", "met"),
    [
        (time(8), time(17), time(7, 59), False),
        (time(8), time(17), time(8), True),
        (time(8), time(17), time(16, 59), True),
        (time(8), time(17), time(17), False),
        (time(22), time(7), time(22), True),
        (time(22), time(7), time(23, 30), True),
        (time(22), time(7), time(6, 59), True),
        (time(22), time(7), time(7), False),
        (time(22), time(7), time(12), False),
    ],
)
def test_time_window(start: time, end: time, local_time: time, met: bool) -> None:
    condition = ConditionSpec(ConditionKind.TIME_BETWEEN, start=start, end=end)
    now = datetime.combine(datetime(2026, 12, 11).date(), local_time, LOCAL)
    assert (not evaluate([condition], Readings(now=now))) is met


def test_overnight_window_uses_the_day_of_the_trigger() -> None:
    window = ConditionSpec(ConditionKind.TIME_BETWEEN, start=time(22), end=time(7))
    friday = ConditionSpec(ConditionKind.WEEKDAYS, days=(Weekday.FRI,))
    readings = Readings(now=datetime(2026, 12, 12, 1, tzinfo=LOCAL))
    assert evaluate([window, friday], readings) == ["On Friday"]


def test_time_only_checks_do_not_use_other_readings() -> None:
    @dataclass(frozen=True)
    class LocalTime:
        now: datetime

        def __getattr__(self, name: str) -> Never:
            raise AssertionError(f"Unexpected read: {name}")

    trigger_time = datetime(2026, 12, 11, 16, tzinfo=LOCAL)
    friday = ConditionSpec(ConditionKind.WEEKDAYS, days=(Weekday.FRI,))
    assert evaluate([friday], LocalTime(trigger_time)) == []
