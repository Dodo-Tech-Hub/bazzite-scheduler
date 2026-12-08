"""FR-062: a failing save keeps the changes, shows the banner, and asks before leaving."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


@pytest.fixture
def failing(window: Any, put_fixture: Any, store: Any, wait_idle: Any) -> Any:
    from bazzite_scheduler.ui.model.document import RenameWorkflow

    window.open_workflow(put_fixture("two-card.json"))
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    original = window.store.save
    state = {"fail": True}

    def save(workflow: Any) -> str:
        if state["fail"]:
            raise OSError("Disk full")
        return str(original(workflow))

    window.store.save = save
    editor.document.apply(RenameWorkflow("Changed"))
    return editor, state


def test_a_failing_save_keeps_the_changes_and_shows_the_banner(
    failing: Any, find: Any
) -> None:
    editor, state = failing
    assert editor.autosave.flush() is False
    assert editor.document.dirty
    assert editor.document.workflow.name == "Changed"
    banner = find(editor, "save-error-banner")
    assert banner.get_revealed()
    assert "Disk full" in banner.get_title()
    state["fail"] = False
    banner.emit("button-clicked")
    assert not editor.document.dirty
    assert not banner.get_revealed()


def test_leaving_asks_and_cancel_stays(failing: Any, window: Any) -> None:
    editor, _state = failing
    window.go_back()
    dialog = window.save_failed_dialog
    assert dialog.get_heading() == "Save failed"
    for response in ("retry", "export", "cancel"):
        assert dialog.has_response(response)
    dialog.emit("response", "cancel")
    assert window.editor is editor


def test_try_again_leaves_once_the_save_works(
    failing: Any, window: Any, wait_idle: Any
) -> None:
    _editor, state = failing
    window.go_back()
    state["fail"] = False
    window.save_failed_dialog.emit("response", "retry")
    assert wait_idle(lambda: window.editor is None)


def test_closing_asks_too(failing: Any, window: Any) -> None:
    editor, _state = failing
    assert window.emit("close-request") is True
    assert window.save_failed_dialog is not None
    assert window.editor is editor
