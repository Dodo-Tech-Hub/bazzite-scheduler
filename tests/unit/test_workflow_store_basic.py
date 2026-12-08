import json
import stat
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.paths import data_home
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import (
    WorkflowNotFound,
    WorkflowStore,
    workflow_to_dict,
)
from tests.unit.builders import STAMP, emit_text, make_record, make_workflow, new_id


def without_modified(workflow: Workflow) -> dict[str, object]:
    data = workflow_to_dict(workflow)
    data.pop("modified")
    return data


def test_save_then_load_round_trip() -> None:
    store = WorkflowStore()
    workflow = make_workflow(actions=[emit_text("a\nb")])
    modified = store.save(workflow)
    loaded = store.load(workflow.id)
    assert without_modified(loaded) == without_modified(workflow)
    assert loaded.modified == modified
    assert modified != STAMP
    assert loaded.in_store is True
    assert loaded.source_path == store.path(workflow.id)
    assert loaded.loaded_from_version == 1


def test_files_are_private() -> None:
    store = WorkflowStore()
    workflow = make_workflow()
    store.save(workflow)
    path = store.path(workflow.id)
    assert path == data_home() / "workflows" / f"{workflow.id}.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_saved_file_is_json_with_the_documented_shape() -> None:
    store = WorkflowStore()
    workflow = make_workflow(actions=[emit_text("a")])
    store.save(workflow)
    data = json.loads(store.path(workflow.id).read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["trigger"] == {}
    assert data["actions"][0]["settings"] == {"text": "a"}


def test_list_returns_every_file() -> None:
    store = WorkflowStore()
    good = make_workflow(name="Good")
    store.save(good)
    broken_id = new_id()
    store.path(broken_id).write_text("{", encoding="utf-8")
    (store.path(broken_id).parent / f"{good.id}.json.v0.bak").write_text("x")
    listed = {item.id: item for item in store.list()}
    assert set(listed) == {good.id, broken_id}
    assert listed[good.id].workflow is not None
    assert listed[good.id].error is None
    assert listed[broken_id].workflow is None
    assert listed[broken_id].error
    assert listed[broken_id].modified is None


def test_list_of_an_empty_store() -> None:
    assert WorkflowStore().list() == []


def test_delete_removes_the_file_and_its_run_records() -> None:
    store = WorkflowStore()
    workflow = make_workflow()
    store.save(workflow)
    runs = RunRecordStore()
    runs.create(make_record(workflow.id))
    store.delete(workflow.id)
    assert not store.path(workflow.id).exists()
    assert runs.list(workflow.id) == []


def test_missing_ids_raise_not_found() -> None:
    store = WorkflowStore()
    with pytest.raises(WorkflowNotFound):
        store.load(new_id())
    with pytest.raises(WorkflowNotFound):
        store.delete(new_id())


@pytest.mark.parametrize("bad", ["../escape", "a/b", "", "not-a-uuid", "x" * 300])
def test_ids_that_are_not_uuids_never_reach_the_file_system(
    bad: str, tmp_path: Path
) -> None:
    store = WorkflowStore()
    with pytest.raises(WorkflowNotFound):
        store.path(bad)
    with pytest.raises(WorkflowNotFound):
        store.load(bad)
