"""Isolated systemd unit and schedule state directories."""

from pathlib import Path

import pytest

from bazzite_scheduler.storage import paths


@pytest.fixture
def unit_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "units"
    folder.mkdir()
    monkeypatch.setattr(paths, "systemd_user_unit_dir", lambda: folder)
    return folder


@pytest.fixture
def state_dir() -> Path:
    folder = paths.state_home()
    folder.mkdir(parents=True, exist_ok=True)
    return folder
