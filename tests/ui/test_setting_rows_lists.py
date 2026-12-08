"""US1.2 settings: file, folder, list, rule, variable, workflow, and app rows."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from tests.ui.harness import make_row, setting


def test_file_and_folder_rows_keep_an_editable_path_and_a_choose_button() -> None:
    for kind in ("file", "folder"):
        row, state = make_row(setting(kind, label="Source"), "/a")
        assert row.row.get_text() == "/a" and row.choose_button.get_label() == "Choose…"
        row.row.set_text("/b")
        assert state.sets[-1] == ("/b", True)


def test_path_list_shows_one_row_per_path_and_removes() -> None:
    row, state = make_row(setting("path_list", default=[]), ["/a", "/b"])
    assert (
        len(row._children) == 2 + 3
    )  # two paths, Add Files, Add Folders, Add Variable
    row._remove("/a")
    assert state.sets[-1] == (["/b"], False)
    assert len(row._children) == 1 + 3


def test_text_list_edits_adds_and_removes_entries() -> None:
    row, state = make_row(setting("text_list", default=[]), ["x", "y"])
    assert [e.get_text() for e in row._entries] == ["x", "y"]
    row._entries[1].set_text("z")
    assert state.sets[-1] == (["x", "z"], True)
    row._add_entry_value()
    assert state.value == ["x", "z", ""] and len(row._entries) == 3
    row._remove(0)
    assert state.value == ["z", ""]
    assert [e.get_text() for e in row._entries] == ["z", ""]


def test_text_list_typing_does_not_rebuild_the_entry() -> None:
    row, _ = make_row(setting("text_list", default=[]), ["x"])
    entry = row._entries[0]
    entry.set_text("xy")
    assert row._entries[0] is entry


def rule_widgets(rule_row: Any) -> list[Any]:
    box = rule_row.get_child()
    parts = []
    child = box.get_first_child()
    while child is not None:
        parts.append(child)
        child = child.get_next_sibling()
    return parts


def test_file_rules_build_a_rule_list_with_property_qualifier_value_and_remove() -> (
    None
):
    row, state = make_row(
        setting("file_rules", default=[]), ["name contains pdf", "kind is image"]
    )
    first, second = row._children[0], row._children[1]
    props, qualifier, value, _remove = rule_widgets(first)
    assert props.get_selected() == 0 and value.get_text() == "pdf"
    value.set_text("txt")
    assert state.sets[-1] == (["name contains txt", "kind is image"], True)
    # a rule row is not rebuilt under the cursor
    assert row._children[0] is first
    qualifier.set_selected(1)
    assert state.value[0] == "name not_contains txt"
    kind_value = rule_widgets(second)[2]
    assert kind_value.get_selected() == 1
    kind_value.set_selected(2)
    assert state.value[1] == "kind is video"
    rule_widgets(row._children[0])[0].set_selected(3)  # size
    assert state.value[0] == "size more_than "
    rule_widgets(row._children[0])[3].emit("clicked")
    assert state.value == ["kind is video"]
    row._add_rule()
    assert state.value[-1] == "name contains "
    assert len(row._children) == 2 + 1


def test_variable_row_lists_names_and_says_when_there_are_none() -> None:
    row, state = make_row(setting("variable"), "b", variables=["a", "b", "c"])
    assert row.row.get_selected() == 1
    row.row.set_selected(2)
    assert state.sets[-1] == ("c", False)
    empty, estate = make_row(setting("variable"), "")
    assert empty.row.get_model().get_string(0) == "No variables yet"
    assert not empty.row.get_sensitive() and not estate.sets


def test_workflow_row_lists_names_and_writes_the_id() -> None:
    row, state = make_row(
        setting("workflow"), "", workflows=[("id-1", "First"), ("id-2", "Second")]
    )
    row.row.set_selected(1)
    assert state.sets[-1] == ("id-2", False)
    assert row.row.get_model().get_string(0) == "First"


def test_app_row_loads_the_host_list_in_a_worker_and_picks(
    monkeypatch: pytest.MonkeyPatch, wait_idle: Any
) -> None:
    from bazzite_scheduler.actions.apps import InstalledApp
    from bazzite_scheduler.ui import setting_rows

    monkeypatch.setattr(
        setting_rows,
        "installed_apps",
        lambda: [
            InstalledApp("org.gnome.Calculator", "Calculator", "org.gnome.Calculator"),
            InstalledApp("firefox", "Firefox", "firefox"),
        ],
    )
    row, state = make_row(setting("app"), "firefox")
    row.load_apps()
    assert wait_idle(lambda: len(row.apps) == 2)
    assert row.list.get_first_child().app.name == "Calculator"
    assert "Firefox" in row.row.get_subtitle()
    row.search.set_text("calc")
    row.list.invalidate_filter()
    assert row.list.get_first_child().get_child_visible()
    row._pick(row.apps[0])
    assert state.sets[-1] == ("org.gnome.Calculator", False)


def test_app_row_says_so_when_the_host_cannot_be_reached(
    monkeypatch: pytest.MonkeyPatch, wait_idle: Any
) -> None:
    from bazzite_scheduler.host.bridge import HostUnreachable
    from bazzite_scheduler.ui import setting_rows

    def fail() -> list[Any]:
        raise HostUnreachable

    monkeypatch.setattr(setting_rows, "installed_apps", fail)
    row, _ = make_row(setting("app"), "")
    row.load_apps()
    assert wait_idle(lambda: "cannot reach the host" in row.status.get_label())
