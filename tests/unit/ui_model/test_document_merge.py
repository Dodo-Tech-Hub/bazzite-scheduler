"""Research R21 of 001: after an outside write, `trust` and `trigger.enabled` come from disk unless the user changed them."""

from dataclasses import replace

from bazzite_scheduler.engine.model import TriggerSettings, Trust
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.ui.model.document import RenameWorkflow, WorkflowDocument
from tests.unit.builders import make_workflow


def make_document() -> WorkflowDocument:
    workflow = make_workflow(
        trust=Trust.UNTRUSTED, trigger=TriggerSettings(enabled=False)
    )
    return WorkflowDocument(workflow, Registry([]))


def test_unchanged_values_are_taken_from_disk() -> None:
    document = make_document()
    disk = replace(
        document.saved,
        trust=Trust.TRUSTED,
        trigger=TriggerSettings(enabled=True),
        modified="2026-12-08T12:00:00.000+01:00",
    )
    document.merge_external(disk)
    assert document.workflow.trust is Trust.TRUSTED
    assert document.workflow.trigger.enabled is True
    assert document.saved.trust is Trust.TRUSTED
    assert document.saved.trigger.enabled is True
    assert document.saved_modified == "2026-12-08T12:00:00.000+01:00"
    assert not document.dirty


def test_the_users_changed_value_wins() -> None:
    document = make_document()
    document.apply(RenameWorkflow("Mine"))
    document.workflow = replace(
        document.workflow, trust=Trust.TRUSTED, trigger=TriggerSettings(enabled=True)
    )
    disk = replace(
        document.saved,
        trust=Trust.UNTRUSTED,
        trigger=TriggerSettings(enabled=False),
        modified="2026-12-08T12:00:00.000+01:00",
    )
    document.merge_external(disk)
    assert document.workflow.trust is Trust.TRUSTED
    assert document.workflow.trigger.enabled is True
    assert document.workflow.name == "Mine"
    assert document.dirty


def test_other_fields_on_disk_are_ignored() -> None:
    document = make_document()
    disk = replace(
        document.saved, name="Changed outside", modified="2026-12-08T12:00:00.000+01:00"
    )
    document.merge_external(disk)
    assert document.workflow.name == document.saved.name != "Changed outside"
    assert document.saved_modified == "2026-12-08T12:00:00.000+01:00"


def test_merged_values_reach_the_undo_history() -> None:
    document = make_document()
    document.apply(RenameWorkflow("A"))
    disk = replace(
        document.saved,
        trust=Trust.TRUSTED,
        modified="2026-12-08T12:00:00.000+01:00",
    )
    document.merge_external(disk)
    document.undo()
    assert (
        document.workflow.trust is Trust.TRUSTED
    )  # undo must not write the old trust back


def test_only_the_trigger_enabled_flag_is_merged() -> None:
    document = make_document()
    disk = replace(
        document.saved,
        trigger=TriggerSettings(enabled=True, notify_on_failure=True),
        modified="2026-12-08T12:00:00.000+01:00",
    )
    document.merge_external(disk)
    assert document.workflow.trigger.enabled is True
    assert document.workflow.trigger.notify_on_failure is None
