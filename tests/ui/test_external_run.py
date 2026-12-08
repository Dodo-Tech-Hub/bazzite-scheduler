"""R8: a run started by another process shows in the editor; Stop and a refused start use `stop_run` (T190 to T192)."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


@pytest.fixture
def external(window: Any, put_fixture: Any, store: Any, wait_idle: Any) -> Any:
    from bazzite_scheduler.engine.model import Trigger
    from tests.unit.builders import make_record

    workflow_id = put_fixture("two-card.json")
    store.set_trust(workflow_id)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    record = make_record(workflow_id, trigger=Trigger.COMMAND_LINE)
    window.store.runs.create(record)
    held = {"id": None}
    window._active = lambda _id: held["id"]
    stopped: list[str] = []

    def stop(workflow_id: str) -> str:
        stopped.append(workflow_id)
        return "stopped"

    window.bridge._stop = stop
    return window, window.editor, record, held, stopped


def test_an_external_run_shows_in_the_selector_status_toast_and_stops(
    external: Any, wait_idle: Any
) -> None:
    window, editor, record, held, stopped = external
    held["id"] = record.run_id
    window._poll()
    assert window.last_toast.get_title() == "A run started from Command line"
    assert editor.status.label.get_label() == "Running from Command line"
    assert record.run_id in editor.log_pane._entries
    assert window.stop_action.get_enabled()
    editor.stop()
    assert wait_idle(lambda: stopped == [editor.document.workflow.id])
    held["id"] = None
    window._poll()
    assert editor.status.label.get_label() != "Running from Command line"


def test_a_refused_start_offers_stop(external: Any, wait_idle: Any) -> None:
    window, editor, _record, _held, _stopped = external
    window.bridge._refused(editor.document.workflow.id)
    toast = window.last_toast
    assert toast.get_title() == "This workflow is already running"
    assert toast.get_button_label() == "Stop"
    assert toast.get_action_name() == "app.stop-run"
