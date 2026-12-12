"""Searchable inline pickers backed by the event probes."""

import threading
from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from bazzite_scheduler.host.bridge import HostError  # noqa: E402
from bazzite_scheduler.ui.model.event_pickers import (  # noqa: E402
    Choice as Choice,
)
from bazzite_scheduler.ui.model.event_pickers import (  # noqa: E402
    choices_for as choices_for,
)
from bazzite_scheduler.ui.model.event_pickers import (  # noqa: E402
    choose_value as choose_value,
)
from bazzite_scheduler.ui.model.event_pickers import (  # noqa: E402
    picker_choices,
)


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
        choices[:] = picker_choices(result, current, include_any=bool(any_label))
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
