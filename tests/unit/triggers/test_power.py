"""Power reads use the same sysfs rules for conditions and events."""

from pathlib import Path

import pytest

from bazzite_scheduler.triggers.power import PowerState, power_state

SYSFS = Path(__file__).resolve().parents[2] / "fixtures" / "sysfs"


@pytest.mark.parametrize(
    ("tree", "expected"),
    [
        ("desktop", PowerState(False, True, None)),
        ("laptop_ac", PowerState(True, True, 80)),
        ("laptop_discharging", PowerState(True, False, 21)),
        ("handheld", PowerState(True, False, 50)),
        ("gamepad", PowerState(False, True, None)),
        ("wireless", PowerState(False, True, None)),
    ],
)
def test_power_state(tree: str, expected: PowerState) -> None:
    assert power_state(SYSFS / tree / "class" / "power_supply") == expected


def test_online_usb_takes_precedence_over_discharging_battery(tmp_path: Path) -> None:
    battery = tmp_path / "BAT0"
    charger = tmp_path / "USB"
    battery.mkdir()
    charger.mkdir()
    (battery / "type").write_text("Battery\n")
    (battery / "status").write_text("Discharging\n")
    (charger / "type").write_text("USB_C\n")
    (charger / "online").write_text("1\n")

    assert power_state(tmp_path) == PowerState(True, True, None)
