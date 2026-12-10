from datetime import date, time
from zoneinfo import ZoneInfo

import pytest

from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    Weekday,
    dst_gap_note,
)

BERLIN = ZoneInfo("Europe/Berlin")
GAP_NOTE = "On the day the clocks go forward, this time does not exist and that run is skipped."


@pytest.mark.parametrize(
    ("schedule", "expected"),
    [
        (Schedule(ScheduleKind.DAILY, time=time(2, 30)), GAP_NOTE),
        (Schedule(ScheduleKind.DAILY, time=time(8)), None),
        (
            Schedule(ScheduleKind.WEEKLY, time=time(2, 30), weekdays=(Weekday.SUN,)),
            GAP_NOTE,
        ),
        (
            Schedule(ScheduleKind.WEEKLY, time=time(2, 30), weekdays=(Weekday.MON,)),
            None,
        ),
        (Schedule(ScheduleKind.MONTHLY, time=time(2, 30), day_of_month=28), GAP_NOTE),
        (Schedule(ScheduleKind.MONTHLY, time=time(2, 30), day_of_month="last"), None),
        (Schedule(ScheduleKind.EVERY_MINUTES, interval=5), None),
        (Schedule(ScheduleKind.EVERY_HOURS, interval=1), None),
        (Schedule(ScheduleKind.ONCE, date=date(2027, 3, 28), time=time(2, 30)), None),
    ],
)
def test_dst_gap_note(schedule: Schedule, expected: str | None) -> None:
    assert dst_gap_note(schedule, BERLIN, date(2027, 1, 1)) == expected


def test_dst_gap_note_monthly_last_day() -> None:
    schedule = Schedule(ScheduleKind.MONTHLY, time=time(2, 30), day_of_month="last")
    assert dst_gap_note(schedule, BERLIN, date(2024, 3, 1)) == GAP_NOTE
    assert dst_gap_note(schedule, BERLIN, date(2024, 3, 31)) == GAP_NOTE


def test_dst_gap_note_no_gap_in_utc() -> None:
    daily = Schedule(ScheduleKind.DAILY, time=time(2, 30))
    assert dst_gap_note(daily, ZoneInfo("UTC"), date(2027, 1, 1)) is None
