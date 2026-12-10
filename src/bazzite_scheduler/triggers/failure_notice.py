"""Send scheduled-run failure notifications through the app (004 research S15)."""

import sys

from bazzite_scheduler.engine.model import (
    ActionOutcome,
    Reason,
    RunRecord,
    RunResult,
    Workflow,
)
from bazzite_scheduler.engine.notifications import (
    Notification,
    NotificationAction,
    command,
)
from bazzite_scheduler.host import bridge


def _body(record: RunRecord) -> str | None:
    if record.result is RunResult.SKIPPED and record.reason is Reason.LOOP_GUARD:
        return "Paused: it kept triggering itself."
    if record.result is not RunResult.FAILED:
        return None
    if record.reason is Reason.NEEDS_REVIEW:
        return "Review this workflow before it runs on a schedule."
    if record.reason is Reason.TIMED_OUT:
        return f"It took longer than {record.timeout_seconds} seconds and was stopped."
    failed = next(
        (a for a in record.actions if a.outcome is ActionOutcome.FAILED), None
    )
    if failed is not None:
        return f'Action {failed.index + 1} "{failed.name}" failed.'
    return "Open the run log for details."


def send_run_failed(workflow: Workflow, record: RunRecord) -> bool:
    body = _body(record)
    if body is None:
        return False
    notification = Notification(
        id=f"failed-{workflow.id}",
        title=f'"{workflow.name}" failed',
        body=body,
        default_action=NotificationAction(
            "app.show-run", f"{workflow.id}/{record.run_id}"
        ),
    )
    try:
        if bridge.run(command(notification)).exit_status == 0:
            return True
    except bridge.HostError:
        pass
    sys.stderr.write("bazzite-scheduler: Could not send the run notification.\n")
    return False
