"""A failure at any stage of `save` leaves the complete old or the complete new file (FR-008)."""

import json
import os
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage import workflows
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import emit_text, make_workflow


def stored() -> tuple[WorkflowStore, Path, bytes, str]:
    store = WorkflowStore()
    workflow = make_workflow([emit_text("old")])
    store.save(workflow)
    path = store.path(workflow.id)
    return store, path, path.read_bytes(), workflow.id


def changed(workflow_id: str) -> Workflow:
    return make_workflow([emit_text("new")], id=workflow_id)


def assert_complete(path: Path, old: bytes) -> None:
    now = path.read_bytes()
    assert now == old or json.loads(now)["actions"][0]["settings"]["text"] == "new"
    assert list(path.parent.glob("*.tmp")) == []  # no leftover temporary file


def test_failure_before_the_write(monkeypatch: pytest.MonkeyPatch) -> None:
    store, path, old, workflow_id = stored()

    def boom(*_: object, **__: object) -> None:
        raise OSError("no space")

    monkeypatch.setattr(workflows, "write_atomic", boom)
    with pytest.raises(OSError):
        store.save(changed(workflow_id))
    assert path.read_bytes() == old


def test_failure_after_the_write_before_the_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, path, old, workflow_id = stored()
    monkeypatch.setattr(os, "fsync", lambda *_: (_ for _ in ()).throw(OSError("fsync")))
    with pytest.raises(OSError):
        store.save(changed(workflow_id))
    assert path.read_bytes() == old
    assert_complete(path, old)


def test_failure_at_the_replace(monkeypatch: pytest.MonkeyPatch) -> None:
    store, path, old, workflow_id = stored()
    monkeypatch.setattr(
        os, "replace", lambda *_: (_ for _ in ()).throw(OSError("replace"))
    )
    with pytest.raises(OSError):
        store.save(changed(workflow_id))
    assert path.read_bytes() == old
    assert_complete(path, old)


def test_success_writes_the_complete_new_file() -> None:
    store, path, old, workflow_id = stored()
    store.save(changed(workflow_id))
    assert_complete(path, old)
    assert path.read_bytes() != old
