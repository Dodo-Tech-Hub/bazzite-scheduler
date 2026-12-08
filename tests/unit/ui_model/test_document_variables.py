"""AddVariable, RenameVariable, SetVariableValue, SetVariableSecret, RemoveVariable (FR-047, FR-063)."""

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import Variable, Workflow
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import (
    AddVariable,
    RemoveVariable,
    RenameVariable,
    SetVariableSecret,
    SetVariableValue,
    WorkflowDocument,
)
from tests.unit.builders import make_workflow


@pytest.fixture
def registry() -> Registry:
    return load_registry()


WORKFLOW = make_workflow(
    variables=[Variable("dest", "/tmp"), Variable("key", "k", True)]
)


def two() -> Workflow:
    return WORKFLOW


def test_add_appends_a_variable(registry: Registry) -> None:
    after = AddVariable("name", "v", True).apply(two(), registry)
    assert after.variables[-1] == Variable("name", "v", True)
    assert len(after.variables) == 3


@pytest.mark.parametrize("bad", ["", "1abc", "a b", "a-b", "x" * 65, "a\n", "é"])
def test_add_refuses_a_name_that_is_not_valid(registry: Registry, bad: str) -> None:
    with pytest.raises(ValueError, match="not a valid variable name"):
        AddVariable(bad).apply(two(), registry)


def test_add_refuses_a_duplicate_and_a_built_in(registry: Registry) -> None:
    with pytest.raises(ValueError, match="already a variable"):
        AddVariable("dest").apply(two(), registry)
    with pytest.raises(ValueError, match="built-in"):
        AddVariable("home").apply(two(), registry)


def test_a_refused_edit_leaves_the_document_alone(registry: Registry) -> None:
    document = WorkflowDocument(two(), registry)
    with pytest.raises(ValueError, match="already"):
        document.apply(AddVariable("dest"))
    assert document.workflow == two() and not document.can_undo and not document.dirty


def test_rename_keeps_position_value_and_secret(registry: Registry) -> None:
    after = RenameVariable("dest", "target").apply(two(), registry)
    assert after.variables == (Variable("target", "/tmp"), Variable("key", "k", True))


def test_rename_checks_the_new_name(registry: Registry) -> None:
    with pytest.raises(ValueError, match="already"):
        RenameVariable("dest", "key").apply(two(), registry)
    with pytest.raises(ValueError, match="built-in"):
        RenameVariable("dest", "user").apply(two(), registry)
    with pytest.raises(ValueError, match="not a valid"):
        RenameVariable("dest", "9").apply(two(), registry)
    with pytest.raises(ValueError, match="no variable"):
        RenameVariable("missing", "x").apply(two(), registry)
    assert RenameVariable("dest", "dest").apply(two(), registry) == two()


def test_merge_keys_follow_the_data_model() -> None:
    assert RenameVariable("a", "b").merge_key == ("var-name", "a")
    assert SetVariableValue("a", "x").merge_key == ("var-value", "a")
    assert AddVariable("a").merge_key is None
    assert RemoveVariable("a").merge_key is None
    assert SetVariableSecret("a", True).merge_key is None


def test_typing_a_value_is_one_undo_step(registry: Registry) -> None:
    document = WorkflowDocument(two(), registry)
    for text in ("/", "/h", "/ho"):
        document.apply(SetVariableValue("dest", text))
    assert document.workflow.variables[0].value == "/ho"
    document.undo()
    assert document.workflow == two()


def test_secret_and_remove(registry: Registry) -> None:
    after = SetVariableSecret("dest", True).apply(two(), registry)
    assert after.variables[0].secret
    gone = RemoveVariable("dest").apply(two(), registry)
    assert [v.name for v in gone.variables] == ["key"]
    with pytest.raises(ValueError, match="no variable"):
        RemoveVariable("dest").apply(gone, registry)
