"""Event capability detection reads the sandbox filesystem and desktop environment."""

from pathlib import Path

import pytest

from bazzite_scheduler.triggers.probes import Capabilities, capabilities, session_kind

SYSFS = Path(__file__).resolve().parents[2] / "fixtures" / "sysfs"


def test_capabilities_on_gnome_with_battery_and_steam(tmp_path: Path) -> None:
    (tmp_path / "sys").symlink_to(SYSFS / "laptop_ac", target_is_directory=True)
    (tmp_path / "home/test/.local/share/Steam").mkdir(parents=True)

    assert capabilities(
        {"HOME": "/home/test", "XDG_CURRENT_DESKTOP": "BAZZITE:GNOME"}, tmp_path
    ) == Capabilities(True, False, False, True, "gnome", "desktop")


def test_capabilities_on_kde_with_wireless_devices(tmp_path: Path) -> None:
    (tmp_path / "sys").symlink_to(SYSFS / "wireless", target_is_directory=True)

    assert capabilities({"XDG_CURRENT_DESKTOP": "KDE"}, tmp_path) == Capabilities(
        False, True, True, False, "kde", "desktop"
    )


@pytest.mark.parametrize(
    ("env", "session"),
    [
        ({"XDG_CURRENT_DESKTOP": "gamescope"}, "gaming"),
        ({"XDG_CURRENT_DESKTOP": "XFCE"}, "desktop"),
        ({}, "desktop"),
    ],
)
def test_capabilities_without_an_idle_source(
    tmp_path: Path, env: dict[str, str], session: str
) -> None:
    result = capabilities(env, tmp_path)

    assert result.idle_source == "none"
    assert result.session == session_kind(env) == session
