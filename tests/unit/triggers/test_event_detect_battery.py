"""Power thresholds are edge-triggered and keyed by current event settings."""

from dataclasses import replace
from pathlib import Path

from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.event_detect import (
    ArmState,
    Readings,
    needed_probes,
    step,
)
from bazzite_scheduler.triggers.power import PowerState

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")


def _read(level: int, *, on_ac: bool = False) -> Readings:
    return Readings(PowerState(True, on_ac, level))


def _levels(workflow: Workflow, *levels: int) -> list[int]:
    previous = None
    armed: ArmState = {}
    fired = []
    for level in levels:
        current = _read(level)
        occurrences, armed = step(previous, current, [workflow], armed)
        if occurrences:
            assert len(occurrences) == 1
            assert occurrences[0].variables == {"event_battery_level": str(level)}
            fired.append(level)
        previous = current
    return fired


def test_falling_battery_fires_on_the_boundary_once_per_crossing() -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    assert needed_probes([workflow]) == frozenset({"power"})
    assert _levels(workflow, 21, 20, 15, 10, 25, 19) == [20, 19]
    assert _levels(workflow, 22, 18) == [18]


def test_first_reading_past_threshold_only_arms_after_a_recovery() -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    assert _levels(workflow, 15, 10, 20, 19, 25, 18) == [18]


def test_edited_settings_do_not_fire_without_a_new_baseline() -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    previous = _read(21)
    _, armed = step(None, previous, [workflow], {})
    extra = dict(workflow.trigger.extra)
    extra["event"] = {
        **extra["event"],
        "events": [{"kind": "battery_below", "percent": 25}],
    }
    changed = replace(workflow, trigger=replace(workflow.trigger, extra=extra))

    occurrences, next_armed = step(previous, _read(19), [changed], armed)

    assert occurrences == []
    assert set(next_armed).isdisjoint(armed)


def test_simultaneous_edges_only_emit_first_but_disarm_both() -> None:
    workflow = WorkflowStore().load_path(FIXTURE)
    extra = dict(workflow.trigger.extra)
    extra["event"] = {
        **extra["event"],
        "events": [
            {"kind": "battery_below", "percent": 20},
            {"kind": "charger_disconnected"},
        ],
    }
    workflow = replace(workflow, trigger=replace(workflow.trigger, extra=extra))
    previous, current = _read(22, on_ac=True), _read(18)
    _, armed = step(None, previous, [workflow], {})
    [event], next_armed = step(previous, current, [workflow], armed)

    assert event.event_index == 0
    assert event.label == "Battery falls below 20%"
    assert step(current, _read(17), [workflow], next_armed)[0] == []
