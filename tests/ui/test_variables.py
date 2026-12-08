"""US6: variables in the bottom pane and the library, Insert Variable, masking, and a run that uses the value (FR-022, FR-032, FR-047)."""

import uuid
from typing import Any

import pytest

from tests.ui.harness import make_row, setting
from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()


def open_editor(window: Any, workflow_id: str, wait_idle: Any) -> Any:
    window.open_workflow(workflow_id)
    assert wait_idle(lambda: window.editor is not None)
    return window.editor


def make(store: Any, text: str, *variables: Any) -> str:
    from bazzite_scheduler.engine.model import Action, Workflow

    action = Action(
        id=str(uuid.uuid4()), definition="test.emit-text", settings={"text": text}
    )
    workflow = Workflow(
        id=str(uuid.uuid4()),
        name="Variables",
        actions=(action,),
        variables=tuple(variables),
    )
    store.save(workflow)
    return workflow.id


def pane_row(editor: Any, name: str) -> Any:
    return editor.variables_pane._rows[name]


def test_add_rename_edit_and_remove_a_variable_in_the_bottom_pane(
    window: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, make(store, "x"), wait_idle)
    editor.bottom_stack.set_visible_child_name("variables")
    pane = editor.variables_pane
    pane.add_button.emit("clicked")
    assert [v.name for v in editor.document.workflow.variables] == ["variable"]
    row = pane_row(editor, "variable")
    row.name_entry.set_text("dest")
    row.name_entry.emit("activate")
    row = pane_row(editor, "dest")
    row.value_entry.set_text("/tmp/out")
    variable = editor.document.workflow.variables[0]
    assert (variable.name, variable.value) == ("dest", "/tmp/out")
    row.remove.emit("clicked")
    assert editor.document.workflow.variables == ()
    assert pane.empty.get_visible()
    editor.undo()
    assert [v.name for v in editor.document.workflow.variables] == ["dest"]


