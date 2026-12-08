"""Helpers for tests that run the command line as a real process."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from bazzite_scheduler.storage.paths import data_home

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "workflows"


def install_fixture(name: str, folder: str = "v1") -> str:
    """Copy a fixture into the workflow store and return its id."""
    source = FIXTURES / folder / name
    data: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
    target = data_home() / "workflows" / f"{data['id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return str(data["id"])


def install_data(data: dict[str, Any]) -> str:
    """Write a workflow dictionary into the workflow store and return its id."""
    target = data_home() / "workflows" / f"{data['id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data), encoding="utf-8")
    return str(data["id"])


def run_cli(
    *args: str,
    stdin: str | None = None,
    timeout: float = 60,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    environment = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, "-m", "bazzite_scheduler", *args],
        input=stdin if stdin is not None else "",
        capture_output=True,
        text=True,
        timeout=timeout,
        env=environment,
        check=False,
    )


def install_fixture_for_home(name: str, folder: str) -> str:
    """Install a fixture whose paths use `@HOME@` for the test home folder."""
    text = (FIXTURES / folder / name).read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text.replace("@HOME@", os.environ["HOME"]))
    return install_data(data)
