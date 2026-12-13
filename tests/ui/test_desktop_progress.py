"""The desktop runner presents progress only when requested and closes it on success."""

import gc
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.cli.main import main
from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.triggers.desktop_entries import DesktopSettings
from bazzite_scheduler.ui.progress_window import ProgressWindow
from tests.unit.builders import emit_text, make_workflow


@pytest.mark.parametrize("enabled", [False, True])
def test_desktop_run_progress(
    enabled: bool, store: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = DesktopSettings("files", show_progress_window=enabled)
    workflow = make_workflow(
        actions=[emit_text("done")],
        type=WorkflowType.QUICK_ACTION,
        trigger=TriggerSettings(desktop=asdict(settings)),
    )
    store.save(workflow)
    selected = tmp_path / "Selected"
    selected.touch()
    shown = []
    finish = ProgressWindow.finish

    def capture(window: ProgressWindow, record: Any) -> None:
        shown.append(
            (
                window,
                window.get_visible(),
                window.get_title(),
                window._current.get_text(),
                window._progress.get_text(),
                window._stop.get_visible(),
            )
        )
        finish(window, record)

    monkeypatch.setattr(ProgressWindow, "finish", capture)
    assert (
        main(
            [
                "run",
                workflow.id,
                "--trigger",
                "Quick Action (Files)",
                "--",
                str(selected),
            ]
        )
        == 0
    )
    if enabled:
        (window, visible, name, action, count, stop) = shown[0]
        assert visible and stop
        assert (name, action, count) == (workflow.name, "Emit Text", "1 of 1 actions")
        assert not window.get_visible()
    else:
        assert not shown


@pytest.mark.parametrize("case", ["missing", "error"])
def test_a_run_without_a_record_still_notifies(
    case: str, store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bazzite_scheduler.ui import desktop_run

    def fail(*_args: object, **_options: object) -> None:
        raise PermissionError("read-only")

    sent: list[Any] = []
    monkeypatch.setattr(desktop_run, "send", lambda notice, _app: sent.append(notice))
    workflow = make_workflow(type=WorkflowType.APPLICATION)
    if case == "error":
        store.save(workflow)
        monkeypatch.setattr(desktop_run, "start_run", fail)
    gc.collect()  # Frees the D-Bus object of an earlier run in this process.
    assert main(["run", workflow.id, "--trigger", "Application"]) == 3
    assert [(notice.title, notice.body) for notice in sent] == [
        ("Workflow failed", "The workflow no longer exists.")
        if case == "missing"
        else (f"{workflow.name} failed", "The run could not be started or saved.")
    ]
