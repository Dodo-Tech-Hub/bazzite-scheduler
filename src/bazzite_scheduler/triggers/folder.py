"""Folder Action settings and candidate selection."""

from collections.abc import Set
from dataclasses import dataclass
from pathlib import Path

IGNORED_SUFFIXES = (
    ".part",
    ".partial",
    ".crdownload",
    ".download",
    ".tmp",
    ".!qB",
    "~",
)


@dataclass(frozen=True)
class FolderSettings:
    path: Path
    settle_seconds: int = 5
    include_hidden: bool = False


def is_ignored(name: str, *, include_hidden: bool = False) -> bool:
    return not include_hidden and (
        name.startswith(".") or name.endswith(IGNORED_SUFFIXES)
    )


def new_names(
    present: Set[str], remembered: Set[str], *, include_hidden: bool = False
) -> set[str]:
    return {
        name
        for name in present - remembered
        if not is_ignored(name, include_hidden=include_hidden)
    }
