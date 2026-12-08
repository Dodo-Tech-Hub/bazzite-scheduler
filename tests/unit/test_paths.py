import os
import tempfile
from pathlib import Path

import pytest

from bazzite_scheduler.storage import paths


def test_data_and_state_home_use_xdg(tmp_path: Path) -> None:
    assert paths.data_home() == tmp_path / "data" / "bazzite-scheduler"
    assert paths.state_home() == tmp_path / "state" / "bazzite-scheduler"


def test_data_and_state_home_fall_back_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("XDG_DATA_HOME")
    monkeypatch.delenv("XDG_STATE_HOME")
    home = tmp_path / "home"
    assert paths.data_home() == home / ".local/share/bazzite-scheduler"
    assert paths.state_home() == home / ".local/state/bazzite-scheduler"


def test_runtime_dir_in_flatpak(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FLATPAK_ID", "io.example.App")
    assert paths.runtime_dir() == tmp_path / "runtime" / "app" / "io.example.App"


def test_runtime_dir_plain(tmp_path: Path) -> None:
    assert paths.runtime_dir() == tmp_path / "runtime" / "bazzite-scheduler"


def test_runtime_dir_without_xdg_runtime_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    expected = Path(tempfile.gettempdir()) / f"bazzite-scheduler-{os.getuid()}"
    assert paths.runtime_dir() == expected


def test_host_config_home_ignores_the_sandbox_config_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "sandbox-config"))
    assert paths.host_config_home() == tmp_path / "home" / ".config"
    monkeypatch.setenv("HOST_XDG_CONFIG_HOME", str(tmp_path / "host-config"))
    assert paths.host_config_home() == tmp_path / "host-config"


def test_host_data_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert paths.host_data_home() == tmp_path / "home" / ".local/share"
    monkeypatch.setenv("HOST_XDG_DATA_HOME", str(tmp_path / "host-data"))
    assert paths.host_data_home() == tmp_path / "host-data"


def test_systemd_user_unit_dir(tmp_path: Path) -> None:
    assert paths.systemd_user_unit_dir() == tmp_path / "home/.config/systemd/user"


def test_config_home_uses_xdg_then_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert paths.config_home() == tmp_path / "xdg-config" / "bazzite-scheduler"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert paths.config_home() == tmp_path / "home" / ".config/bazzite-scheduler"
