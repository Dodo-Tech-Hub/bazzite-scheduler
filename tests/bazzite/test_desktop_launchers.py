"""Check GNOME Open With resolution against an isolated applications folder."""

import os
from dataclasses import asdict
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import TriggerSettings, WorkflowType
from bazzite_scheduler.host import bridge
from bazzite_scheduler.triggers.desktop_entries import KINDS, DesktopSettings
from bazzite_scheduler.triggers.desktop_sync import sync
from tests.unit.builders import make_workflow

pytestmark = pytest.mark.bazzite


def test_gio_lists_matching_applications(monkeypatch: pytest.MonkeyPatch) -> None:
    data = Path(os.environ["XDG_DATA_HOME"])
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(data))
    workflows = {
        kind: make_workflow(
            name=kind,
            type=WorkflowType.APPLICATION,
            trigger=TriggerSettings(desktop=asdict(DesktopSettings(kind))),
        )
        for kind in KINDS
    }
    assert not sync(list(workflows.values())).problems
    for mime, expected in (
        ("image/png", "images"),
        ("audio/mpeg", "audio"),
        ("video/mp4", "video"),
        ("text/plain", "text"),
        ("application/pdf", "pdf"),
    ):
        result = bridge.run(bridge.HostCommand("gio", ("mime", mime), timeout=5))
        assert result.exit_status == 0, result.stderr
        matches = {
            kind
            for kind, workflow in workflows.items()
            if f"bazzite-scheduler-{workflow.id}.desktop" in result.stdout
        }
        assert matches == {"files", "files_and_folders", expected}, mime
