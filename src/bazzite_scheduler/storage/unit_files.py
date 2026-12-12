"""Owned systemd user units and enablement links (004 contracts/units.md)."""

import os
import stat
from pathlib import Path

from bazzite_scheduler.storage import paths
from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.owned_files import (
    WATCHER_MARKER,
    WATCHER_UNIT,
    marker_line,
    owner_of,
)
from bazzite_scheduler.triggers.units import is_owned_name

_WANTS = ("default.target.wants", "paths.target.wants", "timers.target.wants")
_WATCHER_WANTS = "graphical-session.target.wants"


def _entries(folder: Path) -> tuple[Path, ...]:
    try:
        if stat.S_ISDIR(folder.lstat().st_mode):
            return tuple(sorted(folder.iterdir()))
    except FileNotFoundError:
        pass
    return ()


def _has_marker(text: str, owner: str) -> bool:
    expected = WATCHER_MARKER if owner == WATCHER_UNIT else marker_line(owner)
    return text.partition("\n")[0] == expected


def _owns_link(folder: str, name: str) -> bool:
    if folder == _WATCHER_WANTS:
        return name == WATCHER_UNIT
    return folder in _WANTS and name != WATCHER_UNIT and is_owned_name(name)


class UnitFileStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root if root is not None else paths.systemd_user_unit_dir()

    def _path(self, name: str) -> Path:
        if not is_owned_name(name):
            raise ValueError(f"Invalid unit name: {name}")
        self._check_root()
        return self.root / name

    def _check_root(self) -> None:
        try:
            if not stat.S_ISDIR(self.root.lstat().st_mode):
                raise PermissionError(f"Not a unit directory: {self.root}")
        except FileNotFoundError:
            pass

    def list_candidates(self) -> tuple[str, ...]:
        """Include reserved names that belong to another owner for diagnostics."""
        self._check_root()
        return tuple(
            path.name for path in _entries(self.root) if is_owned_name(path.name)
        )

    def list_owned(self) -> tuple[str, ...]:
        names = []
        for name in self.list_candidates():
            try:
                if self.read(name) is not None:
                    names.append(name)
            except PermissionError:
                continue
        return tuple(names)

    def read(self, name: str) -> str | None:
        path = self._path(name)
        try:
            path.lstat()
        except FileNotFoundError:
            return None
        workflow_id = owner_of(path)
        if workflow_id is not None:
            try:
                descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                return None
            with os.fdopen(
                descriptor, encoding="utf-8", errors="replace", newline=""
            ) as unit:
                if stat.S_ISREG(os.fstat(unit.fileno()).st_mode):
                    text = unit.read()
                    if _has_marker(text, workflow_id):
                        return text
        raise PermissionError(f"Unit was not created by Bazzite Scheduler: {name}")

    def write(self, name: str, text: str) -> None:
        path = self._path(name)
        owner = (
            name
            if name == WATCHER_UNIT
            else name.removeprefix("bazzite-scheduler-").partition(".")[0]
        )
        if not _has_marker(text, owner):
            raise ValueError(f"Unit ownership marker does not match: {name}")
        self.read(name)
        write_atomic(path, text.encode("utf-8"))

    def delete(self, name: str) -> bool:
        path = self._path(name)
        try:
            if self.read(name) is None:
                return False
        except PermissionError:
            return False
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        return True

    def list_links(self) -> tuple[Path, ...]:
        if self.root.is_symlink():
            return ()
        return tuple(
            link.relative_to(self.root)
            for folder in (*_WANTS, _WATCHER_WANTS)
            for link in _entries(self.root / folder)
            if _owns_link(folder, link.name) and link.is_symlink()
        )

    def delete_link(self, link: Path) -> bool:
        if len(link.parts) != 2 or not _owns_link(link.parts[0], link.name):
            return False
        path = self.root / link
        if self.root.is_symlink() or path.parent.is_symlink() or not path.is_symlink():
            return False
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        return True
