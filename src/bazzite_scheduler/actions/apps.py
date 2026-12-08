"""Apps and System actions: Launch Application and Quit Application (contracts/actions.md rows 13 and 14)."""

import json
import re
from dataclasses import dataclass
from time import monotonic, sleep

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    CheckInput,
    Description,
    FieldType,
    Option,
    Problem,
    RunContext,
    SettingField,
    Settings,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand

CATEGORY = "Apps and System"
APP_TOUCH = Touch(TouchKind.APP)
OWN_APP_ID = "io.github.dodotechhub.bazzitescheduler"
STEAM_ID = re.compile(r"^[0-9]{1,10}$")
LAUNCHER = 'exec "$@" >/dev/null 2>&1'
POLL_SECONDS = 0.5


def _app_id(value: str) -> str:
    return value.removesuffix(".desktop")


@dataclass(frozen=True)
class InstalledApp:
    id: str
    name: str
    icon: str


# Prints `<file>:<Key>=<value>` for the keys of every desktop file the host's app menu may use.
LIST_APPS = (
    "for d in /usr/share/applications /var/lib/flatpak/exports/share/applications "
    '"$HOME/.local/share/flatpak/exports/share/applications" '
    '"$HOME/.local/share/applications"; do '
    'grep -H -E "^(Name|Icon|NoDisplay|Hidden)=" "$d"/*.desktop 2>/dev/null; done; true'
)


def parse_apps(output: str) -> list[InstalledApp]:
    """Apps from `LIST_APPS` output: the first value of each key per file wins, the first file of an id wins, NoDisplay and Hidden files are left out."""
    files: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        path, found, rest = line.partition(".desktop:")
        key, _, value = rest.partition("=")
        if found:
            files.setdefault(path, {}).setdefault(key, value)
    apps: dict[str, InstalledApp] = {}
    for path, keys in files.items():
        app_id = path.rsplit("/", 1)[-1]
        if "true" in (keys.get("NoDisplay"), keys.get("Hidden")) or not keys.get(
            "Name"
        ):
            continue
        apps.setdefault(
            app_id, InstalledApp(app_id, keys["Name"], keys.get("Icon", ""))
        )
    return sorted(apps.values(), key=lambda a: a.name.casefold())


def installed_apps() -> list[InstalledApp]:
    """The apps in the host's app menu, by name; raises `HostError` when the host cannot be reached (editor App setting, research R5)."""
    result = bridge.run(HostCommand("sh", ["-c", LIST_APPS], timeout=15))
    return parse_apps(result.stdout)


# 13. Launch Application


