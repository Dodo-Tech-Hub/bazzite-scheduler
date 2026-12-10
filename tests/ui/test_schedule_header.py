"""Schedule edits reach the document only after the current draft validates."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.actions import load_registry
from bazzite_scheduler.engine.model import TriggerSettings, Workflow, WorkflowType
from bazzite_scheduler.triggers import systemd
from bazzite_scheduler.triggers.schedule import default_schedule, serialize_schedule
from bazzite_scheduler.ui.model.document import WorkflowDocument
from bazzite_scheduler.ui.schedule_header import ScheduleHeader
from bazzite_scheduler.ui.types import EditorContext


def test_schedule_header_updates_only_for_valid_draft(
    monkeypatch: pytest.MonkeyPatch,
    wait_idle: Callable[..., bool],
    find: Callable[[Any, str], Any],
) -> None:
    from gi.repository import Gdk, Gtk

    if Gdk.Display.get_default() is None:
        pytest.skip("GTK needs a display")

    def analyze(expression: str, _: int, base: datetime) -> systemd.CalendarResult:
        return systemd.CalendarResult(
            True, None, expression, (base + timedelta(days=1),)
        )

    monkeypatch.setattr(systemd, "analyze_calendar", analyze)
    stored = serialize_schedule(default_schedule())
    workflow = Workflow(
        "c3d4e5f6-0004-4000-8000-000000000001",
        "Schedule",
        type=WorkflowType.SCHEDULED,
        trigger=TriggerSettings(enabled=True, notify_on_failure=True, schedule=stored),
    )
    registry = load_registry()
    document = WorkflowDocument(workflow, registry)
    header = ScheduleHeader(EditorContext(document, registry, document.apply))
    window = Gtk.Window(child=header)
    window.present()
    try:
        header.expand()
        entry = find(header, "schedule-time")
        assert entry is not None
        assert find(header, "schedule-enabled").get_title() == "Run on schedule"
        entry.set_text("bad")
        assert wait_idle(
            lambda: find(header, "schedule-validity").get_text() == "Pick a time."
        )
        assert document.workflow.trigger.schedule == stored
        assert not document.dirty
        entry.set_text("18:30")
        assert wait_idle(lambda: document.workflow.trigger.schedule != stored)
        assert document.workflow.trigger.schedule is not None
        assert document.workflow.trigger.schedule["time"] == "18:30"
        assert "Upcoming runs" in find(header, "schedule-preview").get_text()
        find(header, "schedule-enabled").set_active(False)
        assert document.workflow.trigger.enabled is False
    finally:
        header.close()
        window.destroy()
