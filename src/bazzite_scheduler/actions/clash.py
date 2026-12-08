"""One rule for "If the name exists", the new-name rule, and partial outputs (research A3, FR-007).

ponytail: Keep both checks then renames, so another program creating the same name at the same moment can win, upgrade to `os.link` plus `unlink` if it is ever seen.
ponytail: copies read and write 1 MiB chunks and do not use `copy_file_range` reflinks on btrfs, add them if large copies are too slow.
"""

import functools
import os
import secrets
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any

from bazzite_scheduler.actions import trash
from bazzite_scheduler.engine.contract import ActionError, RunContext

CHUNK = 1024 * 1024
MAX_NAME_BYTES = 255


def validate_name(name: str, item: str | Path) -> str:
    """A new file name: not empty, no `/`, no NUL, at most 255 bytes in UTF-8."""
    if (
        not name
        or "/" in name
        or "\0" in name
        or name in {".", ".."}
        or len(name.encode("utf-8", errors="replace")) > MAX_NAME_BYTES
    ):
        raise ActionError(f'The new name for "{item}" is not allowed.')
    return name


def free_name(folder: Path, name: str, *, folder_item: bool = False) -> str:
    """`name` if free, else `stem (2).ext`, `stem (3).ext`, … (a folder gets `name (2)`)."""
    if not os.path.lexists(folder / name):
        return name
    stem, extension = (name, "") if folder_item else os.path.splitext(name)
    number = 2
    while os.path.lexists(folder / f"{stem} ({number}){extension}"):
        number += 1
    return f"{stem} ({number}){extension}"


@dataclass(frozen=True)
class Target:
    path: Path
    trash_existing: bool = (
        False  # Replace: the old item goes to the trash when the new one is done
    )
    append: bool = False  # New Text File: add to the end of the existing file


def decide(
    folder: Path, name: str, if_exists: str, *, folder_item: bool = False
) -> Target | None:
    """Where to write `name` in `folder`; None means skip this item."""
    path = folder / name
    if not os.path.lexists(path):
        return Target(path)
    match if_exists:
        case "skip":
            return None
        case "fail":
            raise ActionError(f'"{path}" already exists.')
        case "replace":
            return Target(path, trash_existing=True)
        case "append":
            return Target(path, append=True)
        case _:
            return Target(folder / free_name(folder, name, folder_item=folder_item))


class Partial:
    """A hidden `.<name>.bs-part-<8 hex>` item that becomes the final name when complete."""

    def __init__(self, target: Target) -> None:
        self.target = target
        name = f".{target.path.name}.bs-part-{secrets.token_hex(4)}"
        self.path = target.path.parent / name

    def __enter__(self) -> Partial:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        if kind is None:
            try:
                if self.target.trash_existing and os.path.lexists(self.target.path):
                    trash.move_to_trash(self.target.path)
                os.rename(self.path, self.target.path)
            except BaseException:
                self.discard()
                raise
        else:
            self.discard()

    def discard(self) -> None:
        if self.path.is_dir() and not self.path.is_symlink():
            shutil.rmtree(self.path, ignore_errors=True)
        else:
            self.path.unlink(missing_ok=True)


def plain_errors[F: Callable[..., Any]](run: F) -> F:
    """Turn a file system error into an `ActionError` with a plain message."""

    @functools.wraps(run)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return run(*args, **kwargs)
        except OSError as error:
            where = f' "{error.filename}"' if error.filename else ""
            raise ActionError(
                f"The files could not be written{where}: {error.strerror or error}."
            ) from error

    return wrapper  # type: ignore[return-value]


def stopped() -> ActionError:
    return ActionError("The action was stopped.")


def copy_file(source: Path, destination: Path, ctx: RunContext) -> None:
    """Copy contents in 1 MiB chunks with a stop check each, then the dates."""
    with open(source, "rb") as reader, open(destination, "wb") as writer:
        while True:
            if ctx.stop_requested():
                raise stopped()
            chunk = reader.read(CHUNK)
            if not chunk:
                break
            writer.write(chunk)
    shutil.copystat(source, destination, follow_symlinks=True)


def copy_tree(source: Path, destination: Path, ctx: RunContext) -> None:
    """Copy a folder; links inside are copied as links, never followed."""
    destination.mkdir()
    for entry in sorted(os.scandir(source), key=lambda e: e.name):
        path = Path(entry.path)
        target = destination / entry.name
        if ctx.stop_requested():
            raise stopped()
        if entry.is_symlink():
            os.symlink(os.readlink(path), target)
        elif entry.is_dir():
            copy_tree(path, target, ctx)
        else:
            copy_file(path, target, ctx)
    shutil.copystat(source, destination)
