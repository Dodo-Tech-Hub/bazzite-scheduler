from dataclasses import dataclass, replace

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import WorkflowDocument
from tests.unit.builders import STAMP, make_workflow


@dataclass(frozen=True)
class Rename:
    name: str
    key: tuple[str, ...] | None = None

    @property
    def merge_key(self) -> tuple[str, ...] | None:
        return self.key

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        return replace(workflow, name=self.name)


def make_document() -> WorkflowDocument:
    return WorkflowDocument(make_workflow(name="Start"), Registry([]))


def test_apply_pushes_to_past_and_clears_future() -> None:
    document = make_document()
    assert document.apply(Rename("A"))
    assert document.apply(Rename("B"))
    assert document.workflow.name == "B"
    assert [w.name for w in document.past] == ["Start", "A"]
    document.undo()
    assert document.future
    document.apply(Rename("C"))
    assert document.future == []


def test_undo_and_redo_swap_snapshots() -> None:
    document = make_document()
    document.apply(Rename("A"))
    assert document.can_undo
    assert not document.can_redo
    document.undo()
    assert document.workflow.name == "Start"
    assert document.can_redo
    assert not document.can_undo
    document.redo()
    assert document.workflow.name == "A"
    document.undo()
    document.undo()  # nothing more: stays put
    assert document.workflow.name == "Start"


def test_equal_merge_keys_merge_into_one_step() -> None:
    document = make_document()
    for text in ("A", "AB", "ABC"):
        document.apply(Rename(text, key=("name",)))
    assert len(document.past) == 1
    document.undo()
    assert document.workflow.name == "Start"


def test_different_or_missing_keys_do_not_merge() -> None:
    document = make_document()
    document.apply(Rename("A", key=("name",)))
    document.apply(Rename("B", key=("other",)))
    document.apply(Rename("C"))
    document.apply(Rename("D"))
    assert len(document.past) == 4


def test_end_merge_splits_steps() -> None:
    document = make_document()
    document.apply(Rename("A", key=("name",)))
    document.end_merge()
    document.apply(Rename("AB", key=("name",)))
    assert len(document.past) == 2
    document.undo()
    assert document.workflow.name == "A"


def test_undo_ends_a_merge() -> None:
    document = make_document()
    document.apply(Rename("A", key=("name",)))
    document.undo()
    document.apply(Rename("B", key=("name",)))
    document.apply(Rename("BC", key=("name",)))
    assert len(document.past) == 1


def test_an_edit_that_changes_nothing_is_not_a_step() -> None:
    document = make_document()
    document.apply(Rename("Start"))
    assert document.past == []
    assert not document.dirty


def test_dirty_saved_and_failed_save() -> None:
    document = make_document()
    assert not document.dirty
    document.apply(Rename("A"))
    assert document.dirty
    document.mark_save_failed("The disk is full.")
    assert document.dirty
    assert document.save_error == "The disk is full."
    document.mark_saved("2026-12-08T11:00:00.000+01:00")
    assert not document.dirty
    assert document.save_error is None
    assert document.saved_modified == "2026-12-08T11:00:00.000+01:00"
    assert document.saved.name == "A"
    document.undo()
    assert document.dirty


def test_initial_saved_state_comes_from_the_loaded_workflow() -> None:
    document = make_document()
    assert document.saved == document.workflow
    assert document.saved_modified == STAMP
    assert document.save_error is None


def test_apply_is_refused_while_read_only() -> None:
    document = make_document()
    document.read_only = True
    assert not document.apply(Rename("A"))
    assert document.workflow.name == "Start"
    assert document.past == []
    document.read_only = False
    assert document.apply(Rename("A"))


def test_reload_clears_both_stacks() -> None:
    document = make_document()
    document.apply(Rename("A"))
    document.undo()
    document.apply(Rename("B"))
    document.undo()
    fresh = make_workflow(name="From disk")
    document.reload(fresh)
    assert (document.past, document.future) == ([], [])
    assert document.workflow == fresh
    assert document.saved == fresh
    assert not document.dirty
    assert document.merge_key is None


def test_subscribers_are_told_and_can_leave() -> None:
    document = make_document()
    calls: list[str] = []
    leave = document.subscribe(lambda: calls.append(document.workflow.name))
    document.apply(Rename("A"))
    document.undo()
    leave()
    document.redo()
    assert calls == ["A", "Start"]


def test_set_read_only_tells_subscribers_once() -> None:
    document = make_document()
    heard: list[bool] = []
    document.subscribe(lambda: heard.append(document.read_only))
    document.set_read_only(True)
    document.set_read_only(True)
    document.set_read_only(False)
    assert heard == [True, False]


def test_undo_and_redo_do_nothing_while_read_only() -> None:
    from bazzite_scheduler.ui.model.document import RenameWorkflow

    document = WorkflowDocument(make_workflow(), Registry([]))
    document.apply(RenameWorkflow("One"))
    document.undo()
    document.set_read_only(True)
    document.redo()
    assert document.workflow.name != "One" and document.can_redo
    document.set_read_only(False)
    document.redo()
    document.set_read_only(True)
    document.undo()
    assert document.workflow.name == "One" and document.can_undo


def test_clear_history_drops_undo_and_redo() -> None:
    from bazzite_scheduler.ui.model.document import RenameWorkflow

    document = WorkflowDocument(make_workflow(), Registry([]))
    document.apply(RenameWorkflow("One"))
    document.end_merge()
    document.apply(RenameWorkflow("Two"))
    document.undo()
    assert document.can_redo
    document.clear_history()
    assert not document.can_undo and not document.can_redo
    assert document.workflow.name == "One"
