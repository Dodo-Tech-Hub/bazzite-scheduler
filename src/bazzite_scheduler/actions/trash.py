"""The freedesktop trash specification with the standard library (research A2, FR-010).

ponytail: the optional `directorysizes` cache is not written, file managers work out folder sizes themselves, add it only if one shows wrong sizes.
"""

import contextlib
import os
import stat
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.storage.atomic import make_dir


def home_trash_dir() -> Path:
    """`$HOST_XDG_DATA_HOME/Trash`, else `$XDG_DATA_HOME/Trash` outside Flatpak, else `~/.local/share/Trash`."""
    host = os.environ.get("HOST_XDG_DATA_HOME")
    if host:
        return Path(host) / "Trash"
    own = os.environ.get("XDG_DATA_HOME")
    if own and not os.environ.get("FLATPAK_ID"):
        return Path(own) / "Trash"
    return Path(os.environ.get("HOME") or Path.home()) / ".local/share/Trash"


def same_device(first: Path, second: Path) -> bool:
    return os.lstat(first).st_dev == os.lstat(second).st_dev


def mount_point(path: Path) -> Path:
    current = path.parent
    while not os.path.ismount(current) and current.parent != current:
        current = current.parent
    return current


def _private_folder(path: Path) -> bool:
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()


def top_trash_dir(top: Path, uid: int) -> Path | None:
    """`$top/.Trash/$uid` when `.Trash` is a real sticky folder, else `$top/.Trash-$uid`; None if neither can be used."""
    if not top.is_dir():
        return None
    shared = top / ".Trash"
    with contextlib.suppress(OSError):
        info = os.lstat(shared)
        if stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX:
            mine = shared / str(uid)
            make_dir(mine)
            if _private_folder(mine):
                return mine
    private = top / f".Trash-{uid}"
    try:
        make_dir(private)
    except OSError:
        return None
    return private if _private_folder(private) else None


def _unusable(path: Path) -> ActionError:
    return ActionError(
        f'"{path}" cannot be moved to the trash on this drive, so it was not deleted.'
    )


def _reserve(folder: Path, name: str, written: str) -> tuple[Path, str]:
    """Create `info/<name>.trashinfo` with O_EXCL, adding `.2`, `.3`, … on a clash."""
    number = 1
    while True:
        candidate = name if number == 1 else f"{name}.{number}"
        info = folder / "info" / f"{candidate}.trashinfo"
        if not os.path.lexists(folder / "files" / candidate):
            try:
                descriptor = os.open(info, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(written)
                return info, candidate
        number += 1


def move_to_trash(path: Path) -> Path:
    """Move `path` to the trash and return where it is now. Never deletes (FR-010)."""
    path = Path(os.path.abspath(path))
    if not os.path.lexists(path):
        raise ActionError(f'"{path}" does not exist.')
    try:
        home = home_trash_dir()
        make_dir(home / "files")
        make_dir(home / "info")
        if same_device(path, home):
            folder, recorded = home, str(path)
        else:
            top = mount_point(path)
            found = top_trash_dir(top, os.getuid())
            if found is None:
                raise _unusable(path)
            make_dir(found / "files")
            make_dir(found / "info")
            folder, recorded = found, str(path.relative_to(top))
    except (OSError, ValueError) as error:
        raise _unusable(path) from error
    stamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    body = f"[Trash Info]\nPath={quote(recorded, safe='/')}\nDeletionDate={stamp}\n"
    try:
        info, name = _reserve(folder, path.name, body)
    except OSError as error:
        raise _unusable(path) from error
    target = folder / "files" / name
    try:
        os.rename(path, target)
    except OSError as error:
        info.unlink(missing_ok=True)
        raise _unusable(path) from error
    return target
