"""Notifications for desktop-started runs."""

from bazzite_scheduler.engine.events import RunStarted
from bazzite_scheduler.engine.model import ActionOutcome, Reason, RunRecord, RunResult
from bazzite_scheduler.engine.notifications import (
    Notification,
    NotificationAction,
    NotificationButton,
)
from bazzite_scheduler.storage.workflows import WorkflowLoadError, WorkflowNotFound


def running_notice(event: RunStarted) -> Notification:
    return Notification(
        id=f"running-{event.workflow_id}",
        title=f"{event.workflow_name} is running",
        body="",
        buttons=(NotificationButton("Stop", "app.stop-run", event.workflow_id),),
    )


def not_started_notice(
    ref: str, name: str | None, error: BaseException
) -> Notification:
    """For a run that ended without a record, so there are no details to show."""
    if isinstance(error, WorkflowNotFound):
        body = "The workflow no longer exists."
    elif isinstance(error, WorkflowLoadError):
        body = str(error)
    else:
        body = "The run could not be started or saved."
    return Notification(
        id=f"failed-{ref}", title=f"{name or 'Workflow'} failed", body=body
    )


def ended_notice(record: RunRecord) -> Notification | None:
    if record.result is RunResult.FAILED:
        target = f"{record.workflow_id}/{record.run_id}"
        failed_action = next(
            (
                action
                for action in record.actions
                if action.outcome is ActionOutcome.FAILED
            ),
            None,
        )
        body = record.message or "Open the run log for details."
        if failed_action is not None:
            body = f"{failed_action.name}: {failed_action.message or body}"
        return Notification(
            id=f"failed-{record.workflow_id}",
            title=f"{record.workflow_name} failed",
            body=body,
            default_action=NotificationAction("app.show-run", target),
            buttons=(NotificationButton("Show Details", "app.show-run", target),),
        )
    if record.result is RunResult.SKIPPED and record.reason is Reason.ALREADY_RUNNING:
        return Notification(
            id=f"skipped-{record.workflow_id}",
            title=f"{record.workflow_name} is already running.",
            body="",
        )
    return None
