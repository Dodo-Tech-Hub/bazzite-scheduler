"""Event state precedence and the text used in workflow list rows."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import RunResult, Trust
from bazzite_scheduler.storage.owned_files import WATCHER_UNIT
from bazzite_scheduler.storage.workflows import StoredWorkflow, WorkflowStore
from bazzite_scheduler.triggers import probes, unit_sync, units
from bazzite_scheduler.ui.model.schedule_status import schedule_status_text
from bazzite_scheduler.ui.model.start_list import StartListModel, StartRowResult
from bazzite_scheduler.ui.types import type_status, type_title
from tests.unit.builders import make_record

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("trust", "enabled", "battery", "watcher_ok", "running", "expected"),
    [
        (Trust.UNTRUSTED, False, False, False, True, "needs_review"),
        (Trust.TRUSTED, False, False, False, True, "cannot_work"),
        (Trust.TRUSTED, True, True, False, True, "needs_repair"),
        (Trust.TRUSTED, False, True, True, True, "running"),
        (Trust.TRUSTED, False, True, True, False, "paused"),
        (Trust.TRUSTED, True, True, True, False, "watching"),
    ],
)
def test_event_state_precedence(
    monkeypatch: pytest.MonkeyPatch,
    trust: Trust,
    enabled: bool,
    battery: bool,
    watcher_ok: bool,
    running: bool,
    expected: str,
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    workflow = replace(
        workflow, trust=trust, trigger=replace(workflow.trigger, enabled=enabled)
    )
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(battery, False, False, False, "none", "desktop"),
    )
    monkeypatch.setattr(unit_sync, "active_run", lambda _: "run" if running else None)
    installed = {WATCHER_UNIT: units.render_watcher()} if watcher_ok else {}
    enabled_units = {WATCHER_UNIT: "enabled"} if watcher_ok else {}
    rows, needed = unit_sync._event_status(
        [workflow],
        installed,
        set(),
        enabled_units,
        unit_sync.WatcherStatus(watcher_ok, 0, None),
    )
    assert rows[0].state.value == expected
    assert needed is (trust is Trust.TRUSTED and enabled and battery)
    text = schedule_status_text(workflow, rows[0], now=NOW, clock_24h=True)
    if expected == "cannot_work":
        assert (
            text
            == "Cannot work: None of this workflow's events can work on this computer."
        )
    else:
        assert text == expected.replace("_", " ").capitalize()


def test_watching_list_row_contains_summary_and_last_result() -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    latest = make_record(
        workflow.id, started=NOW, ended=NOW, result=RunResult.SUCCEEDED
    )
    status = unit_sync.WorkflowStatus(
        workflow.id, unit_sync.ScheduleState.WATCHING, None, None, ()
    )
    model = StartListModel(
        type_title,
        lambda item: (
            f"{type_status(item)}\n{schedule_status_text(item, status, latest, now=NOW, clock_24h=True)}"
        ),
    )
    [row] = model.rows(
        [StoredWorkflow(workflow.id, workflow, None, workflow.modified)],
        lambda _: None,
        lambda _: latest,
    )
    assert row.type_title == "Event"
    assert (
        row.type_status
        == "When battery falls below 20%\nWatching\nLast run: today at 12:00 · Succeeded"
    )
    assert row.last_result is StartRowResult.SUCCEEDED
