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
