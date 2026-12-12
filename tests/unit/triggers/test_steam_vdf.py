"""Steam text VDF and RunningAppID handling."""

from pathlib import Path
from shutil import copytree

import pytest

from bazzite_scheduler.triggers.steam import (
    SteamGame,
    game_name,
    installed_games,
    parse_vdf,
    running_app_id,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "steam"


def test_parse_vdf_handles_comments_and_escaped_text() -> None:
    assert parse_vdf(r"""
        // Steam settings
        "libraryfolders"
        {
            "0" { "path" "C:\\Games\\Steam" "label" "my \"library\"" }
            "1" { "path" "/run/media/test/Games/SteamLibrary" }
        }
    """) == {
        "libraryfolders": {
            "0": {"path": r"C:\Games\Steam", "label": 'my "library"'},
            "1": {"path": "/run/media/test/Games/SteamLibrary"},
        }
    }


@pytest.mark.parametrize("text", ['"unfinished"', '"a" { "b" "c"', "}", '"a" nope'])
def test_parse_vdf_rejects_invalid_documents(text: str) -> None:
    with pytest.raises(ValueError):
        parse_vdf(text)


@pytest.mark.parametrize(("state", "app_id"), [("idle", None), ("running", "4242")])
def test_running_app_id(tmp_path: Path, state: str, app_id: str | None) -> None:
    (tmp_path / ".steam").mkdir()
    (tmp_path / ".steam" / "registry.vdf").write_bytes(
        (FIXTURES / state / "registry.vdf").read_bytes()
    )

    assert running_app_id(tmp_path) == app_id


def test_missing_registry_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        running_app_id(tmp_path)


def test_corrupt_app_id_is_unavailable(tmp_path: Path) -> None:
    (tmp_path / ".steam").mkdir()
    registry = (FIXTURES / "running" / "registry.vdf").read_text()
    (tmp_path / ".steam" / "registry.vdf").write_text(registry.replace("4242", "nope"))
    with pytest.raises(ValueError, match="RunningAppID"):
        running_app_id(tmp_path)


def test_installed_games_excludes_steam_tools(tmp_path: Path) -> None:
    copytree(FIXTURES / "home", tmp_path / "home", dirs_exist_ok=True)
    copytree(FIXTURES / "run", tmp_path / "run")
    home = tmp_path / "home/test"
    media = tmp_path / "run/media"
    libraries = (FIXTURES / "libraryfolders.vdf").read_text(encoding="utf-8")
    libraries = libraries.replace('"/home/', f'"{tmp_path}/home/')
    libraries = libraries.replace('"/run/', f'"{tmp_path}/run/')
    (home / ".local/share/Steam/steamapps/libraryfolders.vdf").write_text(
        libraries, encoding="utf-8"
    )

    games = installed_games(home, media)

    assert games == [SteamGame("4242", "Test Game")]
    assert game_name("4242", games) == "Test Game"
    assert game_name("9999", games) == "Non-Steam game"
