"""GTK-free event picker inventory and selection helpers."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from bazzite_scheduler.actions.apps import installed_apps
from bazzite_scheduler.triggers import probes, steam
from bazzite_scheduler.triggers.event_model import (
    DeviceRef,
    DriveRef,
    EventKind,
    EventSpec,
)

type Choice = tuple[str, str]
type Choices = tuple[Choice, ...]


def choices_for(kind: EventKind) -> Choices:
    match kind:
        case EventKind.APP_OPENED | EventKind.APP_CLOSED:
            return tuple(
                (app.id.removesuffix(".desktop"), app.name) for app in installed_apps()
            )
        case EventKind.GAME_STARTED | EventKind.GAME_CLOSED:
            return tuple(
                (game.app_id, game.name)
                for game in steam.installed_games(Path.home(), Path("/run/media"))
            )
        case EventKind.WIFI_JOINED | EventKind.WIFI_LEFT:
            return tuple((name, name) for name in probes.known_wifi_networks())
        case EventKind.STORAGE_CONNECTED | EventKind.STORAGE_REMOVED:
            return tuple(
                sorted(
                    {
                        (drive.uuid, drive.label or path.name)
                        for path, drive in probes.drive_ids().items()
                    }
                )
            )
        case EventKind.BLUETOOTH_CONNECTED | EventKind.BLUETOOTH_DISCONNECTED:
            return tuple(
                (device.address, device.name)
                for device in probes.bluetooth_devices()
                if device.paired
            )
        case _:
            return ()


def choose_value(event: EventSpec, choice: Choice | None) -> EventSpec:
    identifier, name = choice if choice is not None else (None, None)
    match event.kind:
        case EventKind.APP_OPENED | EventKind.APP_CLOSED:
            return replace(event, app_id=identifier, app_name=name)
        case EventKind.GAME_STARTED | EventKind.GAME_CLOSED:
            return replace(event, game_id=identifier, game_name=name)
        case EventKind.WIFI_JOINED | EventKind.WIFI_LEFT:
            return replace(event, network=name)
        case EventKind.STORAGE_CONNECTED | EventKind.STORAGE_REMOVED:
            return replace(event, drive=DriveRef(*choice) if choice else None)
        case _:
            return replace(event, device=DeviceRef(*choice) if choice else None)


def picker_choices(
    available: Sequence[Choice], current: Choice | None, *, include_any: bool
) -> list[Choice | None]:
    """Keep a saved choice visible even when it is absent from the inventory."""
    choices: list[Choice | None] = ([None] if include_any else []) + list(available)
    if current is not None and all(
        item is None or item[0] != current[0] for item in choices
    ):
        choices.append(current)
    return choices
