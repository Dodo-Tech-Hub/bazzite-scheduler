"""Import, export, and raw bytes (FR-054, FR-058, SC-006)."""

import json
from typing import Any

import pytest

from bazzite_scheduler.engine.contract import FieldType, SettingField
from bazzite_scheduler.engine.model import Trust, Variable
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
    workflow_to_dict,
)
from tests.unit.builders import emit_text, make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry


def encode(workflow_dict: dict[str, Any]) -> bytes:
    return json.dumps(workflow_dict).encode()


def exported() -> dict[str, Any]:
    return workflow_to_dict(make_workflow([emit_text("a\nb")]))


def test_import_stores_an_untrusted_copy_with_the_trigger_off() -> None:
    store = WorkflowStore()
    data = exported()
    data["trust"] = "trusted"
    imported = store.import_bytes(encode(data))
    assert imported.id == data["id"]
    assert imported.trust is Trust.UNTRUSTED
    assert imported.trigger.enabled is False
    on_disk = store.load(imported.id)
    assert on_disk.trust is Trust.UNTRUSTED and on_disk.trigger.enabled is False
    assert [a.settings["text"] for a in on_disk.actions] == ["a\nb"]


def test_import_gives_a_new_id_when_the_id_exists() -> None:
    store = WorkflowStore()
    first = store.import_bytes(encode(exported()))
    second = store.import_bytes(encode(exported()))
    assert first.id != second.id
    assert {s.id for s in store.list()} == {first.id, second.id}


def test_import_refuses_an_invalid_file_and_stores_nothing() -> None:
    store = WorkflowStore()
    data = exported()
    data["colour"] = "red"
    with pytest.raises(WorkflowLoadError):
        store.import_bytes(encode(data))
    with pytest.raises(WorkflowLoadError):
        store.import_bytes(b"\xff\xfe not text")
    assert store.list() == []


def test_import_runs_nothing_and_creates_no_trigger() -> None:
    store = WorkflowStore()
    store.import_bytes(encode(exported()))
    assert [p.suffix for p in store.root.iterdir()] == [
        ".json"
    ]  # SC-006: only the file
    assert not list(store.root.parent.glob("**/*.service"))


def test_export_blanks_secret_variables_and_secret_text_settings() -> None:
    secret_field = SettingField("token", "Token", FieldType.TEXT, "", secret=True)
    plain_field = SettingField("note", "Note", FieldType.TEXT, "")
    registry = make_registry(
        make_definition("test.secret", settings=(secret_field, plain_field))
    )
    workflow = make_workflow(
        [make_action("test.secret", {"token": "s3cr3t", "note": "keep me"})],
        variables=[Variable("pw", "hunter2", True), Variable("name", "visible", False)],
    )
    store = WorkflowStore()
    store.save(workflow)
    data = json.loads(store.export_bytes(workflow.id, registry))
    assert data["variables"] == [
        {"name": "pw", "value": "", "secret": True},
        {"name": "name", "value": "visible", "secret": False},
    ]
    assert data["actions"][0]["settings"] == {"token": "", "note": "keep me"}
    assert b"s3cr3t" not in store.export_bytes(workflow.id, registry)
    assert (
        "s3cr3t" in store.path(workflow.id).read_text()
    )  # the stored file is unchanged


def test_raw_bytes_returns_the_file_as_is_even_when_it_cannot_load() -> None:
    store = WorkflowStore()
    workflow = make_workflow()
    store.save(workflow)
    path = store.path(workflow.id)
    path.write_bytes(b"{ broken")
    assert store.raw_bytes(workflow.id) == b"{ broken"
    with pytest.raises(WorkflowNotFound):
        store.raw_bytes("11111111-1111-4111-8111-111111111111")
