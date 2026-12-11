"""Event tokens carry one pending occurrence into a headless workflow run."""

import json
import sys
from datetime import UTC, datetime
from typing import Any

import pytest

from bazzite_scheduler.cli import main as cli
from bazzite_scheduler.engine.model import NO_ITEMS, ItemList, Kind, Trust
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.event_state import EventStateStore, PendingEvent
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.event_model import (
    EventKind,
    EventSpec,
    event_fingerprint,
)
from tests.integration.support import FIXTURES, install_data, run_cli

TOKEN = "25" * 16
LABEL = "Network connected"


def _event_document(*, enabled: bool = True) -> dict[str, Any]:
    folder = FIXTURES / "v1"
    document: dict[str, Any] = json.loads(
        (folder / "event_battery.json").read_text(encoding="utf-8")
    )
    document["trigger"]["enabled"] = enabled
    document["trigger"]["event"]["events"] = [{"kind": "network_connected"}]
    return document


def _workflow(*, enabled: bool = True) -> str:
    return install_data(_event_document(enabled=enabled))


def _pending(workflow_id: str, *, items: ItemList = NO_ITEMS) -> EventStateStore:
    store = EventStateStore()
    store.write_pending(
        TOKEN,
        PendingEvent(
            workflow_id,
            0,
            LABEL,
            {},
            items,
            datetime.now(UTC),
            event_fingerprint(EventSpec(EventKind.NETWORK_CONNECTED)),
        ),
    )
    return store


def test_run_records_the_event_and_consumes_the_token() -> None:
    workflow_id = _workflow()
    store = _pending(workflow_id, items=ItemList.of(Kind.TEXT, ["from the event"]))

    result = run_cli(
        "run", workflow_id, "--trigger", "Event", "--event", TOKEN, "--json"
    )
    assert result.returncode == 0
    record = json.loads(result.stdout)
    assert record["trigger"] == "Event"
    assert record["event"] == LABEL
    assert record["input"] == {"kind": "text", "values": ["from the event"]}
    assert store.read_pending(TOKEN) is None
    assert store.read_run(workflow_id).last_start is not None

    replay = run_cli("run", workflow_id, "--trigger", "Event", "--event", TOKEN)
    assert replay.returncode == 0
    assert f"event {TOKEN} was not found" in replay.stderr
    assert len(RunRecordStore().list(workflow_id)) == 1


def test_paused_event_does_not_leave_a_run_record() -> None:
    workflow_id = _workflow(enabled=False)
    _pending(workflow_id)
    result = run_cli("run", workflow_id, "--trigger", "Event", "--event", TOKEN)

    assert result.returncode == 0
    assert "has no active event trigger" in result.stderr
    assert RunRecordStore().list(workflow_id) == []


def test_event_skip_while_running_keeps_the_label_without_advancing_cooldown() -> None:
    workflow_id = _workflow()
    store = _pending(workflow_id)
    lock = RunLock(workflow_id)
    assert lock.acquire("other-run", datetime.now(UTC).isoformat())
    try:
        result = run_cli(
            "run", workflow_id, "--trigger", "Event", "--event", TOKEN, "--json"
        )
    finally:
        lock.release()

    assert result.returncode == 7
    record = json.loads(result.stdout)
    assert record["reason"] == "already_running"
    assert record["event"] == LABEL
    assert store.read_run(workflow_id).last_start is None


def test_imported_event_requires_separate_review_and_activation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workflows = WorkflowStore()
    imported = workflows.import_bytes(json.dumps(_event_document()).encode())
    state = _pending(imported.id)

    def unexpected_prompt(*_: object) -> bool:
        pytest.fail("An Event invocation must not prompt for workflow approval")

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setattr(cli, "_confirm_review", unexpected_prompt)

    args = ["run", imported.id, "--trigger", "Event", "--event", TOKEN, "--json"]
    assert cli.main(args) == 6
    assert json.loads(capsys.readouterr().out)["reason"] == "needs_review"
    assert workflows.load(imported.id).trust is Trust.UNTRUSTED
    assert state.read_pending(TOKEN) is not None

    workflows.set_trust(imported.id)
    assert not workflows.load(imported.id).trigger.enabled
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert "has no active event trigger" in captured.err
    assert captured.out == ""
    assert state.read_pending(TOKEN) is None
    assert state.read_run(imported.id).last_start is None
