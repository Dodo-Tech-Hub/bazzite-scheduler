import pytest

from bazzite_scheduler.triggers.schedule import Schedule, ScheduleKind, summary


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("*-*-* 08:00:00", "Every day at 8:00 AM"),
        ("Mon..Fri *-*-* 08:00:00", "Every weekday at 8:00 AM"),
        (
            "Mon,Fri *-*-* 00:00:00,12:00:00,18:30:00",
            "Every Monday and Friday at 12:00 AM, 12:00 PM and 6:30 PM",
        ),
        ("Fri..Sun *-*-* 18:30:00", "Every Friday, Saturday and Sunday at 6:30 PM"),
        ("Fri..Mon *-*-* 18:30:00", None),
        ("*-*-* 08:00:00 UTC", None),
        ("Mon..Fri 08:00", None),
        ("*-*-* 08:00:01", None),
        ("*-*-* 08:60:00", None),
        ("*-*-* 24:00:00", None),
        ("*-*-* *:00/15:00", None),
        ("*-*-* 08:00:00,", None),
        ("2027-03-28 08:00:00", None),
    ],
)
def test_advanced_summary(expression: str, expected: str | None) -> None:
    schedule = Schedule(ScheduleKind.ADVANCED, expression=expression)
    assert summary(schedule, clock_24h=False) == expected
