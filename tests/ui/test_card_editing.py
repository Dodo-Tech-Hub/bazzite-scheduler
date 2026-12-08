"""US4: move, duplicate, disable, rename, remove, collapse, undo, and redo of cards (FR-035 to FR-040, FR-063)."""

from collections.abc import Callable
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_editor(
    window: Any, put_fixture: Callable[[str], str], wait_idle: Any, name: str
) -> Any:
    window.open_workflow(put_fixture(name))
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def ids(editor: Any) -> list[str]:
    return [a.id for a in editor.document.workflow.actions]


def texts(editor: Any) -> list[str]:
    return [a.settings.get("text", "") for a in editor.document.workflow.actions]


def command(editor: Any, name: str) -> Any:
    return editor.canvas.card_actions[name]


def select(editor: Any, index: int, wait_idle: Any) -> None:
    editor.model.select(ids(editor)[index])
    wait_idle()


def test_move_up_and_down_are_off_at_the_ends(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 0, wait_idle)
    assert not command(editor, "move-up").get_enabled()
    assert command(editor, "move-down").get_enabled()
    select(editor, 2, wait_idle)
    assert command(editor, "move-up").get_enabled()
    assert not command(editor, "move-down").get_enabled()
    editor.model.select(None)
    wait_idle()
    assert not any(a.get_enabled() for a in editor.canvas.card_actions.values())


def test_move_down_and_up_reorder_the_cards(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 0, wait_idle)
    command(editor, "move-down").activate(None)
    assert texts(editor) == ["second", "first", "third"]
    assert editor.model.selected == ids(editor)[1]
    command(editor, "move-up").activate(None)
    assert texts(editor) == ["first", "second", "third"]


def test_duplicate_inserts_a_copy_below_and_selects_it(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 0, wait_idle)
    command(editor, "duplicate").activate(None)
    assert texts(editor) == ["first", "first", "second", "third"]
    assert len(set(ids(editor))) == 4
    assert editor.model.selected == ids(editor)[1]


def test_disable_and_enable_from_the_menu(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 1, wait_idle)
    row = editor.canvas.rows[ids(editor)[1]]
    command(editor, "toggle-disabled").activate(None)
    assert editor.document.workflow.actions[1].disabled
    assert row.has_css_class("disabled-card")
    assert row.status_label.get_label() == "Disabled"
    first_section = row.menu_button.get_menu_model().get_item_link(0, "section")
    labels = [
        first_section.get_item_attribute_value(i, "label").get_string()
        for i in range(first_section.get_n_items())
    ]
    assert "Enable" in labels
    command(editor, "toggle-disabled").activate(None)
    assert not editor.document.workflow.actions[1].disabled


def test_ignore_input_is_off_for_a_card_without_input_and_toggles_otherwise(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "notches.json")
    select(editor, 0, wait_idle)  # Emit Text accepts no input
    assert not command(editor, "toggle-ignore-input").get_enabled()
    select(editor, 1, wait_idle)
    assert command(editor, "toggle-ignore-input").get_enabled()
    command(editor, "toggle-ignore-input").activate(None)
    assert editor.document.workflow.actions[1].ignore_input
    assert command(editor, "toggle-ignore-input").get_state().get_boolean()


