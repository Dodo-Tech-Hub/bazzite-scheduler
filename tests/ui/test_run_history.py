"""US4: open a stored run from History in the same editor's Log tab."""

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_history_activates_a_stored_log_for_a_manual_workflow(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any, accessible: Any
) -> None:
    from bazzite_scheduler.engine.model import Trigger, WorkflowType
    from tests.unit.builders import make_record

    workflow_id = put_fixture("two-card.json")
    assert store.load(workflow_id).type == WorkflowType.MANUAL
    store.set_trust(workflow_id)
    newest = make_record(workflow_id, trigger=Trigger.COMMAND_LINE)
    older = make_record(workflow_id, trigger=Trigger.EDITOR)
    older = replace(
        older, started=newest.started - timedelta(days=1), ended=newest.started
    )
    window.store.runs.finish(older)
    window.store.runs.finish(newest)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)

    editor = window.editor
    editor.bottom_stack.set_visible_child_name("history")
    pane = editor.history_pane
    first = pane.list_box.get_row_at_index(0)
    second = pane.list_box.get_row_at_index(1)
    assert "Command line" in accessible(first)["label"]
    assert "Editor" in accessible(second)["label"]
    assert pane.list_box.get_row_at_index(2) is None

    pane.list_box.emit("row-activated", second)
    assert editor.bottom_stack.get_visible_child_name() == "log"
    assert editor.log_pane._current_entry() == older.run_id
