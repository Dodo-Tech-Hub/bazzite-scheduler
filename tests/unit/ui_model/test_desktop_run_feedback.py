from dataclasses import replace

from bazzite_scheduler.engine.events import ActionFinished, ActionStarted, RunStarted
from bazzite_scheduler.engine.model import NO_ITEMS, Reason, RunResult, Trigger
from bazzite_scheduler.ui.model.desktop_notifications import (
    ended_notice,
    running_notice,
)
from bazzite_scheduler.ui.model.desktop_progress import DesktopProgress
from tests.unit.builders import START, make_record, make_workflow


def test_desktop_notifications_have_stable_targets() -> None:
    workflow = make_workflow()
    start = RunStarted("run", START, workflow.id, workflow.name, Trigger.APPLICATION, 2)
    running = running_notice(start)
    assert running.id == f"running-{workflow.id}"
    assert [(button.action, button.target) for button in running.buttons] == [
        ("app.stop-run", workflow.id)
    ]
    failed = make_record(
        workflow.id,
        result=RunResult.FAILED,
        reason=Reason.NOTHING_SELECTED,
        message="Nothing was selected.",
    )
    notice = ended_notice(failed)
    assert notice is not None and notice.id == f"failed-{workflow.id}"
    assert notice.body == "Nothing was selected."
    assert notice.default_action is not None
    assert notice.default_action.target == f"{workflow.id}/{failed.run_id}"
    assert notice.buttons[0].action == "app.show-run"
    skipped = ended_notice(
        replace(failed, result=RunResult.SKIPPED, reason=Reason.ALREADY_RUNNING)
    )
    assert skipped is not None and skipped.id == f"skipped-{workflow.id}"
    assert skipped.buttons == () and skipped.default_action is None
    assert ended_notice(replace(failed, result=RunResult.SUCCEEDED)) is None


def test_progress_ignores_child_runs_and_keeps_a_failure_message() -> None:
    progress = DesktopProgress("root", 2)
    progress.observe(ActionStarted("root", START, 0, "action", "Resize", 1))
    assert progress.current == "Resize"
    progress.observe(ActionFinished("child", START, 0, 20, NO_ITEMS))
    assert progress.completed == 0
    progress.observe(ActionFinished("root", START, 0, 20, NO_ITEMS))
    assert progress.text == "1 of 2 actions"
    assert progress.fraction == 0.5
    record = make_record(
        make_workflow().id, result=RunResult.FAILED, message="Cannot resize."
    )
    assert progress.finish(record)
    assert progress.current == "Cannot resize."
    assert not progress.finish(replace(record, result=RunResult.SUCCEEDED))
