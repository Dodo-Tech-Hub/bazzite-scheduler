from datetime import date, time

import pytest

from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    Weekday,
    calendar_expression,
)


@pytest.mark.parametrize(
    ("schedule", "expression"),
    [
        (
            Schedule(ScheduleKind.ONCE, date=date(2027, 1, 1), time=time(18, 5)),
            "2027-01-01 18:05:00",
        ),
        (Schedule(ScheduleKind.EVERY_MINUTES, interval=15), "*-*-* *:00/15:00"),
        (Schedule(ScheduleKind.EVERY_HOURS, interval=6), "*-*-* 00/6:00:00"),
        (Schedule(ScheduleKind.DAILY, time=time(8)), "*-*-* 08:00:00"),
        (
            Schedule(
                ScheduleKind.WEEKLY, time=time(8), weekdays=(Weekday.FRI, Weekday.MON)
            ),
            "Mon,Fri *-*-* 08:00:00",
        ),
        (
            Schedule(ScheduleKind.MONTHLY, time=time(8), day_of_month=31),
            "*-*-31 08:00:00",
        ),
        (
            Schedule(ScheduleKind.MONTHLY, time=time(8), day_of_month="last"),
            "*-*~01 08:00:00",
        ),
        (
            Schedule(ScheduleKind.ADVANCED, expression="Mon..Fri *-*-* 13:00:00"),
            "Mon..Fri *-*-* 13:00:00",
        ),
        (Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=0), None),
        (Schedule(ScheduleKind.AT_LOGIN), None),
    ],
)
def test_kind_has_its_calendar_expression(
    schedule: Schedule, expression: str | None
) -> None:
    assert calendar_expression(schedule) == expression
