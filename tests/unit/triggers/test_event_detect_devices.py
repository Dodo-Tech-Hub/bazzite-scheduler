"""Device edges carry the actual display name and mounted path."""

from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.triggers.event_detect import Readings, step
from bazzite_scheduler.triggers.event_model import DriveRef
from tests.unit.triggers.test_event_detect_changes import _workflow

MOUNT = Path("/run/media/test/Disk")
DRIVE = DriveRef("ABCD-1234", "Backup")
ADDRESS = "01:23:45:67:89:AB"


@pytest.mark.parametrize(
    ("event", "previous", "current", "variable", "value", "items"),
    [
        (
            {"kind": "storage_connected"},
            Readings(drives={}),
            Readings(drives={MOUNT: DRIVE}),
            "event_drive_name",
            "Backup",
            ItemList.of(Kind.FILE, [str(MOUNT)]),
        ),
        (
            {
                "kind": "storage_removed",
                "drive": {"uuid": DRIVE.uuid, "label": "Saved label"},
            },
            Readings(drives={MOUNT: DRIVE}),
            Readings(drives={}),
            "event_drive_name",
            "Backup",
            ItemList.empty(),
        ),
        (
            {"kind": "bluetooth_connected"},
            Readings(bt_connected={}),
            Readings(bt_connected={ADDRESS: "Controller"}),
            "event_device_name",
            "Controller",
            ItemList.empty(),
        ),
        (
            {
                "kind": "bluetooth_disconnected",
                "device": {"address": ADDRESS, "name": "Old name"},
            },
            Readings(bt_connected={ADDRESS: "Controller"}),
            Readings(bt_connected={}),
            "event_device_name",
            "Controller",
            ItemList.empty(),
        ),
    ],
)
def test_devices_fire_after_known_baseline(
    event: dict[str, Any],
    previous: Readings,
    current: Readings,
    variable: str,
    value: str,
    items: ItemList,
) -> None:
    workflow = _workflow(event)
    baseline, armed = step(None, previous, [workflow], {})
    assert not baseline
    [occurrence], _ = step(previous, current, [workflow], armed)
    assert occurrence.variables == {variable: value}
    assert occurrence.items == items


def test_unknown_device_reading_is_not_a_disconnection() -> None:
    workflow = _workflow({"kind": "bluetooth_disconnected"})
    previous = Readings(bt_connected={ADDRESS: "Controller"})
    _, armed = step(None, previous, [workflow], {})
    assert not step(previous, Readings(), [workflow], armed)[0]
