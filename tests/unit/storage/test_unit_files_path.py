"""Folder Action units obey the same ownership rules as timers."""

from pathlib import Path

import pytest

from bazzite_scheduler.storage.owned_files import marker_line
from bazzite_scheduler.storage.unit_files import UnitFileStore
from tests.unit.triggers.test_unit_names import ID, PREFIX


def test_managed_path_unit_and_enablement_link(tmp_path: Path) -> None:
    name = f"{PREFIX}.path"
    store = UnitFileStore(tmp_path)
    store.write(name, f"{marker_line(ID)}\n[Path]\nPathChanged=/var/mnt/data\n")
    wants = tmp_path / "paths.target.wants"
    wants.mkdir()
    link = wants / name
    link.symlink_to(f"../{name}")
    (wants / "unrelated.path").symlink_to("../unrelated.path")

    assert store.list_owned() == (name,)
    assert store.list_links() == (link.relative_to(tmp_path),)
    assert store.delete_link(link.relative_to(tmp_path))
    assert store.delete(name)
    assert (wants / "unrelated.path").is_symlink()


def test_unmarked_path_unit_is_reported_and_preserved(tmp_path: Path) -> None:
    name = f"{PREFIX}.path"
    path = tmp_path / name
    content = "[Path]\nPathChanged=/var/mnt/external\n"
    path.write_text(content)
    store = UnitFileStore(tmp_path)

    assert store.list_candidates() == (name,)
    assert store.list_owned() == ()
    assert not store.delete(name)
    with pytest.raises(PermissionError, match="not created by Bazzite Scheduler"):
        store.write(name, f"{marker_line(ID)}\n{content}")
    assert path.read_text() == content
