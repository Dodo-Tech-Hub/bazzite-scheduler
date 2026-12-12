"""Set and connection changes trigger only after a known baseline."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine.model import ItemList, Kind, Workflow
from bazzite_scheduler.storage.workflows import WorkflowStore
from bazzite_scheduler.triggers.event_detect import Readings, needed_probes, step

FIXTURE = Path("tests/fixtures/workflows/v1/event_battery.json")
APP = "org.gnome.Calculator"


def _workflow(event: dict[str, Any]) -> Workflow:
    workflow = WorkflowStore().load_path(FIXTURE)
    extra = dict(workflow.trigger.extra)
    extra["event"] = {**extra["event"], "events": [event]}
    return replace(workflow, trigger=replace(workflow.trigger, extra=extra))


@pytest.mark.parametrize(
    ("event", "before", "after", "variables", "item"),
    [
        (
            {"kind": "app_opened", "app_id": APP, "app_name": "Calculator"},
            {"apps": frozenset()},
            {"apps": frozenset({APP})},
            {"event_app_name": "Calculator"},
            "Calculator",
        ),
        (
            {"kind": "app_closed", "app_id": APP, "app_name": "Calculator"},
            {"apps": frozenset({APP})},
            {"apps": frozenset()},
            {"event_app_name": "Calculator"},
            None,
        ),
        (
            {"kind": "game_started"},
            {"game_id": "1"},
            {"game_id": "2", "game_name": "Second"},
            {"event_game_id": "2", "event_game_name": "Second"},
            "Second",
        ),
        (
            {"kind": "game_closed", "game_id": "1", "game_name": "First"},
            {"game_id": "1", "game_name": "First"},
            {"game_id": "2"},
            {"event_game_id": "1", "event_game_name": "First"},
            None,
        ),
        (
            {"kind": "network_connected"},
            {"route_up": False},
            {"route_up": True, "wifi_name": "Home"},
            {"event_network_name": "Home"},
            None,
        ),
        (
            {"kind": "network_disconnected"},
            {"route_up": True},
            {"route_up": False},
            {},
            None,
        ),
        (
            {"kind": "wifi_joined", "network": "Home"},
            {"wifi_name": "Office"},
            {"wifi_name": "Home"},
            {"event_network_name": "Home"},
            None,
        ),
        (
            {"kind": "wifi_left"},
            {"wifi_name": "Home"},
            {"wifi_name": "Office"},
            {"event_network_name": "Home"},
            None,
        ),
    ],
)
def test_change_fires_once_and_preserves_the_associated_values(
    event: dict[str, Any],
    before: dict[str, Any],
    after: dict[str, Any],
    variables: dict[str, str],
    item: str | None,
) -> None:
    workflow = _workflow(event)
    first, second = Readings(**before), Readings(**after)
    assert needed_probes([workflow])
    missing, armed = step(None, first, [workflow], {})
    assert missing == []
    [occurrence], armed = step(first, second, [workflow], armed)
    assert occurrence.variables == variables
    assert occurrence.items == (
        ItemList.of(Kind.TEXT, [item]) if item else ItemList.empty()
    )
    assert step(second, second, [workflow], armed)[0] == []


def test_a_failed_probe_does_not_simulate_a_disconnect() -> None:
    workflow = _workflow({"kind": "wifi_left"})
    up = Readings(wifi_name="Home")
    missing = Readings()
    _, armed = step(None, up, [workflow], {})
    assert step(up, missing, [workflow], armed)[0] == []
    assert step(missing, Readings(wifi_name=""), [workflow], armed)[0] == []


def test_newly_enabled_event_does_not_inherit_a_prior_edge() -> None:
    workflow = _workflow({"kind": "network_connected"})
    assert (
        step(Readings(route_up=False), Readings(route_up=True), [workflow], {})[0] == []
    )