def _launch(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    paths: list[str] = []
    steam = settings["launch"] == "steam_game"
    if steam:
        app_id = str(settings["steam_app_id"])
        if not STEAM_ID.match(app_id):
            raise ActionError(f'"{app_id}" is not a Steam App ID.')
        arguments = ["steam", f"steam://rungameid/{app_id}"]
        failure = "Steam could not be started. Is Steam installed?"
    else:
        name = str(settings["app"])
        arguments = [name]
        failure = (
            f'The app "{name}" could not be started. It may no longer be installed.'
        )
        if settings["open_files"] and items.kind is Kind.FILE:
            paths = list(items.values)
    result = ctx.run_host(
        "sh", ["-c", LAUNCHER, "sh", "gtk-launch", *arguments, *paths]
    )
    if result.exit_status == 127:
        raise ActionError('The program "gtk-launch" was not found on the host system.')
    if result.exit_status != 0:
        raise ActionError(failure)
    ctx.log(f'Started "{arguments[0]}"' if not steam else "Started the Steam game")
    return items


def _check_launch(check: CheckInput) -> list[Problem]:
    if check.settings.get("launch") != "steam_game":
        return []
    value = str(check.settings.get("steam_app_id", ""))
    if "${" in value or STEAM_ID.match(value):
        return []
    return [
        Problem("The Steam App ID must be a number, as in the game's store address.")
    ]


LAUNCH = ActionDefinition(
    id="apps.launch",
    version=1,
    name="Launch Application",
    category=CATEGORY,
    description=Description(
        summary="Starts an app, or a Steam game through Steam.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="Launch: an app or a Steam game. Open input files with the app: hands the input files to the app.",
    ),
    keywords=("start", "open", "run", "game", "steam", "play"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    runs_on_host=True,
    settings=(
        SettingField(
            key="launch",
            label="Launch",
            type=FieldType.CHOICE,
            default="app",
            options=(Option("app", "An app"), Option("steam_game", "A Steam game")),
        ),
        SettingField(
            key="app",
            label="App",
            type=FieldType.APP,
            default="",
            required=True,
            touch=APP_TOUCH,
            shown_when=("launch", "app"),
        ),
        SettingField(
            key="open_files",
            label="Open input files with the app",
            type=FieldType.SWITCH,
            default=False,
            shown_when=("launch", "app"),
        ),
        SettingField(
            key="steam_app_id",
            label="App ID",
            type=FieldType.TEXT,
            default="",
            required=True,
            help="The number in the game's Steam store address.",
            touch=APP_TOUCH,
            shown_when=("launch", "steam_game"),
        ),
    ),
    check=_check_launch,
    run=_launch,
)


# 14. Quit Application


def escape_unit(text: str) -> str:
    """systemd's unit name escaping: `-` and anything unusual becomes `\\xHH`."""
    out: list[str] = []
    for index, byte in enumerate(text.encode()):
        char = chr(byte)
        if (
            (char.isascii() and char.isalnum())
            or char in ":_"
            or (char == "." and index)
        ):
            out.append(char)
        else:
            out.append(f"\\x{byte:02x}")
    return "".join(out)


def unit_pattern(app_id: str) -> re.Pattern[str]:
    escaped = re.escape(escape_unit(_app_id(app_id)))
    return re.compile(
        rf"^app-(?:(?:gnome|flatpak|glib|kde)-)?{escaped}(?:-[0-9]+\.scope|@[^.]+\.service)$"
    )


def _quit(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    app = str(settings["app"])
    if _app_id(app) == OWN_APP_ID:
        raise ActionError("This app cannot quit itself.")
    listing = ctx.run_host(
        "systemctl",
        [
            "--user",
            "list-units",
            "--type=scope,service",
            "--state=active",
            "--plain",
            "--no-legend",
            "-o",
            "json",
            "app-*",
        ],
    )
    if listing.exit_status != 0:
        raise ActionError("The running apps could not be listed.")
    try:
        found = json.loads(listing.stdout or "[]")
    except ValueError as error:
        raise ActionError("The running apps could not be listed.") from error
    pattern = unit_pattern(app)
    units = [
        u["unit"]
        for u in found
        if isinstance(u, dict) and pattern.match(str(u.get("unit", "")))
    ]
    if not units:
        ctx.log(f'"{app}" was not running.')
        return items
    signal = "SIGKILL" if settings["how"] == "force" else "SIGTERM"
    ctx.run_host("systemctl", ["--user", "kill", f"--signal={signal}", "--", *units])
    end = monotonic() + float(str(settings["wait"]))
    while True:
        active = ctx.run_host("systemctl", ["--user", "is-active", "--", *units])
        if not any(line == "active" for line in active.stdout.split()):
            ctx.log(f'"{app}" quit.')
            return items
        if monotonic() >= end or ctx.stop_requested():
            break
        sleep(POLL_SECONDS)
    if settings["how"] == "force":
        ctx.log(f'"{app}" is still running after the wait.')
        return items
    raise ActionError("The app did not quit.")


def _check_quit(check: CheckInput) -> list[Problem]:
    if _app_id(str(check.settings.get("app", ""))) == OWN_APP_ID:
        return [Problem("This app cannot quit itself.")]
    return []


QUIT = ActionDefinition(
    id="apps.quit",
    version=1,
    name="Quit Application",
    category=CATEGORY,
    description=Description(
        summary="Closes a running app.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="How: ask the app to quit, or force it. Wait up to: seconds to wait for it to close. An app that is not running counts as done. Some apps close without asking to save changes.",
    ),
    keywords=("close", "stop", "kill", "exit"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    runs_on_host=True,
    settings=(
        SettingField(
            key="app",
            label="App",
            type=FieldType.APP,
            default="",
            required=True,
            touch=APP_TOUCH,
        ),
        SettingField(
            key="how",
            label="How",
            type=FieldType.CHOICE,
            default="ask",
            options=(
                Option("ask", "Ask the app to quit"),
                Option("force", "Force quit"),
            ),
        ),
        SettingField(
            key="wait",
            label="Wait up to",
            type=FieldType.NUMBER,
            default=10,
            integer=True,
            minimum=1,
            maximum=600,
            unit="seconds",
        ),
    ),
    check=_check_quit,
    run=_quit,
)
