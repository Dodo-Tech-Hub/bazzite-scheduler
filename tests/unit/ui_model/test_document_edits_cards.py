"""RemoveAction, MoveAction, DuplicateAction, RenameAction, and undo and redo through every edit (FR-035 to FR-039, FR-063)."""

import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import (
    AddAction,
    DuplicateAction,
    Edit,
    MoveAction,
    RemoveAction,
    RenameAction,
    RenameWorkflow,
    SetSetting,
    SetSwitch,
    WorkflowDocument,
)
from tests.unit.builders import emit_text, make_workflow


@pytest.fixture
def registry() -> Registry:
    return load_registry()


def ids(workflow: Workflow) -> list[str]:
    return [a.id for a in workflow.actions]


def three() -> tuple[Workflow, list[str]]:
    actions = [emit_text("a"), emit_text("b"), emit_text("c")]
    return make_workflow(actions), [a.id for a in actions]


def test_remove_takes_out_one_action(registry: Registry) -> None:
    workflow, (a, b, c) = three()
    assert ids(RemoveAction(b).apply(workflow, registry)) == [a, c]


def test_remove_of_a_missing_action_is_refused(registry: Registry) -> None:
    workflow, _ = three()
    with pytest.raises(ValueError, match="There is no action"):
        RemoveAction("nope").apply(workflow, registry)


@pytest.mark.parametrize(
    ("moved", "index", "expected"),
    [
        (0, 1, [1, 0, 2]),
        (0, 2, [1, 2, 0]),
        (2, 0, [2, 0, 1]),
        (1, 1, [0, 1, 2]),
        (0, 0, [0, 1, 2]),
        (0, 99, [1, 2, 0]),
        (2, -5, [2, 0, 1]),
    ],
)
def test_move_goes_to_the_index_and_stops_at_the_ends(
    moved: int, index: int, expected: list[int], registry: Registry
) -> None:
    workflow, order = three()
    result = MoveAction(order[moved], index).apply(workflow, registry)
    assert ids(result) == [order[i] for i in expected]


def test_duplicate_inserts_a_copy_below_with_a_new_id(registry: Registry) -> None:
    first = emit_text("a", ignore_input=True, show_when_run=True, title="Mine")
    second = emit_text("b")
    workflow = make_workflow([first, second])
    result = DuplicateAction(first.id).apply(workflow, registry)
    assert len(result.actions) == 3
    copied = result.actions[1]
    assert result.actions[0] is first and result.actions[2] is second
    assert copied.id != first.id and len(copied.id) == 36
    assert copied.definition == first.definition
    assert dict(copied.settings) == dict(first.settings)
    assert (copied.ignore_input, copied.show_when_run, copied.title) == (
        True,
        True,
        "Mine",
    )


def test_duplicate_twice_gives_distinct_ids(registry: Registry) -> None:
    workflow, order = three()
    once = DuplicateAction(order[0]).apply(workflow, registry)
    twice = DuplicateAction(order[0]).apply(once, registry)
    assert len(set(ids(twice))) == 5


def test_rename_sets_clears_and_cuts_the_title(registry: Registry) -> None:
    workflow, (a, *_rest) = three()
    named = RenameAction(a, "  My step  ").apply(workflow, registry)
    assert named.actions[0].title == "My step"
    assert RenameAction(a, "").apply(named, registry).actions[0].title is None
    assert RenameAction(a, "   ").apply(named, registry).actions[0].title is None
    long = RenameAction(a, "x" * 300).apply(workflow, registry)
    assert long.actions[0].title == "x" * 100
    assert RenameAction(a, "x").merge_key == ("title", a)


def test_rename_of_a_missing_action_is_refused(registry: Registry) -> None:
    workflow, _ = three()
    with pytest.raises(ValueError, match="There is no action"):
        RenameAction("nope", "x").apply(workflow, registry)


def test_every_edit_undoes_and_redoes(registry: Registry) -> None:
    first = emit_text("a")
    document = WorkflowDocument(make_workflow([first]), registry)
    add = AddAction("test.emit-text", 1)
    steps: list[Edit] = [
        add,
        SetSetting(first.id, "text", "changed", text_like=True),
        SetSwitch(first.id, "disabled", True),
        RenameAction(first.id, "Title"),
        DuplicateAction(first.id),
        MoveAction(first.id, 2),
        RemoveAction(add.action_id),
        RenameWorkflow("New name"),
    ]
    snapshots = [document.workflow]
    for edit in steps:
        assert document.apply(edit)
        document.end_merge()
        snapshots.append(document.workflow)
    assert len({id(s) for s in snapshots}) == len(snapshots)
    for expected in reversed(snapshots[:-1]):
        document.undo()
        assert document.workflow == expected
    assert not document.can_undo
    for expected in snapshots[1:]:
        document.redo()
        assert document.workflow == expected
    assert not document.can_redo


def test_no_edit_changes_trust(registry: Registry) -> None:
    first = emit_text("a")
    document = WorkflowDocument(make_workflow([first], trust=Trust.UNTRUSTED), registry)
    add = AddAction("test.emit-text", 1)
    for edit in (
        add,
        SetSetting(first.id, "text", "x"),
        SetSwitch(first.id, "disabled", True),
        RenameAction(first.id, "T"),
        DuplicateAction(first.id),
        MoveAction(first.id, 1),
        RemoveAction(add.action_id),
        RenameWorkflow("N"),
    ):
        document.apply(edit)
        assert document.workflow.trust is Trust.UNTRUSTED
    document.undo()
    document.redo()
    assert document.workflow.trust is Trust.UNTRUSTED
