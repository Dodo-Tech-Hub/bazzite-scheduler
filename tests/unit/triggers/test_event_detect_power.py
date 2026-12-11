"""Rising thresholds and charger state changes preserve the battery level."""

from bazzite_scheduler.triggers.event_detect import ArmState, Readings, step
from tests.unit.triggers.test_event_detect_battery import _levels, _read
from tests.unit.triggers.test_event_detect_changes import _workflow


def test_rising_threshold_fires_at_boundary_and_rearms_below() -> None:
    workflow = _workflow({"kind": "battery_above", "percent": 80})
    assert _levels(workflow, 78, 80, 83, 87, 76, 85) == [80, 85]


def test_charger_events_fire_each_time_the_power_source_changes() -> None:
    connected = _workflow({"kind": "charger_connected"})
    disconnected = _workflow({"kind": "charger_disconnected"})
    watching = [connected, disconnected]
    prev: Readings | None = None
    armed: ArmState = {}
    labels: list[tuple[str, str]] = []
    for reading in (_read(40), _read(41, on_ac=True), _read(42), _read(43, on_ac=True)):
        matches, armed = step(prev, reading, watching, armed)
        labels.extend(
            (match.label, match.variables["event_battery_level"]) for match in matches
        )
        prev = reading
    assert labels == [
        ("Charger connected", "41"),
        ("Charger disconnected", "42"),
        ("Charger connected", "43"),
    ]
