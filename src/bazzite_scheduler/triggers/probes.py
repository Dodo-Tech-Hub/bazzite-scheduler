"""Read the sandbox-visible system facts used by event triggers."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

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
