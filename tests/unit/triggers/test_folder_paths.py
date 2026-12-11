"""Folder paths must be readable host paths that are safe to put in a unit."""

from pathlib import Path

import pytest

from bazzite_scheduler.triggers.folder import check_folder, real_folder


@pytest.mark.parametrize(
    "path",
    [
        "Downloads",
        "/etc",
        "/var/home/desk/.var/app/io.github.dodotechhub.bazzitescheduler/data",
        "/var/home/desk/.config/systemd/user",
        "/var/home/desk/bad\\name",
        "/var/home/desk/bad\nname",
        "/var/home/desk/trailing ",
        "/var/mnt/../lib",
    ],
)
def test_disallowed_folder(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/var/home/desk")
    monkeypatch.delenv("HOST_XDG_CONFIG_HOME", raising=False)
    assert check_folder(path) is not None


@pytest.mark.parametrize(
    "path",
    ["/var/home/desk/Downloads", "/run/media/desk/SD card/DCIM", "/var/mnt/data/100%"],
)
def test_allowed_folder(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/var/home/desk")
    assert check_folder(path) is None


def test_resolve_folder_alias(tmp_path: Path) -> None:
    target = tmp_path / "var" / "mnt"
    target.mkdir(parents=True)
    alias = tmp_path / "mnt"
    alias.symlink_to(target, target_is_directory=True)
    assert real_folder(alias / "x") == target / "x"