def test_a_bad_name_is_shown_on_the_row_and_the_workflow_keeps_the_old_one(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Variable

    editor = open_editor(
        window, make(store, "x", Variable("a", "1"), Variable("b", "2")), wait_idle
    )
    row = pane_row(editor, "a")
    row.name_entry.set_text("b")
    row.name_entry.emit("activate")
    row = pane_row(editor, "a")
    assert row.problem.get_visible() and "already" in row.problem.get_label()
    assert [v.name for v in editor.document.workflow.variables] == ["a", "b"]
    row.name_entry.set_text("1bad")
    row.name_entry.emit("activate")
    assert "not a valid" in pane_row(editor, "a").problem.get_label()


def test_insert_variable_puts_the_name_at_the_cursor(wait_idle: Any) -> None:
    row, state = make_row(
        setting("multiline_text", default=""), "ab", variables=["dest"]
    )
    buffer = row.view.get_buffer()
    buffer.place_cursor(buffer.get_iter_at_offset(1))
    row.insert_button.pick("dest")
    assert state.value == "a${dest}b"
    entry, entry_state = make_row(setting("text"), "ab", variables=["dest"])
    entry.row.set_position(1)
    entry.insert_button.pick("home")
    assert entry_state.value == "a${home}b"


def test_the_insert_popover_lists_workflow_variables_before_built_ins(
    wait_idle: Any,
) -> None:
    row, _ = make_row(setting("text"), "", variables=["dest"])
    button = row.insert_button
    button.refill()
    names = []
    child = button.list.get_first_child()
    while child is not None:
        names.append((child.variable, child.get_subtitle()))
        child = child.get_next_sibling()
    assert names[0] == ("dest", "Workflow")
    assert ("home", "Built-in") in names


def test_path_list_and_text_list_take_a_variable_as_an_entry(wait_idle: Any) -> None:
    paths, state = make_row(
        setting("path_list", default=[]), ["/a"], variables=["dest"]
    )
    paths._add_variable_button.pick("dest")
    assert state.value == ["/a", "${dest}"]
    texts, state = make_row(setting("text_list", default=[]), ["x"], variables=["dest"])
    entry = texts._entries[0]
    entry.set_position(1)
    assert entry._insert_target.insert("${dest}") is False  # not shown, so not a target


def test_insert_variable_is_offered_for_substituted_settings_only(
    wait_idle: Any,
) -> None:
    assert make_row(setting("script"), "")[0].insert_button is None
    assert not hasattr(make_row(setting("text", secret=True), "")[0], "insert_button")
    assert make_row(setting("command"), "")[0].insert_button is not None
    assert make_row(setting("folder"), "")[0].insert_button is not None


def test_double_click_in_the_library_inserts_into_the_last_focused_text_setting(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Variable
    from bazzite_scheduler.ui.model.library import LibraryMode

    editor = open_editor(window, make(store, "go ", Variable("dest", "x")), wait_idle)
    action = editor.document.workflow.actions[0]
    view = editor.canvas.rows[action.id]._setting_rows["text"].view
    view.grab_focus()
    assert wait_idle(lambda: view.has_focus())
    view.get_buffer().place_cursor(view.get_buffer().get_end_iter())
    editor.library.stack.set_visible_child_name("variables")
    assert editor.library_model.mode is LibraryMode.VARIABLES
    items = editor.library.items
    row = next(r for r in editor.library.item_rows() if r.variable_name == "dest")
    items.emit("row-activated", row)
    assert editor.document.workflow.actions[0].settings["text"] == "go ${dest}"


def test_the_library_lists_two_groups_and_search_says_what_it_searches(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Variable

    editor = open_editor(window, make(store, "x", Variable("dest", "")), wait_idle)
    library = editor.library
    library.stack.set_visible_child_name("variables")
    assert library.search.get_placeholder_text() == "Search variables"
    assert not library.category_column.get_visible()
    groups = [r.group for r in library.item_rows()]
    assert groups[0] == "Workflow" and groups[-1] == "Built-in"
    library.stack.set_visible_child_name("actions")
    assert library.category_column.get_visible()
    assert library.search.get_placeholder_text() == "Search actions"


def test_an_unknown_variable_warns_on_the_card(
    window: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, make(store, "go ${nope}"), wait_idle)
    card = editor.model.cards[0]
    assert card.warnings and any("nope" in w for w in card.warnings)


def test_removing_a_used_variable_makes_the_card_warn(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Variable

    editor = open_editor(
        window, make(store, "${dest}", Variable("dest", "x")), wait_idle
    )
    assert not editor.model.cards[0].warnings
    pane_row(editor, "dest").remove.emit("clicked")
    assert any("dest" in w for w in editor.model.cards[0].warnings)


def test_a_secret_value_is_masked_everywhere_and_revealed_only_on_purpose(
    window: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler.engine.model import Variable

    editor = open_editor(
        window, make(store, "x", Variable("key", "hunter2", True)), wait_idle
    )
    row = pane_row(editor, "key")
    assert not row.value_entry.get_visibility()
    assert row.reveal.get_visible()
    # The library never shows it, not even after the reveal toggle.
    library = editor.library
    library.stack.set_visible_child_name("variables")
    library.model.select_variable("key")
    shown = [
        c.get_label()
        for c in iter_children(library.description)
        if hasattr(c, "get_label")
    ]
    assert "hunter2" not in " ".join(shown)
    row.reveal.set_active(True)
    assert pane_row(editor, "key").value_entry.get_visibility()
    shown = [
        c.get_label()
        for c in iter_children(library.description)
        if hasattr(c, "get_label")
    ]
    assert "hunter2" not in " ".join(shown)
    pane_row(editor, "key").reveal.set_active(False)
    assert not pane_row(editor, "key").value_entry.get_visibility()
    # Turning Secret off shows the value, turning it on hides it again.
    pane_row(editor, "key").secret.set_active(False)
    assert pane_row(editor, "key").value_entry.get_visibility()


def iter_children(widget: Any) -> Any:
    child = widget.get_first_child()
    while child is not None:
        yield child
        yield from iter_children(child)
        child = child.get_next_sibling()


def test_a_run_uses_the_variable_value(window: Any, store: Any, wait_idle: Any) -> None:
    from bazzite_scheduler.engine.model import Variable

    editor = open_editor(
        window, make(store, "to ${dest}", Variable("dest", "/tmp/out")), wait_idle
    )
    editor.activate_action("win.run", None)
    assert wait_idle(lambda: editor.session.finished)
    results = editor.session.per_action[0].results
    assert results is not None and results.first_values == ("to /tmp/out",)


def test_the_pane_is_locked_while_a_run_holds_the_workflow(
    window: Any, store: Any, wait_idle: Any
) -> None:
    editor = open_editor(window, make(store, "x"), wait_idle)
    editor.document.set_read_only(True)
    assert not editor.variables_pane.add_button.is_sensitive()
    editor.document.set_read_only(False)
    assert editor.variables_pane.add_button.is_sensitive()
