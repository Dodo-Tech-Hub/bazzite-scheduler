"""Variables: substitution, built-ins, and the script environment (FR-028 to FR-030, FR-070)."""

import os
import pwd
import re
import socket
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from bazzite_scheduler.engine.contract import FieldType, SettingField
from bazzite_scheduler.engine.model import ItemList, SettingValue, Variable

NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}\Z")

USER_FOLDERS = {
    "XDG_DESKTOP_DIR": "desktop_folder",
    "XDG_DOCUMENTS_DIR": "documents_folder",
    "XDG_DOWNLOAD_DIR": "downloads_folder",
    "XDG_MUSIC_DIR": "music_folder",
    "XDG_PICTURES_DIR": "pictures_folder",
    "XDG_VIDEOS_DIR": "videos_folder",
    "XDG_TEMPLATES_DIR": "templates_folder",
    "XDG_PUBLICSHARE_DIR": "public_folder",
}
EVENT_VARIABLES = (
    "event_name",
    "event_battery_level",
    "event_app_name",
    "event_game_name",
    "event_game_id",
    "event_drive_name",
    "event_device_name",
    "event_network_name",
)
BUILTINS: dict[str, str] = {
    "home": "Your home folder.",
    "user": "Your user name.",
    "host_name": "The name of this computer.",
    "date": "Today's date, like 2026-12-04.",
    "time": "The time now, like 14:05:09.",
    "year": "The year, like 2026.",
    "month": "The month, two digits.",
    "day": "The day of the month, two digits.",
    "hour": "The hour, two digits.",
    "minute": "The minute, two digits.",
    "second": "The second, two digits.",
    "weekday": "The day of the week, 1 for Monday to 7 for Sunday.",
    **{
        name: f"Your {name.removesuffix('_folder')} folder."
        for name in USER_FOLDERS.values()
    },
    **{
        name: "Set by the event that started this run; empty otherwise."
        for name in EVENT_VARIABLES
    },
}

SUBSTITUTED = frozenset(
    {
        FieldType.TEXT,
        FieldType.MULTILINE_TEXT,
        FieldType.TEXT_LIST,
        FieldType.COMMAND,
        FieldType.FILE,
        FieldType.FOLDER,
        FieldType.PATH_LIST,
    }
)
EXPANDED = frozenset({FieldType.FILE, FieldType.FOLDER, FieldType.PATH_LIST})
REFERENCE = re.compile(r"\$\$\{|\$\{([^}]*)\}")


@dataclass(frozen=True)
class VariableValue:
    """Run-time value: `text` is what `${name}` gives, `items` the list it came from."""

    text: str
    items: ItemList | None = None


def is_substituted(field_type: FieldType) -> bool:
    return field_type in SUBSTITUTED


def substitute(text: str, values: Mapping[str, str]) -> str:
    """Replace `${name}` left to right; `$${` gives `${`; inserted text is not scanned again."""

    def replace(match: re.Match[str]) -> str:
        if match.group(0) == "$${":
            return "${"
        return values.get(match.group(1), match.group(0))

    return REFERENCE.sub(replace, text)


def references(text: str) -> list[str]:
    """Names used as `${name}` in `text`, in order, ignoring `$${` escapes."""
    return [m.group(1) for m in REFERENCE.finditer(text) if m.group(0) != "$${"]


def _user_dirs(config_home: Path, home: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    try:
        text = (config_home / "user-dirs.dirs").read_text(encoding="utf-8")
    except OSError:
        return found
    for line in text.splitlines():
        match = re.match(r'^(XDG_[A-Z]+_DIR)="(.*)"\s*$', line.strip())
        if match and match.group(1) in USER_FOLDERS:
            value = match.group(2).replace("$HOME", str(home))
            found[USER_FOLDERS[match.group(1)]] = value.rstrip("/") or "/"
    return found


def builtin_values(moment: datetime, home: Path, config_home: Path) -> dict[str, str]:
    """Every built-in variable, read once (research R15)."""
    values = {
        "home": str(home),
        "user": pwd.getpwuid(os.getuid()).pw_name,
        "host_name": socket.gethostname(),
        "date": f"{moment:%Y-%m-%d}",
        "time": f"{moment:%H:%M:%S}",
        "year": f"{moment:%Y}",
        "month": f"{moment:%m}",
        "day": f"{moment:%d}",
        "hour": f"{moment:%H}",
        "minute": f"{moment:%M}",
        "second": f"{moment:%S}",
        "weekday": str(moment.isoweekday()),
    }
    folders = _user_dirs(config_home, home)
    for name in USER_FOLDERS.values():
        values[name] = folders.get(name, str(home))
    for name in EVENT_VARIABLES:
        values[name] = ""
    return values


def expand_path(value: str, home: Path, working_dir: Path) -> str:
    """`~/x` is below the home folder, a relative path below the working folder."""
    if value == "~" or value.startswith("~/"):
        return str(home / value[2:]) if value != "~" else str(home)
    if Path(value).is_absolute():
        return value
    return str(working_dir / value)


def prepare_settings(
    fields: Sequence[SettingField],
    raw: Mapping[str, SettingValue],
    values: Mapping[str, str],
    *,
    home: Path,
    working_dir: Path,
) -> dict[str, SettingValue]:
    """Substitute variables in the substituted field types, then expand paths."""
    result = dict(raw)
    for field in fields:
        value = result.get(field.key)
        if value is None or not is_substituted(field.type):
            continue
        expand = field.type in EXPANDED
        if isinstance(value, str):
            text = substitute(value, values)
            result[field.key] = (
                expand_path(text, home, working_dir) if expand and text else text
            )
        elif isinstance(value, list):
            items = [substitute(v, values) for v in value]
            result[field.key] = [
                expand_path(v, home, working_dir) if expand and v else v for v in items
            ]
    return result


class RunVariables:
    """The variables of one run: declared ones (with `-D` overrides) and built-ins."""

    def __init__(
        self,
        declared: Sequence[Variable],
        overrides: Mapping[str, str],
        moment: datetime,
        home: Path,
        config_home: Path,
        *,
        event_variables: Mapping[str, str] | None = None,
    ) -> None:
        self._builtin = builtin_values(moment, home, config_home)
        if event_variables is not None:
            self._builtin.update(
                (name, event_variables[name])
                for name in EVENT_VARIABLES
                if name in event_variables
            )
        self._declared = {
            v.name: VariableValue(overrides.get(v.name, v.value)) for v in declared
        }
        self._secret = {v.name for v in declared if v.secret}

    def get(self, name: str) -> VariableValue:
        if name in self._declared:
            return self._declared[name]
        return VariableValue(self._builtin[name])

    def set(self, name: str, value: str | ItemList) -> None:
        if name not in self._declared:
            raise KeyError(name)
        if isinstance(value, ItemList):
            self._declared[name] = VariableValue("\n".join(value.values), value)
        else:
            self._declared[name] = VariableValue(value)

    def is_secret(self, name: str) -> bool:
        return name in self._secret

    def secret_values(self) -> list[str]:
        return [self._declared[n].text for n in self._secret]

    def texts(self) -> dict[str, str]:
        return {**self._builtin, **{n: v.text for n, v in self._declared.items()}}

    def script_env(self) -> dict[str, str]:
        return {f"BS_VAR_{name}": text for name, text in self.texts().items()}
