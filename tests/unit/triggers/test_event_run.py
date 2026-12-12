"""An event run claims its token, supplies inputs, and reports failures."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import RunStarted
from bazzite_scheduler.engine.hooks import Quiet, RunWith
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    WorkflowType,
)
from bazzite_scheduler.storage.event_state import EventStateStore, PendingEvent
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import event_run
from bazzite_scheduler.triggers.event_model import (
    EventKind,
    EventSpec,
    event_fingerprint,
)
from tests.unit.builders import make_record

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")
TOKEN = "53" * 16
NOW = datetime(2026, 12, 10, tzinfo=UTC)
LABEL = "Battery falls below 20%"
FINGERPRINT = event_fingerprint(EventSpec(EventKind.BATTERY_BELOW, percent=20))
INPUT = ItemList.of(Kind.TEXT, ["input"])


def test_tokens_for_other_workflows_are_not_claimed(tmp_path: Path) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    state = EventStateStore(tmp_path)
    hooks = event_run.EventRunHooks(TOKEN, state)
    assert isinstance(hooks.before_start(workflow, NO_ITEMS, NOW), Quiet)

    foreign = PendingEvent(
        "00700000-0000-4000-8000-000000000999", 0, LABEL, {}, INPUT, NOW, FINGERPRINT
    )
    state.write_pending(TOKEN, foreign)
    assert isinstance(hooks.before_start(workflow, NO_ITEMS, NOW), Quiet)
    assert state.read_pending(TOKEN) == foreign

    path = tmp_path / "events" / "pending" / f"{TOKEN}.json"
    path.write_text("not JSON", encoding="utf-8")
    assert isinstance(hooks.before_start(workflow, NO_ITEMS, NOW), Quiet)


@pytest.mark.parametrize("queue", [False, True])
def test_event_token_supplies_inputs_and_cooldown_starts_with_the_run(
    tmp_path: Path, queue: bool
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "if_running": "queue" if queue else "skip"}
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
    state = EventStateStore(tmp_path)
    state.write_pending(
        TOKEN,
        PendingEvent(
            workflow.id,
            0,
            LABEL,
            {"event_battery_level": "19"},
            INPUT,
            NOW,
            FINGERPRINT,
        ),
    )
    hooks = event_run.EventRunHooks(TOKEN, state)
    assert hooks.before_start(workflow, NO_ITEMS, NOW) == RunWith(
        INPUT,
        {"event_battery_level": "19", "event_name": LABEL},
        wait=queue,
        event=LABEL,
    )
    assert state.read_pending(TOKEN) is None
    assert state.read_run(workflow.id).last_start is None
    hooks.on_event(RunStarted("run", NOW, workflow.id, workflow.name, Trigger.EVENT, 0))
    assert state.read_run(workflow.id).last_start == NOW


def test_a_converted_workflow_cannot_run_the_pending_event(tmp_path: Path) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    state = EventStateStore(tmp_path)
    state.write_pending(
        TOKEN, PendingEvent(workflow.id, 0, LABEL, {}, NO_ITEMS, NOW, FINGERPRINT)
    )

    decision = event_run.EventRunHooks(TOKEN, state).before_start(
        replace(workflow, type=WorkflowType.MANUAL), NO_ITEMS, NOW
    )

    assert isinstance(decision, Quiet)
    assert "has no active event trigger" in decision.message
    assert state.read_pending(TOKEN) is None


def test_failure_notification_respects_trigger_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    failure = make_record(
        workflow.id, ended=NOW, result=RunResult.FAILED, reason=Reason.ACTION_FAILED
    )
    calls: list[str] = []
    monkeypatch.setattr(
        event_run, "send_run_failed", lambda *_: calls.append("notification")
    )
    hooks = event_run.EventRunHooks(TOKEN, EventStateStore(tmp_path))
    assert hooks.after_run(workflow, RunOutcome(failure, None, 1)) is False
    assert calls == ["notification"]
    silent = replace(
        workflow, trigger=replace(workflow.trigger, notify_on_failure=False)
    )
    assert hooks.after_run(silent, RunOutcome(failure, None, 1)) is False
    assert calls == ["notification"]


@pytest.mark.parametrize(
    "events",
    [
        [{"kind": "battery_below", "percent": 30}],
        [
            {"kind": "battery_below", "percent": 30},
            {"kind": "battery_below", "percent": 20},
        ],
    ],
)
def test_a_saved_event_edit_invalidates_the_pending_occurrence(
    tmp_path: Path, events: list[dict[str, str | int]]
) -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    state = EventStateStore(tmp_path)
    state.write_pending(
        TOKEN, PendingEvent(workflow.id, 0, LABEL, {}, NO_ITEMS, NOW, FINGERPRINT)
    )
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "events": events}
    edited = replace(workflow, trigger=replace(workflow.trigger, extra=extra))

    decision = event_run.EventRunHooks(TOKEN, state).before_start(edited, NO_ITEMS, NOW)

    assert isinstance(decision, Quiet)
    assert f"event {TOKEN} changed" in decision.message
    assert state.read_pending(TOKEN) is None
    assert state.read_run(workflow.id).last_start is None


def test_imported_event_cannot_watch_or_claim_a_valid_pending_token(
    tmp_path: Path,
    unit_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from bazzite_scheduler.engine.launch import start_run
    from bazzite_scheduler.engine.model import Trust
    from bazzite_scheduler.engine.review import review_summary
    from bazzite_scheduler.triggers import TYPE_RULES, probes, unit_sync
    from bazzite_scheduler.triggers.event_model import watchable_workflows
    from tests.unit.fake_actions import make_registry
    from tests.unit.triggers.test_unit_sync import Host

    raw = json.loads(FIXTURE.read_text())
    raw["trigger"]["conditions"] = [{"kind": "plugged_in"}]
    store = WorkflowStore(tmp_path / "workflows")
    workflow = store.import_bytes(json.dumps(raw).encode())
    assert workflow.trust is Trust.UNTRUSTED
    assert workflow.trigger.enabled is False
    assert watchable_workflows([workflow]) == []
    host = Host(monkeypatch)
    monkeypatch.setattr(
        probes,
        "capabilities",
        lambda: probes.Capabilities(True, False, False, False, "none", "desktop"),
    )
    assert not unit_sync.sync([workflow]).problems
    assert not host.writes()
    assert list(unit_dir.iterdir()) == []

    registry = make_registry()
    review = review_summary(workflow, registry, TYPE_RULES).trigger_line
    assert "Battery falls below 20%" in review
    assert "Plugged in" in review

    state = EventStateStore(tmp_path)
    pending = PendingEvent(workflow.id, 0, LABEL, {}, NO_ITEMS, NOW, FINGERPRINT)
    state.write_pending(TOKEN, pending)
    outcome = start_run(
        workflow.id,
        registry=registry,
        store=store,
        trigger=Trigger.EVENT,
        hooks=event_run.EventRunHooks(TOKEN, state),
        types=TYPE_RULES,
    )
    assert outcome.record is not None
    assert outcome.record.reason is Reason.NEEDS_REVIEW
    assert state.read_pending(TOKEN) == pending


def test_skipped_event_does_not_start_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bazzite_scheduler.engine.hooks import Skip
    from bazzite_scheduler.triggers.event_watch import cooldown_blocks

    workflow = WorkflowStore().load_path(FIXTURE)
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "cooldown_minutes": 5}
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
    state = EventStateStore(tmp_path)
    state.write_pending(
        TOKEN, PendingEvent(workflow.id, 0, LABEL, {}, NO_ITEMS, NOW, FINGERPRINT)
    )
    monkeypatch.setattr(
        event_run,
        "pre_run",
        lambda *args, **kwargs: Skip(Reason.CONDITIONS_NOT_MET, "Skipped"),
    )

    decision = event_run.EventRunHooks(TOKEN, state).before_start(
        workflow, NO_ITEMS, NOW
    )

    assert isinstance(decision, Skip)
    assert state.read_run(workflow.id).last_start is None
    assert not cooldown_blocks(workflow, NOW, state=state)
