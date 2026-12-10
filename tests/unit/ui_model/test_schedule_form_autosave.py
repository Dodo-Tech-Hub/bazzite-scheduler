"""Persist a validated schedule without saving an invalid draft (004 S17)."""

from dataclasses import replace
from datetime import UTC, datetime, time, timedelta

import pytest

from bazzite_scheduler import triggers
from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.ui.model.document import (
    RenameWorkflow,
    SetTriggerSettings,
    WorkflowDocument,
    trigger_defaults,
)
from bazzite_scheduler.ui.model.schedule_form import check_draft, form_for_trigger
from tests.unit.builders import make_workflow

NOW = datetime(2026, 12, 10, tzinfo=UTC)


def test_autosave_keeps_invalid_draft_out_of_file_and_saves_other_edits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def analyze(
        expression: str, iterations: int, base: datetime | None = None
    ) -> systemd.CalendarResult:
        return systemd.CalendarResult(
            True, None, expression, (NOW + timedelta(hours=9),)
        )

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    store = WorkflowStore()
    workflow = make_workflow(
        type=WorkflowType.SCHEDULED,
        trigger=trigger_defaults(WorkflowType.SCHEDULED, Trust.TRUSTED),
    )
    store.save(workflow)
    document = WorkflowDocument(store.load(workflow.id), load_registry())
    stored_at_sync: list[tuple[str, Workflow]] = []

    def sync(workflow_id: str) -> None:
        saved = store.load(workflow_id)
        stored_at_sync.append((workflow_id, saved))
        triggers.sync_all([saved], only=workflow_id)

    synced: list[str | None] = []

    def reconcile(workflows: object, only: str | None = None) -> triggers.SyncReport:
        synced.append(only)
        return triggers.SyncReport()

    monkeypatch.setattr(triggers, "SYNCS", [reconcile])
    draft = replace(form_for_trigger(workflow.trigger), time=time(9))
    valid = check_draft(draft, NOW, True)
    updated = valid.trigger_for_save(document.workflow.trigger)
    assert updated is not None
    assert document.apply(SetTriggerSettings(updated))
    assert document.save(store, sync)
    assert synced == [workflow.id]
    assert stored_at_sync[0][1].trigger == updated

    invalid = check_draft(replace(draft, time=None), NOW, True)
    assert invalid.error == "Pick a time."
    assert invalid.trigger_for_save(updated) is None
    assert document.save(store, sync)
    assert synced == [workflow.id]

    assert document.apply(RenameWorkflow("Back up saves"))
    assert document.save(store, sync)
    assert synced == [workflow.id, workflow.id]
    assert stored_at_sync[1][1].name == "Back up saves"
    assert stored_at_sync[1][1].trigger == updated
    assert invalid.error == "Pick a time."
