from pathlib import Path

import pytest

from bazzite_scheduler.engine.events import Event
from bazzite_scheduler.engine.hooks import RUN, Fail
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ItemList,
    Kind,
    Reason,
    TriggerSettings,
    WorkflowType,
)
from bazzite_scheduler.triggers.desktop_input import DesktopInputHooks
from tests.unit.builders import START, make_workflow


@pytest.mark.parametrize(
    ("kind", "selection", "content_type", "reason"),
    [
        ("files_and_folders", [], "", Reason.NOTHING_SELECTED),
        ("files_and_folders", ["relative"], "", Reason.INPUT_NOT_ACCEPTED),
        ("files", ["missing"], "", Reason.INPUT_NOT_ACCEPTED),
        ("files", ["folder"], "", Reason.INPUT_NOT_ACCEPTED),
        ("folders", ["file"], "", Reason.INPUT_NOT_ACCEPTED),
        ("images", ["file"], "application/pdf", Reason.INPUT_NOT_ACCEPTED),
        ("images", ["file"], "image/png", None),
        ("files_and_folders", ["file", "folder"], "", None),
        ("files", ["file"], "", None),
        ("folders", ["folder"], "", None),
        ("pdf", ["file"], "application/pdf", None),
        ("pdf", ["file"], "image/png", Reason.INPUT_NOT_ACCEPTED),
    ],
)
def test_quick_action_input(
    tmp_path: Path,
    kind: str,
    selection: list[str],
    content_type: str,
    reason: Reason | None,
) -> None:
    (tmp_path / "file").touch()
    (tmp_path / "folder").mkdir()
    workflow = make_workflow(
        type=WorkflowType.QUICK_ACTION,
        trigger=TriggerSettings(
            desktop={
                "kind": kind,
                "file_managers": "files",
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )
    paths = [name if name == "relative" else str(tmp_path / name) for name in selection]
    hooks = DesktopInputHooks(lambda _: content_type)
    items = ItemList.of(Kind.FILE, paths) if paths else NO_ITEMS
    result = hooks.before_start(workflow, items, START)
    if reason is None:
        assert result is RUN
    else:
        assert isinstance(result, Fail)
        assert result.reason is reason
        if reason is Reason.NOTHING_SELECTED:
            assert result.message == "Nothing was selected."
        elif selection == ["missing"]:
            assert "could not open a selected item" in result.message
        elif selection == ["relative"]:
            assert result.message.endswith("works only on files on this computer.")
        elif kind == "images":
            assert result.message.endswith("works only on image files.")
        elif kind == "pdf":
            assert result.message.endswith("works only on PDF files.")


def test_desktop_hook_does_not_schedule_another_run() -> None:
    workflow = make_workflow(type=WorkflowType.QUICK_ACTION)
    hooks = DesktopInputHooks(lambda _: "")
    hooks.on_event(Event("run", START))
    assert not hooks.after_run(workflow, RunOutcome(None, None, 0))
