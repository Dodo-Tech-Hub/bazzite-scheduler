"""Editor window preferences: one small JSON file, never part of a workflow (FR-064)."""

import json
from dataclasses import asdict, dataclass, fields
from typing import Any

from bazzite_scheduler.storage.atomic import write_atomic
from bazzite_scheduler.storage.paths import config_home


@dataclass(frozen=True)
class EditorPreferences:
    version: int = 1
    window_width: int = 1280
    window_height: int = 800
    window_maximized: bool = False
    library_shown: bool = True
    library_width: int = 300
    library_category: str = "All Actions"
    description_expanded: bool = True
    bottom_pane_shown: bool = True
    bottom_pane_height: int = 120


def _fits(default: Any, value: Any) -> bool:
    """A value is usable when it has the type of the default, and sizes are positive."""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool) and value > 0
    return isinstance(value, type(default))


def load() -> EditorPreferences:
    """The stored preferences; any missing, unknown, or bad part falls back to the default."""
    try:
        data = json.loads((config_home() / "editor.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return EditorPreferences()
    if not isinstance(data, dict):
        return EditorPreferences()
    defaults = EditorPreferences()
    values = {
        f.name: data[f.name]
        for f in fields(defaults)
        if f.name in data and _fits(getattr(defaults, f.name), data[f.name])
    }
    return EditorPreferences(**values)


def save(preferences: EditorPreferences) -> None:
    """Write atomically with mode 0600; always as the current file version."""
    data = {**asdict(preferences), "version": 1}
    payload = json.dumps(data, indent=2) + "\n"
    write_atomic(config_home() / "editor.json", payload.encode("utf-8"))
