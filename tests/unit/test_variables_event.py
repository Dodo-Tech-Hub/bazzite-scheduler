"""All event variables are reserved and start empty in a regular run."""

from datetime import UTC, datetime
from pathlib import Path

from bazzite_scheduler.engine.variables import BUILTINS, builtin_values


def test_event_builtins_default_to_empty(tmp_path: Path) -> None:
    event_names = {
        "event_name",
        "event_battery_level",
        "event_app_name",
        "event_game_name",
        "event_game_id",
        "event_drive_name",
        "event_device_name",
        "event_network_name",
    }
    values = builtin_values(datetime(2026, 12, 4, tzinfo=UTC), tmp_path, tmp_path)

    assert {name for name in BUILTINS if name.startswith("event_")} == event_names
    assert {name: values[name] for name in event_names} == dict.fromkeys(
        event_names, ""
    )


def test_event_on_computer_without_battery_leaves_battery_level_empty(
    tmp_path: Path,
) -> None:
    from bazzite_scheduler.triggers.event_detect import Readings, step
    from bazzite_scheduler.triggers.power import PowerState
    from tests.unit.triggers.test_event_detect_changes import _workflow

    app = "org.gnome.Calculator"
    workflow = _workflow(
        {"kind": "app_opened", "app_id": app, "app_name": "Calculator"}
    )
    power = PowerState(False, True, None)
    previous = Readings(power=power, apps=frozenset())
    current = Readings(power=power, apps=frozenset({app}))
    _, armed = step(None, previous, [workflow], {})
    occurrences, _ = step(previous, current, [workflow], armed)
    assert len(occurrences) == 1
    values = builtin_values(datetime(2026, 12, 4, tzinfo=UTC), tmp_path, tmp_path)
    values.update(occurrences[0].variables)
    assert values["event_app_name"] == "Calculator"
    assert values["event_battery_level"] == ""
