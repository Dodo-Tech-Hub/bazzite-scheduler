import json
import stat
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    Reason,
    RunResult,
)
from bazzite_scheduler.storage import schema
from bazzite_scheduler.storage.paths import state_home
from bazzite_scheduler.storage.runs import RunRecordStore
from tests.unit.builders import at, make_record, new_id


def folder_of(workflow_id: str) -> Path:
    return state_home() / "runs" / workflow_id


def test_create_writes_a_private_file_with_the_documented_name() -> None:
    workflow_id = new_id()
    record = make_record(workflow_id)
    RunRecordStore().create(record)
    files = list(folder_of(workflow_id).iterdir())
    assert [f.name for f in files] == [f"20261204T093000123Z-{record.run_id}.json"]
    assert stat.S_IMODE(files[0].stat().st_mode) == 0o600
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["ended"] is None
    assert data["result"] is None


def test_finish_completes_the_same_file() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    record = make_record(workflow_id)
    store.create(record)
    done = make_record(
        workflow_id,
        run_id=record.run_id,
        ended=at(5),
        result=RunResult.SUCCEEDED,
    )
    store.finish(done)
    assert len(list(folder_of(workflow_id).iterdir())) == 1
    assert store.list(workflow_id) == [done]


def test_list_is_newest_first_and_latest() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    older = make_record(workflow_id, started=at(0))
    newer = make_record(workflow_id, started=at(60))
    store.create(older)
    store.create(newer)
    assert [r.run_id for r in store.list(workflow_id)] == [newer.run_id, older.run_id]
    latest = store.latest(workflow_id)
    assert latest is not None
    assert latest.run_id == newer.run_id
    assert store.latest(new_id()) is None
    assert store.list(new_id()) == []


def test_retention_keeps_the_100_newest() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    records = [make_record(workflow_id, started=at(i)) for i in range(101)]
    for record in records:
        store.create(record)
    last = records[-1]
    store.finish(
        make_record(
            workflow_id,
            run_id=last.run_id,
            started=last.started,
            ended=at(200),
            result=RunResult.SUCCEEDED,
        )
    )
    kept = {r.run_id for r in store.list(workflow_id)}
    assert len(kept) == 100
    assert records[0].run_id not in kept
    assert records[1].run_id in kept


def test_delete_all_removes_the_folder() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    store.create(make_record(workflow_id))
    store.delete_all(workflow_id)
    assert not folder_of(workflow_id).exists()
    store.delete_all(workflow_id)


def test_round_trip_validates_against_the_shipped_schema() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    record = make_record(
        workflow_id,
        ended=at(2),
        result=RunResult.FAILED,
        reason=Reason.ACTION_FAILED,
        message="It broke.",
        input=ItemList.of(Kind.TEXT, ["a"]),
    )
    store.create(record)
    path = next(folder_of(workflow_id).iterdir())
    document = json.loads(path.read_text(encoding="utf-8"))
    assert schema.validate(document, schema.load_packaged("run-record-v1")) is None
    assert store.list(workflow_id) == [record]


@pytest.mark.parametrize("result", [RunResult.FAILED, RunResult.SKIPPED])
def test_reason_is_required_for_failed_and_skipped(result: RunResult) -> None:
    record = make_record(new_id(), ended=at(1), result=result)
    with pytest.raises(ValueError, match="reason"):
        RunRecordStore().create(record)


def test_unreadable_files_are_ignored_by_list() -> None:
    workflow_id = new_id()
    store = RunRecordStore()
    store.create(make_record(workflow_id))
    (folder_of(workflow_id) / "20990101T000000000Z-broken.json").write_text("{")
    assert len(store.list(workflow_id)) == 1
