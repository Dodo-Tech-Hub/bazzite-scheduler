from datetime import date, time

import pytest

from bazzite_scheduler.triggers.schedule import Schedule, ScheduleKind, Weekday, summary


@pytest.mark.parametrize(
    ("schedule", "expected"),
    [
        (
            Schedule(ScheduleKind.ONCE, date=date(2027, 1, 5), time=time(18, 30)),
            "Once on 2027-01-05 at <time>",
        ),
        (Schedule(ScheduleKind.EVERY_MINUTES, interval=1), "Every minute"),
        (Schedule(ScheduleKind.EVERY_MINUTES, interval=15), "Every 15 minutes"),
        (Schedule(ScheduleKind.EVERY_HOURS, interval=1), "Every hour"),
        (Schedule(ScheduleKind.EVERY_HOURS, interval=6), "Every 6 hours"),
        (Schedule(ScheduleKind.DAILY, time=time(18, 30)), "Every day at <time>"),
        (
            Schedule(
                ScheduleKind.WEEKLY,
                time=time(18, 30),
                weekdays=(Weekday.FRI, Weekday.MON),
            ),
            "Every Monday and Friday at <time>",
        ),
        (
            Schedule(
                ScheduleKind.WEEKLY,
                time=time(18, 30),
                weekdays=(Weekday.MON, Weekday.THU, Weekday.SUN),
            ),
            "Every Monday, Thursday and Sunday at <time>",
        ),
        (
            Schedule(ScheduleKind.WEEKLY, time=time(18, 30), weekdays=tuple(Weekday)),
            "Every day at <time>",
        ),
        (
            Schedule(
                ScheduleKind.WEEKLY, time=time(18, 30), weekdays=tuple(Weekday)[:5]
            ),
            "Every weekday at <time>",
        ),
        (
            Schedule(ScheduleKind.MONTHLY, time=time(18, 30), day_of_month=31),
            "Every month on day 31 at <time>",
        ),
        (
            Schedule(ScheduleKind.MONTHLY, time=time(18, 30), day_of_month="last"),
            "Every month on the last day at <time>",
        ),
        (Schedule(ScheduleKind.AT_LOGIN), "When you log in"),
        (
            Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=0),
            "When the computer starts",
        ),
        (
            Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=5),
            "5 minutes after the computer starts",
        ),
        (Schedule(ScheduleKind.ADVANCED, expression="*-02-30 08:00:00"), None),
        (Schedule(ScheduleKind.DAILY), None),
        (Schedule(ScheduleKind.WEEKLY, time=time(18, 30)), None),
    ],
)
@pytest.mark.parametrize(
    ("clock_24h", "display_time"), [(True, "18:30"), (False, "6:30 PM")]
)
def test_plain_summary(
    schedule: Schedule, expected: str | None, clock_24h: bool, display_time: str
) -> None:
    assert summary(schedule, clock_24h) == (
        expected.replace("<time>", display_time) if expected is not None else None
    )
