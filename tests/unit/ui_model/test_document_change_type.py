"""ChangeType replaces only the type (FR-014)."""

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import Trust, Variable, WorkflowType
from bazzite_scheduler.ui.model.document import ChangeType, WorkflowDocument
from tests.unit.builders import emit_text, make_workflow


def test_only_the_type_changes() -> None:
    registry = load_registry()
    before = make_workflow(
        actions=(emit_text("a"), emit_text("b")),
        variables=(Variable(name="x", value="1"),),
        trust=Trust.UNTRUSTED,
    )
    after = ChangeType(WorkflowType.SCHEDULED).apply(before, registry)
    assert after.type is WorkflowType.SCHEDULED
    assert after.actions == before.actions
    assert after.variables == before.variables
    assert after.trust is Trust.UNTRUSTED
    assert after.name == before.name and after.id == before.id


def test_it_has_no_merge_key_and_undoes() -> None:
    registry = load_registry()
    edit = ChangeType(WorkflowType.EVENT)
    assert edit.merge_key is None
    document = WorkflowDocument(make_workflow(), registry)
    assert document.apply(edit)
    assert document.workflow.type.value == "event"
    document.undo()
    assert document.workflow.type.value == "manual"
