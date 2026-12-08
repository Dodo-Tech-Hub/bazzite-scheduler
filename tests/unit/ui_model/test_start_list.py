from dataclasses import replace

from bazzite_scheduler.engine.model import (
    RunRecord,
    RunResult,
    Trust,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.storage.workflows import StoredWorkflow
from bazzite_scheduler.ui.model.start_list import (
    NEWER_VERSION,
    StartListModel,
    StartRow,
    StartRowResult,
)
from tests.unit.builders import make_record, make_workflow

OLD = "2026-12-01T10:00:00.000+01:00"
NEW = "2026-12-04T10:00:00.000+01:00"


def stored(workflow: Workflow) -> StoredWorkflow:
    return StoredWorkflow(workflow.id, workflow, None, workflow.modified)


def no_active(workflow_id: str) -> str | None:
    return None


def no_record(workflow_id: str) -> RunRecord | None:
    return None


def model() -> StartListModel:
    return StartListModel(lambda t: t.value.title(), lambda w: f"status of {w.name}")


def rows(
    items: list[StoredWorkflow],
    query: str = "",
    active: dict[str, str] | None = None,
    records: dict[str, RunRecord] | None = None,
) -> list[StartRow]:
    return model().rows(
        items,
        (active or {}).get,
        (records or {}).get,
        query,
    )


def test_newest_first_by_modified() -> None:
    older = make_workflow(name="Older", modified=OLD)
    newer = make_workflow(name="Newer", modified=NEW)
    assert [r.name for r in rows([stored(older), stored(newer)])] == ["Newer", "Older"]


def test_filter_ignores_case() -> None:
    a = make_workflow(name="Save Backup")
    b = make_workflow(name="Other")
    assert [r.name for r in rows([stored(a), stored(b)], "BACKUP")] == ["Save Backup"]
    assert rows([stored(a)], "nothing") == []


def test_row_fields_come_from_the_workflow_and_injected_callables() -> None:
    workflow = make_workflow(name="W", type=WorkflowType.MANUAL, trust=Trust.UNTRUSTED)
    (row,) = rows([stored(workflow)])
    assert row.type_title == "Manual"
    assert row.type_status == "status of W"
    assert row.needs_review
    assert row.modified == workflow.modified
    assert row.error is None


def test_last_result_order_running_then_record_then_never_run() -> None:
    running = make_workflow(name="A", modified=NEW)
    done = make_workflow(name="B", modified=NEW)
    fresh = make_workflow(name="C", modified=NEW)
    records = {
        running.id: replace(make_record(running.id), result=RunResult.FAILED),
        done.id: replace(make_record(done.id), result=RunResult.SUCCEEDED),
    }
    result = {
        r.name: r.last_result
        for r in rows(
            [stored(running), stored(done), stored(fresh)],
            active={running.id: "run-1"},
            records=records,
        )
    }
    assert result == {
        "A": StartRowResult.RUNNING,
        "B": StartRowResult.SUCCEEDED,
        "C": StartRowResult.NEVER_RUN,
    }


def test_error_rows_come_last_with_the_reason() -> None:
    good = make_workflow(name="Good")
    bad = StoredWorkflow("bad-id", None, "Line 1, column 2: oops", None)
    newer = StoredWorkflow("newer-id", None, "made by a newer version", None)
    result = rows([bad, stored(good), newer])
    assert [r.workflow_id for r in result] == [good.id, "bad-id", "newer-id"]
    assert result[1].error == "Line 1, column 2: oops"
    assert (
        result[2].error
        == NEWER_VERSION
        == "Made by a newer version of Bazzite Scheduler"
    )
    assert not result[1].needs_review
