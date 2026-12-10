from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.host.bridge import HostResult
from bazzite_scheduler.triggers.systemd import CalendarResult, parse_analyze_calendar

CAPTURES = Path(__file__).parents[2] / "fixtures" / "systemd"


@pytest.mark.parametrize(
    ("capture", "normalized", "times"),
    [
        (
            "valid",
            "Mon..Fri *-*-* 08:00:00",
            ((10, 1), (11, 1), (14, 1)),
        ),
        ("never", "*-02-30 08:00:00", ()),
        ("utc", "*-*-* 08:00:00", ((10, 8),)),
        ("base_time", "*-*-* 08:00:00", ((8, 1),)),
    ],
)
def test_calendar_capture(
    capture: str, normalized: str, times: tuple[tuple[int, int], ...]
) -> None:
    stdout = (CAPTURES / f"analyze_{capture}.txt").read_text()
    expected = tuple(datetime(2026, 12, day, hour, tzinfo=UTC) for day, hour in times)
    assert parse_analyze_calendar(HostResult(0, stdout, "")) == CalendarResult(
        True, None, normalized, expected
    )


def test_calendar_invalid_uses_hint_or_generic_reason() -> None:
    stderr = (CAPTURES / "analyze_invalid.txt").read_text()
    assert parse_analyze_calendar(HostResult(1, "", stderr)) == CalendarResult(
        False, stderr.splitlines()[-1], None, ()
    )
    assert parse_analyze_calendar(
        HostResult(1, "", stderr.splitlines()[0])
    ) == CalendarResult(False, "systemd cannot read this expression", None, ())


def test_calendar_can_cross_offset_change_into_utc() -> None:
    stdout = (
        "Normalized form: *-*-* 08:00:00\n"
        "Next elapse: Sat 2026-10-24 08:00:00 BST\n"
        "(in UTC): Sat 2026-10-24 07:00:00 UTC\n"
        "Iteration #2: Sun 2026-10-25 08:00:00 GMT\n"
    )
    assert parse_analyze_calendar(HostResult(0, stdout, "")).next_times == (
        datetime(2026, 10, 24, 7, tzinfo=UTC),
        datetime(2026, 10, 25, 8, tzinfo=UTC),
    )
