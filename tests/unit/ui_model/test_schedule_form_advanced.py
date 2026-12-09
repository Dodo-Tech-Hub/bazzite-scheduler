from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule import Schedule, ScheduleKind, default_schedule
from bazzite_scheduler.ui.model import schedule_form as form

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


def test_valid_advanced_keeps_input_and_displays_normalized_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    times = tuple(NOW + timedelta(days=day) for day in range(1, 6))

    def analyze(
        expression: str, iterations: int, base: datetime | None
    ) -> systemd.CalendarResult:
        assert (expression, iterations, base) == ("Mon..Fri 08:00", 5, NOW)
        return systemd.CalendarResult(True, None, "Mon..Fri *-*-* 08:00:00", times)

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    draft = Schedule(ScheduleKind.ADVANCED, expression="Mon..Fri 08:00")
    result = form.check_draft(draft, NOW, True)
    assert result.validity == "Valid"
    assert result.summary == "Every weekday at 08:00"
    assert result.next_times == times
    assert result.saveable == draft


@pytest.mark.parametrize(
    ("calendar", "expected"),
    [
        (
            systemd.CalendarResult(False, "Invalid argument", None, ()),
            "This expression is not valid. Invalid argument",
        ),
        (
            systemd.CalendarResult(True, None, "*-02-30 08:00:00", ()),
            "This schedule never runs again.",
        ),
    ],
)
def test_invalid_draft_has_no_autosave_value(
    calendar: systemd.CalendarResult, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(systemd, "analyze_calendar", lambda *args: calendar)
    saved = default_schedule()
    draft = replace(
        form.with_kind(saved, ScheduleKind.ADVANCED, NOW), expression="bogus"
    )
    result = form.check_draft(draft, NOW, True)
    assert result.error == expected
    assert result.saveable is None
    assert result.validity is None
