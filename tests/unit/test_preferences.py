import json
import stat
from pathlib import Path

import pytest

from bazzite_scheduler.storage import preferences
from bazzite_scheduler.storage.paths import config_home
from bazzite_scheduler.storage.preferences import EditorPreferences


def path() -> Path:
    return config_home() / "editor.json"


def test_defaults_when_there_is_no_file() -> None:
    assert preferences.load() == EditorPreferences()
    defaults = EditorPreferences()
    assert (defaults.version, defaults.window_width, defaults.window_height) == (
        1,
        1280,
        800,
    )
    assert defaults.window_maximized is False
    assert defaults.library_shown is True
    assert defaults.library_width == 300
    assert defaults.library_category == "All Actions"
    assert defaults.description_expanded is True
    assert defaults.bottom_pane_shown is True
    assert defaults.bottom_pane_height == 180


def test_save_then_load_round_trips() -> None:
    saved = EditorPreferences(
        window_width=900, library_category="Files", library_shown=False
    )
    preferences.save(saved)
    assert preferences.load() == saved


def test_file_mode_is_private() -> None:
    preferences.save(EditorPreferences())
    assert stat.S_IMODE(path().stat().st_mode) == 0o600
    assert not list(path().parent.glob("*.tmp"))


def test_unknown_keys_are_ignored() -> None:
    path().parent.mkdir(parents=True)
    path().write_text(json.dumps({"window_width": 700, "color": "red"}))
    assert preferences.load() == EditorPreferences(window_width=700)


@pytest.mark.parametrize(
    "bad",
    [
        {"window_width": "wide"},
        {"window_width": True},
        {"window_width": -5},
        {"window_height": 0},
        {"library_shown": "yes"},
        {"library_category": 7},
        {"bottom_pane_height": 1.5},
    ],
)
def test_bad_values_fall_back_to_defaults(bad: dict[str, object]) -> None:
    path().parent.mkdir(parents=True)
    path().write_text(json.dumps({**bad, "library_width": 410}))
    loaded = preferences.load()
    default = EditorPreferences()
    key = next(iter(bad))
    assert getattr(loaded, key) == getattr(default, key)
    assert loaded.library_width == 410  # a good value beside a bad one is kept


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", "", '"text"'])
def test_a_broken_file_gives_defaults_and_is_replaced_on_save(text: str) -> None:
    path().parent.mkdir(parents=True)
    path().write_text(text)
    assert preferences.load() == EditorPreferences()
    preferences.save(EditorPreferences(window_width=800))
    assert json.loads(path().read_text())["window_width"] == 800
    assert preferences.load().window_width == 800


def test_a_newer_version_is_read_but_written_as_version_one() -> None:
    path().parent.mkdir(parents=True)
    path().write_text(json.dumps({"version": 9, "window_width": 700}))
    loaded = preferences.load()
    assert loaded.window_width == 700
    preferences.save(loaded)
    assert json.loads(path().read_text())["version"] == 1
