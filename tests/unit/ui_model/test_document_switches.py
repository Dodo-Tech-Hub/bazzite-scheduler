import pytest

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.ui.model.document import SetSwitch, WorkflowDocument
from tests.unit.builders import emit_text, make_workflow


def test_each_switch_sets_only_its_own_flag() -> None:
    registry = load_registry()
    action = emit_text("a")
    other = emit_text("b")
    workflow = make_workflow([action, other])
    for switch in ("disabled", "ignore_input", "show_when_run"):
        changed = SetSwitch(action.id, switch, True).apply(workflow, registry)
        first, second = changed.actions
        assert getattr(first, switch) is True
        flags = {"disabled", "ignore_input", "show_when_run"} - {switch}
        assert not any(getattr(first, f) for f in flags)
        assert second == other
        back = SetSwitch(action.id, switch, False).apply(changed, registry)
        assert back == workflow


def test_switches_have_no_merge_key() -> None:
    assert SetSwitch("x", "disabled", True).merge_key is None


def test_unknown_action_or_switch_is_refused() -> None:
    registry = load_registry()
    workflow = make_workflow([emit_text("a")])
    with pytest.raises(ValueError, match="no action"):
        SetSwitch("missing", "disabled", True).apply(workflow, registry)
    with pytest.raises(ValueError, match="no switch"):
        SetSwitch(workflow.actions[0].id, "bogus", True).apply(workflow, registry)  # type: ignore[arg-type]


def test_each_switch_change_is_its_own_undo_step() -> None:
    action = emit_text("a")
    document = WorkflowDocument(make_workflow([action]), load_registry())
    document.apply(SetSwitch(action.id, "disabled", True))
    document.apply(SetSwitch(action.id, "disabled", False))
    document.apply(SetSwitch(action.id, "disabled", True))
    assert len(document.past) == 3
    document.undo()
    assert not document.workflow.actions[0].disabled


def test_edit_subscribers_hear_edits_undo_and_redo_but_not_saves() -> None:
    action = emit_text("a")
    document = WorkflowDocument(make_workflow([action]), load_registry())
    calls: list[int] = []
    unsubscribe = document.subscribe_edits(lambda: calls.append(1))
    document.apply(SetSwitch(action.id, "disabled", True))
    document.undo()
    document.redo()
    document.mark_saved("2026-12-05T10:00:00.000+01:00")
    assert len(calls) == 3
    unsubscribe()
    document.undo()
    assert len(calls) == 3
