"""Shared fixtures: every test gets its own XDG and home folders."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.environ.get("BAZZITE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="Set BAZZITE_TESTS=1 on the Bazzite test machine")
    for item in items:
        if any(
            item.get_closest_marker(marker)
            for marker in ("bazzite", "gamingmode", "hardware", "kde")
        ):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def isolated_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    home = tmp_path / "home"
    for name, sub in (
        ("XDG_CONFIG_HOME", "xdg-config"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_STATE_HOME", "state"),
        ("XDG_RUNTIME_DIR", "runtime"),
    ):
        folder = tmp_path / sub
        folder.mkdir(mode=0o700)
        monkeypatch.setenv(name, str(folder))
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("HOST_XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("HOST_XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    monkeypatch.setenv("BAZZITE_SCHEDULER_TEST_ACTIONS", "1")
    yield
