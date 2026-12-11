"""Removable media and Bluetooth probes use simulated host replies."""

import json
from pathlib import Path

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_model import DriveRef
from tests.unit.triggers.fakes import FakeBridge

DRIVES = ("lsblk", "-J", "-o", "UUID,LABEL,MOUNTPOINTS")
DEVICES = (
    "busctl",
    "--system",
    "--json=short",
    "call",
    "org.bluez",
    "/",
    "org.freedesktop.DBus.ObjectManager",
    "GetManagedObjects",
)


def test_only_real_mounts_are_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = tmp_path / "test"
    mounted = user / "Flash Drive"
    mounted.mkdir(parents=True)
    (user / "ordinary folder").mkdir()
    monkeypatch.setattr("os.path.ismount", lambda path: path == mounted)
    assert probes.mounted_drives("test", tmp_path) == frozenset({mounted})
    assert not probes.mounted_drives("missing", tmp_path)


def test_lsblk_nested_partitions_yield_all_mount_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = {
        "blockdevices": [
            {
                "uuid": None,
                "children": [
                    {
                        "uuid": "ABCD-1234",
                        "label": "Backup",
                        "mountpoints": ["/run/media/test/Drive", None],
                    },
                    {"uuid": "bad/uuid", "label": "Bad", "mountpoints": ["/bad"]},
                ],
            },
        ]
    }
    monkeypatch.setattr(
        bridge,
        "run",
        FakeBridge({DRIVES: bridge.HostResult(0, json.dumps(output), "")}),
    )
    assert probes.drive_ids() == {
        Path("/run/media/test/Drive"): DriveRef("ABCD-1234", "Backup")
    }


@pytest.mark.parametrize("has_adapter", [False, True])
def test_bluez_devices_use_name_or_alias(
    monkeypatch: pytest.MonkeyPatch,
    has_adapter: bool,
) -> None:
    objects = {
        "/org/bluez/hci0/dev_01": {
            "org.bluez.Device1": {
                "Address": {"type": "s", "data": "01:23:45:67:89:ab"},
                "Alias": {"type": "s", "data": "Keyboard"},
                "Paired": {"type": "b", "data": True},
                "Connected": {"type": "b", "data": False},
            }
        },
    }
    if has_adapter:
        objects["/org/bluez/hci0"] = {"org.bluez.Adapter1": {}}
    output = json.dumps({"type": "a{oa{sa{sv}}}", "data": [objects]})
    monkeypatch.setattr(
        bridge, "run", FakeBridge({DEVICES: bridge.HostResult(0, output, "")})
    )

    assert probes.bluetooth_devices() == (
        [probes.BluetoothDevice("01:23:45:67:89:AB", "Keyboard", True, False)]
        if has_adapter
        else []
    )


def test_watcher_only_queries_drive_identity_for_new_mounts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from bazzite_scheduler.triggers import event_watch

    now = datetime(2026, 12, 11, tzinfo=UTC)
    mount = Path("/run/media/test/Backup")
    drive = DriveRef("ABCD-1234", "Backup")
    mounts: frozenset[Path] = frozenset()
    calls: list[str] = []

    def list_ids() -> dict[Path, DriveRef]:
        calls.append("lsblk")
        return {mount: drive}

    def list_devices() -> list[probes.BluetoothDevice]:
        calls.append("busctl")
        return [
            probes.BluetoothDevice("01:23:45:67:89:AB", "Keyboard", True, True),
            probes.BluetoothDevice("01:23:45:67:89:AC", "Mouse", True, False),
        ]

    monkeypatch.setattr(probes, "mounted_drives", lambda _: mounts)
    monkeypatch.setattr(probes, "drive_ids", list_ids)
    monkeypatch.setattr(probes, "bluetooth_devices", list_devices)
    system = event_watch._ReadSystem()
    drives = frozenset({"drives"})
    both = frozenset({"drives", "bluetooth"})
    assert system.read(drives, now).drives == {}
    assert calls == []
    mounts = frozenset({mount})
    reading = system.read(both, now)
    assert reading.drives == {mount: drive}
    assert reading.bt_connected == {"01:23:45:67:89:AB": "Keyboard"}
    assert system.read(drives, now).drives == {mount: drive}
    mounts = frozenset()
    assert system.read(drives, now).drives == {}
    assert reading.drives == {mount: drive}
    assert calls == ["lsblk", "busctl"]
