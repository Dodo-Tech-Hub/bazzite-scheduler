from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from bazzite_scheduler.triggers.schedule import Schedule, ScheduleKind, Weekday, check

NOW = datetime(2026, 12, 9, 16, 30, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


@pytest.mark.parametrize(
    ("schedule", "message"),
    [
        (Schedule(ScheduleKind.WEEKLY, time=time(8)), "Pick at least one day."),
        (
            Schedule(ScheduleKind.ONCE, date=date(2026, 12, 9), time=time(16, 30)),
            "Pick a time in the future.",
        ),
    ],
)
def test_spec_messages(schedule: Schedule, message: str) -> None:
    assert check(schedule, NOW) == [message]


@pytest.mark.parametrize(
    "schedule",
    [
        Schedule(ScheduleKind.EVERY_MINUTES, interval=6),
        Schedule(ScheduleKind.EVERY_HOURS, interval=15),
        Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=61),
        Schedule(ScheduleKind.DAILY, time=time(8), random_delay_minutes=6),
        Schedule(
            ScheduleKind.WEEKLY, time=time(8), weekdays=(Weekday.MON, Weekday.MON)
        ),
        Schedule(ScheduleKind.MONTHLY, time=time(8), day_of_month=32),
        Schedule(ScheduleKind.AT_LOGIN, interval=5),
        Schedule(ScheduleKind.DAILY),
        Schedule(ScheduleKind.ADVANCED, expression="daily\n"),
        Schedule(ScheduleKind.ADVANCED, expression="%n"),
        Schedule(ScheduleKind.ADVANCED, expression="x" * 201),
    ],
)
def test_invalid_or_unused_field_has_a_message(schedule: Schedule) -> None:
    assert check(schedule, NOW)


def test_once_uses_local_time() -> None:
    schedule = Schedule(ScheduleKind.ONCE, date=NOW.date(), time=time(16, 31))
    assert check(schedule, NOW) == []
