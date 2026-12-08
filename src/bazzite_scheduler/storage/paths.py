"""Where the app keeps its files (research R10, R15)."""

import os
import tempfile
from pathlib import Path

APP_FOLDER = "bazzite-scheduler"


def _real_home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def _xdg(variable: str, fallback: str) -> Path:
    value = os.environ.get(variable)
    return Path(value) if value else _real_home() / fallback


def config_home() -> Path:
    """The app's own config folder (editor preferences), inside the sandbox when sandboxed."""
    return _xdg("XDG_CONFIG_HOME", ".config") / APP_FOLDER


def data_home() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / APP_FOLDER


def state_home() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state") / APP_FOLDER


def runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:
        return Path(tempfile.gettempdir()) / f"{APP_FOLDER}-{os.getuid()}"
    flatpak_id = os.environ.get("FLATPAK_ID")
    if flatpak_id:
        return Path(base) / "app" / flatpak_id
    return Path(base) / APP_FOLDER


def host_config_home() -> Path:
    """The host's config folder, never the sandbox `$XDG_CONFIG_HOME`."""
    value = os.environ.get("HOST_XDG_CONFIG_HOME")
    return Path(value) if value else _real_home() / ".config"


def host_data_home() -> Path:
    value = os.environ.get("HOST_XDG_DATA_HOME")
    return Path(value) if value else _real_home() / ".local/share"


def systemd_user_unit_dir() -> Path:
    return host_config_home() / "systemd" / "user"
