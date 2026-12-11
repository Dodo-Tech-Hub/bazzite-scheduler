"""Editor text and input options for desktop workflows."""

from collections.abc import Sequence
from dataclasses import dataclass

from bazzite_scheduler.engine.model import Trust, Workflow, WorkflowType
from bazzite_scheduler.triggers import SyncProblem
from bazzite_scheduler.triggers.desktop_entries import (
    KINDS,
    Entry,
    desktop_settings,
    kind_label,
)

FILE_MANAGERS = {
    "dolphin_and_files": "Dolphin and Files",
    "dolphin": "Dolphin",
    "files": "Files",
}


@dataclass(frozen=True)
class DesktopHeaderView:
    sentence: str
    kinds: tuple[str, ...]
    names: tuple[str, ...]
    notes: tuple[str, ...]


def header_for(
    workflow: Workflow, entries: Sequence[Entry] = ()
) -> DesktopHeaderView | None:
    settings = desktop_settings(workflow)
    if settings is None:
        return None
    notes = []
    if not workflow.name.strip():
        notes.append("Give this workflow a name.")
    if workflow.trust is Trust.UNTRUSTED:
        notes.append("Desktop entries are created after you review this workflow.")
    names = tuple(
        dict.fromkeys(
            entry.menu_name for entry in entries if entry.workflow_id == workflow.id
        )
    )
    if not names and workflow.name.strip():
        names = (workflow.name,)
    label = kind_label(settings.kind).lower()
    if workflow.type is WorkflowType.APPLICATION:
        return DesktopHeaderView(
            f"Application receives {label} opened with it or dropped on it",
            tuple(KINDS),
            names,
            tuple(notes),
        )
    managers = FILE_MANAGERS[settings.file_managers]
    notes.append("Linux desktops have no system-wide menu for selected text.")
    if settings.file_managers != "dolphin":
        notes.append("Files shows no icons for scripts.")
        if settings.kind != "files_and_folders":
            notes.append(
                "This action appears for every selection in Files. The selection is checked when the run starts."
            )
    return DesktopHeaderView(
        f"Workflow receives {label} in {managers}",
        tuple(kind for kind in KINDS if kind != "nothing"),
        names,
        tuple(notes),
    )


_DESTINATIONS = {"dolphin": "Dolphin", "files": "Files", "launcher": "the launcher"}


def problem_lines(workflow_id: str, problems: Sequence[SyncProblem]) -> tuple[str, ...]:
    return tuple(
        f"Not added to {_DESTINATIONS[problem.target]}: {problem.message}"
        for problem in problems
        if problem.target in _DESTINATIONS
        and problem.workflow_id in {None, workflow_id}
    )