def test_rename_in_place_shows_the_action_name_as_subtitle(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    action_id = ids(editor)[0]
    row = editor.canvas.rows[action_id]
    assert not row.subtitle.get_visible()
    row.title.start_editing()
    row.title.set_text("My step")
    row.title.stop_editing(True)
    wait_idle()
    assert editor.document.workflow.actions[0].title == "My step"
    row = editor.canvas.rows[action_id]
    assert row.title.get_text() == "My step"
    assert row.subtitle.get_visible() and row.subtitle.get_label() == "Emit Text"
    # An empty title brings the action name back.
    row.title.start_editing()
    row.title.set_text("")
    row.title.stop_editing(True)
    wait_idle()
    assert editor.document.workflow.actions[0].title is None
    assert row.title.get_text() == "Emit Text"
    assert not row.subtitle.get_visible()


def test_rename_from_the_menu_starts_editing(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 0, wait_idle)
    command(editor, "rename").activate(None)
    assert editor.canvas.rows[ids(editor)[0]].title.get_editing()


def test_remove_offers_undo_in_a_toast(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[1]]
    row.remove_button.emit("clicked")
    wait_idle()
    assert texts(editor) == ["first", "third"]
    toast = window.last_toast
    assert toast.get_title() == "Removed Emit Text"
    assert toast.get_button_label() == "Undo"
    assert toast.get_action_name() == "win.undo"
    window.activate_action("win.undo", None)
    wait_idle()
    assert texts(editor) == ["first", "second", "third"]


def test_the_remove_and_menu_buttons_are_named_after_the_card(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[0]]
    assert row.remove_button.get_tooltip_text() == "Remove Emit Text"
    assert row.remove_button.get_name() == "card-remove"
    assert row.menu_button.get_name() == "card-menu"


def test_removing_the_selected_card_selects_the_next_one(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 1, wait_idle)
    command(editor, "remove").activate(None)
    assert texts(editor) == ["first", "third"]
    assert editor.model.selected == ids(editor)[1]
    command(editor, "remove").activate(None)
    assert editor.model.selected == ids(editor)[0]


def test_collapse_is_remembered_when_the_workflow_is_reopened(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    first = ids(editor)[0]
    editor.canvas.rows[first].collapse.set_active(False)
    wait_idle()
    assert not editor.canvas.rows[first].body.get_reveal_child()
    workflow_id = editor.document.workflow.id
    window.go_back()
    assert wait_idle(lambda: window.editor is None)
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    row = window.editor.canvas.rows[first]
    assert not row.body.get_reveal_child() and not row.footer.get_reveal_child()


def test_undo_and_redo_restore_every_step(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    start = editor.document.workflow
    assert not window.undo_action.get_enabled()
    select(editor, 0, wait_idle)
    command(editor, "duplicate").activate(None)
    command(editor, "move-down").activate(None)
    command(editor, "toggle-disabled").activate(None)
    command(editor, "remove").activate(None)
    assert window.undo_action.get_enabled() and not window.redo_action.get_enabled()
    for _ in range(4):
        editor.activate_action("win.undo", None)
    assert editor.document.workflow == start
    assert not window.undo_action.get_enabled() and window.redo_action.get_enabled()
    for _ in range(4):
        editor.activate_action("win.redo", None)
    assert len(editor.document.workflow.actions) == 3
    assert not window.redo_action.get_enabled()


def test_typing_a_word_is_one_undo_step(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[0]]._setting_rows["text"]
    buffer = row.view.get_buffer()
    buffer.set_text("")
    editor.document.end_merge()
    for letter in "hello":
        buffer.insert_at_cursor(letter)
    assert texts(editor)[0] == "hello"
    editor.activate_action("win.undo", None)
    assert texts(editor)[0] == ""
    editor.activate_action("win.undo", None)
    assert texts(editor)[0] == "first"


def test_text_fields_leave_ctrl_z_to_the_app(
    window: Any, put_fixture: Any, wait_idle: Any, app: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[0]]._setting_rows["text"]
    assert not row.view.get_buffer().get_enable_undo()
    assert list(app.get_accels_for_action("win.undo")) == ["<Control>z"]
    (redo,) = app.get_accels_for_action("win.redo")
    assert set(redo.replace(">", "> ").split()) == {"<Control>", "<Shift>", "z"}


def test_a_change_of_focus_ends_a_typing_run(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[0]]._setting_rows["text"]
    buffer = row.view.get_buffer()
    buffer.insert_at_cursor("a")
    assert editor.document.merge_key is not None
    editor.end_merge()
    assert editor.document.merge_key is None


def test_undo_is_off_while_a_run_holds_the_canvas(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    select(editor, 0, wait_idle)
    command(editor, "duplicate").activate(None)
    assert window.undo_action.get_enabled()
    editor.document.set_read_only(True)
    wait_idle()
    assert not window.undo_action.get_enabled()
    actions = editor.canvas.card_actions
    assert not any(
        a.get_enabled() for n, a in actions.items() if n != "show-in-library"
    )
    editor.document.set_read_only(False)


def test_show_in_library_selects_the_action_and_shows_its_description(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "notches.json")
    editor.set_library_shown(False)
    select(editor, 2, wait_idle)  # Move to Trash
    command(editor, "show-in-library").activate(None)
    wait_idle()
    assert editor.library_shown
    assert editor.library_model.selected == "files.trash"
    assert editor.library_model.category == "Files and Folders"
    assert editor.library_model.description
    selected = editor.library.items.get_selected_row()
    assert selected is not None and selected.definition_id == "files.trash"


def test_unknown_actions_cannot_be_shown_in_the_library(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, put_fixture, wait_idle, "unknown-action.json")
    editor.model.select(editor.model.cards[0].action_id)
    wait_idle()
    assert not command(editor, "show-in-library").get_enabled()


def test_keyboard_shortcuts_act_on_the_selected_card_in_the_bubble_phase(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from gi.repository import Gtk

    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    canvas = editor.canvas
    mine = [
        c
        for c in canvas.cards.observe_controllers()
        if isinstance(c, Gtk.ShortcutController) and c.get_n_items() == 5
    ]
    assert len(mine) == 1
    assert mine[0].get_propagation_phase() == Gtk.PropagationPhase.BUBBLE
    # Nothing selected: the key is not handled.
    assert canvas._shortcut(canvas.cards, None, "remove") is False
    select(editor, 1, wait_idle)
    assert canvas._shortcut(canvas.cards, None, "duplicate") is True
    assert len(texts(editor)) == 4
    assert canvas._shortcut(canvas.cards, None, "move-up") is True
    assert canvas._shortcut(canvas.cards, None, "remove") is True
    assert len(texts(editor)) == 3


def test_dragging_a_card_header_moves_the_card(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.ui.canvas import CardDrag

    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    canvas = editor.canvas
    assert wait_idle(lambda: len(canvas.row_bounds()) == 3)
    first, _second, third = ids(editor)
    # Dropped below the last card: the first card goes to the end.
    assert canvas.drop(CardDrag(first), 1.0e6)
    assert ids(editor)[-1] == first
    # Dropped above the first card: the old third card is already last, so move it to the top.
    assert canvas.drop(CardDrag(first), -10.0)
    assert ids(editor)[0] == first
    # Dropped right where it is: nothing changes and no undo step is added.
    steps = len(editor.document.past)
    assert canvas.drop(CardDrag(third), 1.0e6)
    assert len(editor.document.past) == steps
    assert not canvas.drop(CardDrag("not-a-card"), 0.0)


def test_a_card_header_has_a_drag_source(
    window: Any, put_fixture: Any, wait_idle: Any
) -> None:
    from gi.repository import Gtk

    editor = open_editor(window, put_fixture, wait_idle, "three-step.json")
    row = editor.canvas.rows[ids(editor)[0]]
    sources = [
        c for c in row.header.observe_controllers() if isinstance(c, Gtk.DragSource)
    ]
    assert len(sources) == 1
