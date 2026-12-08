"""Names and texts from a file are shown literally: Adw widgets parse Pango markup unless it is turned off (security review of 003, finding 1)."""

import uuid
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

TRICKY = "a <b> & c"


def labels(widget: Any) -> list[Any]:
    from gi.repository import Gtk

    found = [widget] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        found.extend(labels(child))
        child = child.get_next_sibling()
    return found


def shown(widget: Any) -> list[str]:
    """The text each label really renders (markup parsed)."""
    return [label.get_text() for label in labels(widget)]


def untrusted(store: Any, name: str, title: str | None) -> str:
    from bazzite_scheduler.engine.model import Action, Trust, Workflow

    workflow = Workflow(
        id=str(uuid.uuid4()),
        name=name,
        trust=Trust.UNTRUSTED,
        actions=(
            Action(
                id=str(uuid.uuid4()),
                definition="test.emit-text",
                settings={"text": "x"},
                title=title,
            ),
        ),
    )
    store.save(workflow)
    return workflow.id


def test_the_review_dialog_shows_a_card_title_with_markup_characters_literally(
    window: Any, store: Any, wait_idle: Any
) -> None:
    workflow_id = untrusted(store, "<&", TRICKY)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    window.editor.review()
    dialog = window.editor.review_dialog
    assert dialog is not None
    assert f"Step 1: {TRICKY}" in " ".join(shown(dialog.get_child()))
    assert dialog.groups[0].get_title() != ""


def test_the_review_dialog_trigger_row_shows_markup_characters_literally(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.ui.model.review import ReviewView
    from bazzite_scheduler.ui.review_dialog import ReviewDialog

    dialog = ReviewDialog(ReviewView((), TRICKY), "x", "Trust", lambda: None)
    assert TRICKY in shown(dialog.get_child())


def test_toasts_show_a_name_with_markup_characters_literally(window: Any) -> None:
    for text in ("<&", TRICKY):
        window.toast(f"Imported {text}")
        assert not window.last_toast.get_use_markup()
        window.toast_with_undo(text)
        assert not window.last_toast.get_use_markup()
    window.toast_run_refused(str(uuid.uuid4()))
    assert not window.last_toast.get_use_markup()


def test_the_save_banner_shows_an_error_text_literally(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    window.open_workflow(put_fixture("untrusted.json"))
    assert wait_idle(lambda: window.editor is not None)
    banner = window.editor.save_banner
    assert not banner.get_use_markup()
    assert not window.editor.banner.get_use_markup()
