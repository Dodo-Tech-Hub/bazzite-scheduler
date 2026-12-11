"""Unmounted drives must never be scanned as if they were empty drives."""

from pathlib import Path

import pytest

from bazzite_scheduler.triggers.folder import is_available, nearest_mount


@pytest.mark.parametrize(
    ("folder", "mount", "available"),
    [
        ("/var/mnt/data", "/var/mnt/data", True),
        ("/var/mnt/data", "/var/mnt", False),
        ("/var/mnt/data", "/var", False),
        ("/run/media/desk/card/photos", "/run/media/desk/card", True),
        ("/run/media/desk/card", "/run/media", False),
    ],
)
def test_mount_must_be_below_a_drive_root(
    monkeypatch: pytest.MonkeyPatch, folder: str, mount: str, available: bool
) -> None:
    folder_path, mount_path = Path(folder), Path(mount)
    monkeypatch.setattr(Path, "is_dir", lambda path: path == folder_path)

    assert (
        nearest_mount(folder_path, ismount=lambda path: path == mount_path)
        == mount_path
    )
    assert (
        is_available(folder_path, ismount=lambda path: path == mount_path) is available
    )


def test_missing_folder_and_changed_mount_are_unavailable(tmp_path: Path) -> None:
    folder = tmp_path / "photos"

    def ismount(path: Path) -> bool:
        return path == tmp_path

    assert not is_available(folder, ismount=ismount)
    folder.mkdir()
    assert is_available(folder, tmp_path, ismount=ismount)
    assert not is_available(folder, folder, ismount=ismount)
