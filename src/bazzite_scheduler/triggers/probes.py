"""Read the sandbox-visible system facts used by event triggers."""

import json
import os
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.power import power_state

if TYPE_CHECKING:
    from bazzite_scheduler.triggers.event_model import DriveRef


@dataclass(frozen=True)
class Capabilities:
    has_battery: bool
    has_wifi: bool
    has_bluetooth: bool
    has_steam: bool
    idle_source: Literal["gnome", "kde", "none"]
    session: Literal["desktop", "gaming"]


def graphical_session_id() -> str | None:
    """Identify one activation of the graphical target across watcher restarts."""
    args = (
        "--user",
        "show",
        "graphical-session.target",
        "--property=InvocationID",
        "--value",
    )
    try:
        result = bridge.run(bridge.HostCommand("systemctl", args, timeout=5))
    except bridge.HostError:
        return None
    value = result.stdout.strip()
    if result.exit_status or not re.fullmatch(r"[0-9a-f]{32}", value):
        return None
    return value


def session_kind(
    env: Mapping[str, str] = os.environ,
) -> Literal["desktop", "gaming"]:
    desktops = env.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
    return "gaming" if "gamescope" in desktops else "desktop"


def idle_source(env: Mapping[str, str] = os.environ) -> Literal["gnome", "kde", "none"]:
    if session_kind(env) == "desktop":
        desktops = env.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
        if "gnome" in desktops:
            return "gnome"
        if "kde" in desktops:
            return "kde"
    return "none"


def capabilities(
    env: Mapping[str, str] = os.environ, root: Path = Path("/")
) -> Capabilities:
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
        idle_source=idle_source(env),
        session=session_kind(env),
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


APP_UNIT_ARGS = (
    "--user",
    "list-units",
    "--type=scope,service",
    "--state=active",
    "--plain",
    "--no-legend",
    "-o",
    "json",
    "app-*",
)
_APP_UNIT_NAME = re.compile(
    r"app-(?:(?:gnome|flatpak|glib|kde)-)?"
    r"(?P<app>(?:[A-Za-z0-9:_.]|\\x[0-9a-f]{2})+)"
    r"(?:-[0-9]+\.scope|@[^.\s]+\.service)"
)
_UNIT_ESCAPE = re.compile(rb"\\x([0-9a-f]{2})")


def _escape_app_id(app_id: str) -> bytes:
    return "".join(
        chr(byte)
        if (chr(byte).isascii() and chr(byte).isalnum())
        or chr(byte) in ":_"
        or (byte == ord(".") and index)
        else f"\\x{byte:02x}"
        for index, byte in enumerate(app_id.encode())
    ).encode("ascii")


def parse_app_units(result: bridge.HostResult) -> dict[str, list[str]]:
    """Group original unit names by their unescaped desktop application ID."""
    failure = "The running apps could not be listed."
    if result.exit_status:
        raise bridge.HostError(failure)
    try:
        rows = json.loads(result.stdout or "[]")
    except ValueError as error:
        raise bridge.HostError(failure) from error
    if not isinstance(rows, list):
        raise bridge.HostError(failure)

    apps: dict[str, list[str]] = {}
    for row in rows:
        unit = row.get("unit") if isinstance(row, dict) else None
        if (
            not isinstance(unit, str)
            or (match := _APP_UNIT_NAME.fullmatch(unit)) is None
        ):
            continue
        encoded = match["app"].encode("ascii")
        try:
            app_id = _UNIT_ESCAPE.sub(
                lambda escape: bytes.fromhex(escape[1].decode("ascii")), encoded
            ).decode("utf-8")
        except UnicodeDecodeError:
            continue
        if _escape_app_id(app_id) == encoded:
            apps.setdefault(app_id, []).append(unit)
    return apps


def running_apps() -> frozenset[str]:
    """List desktop IDs with active application scopes or services."""
    result = bridge.run(bridge.HostCommand("systemctl", APP_UNIT_ARGS, timeout=5))
    return frozenset(parse_app_units(result))


_IDLE_METHODS = {
    "gnome": (
        "org.gnome.Mutter.IdleMonitor",
        "/org/gnome/Mutter/IdleMonitor/Core",
        "org.gnome.Mutter.IdleMonitor.GetIdletime",
    ),
    "kde": (
        "org.freedesktop.ScreenSaver",
        "/ScreenSaver",
        "org.freedesktop.ScreenSaver.GetSessionIdleTime",
    ),
}
_IDLE_REPLY = re.compile(r"\(uint(?:32|64) ([0-9]{1,20}),\)")


def _session_call(destination: str, path: str, method: str, *args: str) -> str:
    command = bridge.HostCommand(
        "gdbus",
        (
            "call",
            "--session",
            "--dest",
            destination,
            "--object-path",
            path,
            "--method",
            method,
            *args,
        ),
        timeout=5,
    )
    result = bridge.run(command)
    if result.exit_status:
        raise bridge.HostError("The desktop idle service could not be reached.")
    return result.stdout.strip()


