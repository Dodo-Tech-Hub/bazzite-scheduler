"""Idle edges fire once and can respect or ignore desktop inhibitors."""

from dataclasses import replace
from pathlib import Path

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.event_detect import ArmState, Readings, step

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")


def _workflow(kind: str, *, ignore_inhibitors: bool = False) -> Workflow:
    workflow = WorkflowStore().load_path(FIXTURE)
    event = {"kind": kind, "minutes": 1}
    if ignore_inhibitors:
        event["ignore_inhibitors"] = True
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "events": [event]}
    return replace(workflow, trigger=replace(workflow.trigger, extra=extra))


def _fired(workflow: Workflow, *samples: tuple[int | None, bool]) -> list[int]:
    previous = None
    armed: ArmState = {}
    fired = []
    for index, (idle_ms, inhibited) in enumerate(samples):
        current = Readings(idle_ms=idle_ms, inhibited=inhibited)
        events, armed = step(previous, current, [workflow], armed)
        if events:
            [event] = events
            assert not event.variables
            assert not event.items.values
            fired.append(index)
        previous = current
    return fired


def test_idle_crossing_fires_once_until_activity_rearms_it() -> None:
    workflow = _workflow("idle")
    assert _fired(
        workflow,
        (59_000, False),
        (60_000, False),
        (90_000, False),
        (100, False),
        (65_000, False),
    ) == [1, 4]
    assert _fired(workflow, (60_000, False), (65_000, False)) == []


def test_inhibitors_block_unless_the_event_ignores_them() -> None:
    samples = ((100, False), (61_000, True), (62_000, True), (63_000, False))
    assert _fired(_workflow("idle"), *samples) == [3]
    assert _fired(_workflow("idle", ignore_inhibitors=True), *samples) == [1]


def test_back_from_idle_requires_input_after_a_qualifying_idle_period() -> None:
    workflow = _workflow("back_from_idle")
    assert _fired(
        workflow,
        (5_000, False),
        (50_000, False),
        (10, False),
        (60_000, False),
        (70_000, True),
        (80_000, False),
        (50, False),
        (150, False),
    ) == [6]
    assert _fired(workflow, (60_000, False), (None, False), (100, False)) == []
