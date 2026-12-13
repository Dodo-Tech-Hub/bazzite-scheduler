from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import (
    TriggerSettings,
    Trust,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.triggers import SyncProblem, desktop_entries
from bazzite_scheduler.triggers.desktop_entries import (
    DesktopSettings,
    Entry,
    EntryFolders,
    Place,
    desired_entries,
)
from tests.unit.builders import make_workflow


@pytest.mark.parametrize(
    ("workflow_type", "trust", "managers", "kind", "places"),
    [
        (
            WorkflowType.QUICK_ACTION,
            Trust.TRUSTED,
            "dolphin_and_files",
            "files",
            (Place.DOLPHIN, Place.FILES),
        ),
        (
            WorkflowType.QUICK_ACTION,
            Trust.TRUSTED,
            "dolphin",
            "files",
            (Place.DOLPHIN,),
        ),
        (WorkflowType.QUICK_ACTION, Trust.TRUSTED, "files", "files", (Place.FILES,)),
        (WorkflowType.QUICK_ACTION, Trust.TRUSTED, "files", "nothing", ()),
        (WorkflowType.QUICK_ACTION, Trust.UNTRUSTED, "dolphin_and_files", "files", ()),
        (
            WorkflowType.APPLICATION,
            Trust.TRUSTED,
            "files",
            "nothing",
            (Place.LAUNCHER,),
        ),
        (WorkflowType.APPLICATION, Trust.UNTRUSTED, "files", "nothing", ()),
        (WorkflowType.MANUAL, Trust.TRUSTED, "files", "files", ()),
    ],
)
def test_render_only_selected_places_for_trusted_workflows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workflow_type: WorkflowType,
    trust: Trust,
    managers: str,
    kind: str,
    places: tuple[Place, ...],
) -> None:
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")

    def renderer(place: Place) -> desktop_entries.Renderer:
        def render(
            workflow: Workflow,
            settings: DesktopSettings,
            roots: EntryFolders,
            icons: Path,
        ) -> Entry:
            assert settings.kind == kind
            assert roots == folders
            assert icons == tmp_path
            return Entry(place, workflow.id, tmp_path / place, 0o600, "", workflow.name)

        return render

    monkeypatch.setattr(
        desktop_entries, "RENDERERS", {place: renderer(place) for place in Place}
    )
    workflow = make_workflow(
        type=workflow_type,
        trust=trust,
        trigger=TriggerSettings(
            desktop={
                "kind": kind,
                "file_managers": managers,
                "icon": "",
                "show_progress_window": False,
            }
        ),
    )

    entries, problems = desired_entries([workflow], folders, tmp_path)
    assert tuple(entry.place for entry in entries) == places
    if workflow_type is WorkflowType.QUICK_ACTION and kind == "nothing":
        assert problems == [
            SyncProblem(
                workflow.id, Place.FILES, "Choose what the Quick Action receives."
            )
        ]
    else:
        assert problems == []


def test_workflow_render_order_is_independent_of_store_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def render(
        workflow: Workflow, settings: DesktopSettings, roots: EntryFolders, icons: Path
    ) -> Entry:
        return Entry(
            Place.LAUNCHER,
            workflow.id,
            roots.launcher / workflow.id,
            0o600,
            "",
            workflow.name,
        )

    monkeypatch.setitem(desktop_entries.RENDERERS, Place.LAUNCHER, render)
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    workflows = [make_workflow(type=WorkflowType.APPLICATION) for _ in range(2)]
    assert desired_entries(workflows, folders, tmp_path) == desired_entries(
        list(reversed(workflows)), folders, tmp_path
    )
