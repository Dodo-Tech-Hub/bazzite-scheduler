"""Read the sandbox-visible system facts used by event triggers."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.power import power_state


@dataclass(frozen=True)
class Capabilities:
    has_battery: bool
    has_wifi: bool
    has_bluetooth: bool
    has_steam: bool
    idle_source: Literal["gnome", "kde", "none"]
    session: Literal["desktop", "gaming"]


def session_kind(
    env: Mapping[str, str] = os.environ,
) -> Literal["desktop", "gaming"]:
    desktops = env.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
    return "gaming" if "gamescope" in desktops else "desktop"


def capabilities(
    env: Mapping[str, str] = os.environ, root: Path = Path("/")
) -> Capabilities:
    session = session_kind(env)
    idle_source: Literal["gnome", "kde", "none"] = "none"
    if session == "desktop":
        desktops = env.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
        if "gnome" in desktops:
            idle_source = "gnome"
        elif "kde" in desktops:
            idle_source = "kde"

    sys_class = root / "sys/class"
    home = env.get("HOME")
    steam = False
    if home and Path(home).is_absolute():
        home_dir = root / home.lstrip("/")
        steam = (home_dir / ".steam/steam").exists() or (
            home_dir / ".local/share/Steam"
        ).exists()

    return Capabilities(
        has_battery=power_state(sys_class / "power_supply").has_battery,
        has_wifi=any(path.is_dir() for path in (sys_class / "net").glob("*/wireless")),
        has_bluetooth=any((sys_class / "bluetooth").glob("hci*")),
        has_steam=steam,
        idle_source=idle_source,
        session=session,
    )


def default_route_interface(proc: Path = Path("/proc/net")) -> str | None:
    """Return the preferred default interface, using IPv4 first if both are present."""
    for filename in ("route", "ipv6_route"):
        routes = []
        try:
            lines = (proc / filename).read_text(encoding="ascii").splitlines()
        except OSError, UnicodeError:
            continue
        for line in lines:
            fields = line.split()
            if filename == "route":
                if (
                    len(fields) < 8
                    or fields[1] != "00000000"
                    or fields[7] != "00000000"
                ):
                    continue
                interface, flags, metric = fields[0], fields[3], fields[6]
                metric_base = 10
            else:
                if len(fields) != 10 or fields[0] != "0" * 32 or fields[1] != "00":
                    continue
                interface, flags, metric = fields[9], fields[8], fields[5]
                metric_base = 16
            try:
                bits = int(flags, 16)
                priority = int(metric, metric_base)
            except ValueError:
                continue
            if interface != "lo" and bits & 0x1 and not bits & 0x200 and priority >= 0:
                routes.append((priority, interface))
        if routes:
            return min(routes)[1]
    return None


def _nmcli(*args: str) -> str:
    command = bridge.HostCommand("nmcli", args, env={"LC_ALL": "C"}, timeout=5)
    result = bridge.run(command)
    if result.exit_status != 0:
        raise bridge.HostError(
            f"NetworkManager query failed with exit status {result.exit_status}."
        )
    return result.stdout


def _nmcli_fields(line: str) -> list[str]:
    """Split terse nmcli fields after honoring its colon and backslash escapes."""
    fields: list[str] = []
    field: list[str] = []
    chars = iter(line)
    for char in chars:
        if char == "\\":
            escaped = next(chars, "")
            if escaped not in {":", "\\"}:
                field.append("\\")
            field.append(escaped)
        elif char == ":":
            fields.append("".join(field))
            field.clear()
        else:
            field.append(char)
    fields.append("".join(field))
    return fields


def active_wifi_name() -> str | None:
    """Return the NetworkManager profile name for an active Wi-Fi connection."""
    output = _nmcli(
        "-t", "-e", "yes", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"
    )
    for line in output.split("\n"):
        match _nmcli_fields(line):
            case [name, "802-11-wireless", device] if (
                name and device and device != "--"
            ):
                return name
    return None


def known_wifi_networks() -> list[str]:
    """Return distinct saved Wi-Fi profile names for the picker."""
    output = _nmcli("-t", "-e", "yes", "-f", "NAME,TYPE", "connection", "show")
    names = set()
    for line in output.split("\n"):
        match _nmcli_fields(line):
            case [name, "802-11-wireless"] if name:
                names.add(name)
    return sorted(names, key=lambda name: (name.casefold(), name))


def is_metered(device: str) -> bool | None:
    """Return NetworkManager's metered classification, if known."""
    if not device or device.startswith("-"):
        return None
    output = _nmcli("-t", "-f", "GENERAL.METERED", "device", "show", device)
    for line in output.splitlines():
        key, _, value = line.partition(":")
        if key == "GENERAL.METERED":
            return {
                "yes": True,
                "yes (guessed)": True,
                "no": False,
                "no (guessed)": False,
            }.get(value.strip())
    return None
