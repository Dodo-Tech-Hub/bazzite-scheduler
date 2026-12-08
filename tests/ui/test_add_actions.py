"""US1.2 and US1.3: adding actions from the library, dropping at a marker, and the library toggle (FR-023, FR-024)."""

from collections.abc import Callable
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

ACTION = "text.new-file"


@pytest.fixture
def editor(window: Any, put_fixture: Callable[[str], str], wait_idle: Any) -> Any:
    window.open_workflow(put_fixture("two-card.json"))
    assert wait_idle(lambda: window.editor is not None)
    wait_idle()
    return window.editor


def ids(editor: Any) -> list[str]:
    return [a.id for a in editor.document.workflow.actions]


def library_row(editor: Any, definition_id: str) -> Any:
    row = editor.library.items.get_first_child()
    while row is not None and row.definition_id != definition_id:
        row = row.get_next_sibling()
    assert row is not None, definition_id
    return row


def test_activating_a_library_item_adds_after_the_selected_card(
    editor: Any, wait_idle: Any
) -> None:
    before = ids(editor)
    editor.model.select(before[0])
    editor.library.items.emit("row-activated", library_row(editor, ACTION))
    wait_idle()
    after = ids(editor)
    assert len(after) == 3 and after[0] == before[0] and after[2] == before[1]
    assert editor.document.workflow.actions[1].definition == ACTION
    assert editor.model.selected == after[1]
    assert editor.canvas.cards.get_selected_row().action_id == after[1]


def test_without_a_selection_the_action_goes_to_the_end(
    editor: Any, wait_idle: Any
) -> None:
    editor.model.select(None)
    editor.library.items.emit("row-activated", library_row(editor, ACTION))
    wait_idle()
    assert editor.document.workflow.actions[-1].definition == ACTION
    assert len(editor.canvas.rows) == 3


def test_the_drop_marker_and_insertion_follow_the_pointer(
    editor: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.ui.canvas import LibraryActionDrag

    canvas = editor.canvas
    assert wait_idle(
        lambda: (
            len(canvas.row_bounds()) == 2
            and all(height > 20 for _, height in canvas.row_bounds())
        )
    )
    first, second = (canvas.rows[i] for i in ids(editor))
    canvas.drag_motion(0)
    assert first.has_css_class("drop-before")
    canvas.drag_motion(100000)
    assert second.has_css_class("drop-after") and not first.has_css_class("drop-before")
    top, height = canvas.row_bounds()[0]
    canvas.drag_motion(top + height / 2 + 1)
    assert second.has_css_class("drop-before")
    assert canvas.drop(LibraryActionDrag(ACTION), top + height / 2 + 1)
    wait_idle()
    assert editor.document.workflow.actions[1].definition == ACTION
    assert not any(
        r.has_css_class(m)
        for r in canvas.rows.values()
        for m in ("drop-before", "drop-after")
    )


def test_leaving_clears_the_marker_and_the_edge_scroll(editor: Any) -> None:
    canvas = editor.canvas
    canvas.drag_motion(0)
    assert canvas.edge_scrolling  # the pointer is within 48 px of the top
    canvas.drag_leave()
    assert not any(r.has_css_class("drop-before") for r in canvas.rows.values())
    assert not canvas.edge_scrolling


def test_the_library_toggle_hides_shows_and_remembers(
    window: Any, editor: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.storage import preferences

    assert editor.library_shown
    editor.library_toggle.set_active(False)
    assert not editor.library.get_visible()
    assert not preferences.load().library_shown
    editor.library_toggle.set_active(True)
    assert editor.library.get_visible()
    editor.paned.set_position(260)
    assert wait_idle(lambda: preferences.load().library_width == 260)
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    assert window.prefs.library_width == 260
    window.open_workflow(editor.document.workflow.id)
    assert window.editor.paned.get_position() == 260


def test_the_toggle_action_and_back_action_work(
    window: Any, editor: Any, wait_idle: Any
) -> None:
    window.activate_action("win.toggle-library", None)
    assert not editor.library_shown
    window.activate_action("win.back", None)
    assert wait_idle(lambda: window.editor is None)
    assert not window.lookup_action("back").get_enabled()


def test_the_editor_session_comes_back_when_the_workflow_is_reopened(
    window: Any, editor: Any, wait_idle: Any
) -> None:
    workflow_id = editor.document.workflow.id
    first, second = ids(editor)
    editor.model.select(second)
    editor.model.toggle_collapsed(first)
    session = editor.session
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    window.open_workflow(workflow_id)
    reopened = window.editor
    assert reopened.session is session
    assert reopened.model.selected == second and reopened.model.collapsed == {first}
