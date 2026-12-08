"""Edge case: an action this app does not know is shown read-only and blocks Run."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_unknown_action_card_is_read_only_and_blocks_run(
    window: Any, put_fixture: Any, store: Any, wait_idle: Any, find: Any
) -> None:
    from bazzite_scheduler.ui.model.run_session import UiRunState

    workflow_id = put_fixture("unknown-action.json")
    store.set_trust(workflow_id)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    card = editor.model.cards[0]
    assert card.title == "Unknown action: vendor.vanished-action"
    assert card.unknown and card.blocking
    assert editor.canvas.rows[card.action_id].error_label.get_visible()
    row = editor.canvas.rows[card.action_id]
    titles: list[str] = []

    def walk(widget: Any) -> None:
        child = widget.get_first_child()
        while child is not None:
            if hasattr(child, "get_subtitle") and child.get_title():
                titles.append(f"{child.get_title()}={child.get_subtitle()}")
            walk(child)
            child = child.get_next_sibling()

    walk(row)
    assert "mode=fast" in titles
    assert "count=3" in titles
    editor.run()
    assert editor.session.state is UiRunState.IDLE
    assert window.last_toast is not None
    assert window.last_toast.get_title().startswith("Not run.")
