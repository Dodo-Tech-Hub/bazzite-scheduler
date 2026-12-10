from pathlib import Path

import pytest

from bazzite_scheduler.storage.owned_files import marker_line
from bazzite_scheduler.storage.unit_files import UnitFileStore
from tests.unit.triggers.test_unit_names import ID, PREFIX

SERVICE = f"{PREFIX}.service"
TIMER = f"{PREFIX}.timer"
CONTENT = marker_line(ID) + "\n[Unit]\n"


def test_list_reads_only_marked_regular_units(tmp_path: Path) -> None:
    store = UnitFileStore(tmp_path)
    (tmp_path / SERVICE).write_text(CONTENT)
    (tmp_path / TIMER).write_text("Unmarked")
    other_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    (tmp_path / f"bazzite-scheduler-{other_id}.service").write_text(CONTENT)
    (tmp_path / f"bazzite-scheduler-{other_id}.timer").symlink_to(SERVICE)
    (tmp_path / "bazzite-scheduler-backup.service").write_text(CONTENT)
    (tmp_path / f"{PREFIX}.path").write_text("#!/bin/sh\n" + CONTENT)
    assert store.list_owned() == (SERVICE,)
    assert set(store.list_candidates()) == {
        SERVICE,
        TIMER,
        f"{PREFIX}.path",
        f"bazzite-scheduler-{other_id}.service",
        f"bazzite-scheduler-{other_id}.timer",
    }
    assert store.read(SERVICE) == CONTENT
    with pytest.raises(PermissionError):
        store.read(TIMER)
    with pytest.raises(PermissionError):
        store.write(TIMER, CONTENT)
    assert not store.delete(TIMER)
    assert (tmp_path / TIMER).read_text() == "Unmarked"


def test_write_and_remove_unit_and_wants_links(tmp_path: Path) -> None:
    store = UnitFileStore(tmp_path)
    store.write(SERVICE, CONTENT)
    assert (tmp_path / SERVICE).stat().st_mode & 0o777 == 0o600
    store.write(SERVICE, CONTENT + "Description=Changed\n")
    assert store.read(SERVICE) == CONTENT + "Description=Changed\n"
    wants = tmp_path / "default.target.wants"
    wants.mkdir()
    (wants / SERVICE).symlink_to(f"../{SERVICE}")
    (wants / TIMER).write_text(CONTENT)
    link = Path(wants.name) / SERVICE
    assert store.list_links() == (link,)
    assert store.delete(SERVICE)
    assert store.read(SERVICE) is None
    assert store.delete_link(link)
    assert not (tmp_path / link).is_symlink()
    assert (wants / TIMER).is_file()


def test_symlinked_wants_directory_is_ignored(tmp_path: Path) -> None:
    unit_root = tmp_path / "units"
    unit_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / TIMER).symlink_to("elsewhere.timer")
    (unit_root / "timers.target.wants").symlink_to(outside, target_is_directory=True)
    store = UnitFileStore(unit_root)
    assert store.list_links() == ()
    assert not store.delete_link(Path("timers.target.wants") / TIMER)
    assert (outside / TIMER).is_symlink()
