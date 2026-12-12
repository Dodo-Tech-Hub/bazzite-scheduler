"""The desktop runner presents progress only when requested and closes it on success."""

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
