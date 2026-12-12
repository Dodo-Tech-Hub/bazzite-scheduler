"""Presentation of a Folder Action's watch status."""

from bazzite_scheduler.engine.model import Trust, Workflow
from bazzite_scheduler.triggers.folder import check_folder, is_available, stored_folder
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus


def state_text(workflow: Workflow, status: WorkflowStatus | None) -> str:
    if workflow.trust is Trust.UNTRUSTED:
        return "Off until reviewed"
    trigger = workflow.trigger
    if trigger.folder is None:
        return "Choose a folder"
    folder = stored_folder(workflow).path
    if problem := check_folder(folder):
        return problem
    if not trigger.enabled and not folder.is_dir():
        return f"Folder not found: {folder}"
    if status is not None:
        if status.state is ScheduleState.NEEDS_REPAIR:
            return "Needs repair"
        if status.state is ScheduleState.RUNNING:
            return "Running"
    if not trigger.enabled:
        if status is not None and status.reason == "it kept triggering itself":
            return "Paused: it kept triggering itself"
        return "Paused"
    if (
        status is not None and status.state is ScheduleState.NOT_AVAILABLE
    ) or not is_available(folder):
        return f"Folder not available: {folder}"
    return f"Watching {folder.name or folder}"
