"""NetworkManager output parsing against a fake host bridge."""

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.probes import (
    active_wifi_name,
    is_metered,
    known_wifi_networks,
)
from tests.unit.triggers.fakes import FakeBridge

ACTIVE = (
    "nmcli",
    "-t",
    "-e",
    "yes",
    "-f",
    "NAME,TYPE,DEVICE",
    "connection",
    "show",
    "--active",
)
KNOWN = ("nmcli", "-t", "-e", "yes", "-f", "NAME,TYPE", "connection", "show")
METERED = ("nmcli", "-t", "-f", "GENERAL.METERED", "device", "show", "wlan0")


def test_active_wifi_uses_the_connection_name(monkeypatch: pytest.MonkeyPatch) -> None:
    output = "Wired:802-3-ethernet:eth0\n" + r"Home\: East\\West:802-11-wireless:wlan0"
    fake = FakeBridge({ACTIVE: bridge.HostResult(0, output, "")})
    monkeypatch.setattr(bridge, "run", fake)

    assert active_wifi_name() == r"Home: East\West"
    assert len(fake.calls) == 1
    assert fake.calls[0].timeout == 5
    assert fake.calls[0].env["LC_ALL"] == "C"


def test_known_networks_only_include_wifi_connections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = "\n".join(
        (
            r"Home\: East\\West:802-11-wireless",
            "Tun:vpn",
            "malformed",
            "Cafe:802-11-wireless",
            "Cafe:802-11-wireless",
            "Bad:802-11-wireless:extra",
        )
    )
    monkeypatch.setattr(
        bridge, "run", FakeBridge({KNOWN: bridge.HostResult(0, output, "")})
    )

    assert known_wifi_networks() == ["Cafe", r"Home: East\West"]


@pytest.mark.parametrize(
    ("value", "metered"),
    [
        ("yes", True),
        ("yes (guessed)", True),
        ("no", False),
        ("no (guessed)", False),
        ("unknown", None),
    ],
)
def test_metered_state(
    monkeypatch: pytest.MonkeyPatch, value: str, metered: bool | None
) -> None:
    result = bridge.HostResult(0, f"GENERAL.METERED:{value}\n", "")
    monkeypatch.setattr(bridge, "run", FakeBridge({METERED: result}))

    assert is_metered("wlan0") is metered


def test_nonzero_exit_is_a_probe_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        bridge,
        "run",
        FakeBridge({ACTIVE: bridge.HostResult(1, "", "NetworkManager unavailable")}),
    )

    with pytest.raises(bridge.HostError):
        active_wifi_name()


def test_no_active_wifi_is_a_valid_result(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        bridge,
        "run",
        FakeBridge({ACTIVE: bridge.HostResult(0, "Wired:802-3-ethernet:eth0", "")}),
    )
    assert active_wifi_name() is None
