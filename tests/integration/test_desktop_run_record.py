"""Desktop trigger records use the saved workflow and its selected paths."""

from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    Reason,
    RunResult,
    Trigger,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.desktop_input import (
    QUICK_ACTION_TRIGGERS,
    DesktopInputHooks,
)
from tests.unit.builders import STAMP, make_workflow
from tests.unit.fake_actions import make_registry


@pytest.mark.parametrize(
    "trigger",
    [Trigger.QUICK_ACTION_DOLPHIN, Trigger.QUICK_ACTION_FILES, Trigger.APPLICATION],
)
def test_desktop_trigger_and_selected_items_are_recorded(
    tmp_path: Path, trigger: Trigger
) -> None:
    selection = tmp_path / "selected item"
    selection.touch()
    store = WorkflowStore(tmp_path / "workflows")
    runs = RunRecordStore(tmp_path / "runs")
    quick = trigger in QUICK_ACTION_TRIGGERS
    saved = make_workflow(
        type=WorkflowType.QUICK_ACTION if quick else WorkflowType.APPLICATION
    )
    store.save(saved)
    unsaved = replace(saved, name="Unsaved draft")
    items = ItemList.of(Kind.FILE, [str(selection)])
    outcome = start_run(
        unsaved.id,
        registry=make_registry(),
        trigger=trigger,
        items=items,
        store=store,
        runs=runs,
        hooks=DesktopInputHooks(lambda _: "") if quick else None,
    )
    assert outcome.exit_code == 0
    record = runs.latest(saved.id)
    assert record is not None
    assert record.trigger is trigger and record.input == items
    assert record.workflow_name == saved.name


@pytest.mark.parametrize("case", ["empty", "unsafe", "mismatch", "check_error", "busy"])
def test_refusals_and_overlaps_write_desktop_run_records(
    tmp_path: Path, case: str
) -> None:
    store = WorkflowStore(tmp_path / "workflows")
    runs = RunRecordStore(tmp_path / "runs")
    workflow = make_workflow(
        type=WorkflowType.QUICK_ACTION,
        trigger=TriggerSettings(
            desktop={
                "kind": "images",
                "file_managers": "files",
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )
    store.save(workflow)
    selection = tmp_path / "selected"
    selection.touch()
    items = {
        "empty": NO_ITEMS,
        "unsafe": ItemList.of(Kind.TEXT, ["file:///x%2Fy"]),
    }.get(case, ItemList.of(Kind.FILE, [str(selection)]))

    def content_type(_path: str) -> str:
        if case == "check_error":
            raise OSError("Cannot read file metadata")
        return "image/png" if case == "busy" else "application/pdf"

    lock = RunLock(workflow.id)
    if case == "busy":
        assert lock.acquire("other-run", STAMP)
    try:
        outcome = start_run(
            workflow.id,
            registry=make_registry(),
            trigger=Trigger.QUICK_ACTION_FILES,
            items=items,
            store=store,
            runs=runs,
            hooks=DesktopInputHooks(content_type),
        )
    finally:
        if case == "busy":
            lock.release()
    record = runs.latest(workflow.id)
    assert record is not None and record == outcome.record
    expected = {
        "empty": (RunResult.FAILED, Reason.NOTHING_SELECTED),
        "unsafe": (RunResult.FAILED, Reason.INPUT_NOT_ACCEPTED),
        "mismatch": (RunResult.FAILED, Reason.INPUT_NOT_ACCEPTED),
        "check_error": (RunResult.FAILED, Reason.INPUT_NOT_ACCEPTED),
        "busy": (RunResult.SKIPPED, Reason.ALREADY_RUNNING),
    }
    assert (record.result, record.reason) == expected[case]
