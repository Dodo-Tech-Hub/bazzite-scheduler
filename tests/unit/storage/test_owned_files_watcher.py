"""The watcher marker reserves a single unit name and enablement directory."""

from pathlib import Path

from bazzite_scheduler.storage.owned_files import owner_of
from bazzite_scheduler.storage.unit_files import UnitFileStore

NAME = "bazzite-scheduler-events.service"
MARKER = "# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file."


def test_watcher_marker_applies_only_to_its_exact_name(tmp_path: Path) -> None:
    watcher = tmp_path / NAME
    watcher.write_text(MARKER + "\n", encoding="utf-8")
    wrong = tmp_path / "other.service"
    wrong.write_text(MARKER + "\n", encoding="utf-8")
    assert owner_of(watcher) is not None
    assert owner_of(wrong) is None

    watcher.unlink()
    watcher.symlink_to(wrong)
    assert owner_of(watcher) is None


def test_watcher_marker_must_be_on_line_one(tmp_path: Path) -> None:
    path = tmp_path / NAME
    path.write_text("#!/bin/sh\n" + MARKER + "\n", encoding="utf-8")
    assert owner_of(path) is None


def test_watcher_enable_link_in_graphical_session(tmp_path: Path) -> None:
    store = UnitFileStore(tmp_path)
    store.write(NAME, MARKER + "\n")
    link = Path("graphical-session.target.wants") / NAME
    path = tmp_path / link
    path.parent.mkdir()
    path.symlink_to(tmp_path / NAME)
    assert store.read(NAME) == MARKER + "\n"
    assert store.list_links() == (link,)
    assert store.delete_link(link)
    assert store.delete(NAME)
