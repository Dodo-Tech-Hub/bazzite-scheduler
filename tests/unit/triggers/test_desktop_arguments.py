"""Selections stay literal through desktop-entry and Nautilus argument handling."""

import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

from bazzite_scheduler.engine.model import WorkflowType
from bazzite_scheduler.triggers.desktop_entries import (
    APP_ID,
    DesktopSettings,
    EntryFolders,
    render_dolphin,
    render_files,
    render_launcher,
)
from tests.unit.builders import make_workflow

NAMES = (
    "a b",
    " leading space",
    "trailing space ",
    'double"quote',
    "single'quote",
    "two\nlines",
    "tab\there",
    "dollar$(literal)",
    "back`ticks`",
    "semi;colon",
    "back\\slash",
    "%F",
    "%%",
    "--",
    "-n",
    "[brackets]",
    "asterisk*",
    "question?",
    "ação",
    "日本語",
    "📁",
    "~home",
)
FAKE_FLATPAK = Path(__file__).resolve().parents[2] / "fixtures" / "fake_flatpak"


@pytest.mark.parametrize("dolphin", [False, True])
def test_exec_expands_each_selection_as_one_argument(
    tmp_path: Path, dolphin: bool
) -> None:
    folders = EntryFolders(tmp_path, tmp_path, tmp_path)
    workflow = make_workflow(
        type=WorkflowType.QUICK_ACTION if dolphin else WorkflowType.APPLICATION,
        name="Name with %F and quotes",
    )
    renderer = render_dolphin if dolphin else render_launcher
    entry = renderer(workflow, DesktopSettings("files"), folders, tmp_path)
    command = next(
        line.removeprefix("Exec=")
        for line in entry.content.splitlines()
        if line.startswith("Exec=")
    )
    # The templates only use ordinary quoted arguments and the standalone %F field.
    tokens = shlex.split(command.replace("\\\\", "\\"))
    paths = [str(tmp_path / name) for name in NAMES]
    expanded = [
        word
        for token in tokens
        for word in (paths if token == "%F" else [token.replace("%%", "%")])
    ]
    trigger = "Quick Action (Dolphin)" if dolphin else "Application"
    assert expanded == [
        "flatpak",
        "run",
        "--command=bazzite-scheduler",
        APP_ID,
        "run",
        "--trigger",
        trigger,
        workflow.id,
        "--",
        *paths,
    ]


@pytest.mark.parametrize(
    "selection",
    [
        "local",
        "remote",
        "mounted",
        "mixed_local",
        "empty",
        "percent",
        "count",
        "mixed",
        "blank",
    ],
)
def test_files_script_preserves_arguments_and_distinguishes_empty_selection(
    tmp_path: Path,
    selection: str,
) -> None:
    working = tmp_path / "working 'dir; %F"
    working.mkdir()
    folders = EntryFolders(tmp_path, tmp_path, tmp_path)
    workflow = make_workflow(type=WorkflowType.QUICK_ACTION)
    entry = render_files(workflow, DesktopSettings("files"), folders, tmp_path)
    entry.path.write_text(entry.content)
    log = tmp_path / "arguments"
    argv = [*NAMES, str(tmp_path / "absolute path")] if selection == "local" else []
    uris = ""
    if selection == "remote":
        uris = "sftp://host/item"
    elif selection == "mounted":
        argv = ["/run/user/1000/gvfs/dav:host=localhost/item"]
        uris = "dav://localhost/item\n"
    elif selection == "mixed_local":
        argv = ["local", "/run/user/1000/gvfs/sftp:host=host/item"]
        uris = "file:///tmp/local\nsftp://host/item\n"
    elif selection == "percent":
        argv = ["", "%", "two\nlines", "*"]
        uris = "file:///tmp/%25F\nfile:///tmp/%25%25\nfile:///tmp/two%0Alines\nfile:///tmp/*\n"
    elif selection == "count":
        argv, uris = ["one", "two"], "file:///tmp/%25F"
    elif selection == "mixed":
        argv, uris = ["", "remote"], "file:///tmp/%25F\nsftp://host/item"
    elif selection == "blank":
        argv = [""]
    env = {
        **os.environ,
        "PATH": f"{FAKE_FLATPAK}:/usr/bin:/bin",
        "PWD": str(working),
        "FAKE_FLATPAK_LOG": str(log),
        "NAUTILUS_SCRIPT_SELECTED_URIS": uris,
        "NAUTILUS_SCRIPT_SELECTED_FILE_PATHS": "must never be used",
    }
    subprocess.run(
        ["/bin/sh", str(entry.path), *argv],
        cwd=working,
        env=env,
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=5,
    )
    data = log.read_bytes().split(b"\0")
    assert data[:3] == [b"run", b"--command=bazzite-scheduler", APP_ID.encode()]
    if selection in {"remote", "mounted", "mixed_local", "mixed"}:
        assert data[3] == b"notify"
        assert "only on files on this computer" in json.loads(data[4])["body"]
    elif selection in {"count", "blank"}:
        assert data[3] == b"notify"
        assert "selection" in json.loads(data[4])["body"]
    else:
        paths = (
            uris.splitlines()
            if selection == "percent"
            else [str(working / name) for name in argv]
        )
        assert [word.decode() for word in data[3:-1]] == [
            "run",
            "--trigger",
            "Quick Action (Files)",
            workflow.id,
            "--",
            *paths,
        ]
