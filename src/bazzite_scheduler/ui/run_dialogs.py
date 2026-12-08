"""The Show when run dialog: the card's settings for this run only, then Continue or Cancel (FR-053, US7).

Secret settings arrive from the runner as `[hidden]`. The dialog never shows that text and never sends it back: a secret row starts empty, and only a value the person typed is sent.
"""

from collections.abc import Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from bazzite_scheduler.engine import events  # noqa: E402
from bazzite_scheduler.engine.contract import SettingField  # noqa: E402
from bazzite_scheduler.engine.model import SettingValue  # noqa: E402
from bazzite_scheduler.engine.registry import IF_NOBODY_CAN_ANSWER  # noqa: E402
from bazzite_scheduler.engine.runner import HIDDEN  # noqa: E402
from bazzite_scheduler.ui.setting_rows import (  # noqa: E402
    RowContext,
    SettingRow,
    build_row,
)

KEEP_SAVED = "Leave empty to keep the saved value."
type Answer = Callable[[dict[str, SettingValue] | None], None]


class ShowWhenRunDialog(Adw.Dialog):
    """Modal question of a run: `answer` gets the changed settings for Continue, or None for Cancel and Escape."""

    def __init__(
        self,
        title: str,
        event: events.ShowWhenRun,
        variables: Callable[[], Sequence[str]],
        workflows: Callable[[], Sequence[tuple[str, str]]],
        answer: Answer,
    ) -> None:
        super().__init__(title=title, content_width=480, content_height=420)
        self.set_name("show-when-run")
        self._answer = answer
        self._answered = False
        self._closed = False
        # Someone is answering now, so "if nobody can answer" has nothing to say.
        # ponytail: `shown_when` of the fields is not honored here, show every field; honor it with visible_fields once an action needs it.
        self.fields: tuple[SettingField, ...] = tuple(
            f for f in event.fields if f.key != IF_NOBODY_CAN_ANSWER
        )
        # What the dialog shows now, and what the runner showed first (secrets as empty, never `[hidden]`).
        self.initial: dict[str, SettingValue] = {}
        self.values: dict[str, SettingValue] = {}
        for field in self.fields:
            shown = event.settings.get(field.key, field.default)
            if field.secret and shown == HIDDEN:
                shown = ""
            self.initial[field.key] = shown
            self.values[field.key] = shown
        self.rows: dict[str, SettingRow] = {}

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        for field in self.fields:
            row = build_row(field, self._context(field.key, variables, workflows))
            self.rows[field.key] = row
            box.append(row.widget)
            if field.secret:
                row.widget.append(
                    Gtk.Label(
                        label=KEEP_SAVED,
                        xalign=0,
                        css_classes=["dim-label", "caption"],
                        margin_start=12,
                    )
                )
        view = Adw.ToolbarView()
        header = Adw.HeaderBar(
            show_start_title_buttons=False, show_end_title_buttons=False
        )
        self.cancel_button = Gtk.Button(label="Cancel")
        self.continue_button = Gtk.Button(
            label="Continue", css_classes=["suggested-action"]
        )
        self.cancel_button.connect("clicked", lambda _b: self.close())
        self.continue_button.connect("clicked", lambda _b: self.continue_run())
        header.pack_start(self.cancel_button)
        header.pack_end(self.continue_button)
        view.add_top_bar(header)
        view.set_content(
            Gtk.ScrolledWindow(
                child=Adw.Clamp(child=box), hscrollbar_policy=Gtk.PolicyType.NEVER
            )
        )
        self.set_child(view)
        self.set_default_widget(self.continue_button)
        # Closing any other way (Escape) is Cancel.
        self.connect("closed", self._on_closed)

    def _context(
        self,
        key: str,
        variables: Callable[[], Sequence[str]],
        workflows: Callable[[], Sequence[tuple[str, str]]],
    ) -> RowContext:
        def set_(value: SettingValue, _text_like: bool) -> None:
            self.values[key] = value
            self.rows[key].refresh()

        return RowContext(
            get=lambda: self.values[key],
            set=set_,
            end_merge=lambda: None,
            variables=variables,
            workflows=workflows,
        )

    def edits(self) -> dict[str, SettingValue]:
        """Only what the person changed: never an unchanged secret, never `[hidden]`."""
        changed: dict[str, SettingValue] = {}
        for field in self.fields:
            value = self.values[field.key]
            if value == self.initial[field.key] or value == HIDDEN:
                continue
            if field.secret and value == "":
                continue
            changed[field.key] = value
        return changed

    def _on_closed(self, _dialog: Adw.Dialog) -> None:
        self._closed = True
        self._finish(None)

    def _close_now(self) -> None:
        if not self._closed:
            self.force_close()

    def continue_run(self) -> None:
        self._finish(self.edits())
        self._close_now()

    def _finish(self, values: dict[str, SettingValue] | None) -> None:
        if not self._answered:
            self._answered = True
            self._answer(values)

    def close_for_run_end(self) -> None:
        """The run ended without an answer (stopped, timed out): nothing to send."""
        self._answered = True
        self._close_now()


__all__ = ["ShowWhenRunDialog"]
