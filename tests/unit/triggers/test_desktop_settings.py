from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.triggers.desktop_entries import (
    APP_ID,
    KINDS,
    DesktopSettings,
    desktop_settings,
    desktop_string,
    icon_value,
)
from tests.unit.builders import make_workflow


@pytest.mark.parametrize(
    ("workflow_type", "kind"),
    [
        (WorkflowType.QUICK_ACTION, "files_and_folders"),
        (WorkflowType.APPLICATION, "nothing"),
    ],
)
def test_missing_settings_use_type_defaults(
    workflow_type: WorkflowType, kind: str
) -> None:
    assert desktop_settings(make_workflow(type=workflow_type)) == DesktopSettings(
        kind=kind
    )


def test_saved_settings_apply_only_to_desktop_workflows() -> None:
    trigger = TriggerSettings(
        desktop={
            "kind": "pdf",
            "file_managers": "files",
            "icon": "document-save",
            "show_progress_window": True,
        },
    )
    assert desktop_settings(
        make_workflow(type=WorkflowType.APPLICATION, trigger=trigger)
    ) == DesktopSettings("pdf", "files", "document-save", True)
    assert desktop_settings(make_workflow(trigger=trigger)) is None


@pytest.mark.parametrize(
    ("kind", "dolphin", "launcher", "match"),
    [
        (
            "files_and_folders",
            "all/all;",
            "application/octet-stream;inode/directory;",
            "exists",
        ),
        ("files", "all/allfiles;", "application/octet-stream;", "file"),
        ("folders", "inode/directory;", "inode/directory;", "folder"),
        ("images", "image/*;", "image/*;", "image/"),
        ("audio", "audio/*;", "audio/*;", "audio/"),
        ("video", "video/*;", "video/*;", "video/"),
        ("pdf", "application/pdf;", "application/pdf;", "application/pdf"),
        ("text", "text/*;", "text/*;", "text/"),
        ("nothing", None, None, None),
    ],
)
def test_desktop_kind_contract(
    kind: str, dolphin: str | None, launcher: str | None, match: str | None
) -> None:
    rule = KINDS[kind]
    assert rule.label
    assert (rule.dolphin_mime, rule.launcher_mime, rule.match) == (
        dolphin,
        launcher,
        match,
    )


def test_desktop_strings_cannot_add_a_line() -> None:
    assert desktop_string("  Photo\\Album\n\x7f\x85") == r"\s\sPhoto\\Album"


def test_icon_value_uses_app_theme_or_a_workflow_path(tmp_path: Path) -> None:
    workflow = make_workflow()
    assert icon_value(workflow.id, "", tmp_path) == APP_ID
    assert icon_value(workflow.id, "document-save", tmp_path) == "document-save"
    assert icon_value(workflow.id, "custom.png", tmp_path) == str(
        tmp_path / workflow.id / "custom.png"
    )
    with pytest.raises(ValueError, match="Invalid workflow ID"):
        icon_value("../other", "custom.png", tmp_path)
