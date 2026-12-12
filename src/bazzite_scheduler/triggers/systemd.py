"""Read schedule state and manage user units through the host bridge."""

import json
import re
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from bazzite_scheduler.host import bridge
from bazzite_scheduler.storage.owned_files import WATCHER_UNIT

_SHOW_PROPERTIES = "Id,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,Result"
_ELAPSE = re.compile(r"Next elapse|Iteration #[0-9]+")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class CalendarResult:
    valid: bool
    reason: str | None
    normalized: str | None
    next_times: tuple[datetime, ...]


@dataclass(frozen=True)
class TimerInfo:
    next: datetime | None
    last: datetime | None


class SystemdError(bridge.HostError):
    def __init__(self, command: bridge.HostCommand, stderr_last_line: str) -> None:
        self.command = command
        self.stderr_last_line = stderr_last_line
        super().__init__(stderr_last_line or f"{command.program} returned an error.")


def parse_analyze_calendar(result: bridge.HostResult) -> CalendarResult:
    if result.exit_status:
        hint = next(
            (line for line in result.stderr.splitlines() if line.startswith("Hint:")),
            "systemd cannot read this expression",
        )
        return CalendarResult(False, hint, None, ())

    normalized = None
    elapses: list[str] = []
    for line in result.stdout.splitlines():
        label, _, value = line.strip().partition(": ")
        if label == "Normalized form":
            normalized = value
        elif _ELAPSE.fullmatch(label) and value != "never":
            elapses.append(value)
        elif label == "(in UTC)" and elapses:
            elapses[-1] = value

    times = []
    for elapse in elapses:
        _, date, time, _ = elapse.split(maxsplit=3)
        times.append(datetime.fromisoformat(f"{date}T{time}").replace(tzinfo=UTC))
    return CalendarResult(True, None, normalized, tuple(times))


def _timer_timestamp(value: int | None) -> datetime | None:
    return _EPOCH + timedelta(microseconds=value) if value else None


def parse_list_timers(stdout: str) -> dict[str, TimerInfo]:
    return {
        row["unit"]: TimerInfo(
            _timer_timestamp(row["next"]), _timer_timestamp(row["last"])
        )
        for row in json.loads(stdout)
    }


def parse_show(stdout: str) -> dict[str, dict[str, str]]:
    units = {}
    for block in stdout.strip().split("\n\n"):
        properties = dict(
            line.split("=", 1) for line in block.splitlines() if "=" in line
        )
        if "Id" in properties:
            units[properties["Id"]] = properties
    return units


def parse_is_enabled(units: Sequence[str], stdout: str) -> dict[str, str]:
    return dict(zip(units, stdout.splitlines(), strict=True))


def analyze_calendar(
    expression: str, iterations: int, base: datetime | None = None
) -> CalendarResult:
    base_args = () if base is None else (f"--base-time=@{int(base.timestamp())}",)
    command = bridge.HostCommand(
        "systemd-analyze",
        ("calendar", f"--iterations={iterations}", *base_args, "--", expression),
        env={"LC_ALL": "C"},
        timeout=10,
    )
    try:
        return parse_analyze_calendar(bridge.run(command))
    except ValueError as error:
        raise SystemdError(
            command, "Could not read the systemd calendar output."
        ) from error


def _call(
    *args: str, allow_failed_state: bool = False
) -> tuple[bridge.HostCommand, str]:
    command = bridge.HostCommand("systemctl", ("--user", *args), timeout=10)
    result = bridge.run(command)
    if result.exit_status and not (allow_failed_state and result.stdout.strip()):
        lines = result.stderr.rstrip().splitlines()
        raise SystemdError(command, lines[-1] if lines else "")
    return command, result.stdout


def list_timers() -> dict[str, TimerInfo]:
    command, stdout = _call(
        "list-timers", "--all", "--output=json", "bazzite-scheduler-*.timer"
    )
    try:
        return parse_list_timers(stdout)
    except (ValueError, KeyError, TypeError, OverflowError) as error:
        raise SystemdError(command, "Could not read the systemd timer list.") from error


def show(units: Sequence[str]) -> dict[str, dict[str, str]]:
    if not units:
        return {}
    properties = _SHOW_PROPERTIES
    if WATCHER_UNIT in units:
        properties += ",NRestarts,ExecMainStartTimestamp,CPUUsageNSec,MemoryCurrent"
    _, stdout = _call("show", *units, "--timestamp=unix", "-p", properties)
    return parse_show(stdout)


def is_enabled(units: Sequence[str]) -> dict[str, str]:
    if not units:
        return {}
    command, stdout = _call("is-enabled", *units, allow_failed_state=True)
    try:
        return parse_is_enabled(units, stdout)
    except ValueError as error:
        raise SystemdError(
            command, "Could not read the systemd unit states."
        ) from error


def daemon_reload() -> None:
    _call("daemon-reload")


def enable(unit: str, now: bool) -> None:
    _call("enable", *(("--now",) if now else ()), unit)


def disable(unit: str, now: bool) -> None:
    _call("disable", *(("--now",) if now else ()), unit)


def reset_timer_state(timer: str) -> None:
    stop_timer(timer)
    _call("clean", "--what=state", timer)


def stop_timer(timer: str) -> None:
    _call("stop", timer)


def stop_service(unit: str) -> None:
    _call("stop", unit)


def try_restart(unit: str) -> None:
    _call("try-restart", unit)


def reset_failed(units: Sequence[str]) -> None:
    if units:
        with suppress(bridge.HostError):
            _call("reset-failed", *units)
