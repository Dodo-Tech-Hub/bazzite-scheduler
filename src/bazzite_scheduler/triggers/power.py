"""Read system battery and charger state from Linux power supplies."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PowerState:
    has_battery: bool
    on_ac: bool
    level: int | None


def _read(supply: Path, field: str) -> str:
    try:
        return (supply / field).read_text(encoding="ascii").strip()
    except OSError, UnicodeError:
        return ""


def power_state(root: Path = Path("/sys/class/power_supply")) -> PowerState:
    try:
        supplies = list(root.iterdir())
    except OSError:
        return PowerState(False, True, None)

    has_battery = False
    discharging = False
    charger_online = False
    levels: list[int] = []
    for supply in supplies:
        kind = _read(supply, "type")
        if kind == "Mains" or kind.startswith("USB"):
            charger_online |= _read(supply, "online") == "1"
        if kind != "Battery" or _read(supply, "scope") == "Device":
            continue
        has_battery = True
        discharging |= _read(supply, "status") == "Discharging"
        capacity = _read(supply, "capacity")
        if capacity.isdecimal() and len(capacity) <= 3 and int(capacity) <= 100:
            levels.append(int(capacity))

    level = round(sum(levels) / len(levels)) if levels else None
    return PowerState(has_battery, charger_online or not discharging, level)
