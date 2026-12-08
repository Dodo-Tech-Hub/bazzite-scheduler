"""R7: closing during an editor run asks first and stops the run (T193)."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


@pytest.fixture
def paused(window: Any, put_fixture: Any, store: Any, wait_idle: Any) -> Any:
    from bazzite_scheduler.ui.model.run_session import UiRunState

    workflow_id = put_fixture("two-card.json")
    store.set_trust(workflow_id)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    editor.step()  # starts paused: the run thread waits
    assert wait_idle(lambda: editor.session.state is UiRunState.PAUSED)
    return window, editor, workflow_id


def test_closing_asks_and_cancel_keeps_the_run(paused: Any) -> None:
    window, editor, _id = paused
    assert window.emit("close-request") is True
    dialog = window.stop_close_dialog
    assert dialog.get_heading() == "Stop the run and close?"
    dialog.emit("response", "cancel")
    assert window.bridge.has_active()
    assert window.get_visible()
    editor.stop()


def test_stop_and_close_stops_holds_the_app_and_leaves_a_stopped_record(
    paused: Any, app: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import RunResult

    window, _editor, workflow_id = paused
    window.emit("close-request")
    window.stop_close_dialog.emit("response", "stop")
    assert not window.get_visible()
    assert window.closing
    assert wait_idle(lambda: app.window is None, 10.0)
    record = window.store.runs.latest(workflow_id)
    assert record is not None and record.result is RunResult.STOPPED
