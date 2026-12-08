"""Settings rows inside the cards of an open editor."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def test_the_editor_writes_row_edits_into_the_document_and_locks_on_read_only(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    window.open_workflow(put_fixture("two-card.json"))
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    action_id = editor.document.workflow.actions[0].id
    row = editor.canvas.rows[action_id]._setting_rows["text"]
    row.view.get_buffer().set_text("changed")
    assert editor.document.workflow.actions[0].settings["text"] == "changed"
    assert editor.document.can_undo
    editor.document.set_read_only(True)
    assert not row.row.is_sensitive()
    editor.document.set_read_only(False)
    assert row.row.is_sensitive()


def test_workflow_row_in_a_card_excludes_this_workflow(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    this = put_fixture("two-card.json")
    other = put_fixture("three-step.json")
    window.open_workflow(this)
    assert wait_idle(lambda: window.editor is not None)
    editor = window.editor
    assert editor.add_action("flow.run-workflow")
    wait_idle()
    action = editor.document.workflow.actions[-1]
    row = editor.canvas.rows[action.id]._setting_rows["workflow"]
    assert row._values == [other]


def open_editor(window: Any, put_fixture: Any, wait_idle: Any, name: str) -> Any:
    window.open_workflow(put_fixture(name))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def test_a_card_shows_title_status_and_an_empty_results_footer(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    row = editor.canvas.rows[editor.document.workflow.actions[0].id]
    assert row.title.get_label() == "Emit Text"
    assert row.status_label.get_label() == ""  # ready shows nothing
    assert row.results_box.get_first_child().get_label() == "No results yet"
    assert row.get_name().startswith("card-")


def test_collapse_hides_body_and_footer_and_is_remembered_per_card(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "two-card.json")
    first, second = (editor.canvas.rows[a.id] for a in editor.document.workflow.actions)
    first.collapse.set_active(False)
    assert not first.body.get_reveal_child() and not first.footer.get_reveal_child()
    assert second.body.get_reveal_child()
    assert first.collapse.get_active() is False


def test_an_unknown_action_shows_its_settings_read_only(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "unknown-action.json")
    row = next(iter(editor.canvas.rows.values()))
    assert row.view.unknown
    assert not row._setting_rows


def test_a_mismatch_shows_a_notch_with_text(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "mismatch.json")
    rows = list(editor.canvas.rows.values())
    shown = [r for r in rows if r.notch.get_visible()]
    assert shown and shown[0].notch_label.get_label().startswith("Expects")
    assert shown[0].notch.has_css_class("warning")
