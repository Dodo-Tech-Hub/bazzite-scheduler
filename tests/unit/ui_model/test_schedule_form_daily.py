from dataclasses import replace
from datetime import UTC, datetime, time

import pytest

from bazzite_scheduler.engine.model import TriggerSettings
from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.ui.model.schedule_form import (
    check_draft,
    form_for_trigger,
    next_run_line,
)

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)


def test_default_daily_draft_can_change_and_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft = form_for_trigger(TriggerSettings())
    assert draft.time == time(8)
    draft = replace(draft, time=time(18, 30))
    next_time = datetime(2027, 1, 1, 18, 30, tzinfo=UTC)

    def analyze(
        expression: str, iterations: int, base: datetime | None
    ) -> systemd.CalendarResult:
        assert (expression, iterations, base) == ("*-*-* 18:30:00", 3, NOW)
        return systemd.CalendarResult(True, None, expression, (next_time,))

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    result = check_draft(draft, NOW, clock_24h=True)
    assert result.saveable == draft
    assert result.error is None
    assert result.summary == "Every day at 18:30"
    assert result.next_times == (next_time,)
    timer = systemd.TimerInfo(datetime(2027, 1, 2, 18, 30, tzinfo=UTC), None)
    assert (
        next_run_line(draft, timer, NOW, clock_24h=False)
        == "Next run: tomorrow at 6:30 PM"
    )
