"""The Scheduled tile uses the same defaults as conversion and creation."""

from bazzite_scheduler.engine.model import Trust, WorkflowType
from bazzite_scheduler.ui.model.document import trigger_defaults
from bazzite_scheduler.ui.types import SCHEDULED, support_for, type_status
from tests.unit.builders import make_workflow


def test_scheduled_tile_exposes_header_and_summary() -> None:
    workflow = make_workflow(
        type=WorkflowType.SCHEDULED,
        trigger=trigger_defaults(WorkflowType.SCHEDULED, Trust.TRUSTED),
    )
    assert support_for(workflow.type) is SCHEDULED
    assert SCHEDULED.title == "Scheduled"
    assert SCHEDULED.header is not None
    assert type_status(workflow) == "Every day at 08:00"
