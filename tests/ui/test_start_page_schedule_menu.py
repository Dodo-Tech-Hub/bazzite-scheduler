"""Schedule row menu pauses and resumes without dropping schedule settings."""

from typing import Any

import pytest

from tests.ui.support import require_gtk

pytestmark = pytest.mark.ui
require_gtk()

from bazzite_scheduler.engine.model import TriggerSettings, Workflow, WorkflowType
from bazzite_scheduler.triggers import schedule, unit_sync
from tests.unit.builders import make_workflow


def test_pause_and_resume_schedule_from_workflow_row(
    monkeypatch: pytest.MonkeyPatch, make_app: Any, store: Any, wait_idle: Any
) -> None:
    from bazzite_scheduler import triggers

    stored = schedule.serialize_schedule(schedule.default_schedule())
    workflow = make_workflow(
        type=WorkflowType.SCHEDULED,
        trigger=TriggerSettings(enabled=True, schedule=stored),
    )
    store.save(workflow)
    calls: list[tuple[str | None, bool | None]] = []

    def sync(workflows: list[Workflow], only: str | None = None) -> list[Any]:
        calls.append((only, workflows[0].trigger.enabled))
        return []

    monkeypatch.setattr(triggers, "sync_all", sync)
    monkeypatch.setattr(unit_sync, "status", lambda _: ([], []))
    app = make_app()
    app.activate()
    window = app.window
    assert window is not None
    try:
        app.syncer.wait()
        assert wait_idle(lambda: window.start_page.row_for(workflow.id) is not None)

        for label, enabled in (("Pause Schedule", False), ("Resume Schedule", True)):
            row = window.start_page.row_for(workflow.id)
            menu = row.menu_button.get_menu_model()
            actions = {
                menu.get_item_attribute_value(
                    index, "action"
                ).get_string(): menu.get_item_attribute_value(
                    index, "label"
                ).get_string()
                for index in range(menu.get_n_items())
            }
            assert actions["row.edit-schedule"] == "Edit Schedule"
            assert actions["row.toggle-schedule"] == label
            row.activate_row("toggle-schedule")
            app.syncer.wait()
            assert calls[-1] == (workflow.id, enabled)
            wait_idle()
            saved = store.load(workflow.id)
            assert saved.trigger.enabled is enabled
            assert saved.trigger.schedule == stored
    finally:
        app.syncer.wait()
        window.destroy()
