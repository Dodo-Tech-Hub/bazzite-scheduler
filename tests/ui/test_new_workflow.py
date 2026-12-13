"""US1.1: New opens the type picker, Create opens an empty editor (FR-011 to FR-013)."""

from collections.abc import Callable
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_picker(app: Any, window: Any, wait_idle: Callable[..., bool]) -> Any:
    app.activate_action("new", None)
    assert wait_idle(lambda: window.get_visible_dialog() is not None)
    return window.get_visible_dialog()


def test_new_shows_only_the_manual_tile(
    app: Any, window: Any, wait_idle: Any, find: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    assert picker.get_name() == "type-picker"
    assert find(picker, "type-tile-manual") is not None
    assert find(picker, "type-tile-scheduled") is not None
    tile = find(picker, "type-tile-manual")
    assert tile.get_active()
    assert "A manual workflow" in find(picker, "type-description").get_label()


def test_create_opens_an_empty_editor_with_the_name_focused(
    app: Any, window: Any, wait_idle: Any, find: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    find(picker, "type-create").emit("clicked")
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    assert find(editor, "canvas-empty").get_visible()
    assert "double-click" in find(editor, "canvas-empty").get_title()
    assert wait_idle(lambda: find(editor, "workflow-name").get_editing())


def test_cancel_creates_nothing(
    app: Any, window: Any, wait_idle: Any, find: Any, store: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    find(picker, "type-cancel").emit("clicked")
    wait_idle()
    assert window.editor is None
    assert store.list() == []


def test_enter_on_a_tile_creates_at_once(
    app: Any, window: Any, wait_idle: Any, find: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    find(picker, "type-tile-manual").emit("activate")
    assert wait_idle(lambda: window.editor is not None)


def test_double_click_on_a_tile_creates_at_once(
    app: Any, window: Any, wait_idle: Any, find: Any
) -> None:
    picker = open_picker(app, window, wait_idle)
    find(picker, "type-tile-scheduled").emit("clicked")
    find(picker, "type-tile-manual").emit("clicked")
    wait_idle()
    assert window.editor is None
    find(picker, "type-tile-manual").emit("clicked")
    assert wait_idle(lambda: window.editor is not None)


def test_the_new_workflow_is_saved_untitled_manual_and_trusted(
    app: Any, window: Any, wait_idle: Any, find: Any, store: Any
) -> None:
    from bazzite_scheduler.engine.model import Trust, WorkflowType

    picker = open_picker(app, window, wait_idle)
    find(picker, "type-create").emit("clicked")
    assert wait_idle(lambda: window.editor is not None)
    (stored,) = store.list()
    workflow = stored.workflow
    assert workflow is not None
    assert (workflow.name, workflow.type, workflow.trust) == (
        "Untitled Workflow",
        WorkflowType.MANUAL,
        Trust.TRUSTED,
    )
    assert window.editor.document.workflow.id == workflow.id


def test_new_from_inside_the_editor_opens_the_new_workflow(
    app: Any, window: Any, wait_idle: Any, find: Any, store: Any
) -> None:
    open_picker(app, window, wait_idle)
    find(window.get_visible_dialog(), "type-create").emit("clicked")
    assert wait_idle(lambda: window.editor is not None)
    first = window.editor.document.workflow.id
    before = len(store.list())
    picker = open_picker(app, window, wait_idle)
    find(picker, "type-create").emit("clicked")
    assert wait_idle(
        lambda: (
            window.editor is not None and window.editor.document.workflow.id != first
        )
    )
    assert len(store.list()) == before + 1
