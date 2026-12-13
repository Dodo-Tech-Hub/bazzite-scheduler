"""Validate the selection passed by either desktop file manager."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from bazzite_scheduler.engine.events import Event
from bazzite_scheduler.engine.hooks import RUN, Fail, StartDecision
from bazzite_scheduler.engine.launch import RunOutcome
from bazzite_scheduler.engine.model import ItemList, Kind, Reason, Trigger, Workflow
from bazzite_scheduler.triggers.desktop_entries import KINDS, desktop_settings

QUICK_ACTION_TRIGGERS = frozenset(
    {Trigger.QUICK_ACTION_FILES, Trigger.QUICK_ACTION_DOLPHIN}
)
DESKTOP_TRIGGERS = QUICK_ACTION_TRIGGERS | {Trigger.APPLICATION}


def files_uri_path(uri: str) -> str:
    """Decode one local Nautilus URI once, without treating escaped separators as paths."""
    if not uri.startswith("file:///") or re.search(
        r"[?#\x00-\x20]|%(?:00|2[fF]|(?![0-9A-Fa-f]{2}))", uri
    ):
        raise ValueError("Invalid local file URI.")
    path = unquote(uri.removeprefix("file://"), errors="strict")
    if any(part in {"", ".", ".."} for part in path[1:].split("/")):
        raise ValueError("Invalid local file path.")
    return path


@dataclass(frozen=True)
class InputRefusal:
    reason: Reason
    message: str


def _matches(path: Path, match: str | None, content_type: Callable[[str], str]) -> bool:
    if match == "exists":
        return True
    if match == "file":
        return path.is_file()
    if match == "folder":
        return path.is_dir()
    if match is None or not path.is_file():
        return False
    observed = content_type(str(path))
    return observed.startswith(match) if match.endswith("/") else observed == match


def check_input(
    workflow: Workflow, items: ItemList, content_type: Callable[[str], str]
) -> InputRefusal | None:
    if not items.values:
        return InputRefusal(Reason.NOTHING_SELECTED, "Nothing was selected.")
    local_only = f"“{workflow.name}” works only on files on this computer."
    if items.kind is not Kind.FILE:
        return InputRefusal(
            Reason.INPUT_NOT_ACCEPTED, "The selection could not be read safely."
        )
    paths = [Path(value) for value in items.values]
    if any(not path.is_absolute() for path in paths):
        return InputRefusal(Reason.INPUT_NOT_ACCEPTED, local_only)
    if any(not (path.is_file() or path.is_dir()) for path in paths):
        # Missing, or outside the folders the sandbox can see.
        return InputRefusal(
            Reason.INPUT_NOT_ACCEPTED,
            f"“{workflow.name}” could not open a selected item. Use files in your home folder or on a connected drive.",
        )
    settings = desktop_settings(workflow)
    if settings is None:
        return InputRefusal(Reason.INPUT_NOT_ACCEPTED, local_only)
    kind = KINDS[settings.kind]
    if any(not _matches(path, kind.match, content_type) for path in paths):
        return InputRefusal(
            Reason.INPUT_NOT_ACCEPTED,
            f"“{workflow.name}” works only on {kind.label}.",
        )
    return None


class DesktopInputHooks:
    def __init__(self, content_type: Callable[[str], str]) -> None:
        self._content_type = content_type

    def before_start(
        self, workflow: Workflow, items: ItemList, now: datetime
    ) -> StartDecision:
        refusal = check_input(workflow, items, self._content_type)
        return RUN if refusal is None else Fail(refusal.reason, refusal.message)

    def on_event(self, event: Event) -> None:
        pass

    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool:
        return False
