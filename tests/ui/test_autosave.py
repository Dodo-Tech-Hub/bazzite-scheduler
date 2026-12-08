import time
from dataclasses import dataclass, replace
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import TriggerSettings, Workflow
from bazzite_scheduler.ui.autosave import Autosave
from bazzite_scheduler.ui.model.document import (
    RenameWorkflow,
    WorkflowDocument,
)


@pytest.fixture
def setup(store: Any, put_fixture: Any) -> Any:
    workflow_id = put_fixture("two-card.json")
    document = WorkflowDocument(store.load(workflow_id), load_registry())
    synced: list[str | None] = []
    autosave = Autosave(document, store, synced.append, delay_ms=200)
    return document, autosave, synced, workflow_id


def name_on_disk(store: Any, workflow_id: str) -> str:
    return str(store.load(workflow_id).name)


def test_file_changes_after_the_delay(setup: Any, store: Any, wait_idle: Any) -> None:
    document, _autosave, synced, workflow_id = setup
    document.apply(RenameWorkflow("A"))
    assert name_on_disk(store, workflow_id) != "A"
    assert wait_idle(lambda: name_on_disk(store, workflow_id) == "A", 2.0)
    assert synced == [workflow_id]
    assert not document.dirty


def test_later_edits_do_not_restart_the_timer(
    setup: Any, store: Any, wait_idle: Any
) -> None:
    document, _autosave, _synced, workflow_id = setup
    start = time.monotonic()
    document.apply(RenameWorkflow("A"))
    while time.monotonic() - start < 0.12:
        wait_idle()
        document.apply(RenameWorkflow(f"A{time.monotonic()}"))
    assert wait_idle(lambda: name_on_disk(store, workflow_id).startswith("A"), 2.0)
    assert time.monotonic() - start < 0.5


def test_flush_saves_at_once(setup: Any, store: Any) -> None:
    document, autosave, synced, workflow_id = setup
    document.apply(RenameWorkflow("Now"))
    assert autosave.flush() is True
    assert name_on_disk(store, workflow_id) == "Now"
    assert synced == [workflow_id]


def test_flush_without_changes_does_not_sync(setup: Any) -> None:
    _document, autosave, synced, _id = setup
    assert autosave.flush() is True
    assert synced == []


def test_failed_save_is_reported_and_keeps_changes(
    setup: Any, store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    document, autosave, synced, _id = setup

    def broken(workflow: Workflow) -> str:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(store, "save", broken)
    document.apply(RenameWorkflow("Lost?"))
    assert autosave.flush() is False
    assert document.save_error
    assert document.dirty
    assert synced == []
    monkeypatch.undo()
    assert autosave.flush() is True
    assert document.save_error is None


def test_pending_autosave_keeps_a_loop_guard_pause(setup: Any, store: Any) -> None:
    document, autosave, _synced, workflow_id = setup
    document.apply(RenameWorkflow("Edited"))
    time.sleep(0.01)
    store.update_fields(workflow_id, enabled=False)
    assert autosave.flush() is True
    saved = store.load(workflow_id)
    assert saved.name == "Edited"
    assert saved.trigger.enabled is False
    assert document.workflow.trigger.enabled is False


def test_a_switch_flipped_afterwards_wins(setup: Any, store: Any) -> None:
    document, autosave, _synced, workflow_id = setup
    time.sleep(0.01)
    store.update_fields(workflow_id, enabled=False)
    document.apply(SetEnabled(True))
    autosave.flush()
    assert store.load(workflow_id).trigger.enabled is True


@dataclass(frozen=True)
class SetEnabled:
    enabled: bool

    @property
    def merge_key(self) -> None:
        return None

    def apply(self, workflow: Workflow, registry: Any) -> Workflow:
        trigger: TriggerSettings = replace(workflow.trigger, enabled=self.enabled)
        return replace(workflow, trigger=trigger)
