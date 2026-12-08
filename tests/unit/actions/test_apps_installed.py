"""The host app list behind the App setting."""

import pytest

from bazzite_scheduler.actions.apps import InstalledApp, installed_apps, parse_apps
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult

OUTPUT = """/usr/share/applications/org.gnome.Calculator.desktop:Name=Calculator
/usr/share/applications/org.gnome.Calculator.desktop:Icon=org.gnome.Calculator
/usr/share/applications/hidden.desktop:Name=Hidden Thing
/usr/share/applications/hidden.desktop:NoDisplay=true
/usr/share/applications/old.desktop:Name=Old
/usr/share/applications/old.desktop:Hidden=true
/home/u/.local/share/applications/firefox.desktop:Name=Firefox
/home/u/.local/share/applications/firefox.desktop:Icon=firefox
/home/u/.local/share/applications/firefox.desktop:Name=Second Name
/var/lib/flatpak/exports/share/applications/firefox.desktop:Name=Firefox Again
"""


def test_parse_keeps_shown_apps_by_name_without_the_desktop_suffix() -> None:
    assert parse_apps(OUTPUT) == [
        InstalledApp("org.gnome.Calculator", "Calculator", "org.gnome.Calculator"),
        InstalledApp("firefox", "Firefox", "firefox"),
    ]


def test_parse_of_nothing_is_empty() -> None:
    assert parse_apps("") == []


def test_installed_apps_asks_the_host(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[HostCommand] = []

    def fake_run(command: HostCommand, **_: object) -> HostResult:
        seen.append(command)
        return HostResult(0, OUTPUT, "")

    monkeypatch.setattr(bridge, "run", fake_run)
    assert [a.name for a in installed_apps()] == ["Calculator", "Firefox"]
    assert seen[0].program == "sh"
