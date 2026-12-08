"""Rows of the Variables tab: masking, reveal, refused edits, and warnings after a removal (FR-047, US6.4, US6.5)."""

from dataclasses import replace

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.engine.model import Action, Variable
from bazzite_scheduler.ui.model.document import WorkflowDocument
from bazzite_scheduler.ui.model.variables import MASK, VariablesModel
from tests.unit.builders import emit_text, make_workflow


def model_for(*variables: Variable, actions: tuple[Action, ...] = ()) -> VariablesModel:
    registry = load_registry()
    document = WorkflowDocument(make_workflow(actions, variables), registry)
    return VariablesModel(document, registry, triggers.TYPE_RULES)


def test_rows_show_name_value_and_secret() -> None:
    model = model_for(Variable("dest", "/tmp"), Variable("key", "hunter2", True))
    plain, secret = model.rows
    assert (plain.name, plain.value, plain.secret, plain.problem) == (
        "dest",
        "/tmp",
        False,
        None,
    )
    assert (secret.name, secret.value, secret.secret, secret.revealed) == (
        "key",
        MASK,
        True,
        False,
    )
    assert "hunter2" not in repr(model.rows)


def test_reveal_is_for_this_session_and_per_row() -> None:
    model = model_for(Variable("a", "1", True), Variable("b", "2", True))
    model.toggle_reveal("a")
    a, b = model.rows
    assert (a.value, a.revealed, b.value, b.revealed) == ("1", True, MASK, False)
    model.toggle_reveal("a")
    assert model.rows[0].value == MASK
    model.toggle_reveal("a")
    model.set_secret("a", False)
    assert "a" not in model.revealed


def test_an_empty_secret_shows_nothing_to_mask() -> None:
    assert model_for(Variable("a", "", True)).rows[0].value == ""


def test_a_refused_name_becomes_the_row_problem_and_changes_nothing() -> None:
    model = model_for(Variable("dest", "x"), Variable("other", "y"))
    before = model.document.workflow
    message = model.rename("dest", "other")
    assert message is not None and "already" in message
    assert model.document.workflow is before
    assert model.rows[0].problem == message
    assert model.rename("dest", "target") is None
    assert [r.name for r in model.rows] == ["target", "other"]
    assert all(r.problem is None for r in model.rows)


def test_add_picks_a_free_name() -> None:
    model = model_for(Variable("variable", ""))
    assert model.add() is None
    assert [r.name for r in model.rows] == ["variable", "variable_2"]
    assert model.add("home") is not None  # built-in


def test_stored_declaration_problems_come_from_check() -> None:
    registry = load_registry()
    workflow = make_workflow(
        variables=[Variable("1bad"), Variable("ok"), Variable("ok")]
    )
    model = VariablesModel(
        WorkflowDocument(workflow, registry), registry, triggers.TYPE_RULES
    )
    problems = [r.problem for r in model.rows]
    assert problems[0] and "bad name" in problems[0]
    assert problems[1] and "more than once" in problems[1]


def test_removing_a_used_variable_leaves_unknown_variable_warnings() -> None:
    action = replace(emit_text("go ${dest}"), id="a1")
    model = model_for(Variable("dest", "x"), actions=(action,))
    registry, types = model.registry, triggers.TYPE_RULES
    assert not [
        i
        for i in check(model.document.workflow, registry, types)
        if i.code is IssueCode.UNKNOWN_VARIABLE
    ]
    assert model.remove("dest") is None
    issues = [
        i
        for i in check(model.document.workflow, registry, types)
        if i.code is IssueCode.UNKNOWN_VARIABLE
    ]
    assert [i.variable for i in issues] == ["dest"]
    model.document.undo()
    assert [r.name for r in model.rows] == ["dest"]


def test_read_only_refuses_edits_with_a_message() -> None:
    model = model_for(Variable("a", "1"))
    model.document.set_read_only(True)
    assert model.set_value("a", "2") == "The workflow cannot be edited while it runs."
    assert model.document.workflow.variables[0].value == "1"


def test_changes_are_announced_to_subscribers() -> None:
    model = model_for(Variable("a", "1"))
    seen: list[int] = []
    model.subscribe(lambda: seen.append(1))
    model.set_value("a", "2")
    model.toggle_reveal("a")
    assert len(seen) == 2


@pytest.mark.parametrize("secret", [True, False])
def test_value_of_gives_the_real_value_for_editing(secret: bool) -> None:
    assert model_for(Variable("a", "real", secret)).value_of("a") == "real"
