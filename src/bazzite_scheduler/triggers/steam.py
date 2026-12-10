"""Read the text VDF files used by Steam event and condition probes."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_TOKEN = re.compile(r'\s+|//[^\n]*|[{}]|"(?:[^"\\\r\n]|\\[^\r\n])*"')
_ESCAPE = re.compile(r'\\(["\\])')
_APP_ID = re.compile(r"[0-9]{1,20}")
_REGISTRY_LIMIT = 4 * 1024 * 1024


def parse_vdf(text: str) -> dict[str, object]:
    """Parse quoted key/value pairs and nested Valve KeyValues sections."""
    root: dict[str, object] = {}
    stack = [root]
    key: str | None = None
    offset = 0
    if text.startswith("\ufeff"):
        offset = 1
    while offset < len(text):
        match = _TOKEN.match(text, offset)
        if match is None:
            raise ValueError(f"Invalid VDF token at offset {offset}.")
        part = match[0]
        offset = match.end()
        if part.isspace() or part.startswith("//"):
            continue
        if part == "{":
            if key is None:
                raise ValueError("A VDF section needs a name.")
            section: dict[str, object] = {}
            stack[-1][key] = section
            stack.append(section)
            key = None
        elif part == "}":
            if key is not None or len(stack) == 1:
                raise ValueError("Unexpected end of a VDF section.")
            stack.pop()
        else:
            value = _ESCAPE.sub(r"\1", part[1:-1])
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
    if len(stack) != 1 or key is not None:
        raise ValueError("Incomplete VDF document.")
    return root


def running_app_id(home: Path) -> str | None:
    """Return the running Steam App ID or None when Steam reports zero."""
    value: object = _read_vdf(home / ".steam" / "registry.vdf")
    for key in ("hkcu", "software", "valve", "steam", "runningappid"):
        if not isinstance(value, dict):
            raise ValueError("Steam registry has no valid RunningAppID.")
        value = next(
            (item for name, item in value.items() if name.casefold() == key), None
        )
    if not isinstance(value, str) or not _APP_ID.fullmatch(value):
        raise ValueError("Steam registry has no valid RunningAppID.")
    return value if int(value) else None


@dataclass(frozen=True)
class SteamGame:
    app_id: str
    name: str


_RUNTIME_PREFIXES = (
    "proton",
    "steam linux runtime",
    "steamworks common redistributables",
)


def _read_vdf(path: Path) -> dict[str, object]:
    with path.open(encoding="utf-8") as stream:
        text = stream.read(_REGISTRY_LIMIT + 1)
    if len(text) > _REGISTRY_LIMIT:
        raise ValueError("The Steam file is too large.")
    return parse_vdf(text)


def installed_games(home: Path, media: Path) -> list[SteamGame]:
    steam = home / ".local/share/Steam"
    libraries = [steam]
    try:
        folders = _read_vdf(steam / "steamapps/libraryfolders.vdf").get(
            "libraryfolders"
        )
    except OSError, ValueError:
        folders = None
    if isinstance(folders, dict):
        libraries.extend(
            Path(name)
            for entry in folders.values()
            if isinstance(entry, dict)
            and isinstance(name := entry.get("path"), str)
            and Path(name).is_absolute()
        )

    roots = (home.resolve(), media.resolve())
    games: dict[str, SteamGame] = {}
    scanned: set[Path] = set()
    for library in libraries:
        try:
            steamapps = (library / "steamapps").resolve()
        except OSError, RuntimeError:
            continue
        if steamapps in scanned or not any(
            steamapps.is_relative_to(root) for root in roots
        ):
            continue
        scanned.add(steamapps)
        for manifest in steamapps.glob("appmanifest_*.acf"):
            if manifest.is_symlink():
                continue
            try:
                state = _read_vdf(manifest).get("AppState")
            except OSError, ValueError:
                continue
            if not isinstance(state, dict):
                continue
            app_id, name = state.get("appid"), state.get("name")
            if (
                isinstance(app_id, str)
                and _APP_ID.fullmatch(app_id)
                and isinstance(name, str)
                and name
                and not name.casefold().startswith(_RUNTIME_PREFIXES)
            ):
                games.setdefault(app_id, SteamGame(app_id, name))
    return sorted(games.values(), key=lambda game: (game.name.casefold(), game.app_id))


def game_name(app_id: str, games: Sequence[SteamGame]) -> str:
    return next(
        (game.name for game in games if game.app_id == app_id), "Non-Steam game"
    )
