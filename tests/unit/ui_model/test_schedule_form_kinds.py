from dataclasses import replace
from datetime import UTC, date, datetime, time

import pytest

from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule import Schedule, ScheduleKind, default_schedule
from bazzite_scheduler.ui.model import schedule_form as form

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        (ScheduleKind.ONCE, ("date", "time")),
        (ScheduleKind.EVERY_MINUTES, ("interval",)),
        (ScheduleKind.EVERY_HOURS, ("interval",)),
        (ScheduleKind.DAILY, ("time",)),
        (ScheduleKind.WEEKLY, ("weekdays", "time")),
        (ScheduleKind.MONTHLY, ("day_of_month", "time")),
        (ScheduleKind.AT_LOGIN, ()),
        (ScheduleKind.AFTER_BOOT, ("delay_minutes",)),
        (ScheduleKind.ADVANCED, ("expression",)),
    ],
)
def test_kind_uses_its_own_fields(kind: ScheduleKind, fields: tuple[str, ...]) -> None:
    original = replace(default_schedule(), random_delay_minutes=15)
    draft = form.with_kind(original, kind, NOW)
    assert form.visible_fields(kind) == fields
    assert draft.kind == kind
    assert draft.random_delay_minutes == 15
    if kind == ScheduleKind.ONCE:
        assert draft.date == date(2027, 1, 2)


def test_calendar_draft_fails_local_validation_before_host_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected() -> None:
        pytest.fail("Invalid draft reached systemd")

    monkeypatch.setattr(systemd, "analyze_calendar", unexpected)
    weekly = Schedule(ScheduleKind.WEEKLY, time=time(8))
    once = Schedule(ScheduleKind.ONCE, date=NOW.date(), time=time(8))
    assert form.check_draft(weekly, NOW, True).error == "Pick at least one day."
    assert form.check_draft(once, NOW, True).error == "Pick a time in the future."
    assert (
        form.next_run_line(once, systemd.TimerInfo(None, NOW), NOW, True) == "Finished"
    )


def test_monthly_skip_note_and_boot_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    future = datetime(2027, 1, 31, 8, tzinfo=UTC)

    def analyze(
        expression: str, iterations: int, base: datetime | None
    ) -> systemd.CalendarResult:
        assert (expression, iterations, base) == ("*-*-31 08:00:00", 3, NOW)
        return systemd.CalendarResult(True, None, expression, (future,))

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    monthly = Schedule(ScheduleKind.MONTHLY, day_of_month=31, time=time(8))
    assert form.check_draft(monthly, NOW, True).notes == (
        "This schedule skips months without day 31.",
    )
    after_boot = Schedule(ScheduleKind.AFTER_BOOT, delay_minutes=5)
    assert (
        form.check_draft(after_boot, NOW, True).summary
        == "5 minutes after the computer starts"
    )
    assert form.next_run_line(after_boot, None, NOW, True) == "After the next start"


@pytest.mark.parametrize(
    ("clock_format", "expected"),
    [("%H:%M:%S", True), ("%I:%M:%S %p", False), ("%r", False)],
)
def test_locale_clock_fallback(
    monkeypatch: pytest.MonkeyPatch, clock_format: str, expected: bool
) -> None:
    monkeypatch.setattr("locale.nl_langinfo", lambda _: clock_format)
    assert form.locale_clock_24h() is expected
