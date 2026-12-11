"""Searchable inline pickers backed by the event probes."""

import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from bazzite_scheduler.actions.apps import installed_apps  # noqa: E402
from bazzite_scheduler.host.bridge import HostError  # noqa: E402
from bazzite_scheduler.triggers import probes, steam  # noqa: E402
from bazzite_scheduler.triggers.event_model import (  # noqa: E402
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


def picker(
    label: str,
    load: Callable[[], Sequence[Choice]],
    select: Callable[[Choice | None], None],
    *,
    any_label: str | None = None,
    current: Choice | None = None,
    missing_note: Callable[[str, Sequence[Choice]], str | None] | None = None,
) -> Gtk.MenuButton:
    button = Gtk.MenuButton(label=label, tooltip_text=label)
    popover = Gtk.Popover()
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    search = Gtk.SearchEntry(placeholder_text="Search")
    content.append(search)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    scroll = Gtk.ScrolledWindow(
        min_content_width=260, max_content_height=290, propagate_natural_height=True
    )
    scroll.set_child(rows)
    content.append(scroll)
    popover.set_child(content)
    button.set_popover(popover)
    choices: list[Choice | None] = []
    message = "Loading…"
    note: str | None = None

    def render(*_: object) -> None:
        while (child := rows.get_first_child()) is not None:
            rows.remove(child)
        query = search.get_text().casefold()
        for choice in choices:
            title = choice[1] if choice is not None else any_label
            if title is None or query not in title.casefold():
                continue
            unavailable = current is not None and choice == current and note is not None
            item = Gtk.Button(
                label=f"{title} · {note}" if unavailable else title,
                has_frame=False,
                sensitive=not unavailable,
            )
            item.connect("clicked", lambda _item, value=choice: picked(value))
            rows.append(item)
        if rows.get_first_child() is None:
            rows.append(Gtk.Label(label=message, wrap=True))

    def picked(choice: Choice | None) -> None:
        popover.popdown()
        select(choice)

    def loaded(result: Sequence[Choice], error: bool) -> bool:
        nonlocal message, note
        note = (
            missing_note(current[0], result)
            if missing_note and current and not error
            else None
        )
        choices[:] = ([None] if any_label else []) + list(result)
        if current is not None and all(
            item is None or item[0] != current[0] for item in choices
        ):
            choices.append(current)
        message = "Choices are unavailable." if error else "No matches."
        render()
        return False

    def refresh(*_: object) -> None:
        nonlocal message, note
        note = None
        message = "Loading…"
        choices.clear()
        render()

        def work() -> None:
            try:
                available = load()
            except HostError, OSError, ValueError:
                GLib.idle_add(loaded, (), True)
            else:
                GLib.idle_add(loaded, available, False)

        threading.Thread(target=work, daemon=True).start()

    popover.connect("show", refresh)
    search.connect("search-changed", render)
    return button


def grouped_menu[K](
    label: str,
    groups: Sequence[tuple[str, Sequence[tuple[K, str]]]],
    select: Callable[[K], None],
) -> Gtk.MenuButton:
    button = Gtk.MenuButton(label=label, halign=Gtk.Align.START)
    popover = Gtk.Popover()
    menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    scroll = Gtk.ScrolledWindow(
        min_content_width=250, max_content_height=420, propagate_natural_height=True
    )
    scroll.set_child(menu)
    popover.set_child(scroll)
    button.set_popover(popover)

    def picked(key: K) -> None:
        popover.popdown()
        select(key)

    for title, items in groups:
        menu.append(Gtk.Label(label=title, xalign=0))
        for key, text in items:
            item = Gtk.Button(label=text, has_frame=False)
            item.connect("clicked", lambda _, choice=key: picked(choice))
            menu.append(item)
    return button
