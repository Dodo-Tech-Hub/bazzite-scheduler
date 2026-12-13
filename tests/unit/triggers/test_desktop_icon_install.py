from pathlib import Path

import pytest

from bazzite_scheduler.triggers import desktop_sync
from bazzite_scheduler.triggers.desktop_sync import install_custom_icon
from tests.unit.builders import make_workflow

PNG = b"\x89PNG\r\n\x1a\n"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"/>'


def test_install_icon_keeps_the_other_extension_for_undo_and_keeps_private_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path)
    workflow_id = make_workflow().id
    assert install_custom_icon(workflow_id, PNG, ".png") == "custom.png"
    png = tmp_path / "icons" / f"{workflow_id}.png"
    assert png.read_bytes() == PNG
    assert png.stat().st_mode & 0o777 == 0o600
    assert install_custom_icon(workflow_id, SVG, ".svg") == "custom.svg"
    assert png.read_bytes() == PNG
    assert png.with_suffix(".svg").read_bytes() == SVG


@pytest.mark.parametrize(
    ("data", "suffix"),
    [
        (b"", ".png"),
        (SVG, ".jpg"),
        (PNG + bytes(1024 * 1024), ".png"),
        (b"<not-svg/>", ".svg"),
        (b'<?xml version="1.0" encoding="no-such"?><svg/>', ".svg"),
        (b'<?xml version="1.0" encoding="utf-7"?><svg/>', ".svg"),
    ],
)
def test_refuses_unsupported_or_oversized_icons(data: bytes, suffix: str) -> None:
    with pytest.raises(ValueError, match=r"^Choose "):
        install_custom_icon(make_workflow().id, data, suffix)


def test_svg_document_types_are_refused() -> None:
    data = b'<!DOCTYPE svg [<!ENTITY name "example">]><svg>&name;</svg>'
    with pytest.raises(ValueError, match="document type"):
        install_custom_icon(make_workflow().id, data, ".svg")


def test_remove_entries_keeps_icons_and_sync_prunes_deleted_workflows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bazzite_scheduler.triggers.desktop_entries import EntryFolders

    monkeypatch.setattr(desktop_sync, "data_home", lambda: tmp_path)
    monkeypatch.setattr(
        EntryFolders,
        "defaults",
        lambda: EntryFolders(
            tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps"
        ),
    )
    retained, deleted = make_workflow(), make_workflow()
    for workflow in (retained, deleted):
        install_custom_icon(workflow.id, PNG, ".png")
    paths = [
        tmp_path / "icons" / f"{workflow.id}.png" for workflow in (retained, deleted)
    ]
    assert not desktop_sync.remove_all_entries().problems
    assert all(path.exists() for path in paths)
    assert not desktop_sync.sync([retained]).problems
    assert paths[0].exists()
    assert not paths[1].exists()


@pytest.mark.parametrize("linked", ["data", "icons"])
def test_icon_install_rejects_linked_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, linked: str
) -> None:
    data = tmp_path / "app-data"
    target = tmp_path / "elsewhere"
    target.mkdir()
    monkeypatch.setattr(desktop_sync, "data_home", lambda: data)
    if linked == "data":
        data.symlink_to(target, target_is_directory=True)
    else:
        data.mkdir()
        (data / "icons").symlink_to(target, target_is_directory=True)
    with pytest.raises(OSError):
        install_custom_icon(make_workflow().id, PNG, ".png")
    assert not list(target.iterdir())
