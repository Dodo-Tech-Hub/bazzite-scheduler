"""The failure notification switch defaults on and respects an explicit Off."""

from bazzite_scheduler.engine.model import TriggerSettings, Trust, WorkflowType
from bazzite_scheduler.triggers.schedule import default_schedule
from bazzite_scheduler.ui.model.document import trigger_defaults
from bazzite_scheduler.ui.model.schedule_form import (
    NOTIFY_ON_FAILURE_LABEL,
    ScheduleFormResult,
    notify_on_failure_enabled,
)


def test_notification_switch_default_and_label() -> None:
    new = trigger_defaults(WorkflowType.SCHEDULED, Trust.TRUSTED)
    assert new.notify_on_failure is True
    assert notify_on_failure_enabled(new)
    assert notify_on_failure_enabled(TriggerSettings())
    assert NOTIFY_ON_FAILURE_LABEL == "Notify me when a run fails"


def test_explicitly_disabled_notifications_stay_off() -> None:
    stored = TriggerSettings(notify_on_failure=False)
    assert not notify_on_failure_enabled(stored)
    saved = ScheduleFormResult(saveable=default_schedule()).trigger_for_save(stored)
    assert saved is not None
    assert saved.notify_on_failure is False
