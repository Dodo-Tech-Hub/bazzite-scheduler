"""Event checks recognize structural, semantic, and capability problems."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine.checks import IssueCode
from bazzite_scheduler.engine.model import Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers import TYPE_RULES
from bazzite_scheduler.triggers.event_model import check
from bazzite_scheduler.triggers.probes import Capabilities

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "workflows" / "v1"
ALL = Capabilities(True, True, True, True, "gnome", "desktop")
NONE = Capabilities(False, False, False, False, "none", "gaming")
PLUGGED_IN = {"kind": "plugged_in"}


def _workflow() -> Workflow:
    return WorkflowStore().load_path(FIXTURES / "event_battery.json")


def _with_settings(
    *, events: list[dict[str, Any]], conditions: list[dict[str, Any]] | None = None
) -> Workflow:
    workflow = _workflow()
    extra = dict(workflow.trigger.extra)
    extra["event"] = {"events": events, "if_running": "skip", "cooldown_minutes": 0}
    if conditions is not None:
        extra["conditions"] = conditions
    return replace(workflow, trigger=replace(workflow.trigger, extra=extra))


def test_missing_event_is_editable_but_blocks_running() -> None:
    workflow = WorkflowStore().load_path(FIXTURES / "event_empty_trigger.json")
    [issue] = check(workflow, ALL)
    assert issue.code is IssueCode.MISSING_EVENT
    assert issue.blocks_run
    assert TYPE_RULES[workflow.type].check(workflow, datetime.now(UTC)) == [issue]


@pytest.mark.parametrize(
    "events",
    [
        [{"kind": "battery_below", "percent": 21}],
        [{"kind": "battery_below"}],
        [{"kind": "idle", "minutes": 3}],
        [{"kind": "app_opened", "app_id": "a b", "app_name": "App"}],
        [{"kind": "game_started", "game_id": "-5", "game_name": "Game"}],
        [{"kind": "game_started", "game_id": "5"}],
        [{"kind": "wifi_joined", "network": "test\nnetwork"}],
        [{"kind": "storage_connected", "drive": {"uuid": "x/y", "label": "Disk"}}],
        [
            {
                "kind": "bluetooth_connected",
                "device": {"address": "invalid", "name": "Device"},
            }
        ],
        [{"kind": "wake", "percent": 20}],
        [{"kind": "wake"}] * 11,
    ],
)
def test_bad_event_fields(events: list[dict[str, Any]]) -> None:
    [issue] = check(_with_settings(events=events), ALL)
    assert issue.code is IssueCode.BAD_EVENT


@pytest.mark.parametrize(
    "conditions",
    [
        [{"kind": "battery_below", "percent": 23}],
        [{"kind": "weekdays", "days": []}],
        [{"kind": "weekdays", "days": ["mon", "mon"]}],
        [{"kind": "time_between", "start": "09:00", "end": "09:00"}],
        [PLUGGED_IN] * 11,
    ],
)
def test_bad_condition_fields(conditions: list[dict[str, Any]]) -> None:
    [issue] = check(
        _with_settings(events=[{"kind": "wake"}], conditions=conditions), ALL
    )
    assert issue.code is IssueCode.BAD_CONDITIONS


def test_only_events_requiring_missing_capabilities_block_the_workflow() -> None:
    battery = {"kind": "battery_below", "percent": 20}
    [issue] = check(_with_settings(events=[battery, {"kind": "wifi_joined"}]), NONE)
    assert issue.code is IssueCode.NO_WORKING_EVENT
    assert check(_with_settings(events=[battery, {"kind": "wake"}]), NONE) == []


def test_every_valid_fixture_kind_is_accepted() -> None:
    for name in ("event_all_kinds", "event_all_kinds_2"):
        workflow = WorkflowStore().load_path(FIXTURES / f"{name}.json")
        assert check(workflow, ALL) == []


def test_invalid_semantic_fixtures_load_for_repair() -> None:
    for name, code in (
        ("invalid_event_unused_field", IssueCode.BAD_EVENT),
        ("invalid_event_equal_times", IssueCode.BAD_CONDITIONS),
    ):
        path = FIXTURES / "invalid" / f"{name}.json"
        [issue] = check(WorkflowStore().load_path(path), ALL)
        assert issue.code is code
