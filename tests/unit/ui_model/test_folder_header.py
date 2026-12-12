from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, Trust, WorkflowType
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus
from bazzite_scheduler.ui.model.document import trigger_defaults
from bazzite_scheduler.ui.model.folder_header import state_text
from bazzite_scheduler.ui.types import support_for
from tests.unit.builders import make_workflow


@pytest.mark.parametrize(
    ("trusted", "has_folder", "exists", "enabled", "state", "reason", "expected"),
    [
        (
            False,
            False,
            False,
            False,
            ScheduleState.NEEDS_REPAIR,
            None,
            "Off until reviewed",
        ),
        (
            True,
            False,
            False,
            False,
            ScheduleState.NEEDS_REPAIR,
            None,
            "Choose a folder",
        ),
        (
            True,
            True,
            False,
            False,
            ScheduleState.RUNNING,
            None,
            "Folder not found: {path}",
        ),
        (True, True, True, True, ScheduleState.NEEDS_REPAIR, None, "Needs repair"),
        (
            True,
            True,
            True,
            False,
            ScheduleState.RUNNING,
            "it kept triggering itself",
            "Running",
        ),
        (
            True,
            True,
            True,
            False,
            ScheduleState.PAUSED,
            "it kept triggering itself",
            "Paused: it kept triggering itself",
        ),
        (True, True, True, False, ScheduleState.PAUSED, None, "Paused"),
        (
            True,
            True,
            False,
            True,
            ScheduleState.NOT_AVAILABLE,
            None,
            "Folder not available: {path}",
        ),
        (True, True, True, True, ScheduleState.WATCHING, None, "Watching watched"),
    ],
)
def test_folder_state_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    trusted: bool,
    has_folder: bool,
    exists: bool,
    enabled: bool,
    state: ScheduleState,
    reason: str | None,
    expected: str,
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "watched"
    if exists:
        path.mkdir()
    workflow = make_workflow(
        type=WorkflowType.FOLDER_ACTION,
        trust=Trust.TRUSTED if trusted else Trust.UNTRUSTED,
        trigger=TriggerSettings(
            enabled=enabled,
            notify_on_failure=True,
            folder={"path": str(path), "settle_seconds": 5, "include_hidden": False}
            if has_folder
            else None,
        ),
    )
    status = WorkflowStatus(workflow.id, state, None, None, (), reason)
    assert state_text(workflow, status) == expected.format(path=path)


def test_folder_type_is_available_and_defaults_to_paused() -> None:
    support = support_for(WorkflowType.FOLDER_ACTION)
    assert support is not None and support.header is not None
    assert trigger_defaults(
        WorkflowType.FOLDER_ACTION, Trust.TRUSTED
    ) == TriggerSettings(enabled=False, notify_on_failure=True)
