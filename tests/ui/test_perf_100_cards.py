"""SC-006: a workflow of 100 cards opens in under 2 s and add, move, and remove each take under 200 ms."""

import time
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def timed(wait_idle: Any, call: Any) -> float:
    start = time.monotonic()
    call()
    wait_idle()
    return time.monotonic() - start


def test_a_hundred_cards(window: Any, put_fixture: Any, wait_idle: Any) -> None:
    from bazzite_scheduler.ui.model.document import MoveAction, RemoveAction

    workflow_id = put_fixture("100-cards.json")
    opened = timed(wait_idle, lambda: window.open_workflow(workflow_id))
    editor = window.editor
    assert len(editor.document.workflow.actions) == 100
    assert opened < 2.0
    added = timed(wait_idle, lambda: editor.add_action("test.emit-text"))
    middle = editor.document.workflow.actions[50].id
    first = editor.document.workflow.actions[0].id
    moved = timed(wait_idle, lambda: editor.document.apply(MoveAction(middle, 49)))
    removed = timed(wait_idle, lambda: editor.document.apply(RemoveAction(first)))
    print(
        f"open {opened:.2f}s add {added:.3f}s move {moved:.3f}s remove {removed:.3f}s"
    )
    assert max(added, moved, removed) < 0.2
