"""`update_fields` changes only `trust`, `trigger.enabled`, and `modified` (research R21)."""

import json
import stat
import time

import pytest

from bazzite_scheduler.engine.model import Trust
from bazzite_scheduler.storage.workflows import (
    WorkflowNotFound,
    WorkflowStore,
)
from tests.unit.builders import emit_text, make_workflow


def stored(trust: Trust = Trust.TRUSTED) -> tuple[WorkflowStore, str]:
    store = WorkflowStore()
    workflow = make_workflow([emit_text("a")], trust=trust)
    store.save(workflow)
    return store, workflow.id


def raw(store: WorkflowStore, id: str) -> dict[str, object]:
    data: dict[str, object] = json.loads(store.path(id).read_text())
    return data


def test_only_the_named_fields_and_modified_change() -> None:
    store, id = stored(Trust.UNTRUSTED)
    before = raw(store, id)
    # `modified` has millisecond precision; a save and an update in the same millisecond would match
    time.sleep(0.002)
    modified = store.update_fields(id, trust=Trust.TRUSTED, enabled=True)
    after = raw(store, id)
    assert modified == after["modified"] and modified != before["modified"]
    changed = {k for k in after if after[k] != before[k]}
    assert changed == {"trust", "trigger", "modified"}
    assert after["trust"] == "trusted"
    assert after["trigger"] == {"enabled": True}


def test_it_rereads_the_file_so_other_edits_survive() -> None:
    store, id = stored()
    workflow = store.load(id)
    other = json.loads(store.path(id).read_text())
    other["name"] = "Renamed elsewhere"
    store.path(id).write_text(json.dumps(other))
    store.update_fields(id, enabled=False)
    assert raw(store, id)["name"] == "Renamed elsewhere"
    assert workflow.name != "Renamed elsewhere"


def test_nothing_to_change_still_updates_nothing_else() -> None:
    store, id = stored()
    before = raw(store, id)
    store.update_fields(id)
    after = raw(store, id)
    assert {k for k in after if after[k] != before[k]} <= {"modified"}


def test_the_write_is_private_and_leaves_no_temporary_file() -> None:
    store, id = stored()
    store.update_fields(id, enabled=True)
    assert stat.S_IMODE(store.path(id).stat().st_mode) == 0o600
    assert list(store.root.glob("*.tmp")) == []


def test_set_trust_is_update_fields_with_trusted() -> None:
    store, id = stored(Trust.UNTRUSTED)
    store.set_trust(id)
    assert store.load(id).trust is Trust.TRUSTED


def test_unknown_id() -> None:
    with pytest.raises(WorkflowNotFound):
        WorkflowStore().update_fields(
            "11111111-1111-4111-8111-111111111111", enabled=True
        )
