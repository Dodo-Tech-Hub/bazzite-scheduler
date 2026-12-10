from datetime import UTC, datetime

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult, HostUnreachable
from bazzite_scheduler.triggers import systemd
from tests.unit.triggers.fakes import FakeBridge

UNIT = "bazzite-scheduler-08a8d9c4-89d8-443b-8f88-3dff3a0e54fe"
TIMER = UNIT + ".timer"
SERVICE = UNIT + ".service"
SHOW_PROPERTIES = "Id,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,Result"


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> FakeBridge:
    fake = FakeBridge()
    monkeypatch.setattr(bridge, "run", fake)
    return fake


def test_calendar_call(host: FakeBridge) -> None:
    args = (
        "calendar",
        "--iterations=3",
        "--base-time=@1796810409",
        "--",
        "Mon..Fri 08:00",
    )
    host.responses[("systemd-analyze", *args)] = HostResult(
        0, "Normalized form: Mon..Fri *-*-* 08:00:00\nNext elapse: never\n", ""
    )
    base = datetime(2026, 12, 9, 10, 0, 9, tzinfo=UTC)
    assert systemd.analyze_calendar("Mon..Fri 08:00", 3, base).valid
    assert host.calls == [
        HostCommand("systemd-analyze", args, env={"LC_ALL": "C"}, timeout=10)
    ]


def test_calendar_invalid_without_base(host: FakeBridge) -> None:
    args = ("calendar", "--iterations=1", "--", "2 weeks")
    host.responses[("systemd-analyze", *args)] = HostResult(1, "", "Invalid argument")
    assert not systemd.analyze_calendar("2 weeks", 1).valid
    assert host.calls == [
        HostCommand("systemd-analyze", args, env={"LC_ALL": "C"}, timeout=10)
    ]


def test_state_calls(host: FakeBridge) -> None:
    enabled = ("is-enabled", TIMER, SERVICE)
    listed = ("list-timers", "--all", "--output=json", "bazzite-scheduler-*.timer")
    shown = ("show", TIMER, SERVICE, "--timestamp=unix", "-p", SHOW_PROPERTIES)
    host.responses.update(
        {
            ("systemctl", "--user", *enabled): HostResult(
                1, "disabled\nnot-found\n", ""
            ),
            ("systemctl", "--user", *listed): HostResult(0, "[]", ""),
            ("systemctl", "--user", *shown): HostResult(0, f"Id={TIMER}\n", ""),
        }
    )
    assert systemd.is_enabled([TIMER, SERVICE]) == {
        TIMER: "disabled",
        SERVICE: "not-found",
    }
    assert systemd.list_timers() == {}
    assert systemd.show([TIMER, SERVICE]) == {TIMER: {"Id": TIMER}}
    assert host.calls == [
        HostCommand("systemctl", ("--user", *args), timeout=10)
        for args in (enabled, listed, shown)
    ]


def test_mutating_calls(host: FakeBridge) -> None:
    commands = [
        ("daemon-reload",),
        ("enable", "--now", TIMER),
        ("enable", SERVICE),
        ("disable", "--now", TIMER),
        ("disable", SERVICE),
        ("stop", TIMER),
        ("clean", "--what=state", TIMER),
        ("stop", SERVICE),
        ("reset-failed", TIMER, SERVICE),
    ]
    host.responses.update(
        {("systemctl", "--user", *args): HostResult(0, "", "") for args in commands}
    )
    systemd.daemon_reload()
    systemd.enable(TIMER, now=True)
    systemd.enable(SERVICE, now=False)
    systemd.disable(TIMER, now=True)
    systemd.disable(SERVICE, now=False)
    systemd.reset_timer_state(TIMER)
    systemd.stop_service(SERVICE)
    systemd.reset_failed([TIMER, SERVICE])
    assert host.calls == [
        HostCommand("systemctl", ("--user", *args), timeout=10) for args in commands
    ]


def test_command_failure_uses_last_stderr_line_and_stops_reset(
    host: FakeBridge,
) -> None:
    command = HostCommand("systemctl", ("--user", "stop", TIMER), timeout=10)
    host.responses[("systemctl", "--user", "stop", TIMER)] = HostResult(
        1, "", "First line\nCannot stop timer.\n\n"
    )
    with pytest.raises(systemd.SystemdError, match=r"Cannot stop timer\.$") as raised:
        systemd.reset_timer_state(TIMER)
    assert raised.value.command == command
    assert host.calls == [command]


def test_bridge_failure_is_preserved(host: FakeBridge) -> None:
    host.responses[("systemctl", "--user", "daemon-reload")] = HostUnreachable()
    with pytest.raises(HostUnreachable):
        systemd.daemon_reload()


def test_reset_failed_ignores_cleanup_errors(host: FakeBridge) -> None:
    host.responses[("systemctl", "--user", "reset-failed", TIMER)] = HostResult(
        1, "", "Unit not loaded.\n"
    )
    systemd.reset_failed([TIMER])
