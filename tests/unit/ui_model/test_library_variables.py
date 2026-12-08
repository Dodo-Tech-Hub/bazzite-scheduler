"""The library's Variables mode: two groups, `${name}` in the description, secrets masked (FR-022)."""

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import Variable
from bazzite_scheduler.engine.variables import BUILTINS
from bazzite_scheduler.ui.model.library import (
    BUILTIN_GROUP,
    MASK,
    WORKFLOW_GROUP,
    LibraryMode,
    LibraryModel,
)


def model(*variables: Variable) -> LibraryModel:
    result = LibraryModel(load_registry(), variables=lambda: variables)
    result.set_mode(LibraryMode.VARIABLES)
    return result


def test_two_groups_workflow_then_built_in() -> None:
    groups = model(Variable("dest", "x")).variable_groups
    assert [g for g, _ in groups] == [WORKFLOW_GROUP, BUILTIN_GROUP]
    assert [i.name for i in groups[0][1]] == ["dest"]
    assert [i.name for i in groups[1][1]] == list(BUILTINS)


def test_an_empty_workflow_group_is_left_out() -> None:
    assert [g for g, _ in model().variable_groups] == [BUILTIN_GROUP]


def test_description_shows_the_token_and_the_builtin_text() -> None:
    library = model(Variable("dest", "/tmp"))
    library.select_variable("home")
    sections = dict(library.variable_description)
    assert sections["Insert as"] == "${home}"
    assert sections["Summary"] == BUILTINS["home"]
    assert "Value" not in sections
    library.select_variable("dest")
    sections = dict(library.variable_description)
    assert sections["Insert as"] == "${dest}" and sections["Value"] == "/tmp"


def test_secret_values_are_masked() -> None:
    library = model(Variable("key", "hunter2", True))
    library.select_variable("key")
    shown = library.variable_description
    assert dict(shown)["Value"] == MASK
    assert "hunter2" not in repr(shown)


def test_search_filters_by_name_and_text_and_reports_no_match() -> None:
    library = model(Variable("dest", ""))
    library.set_query("DEST")
    assert [i.name for i in library.variable_items] == ["dest"]
    library.set_query("weekday")
    assert [i.name for i in library.variable_items] == ["weekday"]
    library.set_query("zzz")
    assert library.empty_text == 'No variables match "zzz".'


def test_switching_mode_clears_the_search_and_keeps_the_action_category() -> None:
    library = LibraryModel(load_registry(), "Text")
    library.set_mode(LibraryMode.VARIABLES)
    library.set_query("home")
    library.set_mode(LibraryMode.ACTIONS)
    assert library.query == "" and library.category == "Text"


def test_selection_is_dropped_when_the_search_hides_it() -> None:
    library = model(Variable("dest", ""))
    library.select_variable("dest")
    library.set_query("weekday")
    assert library.selected_variable is None