def idle_ms(source: str) -> int | None:
    method = _IDLE_METHODS.get(source)
    if method is None:
        return None
    try:
        reply = _IDLE_REPLY.fullmatch(_session_call(*method))
    except bridge.HostError:
        return None
    return int(reply[1]) if reply is not None else None


def idle_inhibited(source: str) -> bool | None:
    try:
        match source:
            case "gnome":
                reply = _session_call(
                    "org.gnome.SessionManager",
                    "/org/gnome/SessionManager",
                    "org.gnome.SessionManager.IsInhibited",
                    "8",
                )
            case "kde":
                reply = _session_call(
                    "org.freedesktop.PowerManagement.Inhibit",
                    "/org/freedesktop/PowerManagement/Inhibit",
                    "org.freedesktop.PowerManagement.Inhibit.HasInhibit",
                )
            case _:
                return None
    except bridge.HostError:
        return None
    return {"(true,)": True, "(false,)": False}.get(reply)


@dataclass(frozen=True)
class ClockPair:
    monotonic: float
    boottime: float


def read_clocks() -> ClockPair:
    monotonic = time.monotonic()
    boottime = (
        time.clock_gettime(time.CLOCK_BOOTTIME)
        if hasattr(time, "CLOCK_BOOTTIME")
        else monotonic
    )
    return ClockPair(monotonic, boottime)


def sleep_gap(previous: ClockPair, current: ClockPair) -> float:
    return max(
        0.0,
        (current.boottime - previous.boottime)
        - (current.monotonic - previous.monotonic),
    )


@dataclass(frozen=True)
class BluetoothDevice:
    address: str
    name: str
    paired: bool
    connected: bool


_DRIVE_UUID = re.compile(r"[A-Za-z0-9-]{1,64}")
_DEVICE_ADDRESS = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")


def mounted_drives(user: str, media: Path = Path("/run/media")) -> frozenset[Path]:
    if not user or Path(user).name != user or user in {".", ".."}:
        return frozenset()
    try:
        return frozenset(
            path for path in (media / user).iterdir() if os.path.ismount(path)
        )
    except FileNotFoundError:
        return frozenset()


def _json_query(program: str, *args: str) -> dict[str, Any]:
    result = bridge.run(bridge.HostCommand(program, args, timeout=5))
    if result.exit_status != 0:
        raise bridge.HostError(f"{program} returned exit status {result.exit_status}.")
    try:
        data = json.loads(result.stdout)
    except ValueError as error:
        raise bridge.HostError(f"Could not read the {program} reply.") from error
    if not isinstance(data, dict):
        raise bridge.HostError(f"Could not read the {program} reply.")
    return data


def drive_ids() -> dict[Path, DriveRef]:
    from bazzite_scheduler.triggers.event_model import DriveRef

    devices = _json_query("lsblk", "-J", "-o", "UUID,LABEL,MOUNTPOINTS").get(
        "blockdevices"
    )
    if not isinstance(devices, list):
        raise bridge.HostError("Could not read the lsblk device list.")
    pending = list(devices)
    drives: dict[Path, DriveRef] = {}
    while pending:
        entry = pending.pop()
        if not isinstance(entry, dict):
            continue
        children = entry.get("children")
        if isinstance(children, list):
            pending.extend(children)
        uuid, label, mounts = (
            entry.get("uuid"),
            entry.get("label"),
            entry.get("mountpoints"),
        )
        if (
            not isinstance(uuid, str)
            or not _DRIVE_UUID.fullmatch(uuid)
            or not isinstance(mounts, list)
        ):
            continue
        drive = DriveRef(uuid, label if isinstance(label, str) else "")
        for mount in mounts:
            if isinstance(mount, str) and Path(mount).is_absolute():
                drives[Path(mount)] = drive
    return drives


def _bluez_property(properties: dict[str, Any], name: str) -> object:
    variant = properties.get(name)
    return variant.get("data") if isinstance(variant, dict) else variant


def bluetooth_devices() -> list[BluetoothDevice]:
    data = _json_query(
        "busctl",
        "--system",
        "--json=short",
        "call",
        "org.bluez",
        "/",
        "org.freedesktop.DBus.ObjectManager",
        "GetManagedObjects",
    ).get("data")
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    if not isinstance(data, dict):
        raise bridge.HostError("Could not read the BlueZ managed objects.")
    interfaces = [value for value in data.values() if isinstance(value, dict)]
    if not any("org.bluez.Adapter1" in entry for entry in interfaces):
        return []
    devices = []
    for entry in interfaces:
        properties = entry.get("org.bluez.Device1")
        if not isinstance(properties, dict):
            continue
        address = _bluez_property(properties, "Address")
        if not isinstance(address, str) or not _DEVICE_ADDRESS.fullmatch(
            address.upper()
        ):
            continue
        name = _bluez_property(properties, "Name") or _bluez_property(
            properties, "Alias"
        )
        devices.append(
            BluetoothDevice(
                address.upper(),
                name if isinstance(name, str) and name else address.upper(),
                _bluez_property(properties, "Paired") is True,
                _bluez_property(properties, "Connected") is True,
            )
        )
    return devices
