from dataclasses import replace
from datetime import UTC, datetime

import pytest

from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule import ScheduleKind, default_schedule
from bazzite_scheduler.ui.model import schedule_form as form

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize("kind", list(ScheduleKind))
def test_power_is_a_condition_not_a_schedule_option(kind: ScheduleKind) -> None:
    assert "only_on_ac_power" not in form.option_fields(kind)


def test_schedule_options_by_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = default_schedule()
    assert draft.catch_up
    assert draft.if_running == "skip"
    assert form.IF_RUNNING_CHOICES == (
        ("skip", "Skip the new run"),
        ("queue", "Run after the current one"),
    )
    assert form.RANDOM_DELAY_CHOICES == (0, 1, 5, 15, 30, 60)

    def analyze(
        expression: str, _: int, base: datetime | None
    ) -> systemd.CalendarResult:
        return systemd.CalendarResult(True, None, expression, (NOW,))

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    draft = replace(draft, random_delay_minutes=15, if_running="queue")
    daily = form.check_draft(draft, NOW, True)
    assert daily.notes == ("Starts up to 15 minutes later than set.",)
    assert daily.saveable == draft

    login = form.with_kind(draft, ScheduleKind.AT_LOGIN, NOW)
    assert form.option_fields(login.kind) == ("if_running",)
    assert form.check_draft(login, NOW, True).notes == ()
    boot = form.with_kind(draft, ScheduleKind.AFTER_BOOT, NOW)
    assert form.option_fields(boot.kind) == ("random_delay_minutes", "if_running")
    assert form.check_draft(boot, NOW, True).notes == daily.notes
