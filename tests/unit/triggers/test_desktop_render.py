import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.triggers.desktop_entries import (
    APP_ID,
    KINDS,
    DesktopSettings,
    EntryFolders,
    clean_script_name,
    desired_entries,
    render_dolphin,
    render_files,
    render_launcher,
)
from tests.unit.builders import make_workflow

CONTRACTS = (
    Path(__file__).resolve().parents[3] / "specs/006-desktop-integration/contracts"
)


def _template(filename: str, language: str, **values: str) -> str:
    text = (
        (CONTRACTS / filename)
        .read_text()
        .split(f"```{language}\n", 1)[1]
        .split("```", 1)[0]
    )
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


@pytest.mark.parametrize("kind", KINDS)
def test_launcher_matches_contract(kind: str, tmp_path: Path) -> None:
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    workflow = make_workflow(type=WorkflowType.APPLICATION, name="Open PDF")
    settings = DesktopSettings(kind)
    entry = render_launcher(workflow, settings, folders, tmp_path)
    name = f"bazzite-scheduler-{workflow.id}.desktop"
    assert entry.path == folders.launcher / name
    assert entry.mode == 0o600
    mime = KINDS[kind].launcher_mime
    expected = _template(
        "launcher-entry.md",
        "ini",
        workflow_id=workflow.id,
        name=workflow.name,
        icon=APP_ID,
        mime_launcher=mime or "",
    )
    if mime is None:
        expected = expected.replace(" -- %F", "").replace("MimeType=\n", "")
    assert entry.content == expected
    renamed = render_launcher(
        replace(workflow, name="Another name"), settings, folders, tmp_path
    )
    assert renamed.path == entry.path
    assert (
        next(line for line in renamed.content.splitlines() if line.startswith("Exec="))
        in entry.content
    )


@pytest.mark.parametrize("kind", [kind for kind in KINDS if kind != "nothing"])
def test_dolphin_matches_contract(kind: str, tmp_path: Path) -> None:
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    workflow = make_workflow(type=WorkflowType.QUICK_ACTION, name="Resize Photos")
    entry = render_dolphin(workflow, DesktopSettings(kind), folders, tmp_path)
    assert entry.path == folders.dolphin / f"bazzite-scheduler-{workflow.id}.desktop"
    assert entry.mode == 0o700
    assert entry.content == _template(
        "dolphin-service-menu.md",
        "ini",
        workflow_id=workflow.id,
        name=workflow.name,
        icon=APP_ID,
        mime_dolphin=KINDS[kind].dolphin_mime or "",
    )


def test_files_script_and_duplicate_names(tmp_path: Path) -> None:
    folders = EntryFolders(tmp_path / "dolphin", tmp_path / "files", tmp_path / "apps")
    workflows = [
        make_workflow(type=WorkflowType.QUICK_ACTION, name=".Photos/Folder~\n")
        for _ in range(2)
    ]
    entry = render_files(workflows[0], DesktopSettings("files"), folders, tmp_path)
    assert entry.path == folders.files / "Photos-Folder"
    assert entry.mode == 0o700
    assert entry.content == _template(
        "files-script.md", "sh", workflow_id=workflows[0].id
    )

    entries, problems = desired_entries(workflows, folders, tmp_path)
    assert problems == []
    assert [
        entry.menu_name for entry in entries if entry.path.parent == folders.files
    ] == ["Photos-Folder", "Photos-Folder (2)"]


def test_script_names_remain_visible_and_fit_in_a_directory_entry() -> None:
    assert clean_script_name(" . .Photos/Folder ~ ~ \n") == "Photos-Folder"
    assert clean_script_name("... ~") == "Workflow"
    assert clean_script_name("😀" * 100) == "😀" * 50
    assert clean_script_name("a" * 120) == "a" * 100


def test_cloud_validator_accepts_each_launcher_kind(tmp_path: Path) -> None:
    validator = shutil.which("desktop-file-validate")
    if validator is None:
        pytest.skip("desktop-file-validate is unavailable")
    folders = EntryFolders(tmp_path, tmp_path, tmp_path)
    workflow = make_workflow(type=WorkflowType.APPLICATION)
    for kind in KINDS:
        entry = render_launcher(workflow, DesktopSettings(kind), folders, tmp_path)
        entry.path.write_text(entry.content)
        result = subprocess.run(
            [validator, str(entry.path)], capture_output=True, text=True, timeout=5
        )
        assert result.returncode == 0, result.stdout + result.stderr
