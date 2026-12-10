"""The shared app probe recognizes systemd's desktop app units."""

from pathlib import Path

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.probes import parse_app_units, running_apps
from tests.unit.triggers.fakes import FakeBridge

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "host_output"
    / "systemctl_app_units.json"
)
COMMAND = (
    "systemctl",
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


def test_running_apps_uses_the_shared_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    output = FIXTURE.read_text(encoding="utf-8")
    fake = FakeBridge({COMMAND: bridge.HostResult(0, output, "")})
    monkeypatch.setattr(bridge, "run", fake)

    assert running_apps() == frozenset(
        {
            "org.gnome.Calculator",
            "com.example.Flatpak",
            "org.example.my-app",
            "org.kde.dolphin",
        }
    )
    assert len(fake.calls) == 1
    assert fake.calls[0].timeout == 5


def test_multiple_units_for_one_app_keep_their_original_names() -> None:
    apps = parse_app_units(
        bridge.HostResult(0, FIXTURE.read_text(encoding="utf-8"), "")
    )
    assert apps["org.gnome.Calculator"] == [
        "app-gnome-org.gnome.Calculator-4242.scope",
        "app-org.gnome.Calculator@a1b2.service",
    ]


@pytest.mark.parametrize(
    "result",
    [
        bridge.HostResult(1, "", "unreachable"),
        bridge.HostResult(0, "{", ""),
        bridge.HostResult(0, "{}", ""),
    ],
)
def test_query_errors_do_not_look_like_no_apps(result: bridge.HostResult) -> None:
    with pytest.raises(bridge.HostError, match="running apps"):
        parse_app_units(result)
