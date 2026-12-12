"""Shared GTK controls for automatic workflow conditions."""

from collections.abc import Callable, Sequence
from dataclasses import replace

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

from bazzite_scheduler.triggers.event_model import (  # noqa: E402
    AutomaticOptions,
    ConditionKind,
    ConditionSpec,
    EventKind,
    condition_summary,
)
from bazzite_scheduler.triggers.probes import Capabilities  # noqa: E402
from bazzite_scheduler.triggers.schedule import Weekday, display_weekdays  # noqa: E402
from bazzite_scheduler.ui import event_pickers  # noqa: E402
from bazzite_scheduler.ui.model import conditions_form as form  # noqa: E402
from bazzite_scheduler.ui.model.event_form import IDLE_MINUTES, PERCENTAGES  # noqa: E402
from bazzite_scheduler.ui.model.schedule_form import locale_clock_24h  # noqa: E402


class ConditionsSection(Gtk.Box):  # type: ignore[misc]
    def __init__(
        self,
        options: AutomaticOptions,
        caps: Capabilities,
        change: Callable[[tuple[ConditionSpec, ...]], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._change = change
        self._caps = caps
        self._options = options
        self._make_rows()

    def refresh(self, options: AutomaticOptions) -> None:
        if options.conditions != self._options.conditions:
            self._options = options
            self._make_rows()

    def _make_rows(self) -> None:
        while (child := self.get_first_child()) is not None:
            self.remove(child)
        group = Adw.PreferencesGroup(title=form.TITLE)
        self.append(group)
        for index, condition in enumerate(self._options.conditions):
            if index:
                group.add(Adw.ActionRow(title="and"))
            group.add(self._row(index, condition))
        if note := form.overnight_days_note(self._options):
            self.append(Gtk.Label(label=note, xalign=0, wrap=True))
        button = event_pickers.grouped_menu(
            "Add condition",
            form.GROUPS,
            lambda kind: self._save(form.add_condition(self._options, kind)),
        )
        button.set_sensitive(len(self._options.conditions) < form.MAX_CONDITIONS)
        self.append(button)

    def _save(self, options: AutomaticOptions) -> None:
        if options.conditions != self._options.conditions:
            self._change(options.conditions)

    def _set(self, index: int, condition: ConditionSpec) -> None:
        self._save(form.change_condition(self._options, index, condition))

    def _row(self, index: int, condition: ConditionSpec) -> Adw.ActionRow:
        title = condition_summary(condition, locale_clock_24h())
        row = Adw.ActionRow(title=title, use_markup=False)
        kind = condition.kind
        if note := form.capability_note(condition, self._caps):
            row.set_subtitle(note)
        if kind is ConditionKind.PLUGGED_IN:
            row.set_tooltip_text(
                'Use this condition in place of "Only run when plugged in".'
            )
        if kind in {ConditionKind.BATTERY_AT_LEAST, ConditionKind.BATTERY_BELOW}:
            row.add_suffix(
                self._dropdown(
                    "Battery level",
                    PERCENTAGES,
                    condition.percent or 20,
                    "%",
                    lambda value: self._set(index, replace(condition, percent=value)),
                )
            )
        elif kind is ConditionKind.USER_IDLE:
            row.add_suffix(
                self._dropdown(
                    "Idle duration",
                    IDLE_MINUTES,
                    condition.minutes or 5,
                    " min",
                    lambda value: self._set(index, replace(condition, minutes=value)),
                )
            )
        elif kind is ConditionKind.WEEKDAYS:
            row.add_suffix(self._days(index, condition))
        elif kind is ConditionKind.TIME_BETWEEN:
            row.add_suffix(self._times(index, condition))
        elif kind is ConditionKind.ON_WIFI:
            current = (
                (condition.network, condition.network) if condition.network else None
            )
            row.add_suffix(
                event_pickers.picker(
                    condition.network or "Any Wi-Fi",
                    lambda: event_pickers.choices_for(EventKind.WIFI_JOINED),
                    lambda choice: self._set(
                        index, replace(condition, network=choice[0] if choice else None)
                    ),
                    any_label="Any Wi-Fi",
                    current=current,
                )
            )
        elif kind in {ConditionKind.APP_RUNNING, ConditionKind.APP_NOT_RUNNING}:
            current = (
                (condition.app_id, condition.app_name)
                if condition.app_id and condition.app_name
                else None
            )

            def select_app(choice: event_pickers.Choice | None) -> None:
                if choice:
                    self._set(
                        index, replace(condition, app_id=choice[0], app_name=choice[1])
                    )

            row.add_suffix(
                event_pickers.picker(
                    condition.app_name or "Choose app",
                    lambda: event_pickers.choices_for(EventKind.APP_OPENED),
                    select_app,
                    current=current,
                )
            )
        elif kind is ConditionKind.GAME_RUNNING:
            current = (
                (condition.game_id, condition.game_name)
                if condition.game_id and condition.game_name
                else None
            )
            row.add_suffix(
                event_pickers.picker(
                    condition.game_name or "Any game",
                    lambda: event_pickers.choices_for(EventKind.GAME_STARTED),
                    lambda choice: self._set(
                        index,
                        replace(
                            condition,
                            game_id=choice[0] if choice else None,
                            game_name=choice[1] if choice else None,
                        ),
                    ),
                    any_label="Any game",
                    current=current,
                )
            )
        remove = Gtk.Button(
            icon_name="list-remove-symbolic",
            tooltip_text="Remove condition",
            valign=Gtk.Align.CENTER,
        )
        remove.update_property([Gtk.AccessibleProperty.LABEL], ["Remove condition"])
        remove.connect(
            "clicked", lambda _: self._save(form.remove_condition(self._options, index))
        )
        row.add_suffix(remove)
        return row

    def _days(self, index: int, condition: ConditionSpec) -> Gtk.FlowBox:
        days = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=7
        )

        def toggle(button: Gtk.ToggleButton, day: Weekday) -> None:
            changed = form.with_day(condition, day, button.get_active())
            if changed == condition and not button.get_active():
                button.set_active(True)
            else:
                self._set(index, changed)

        for day in Weekday:
            name = display_weekdays((day,))
            chip = Gtk.ToggleButton(
                label=day.value.title(), active=day in condition.days, tooltip_text=name
            )
            chip.update_property([Gtk.AccessibleProperty.LABEL], [name])
            chip.connect("toggled", toggle, day)
            days.append(chip)
        return days

    def _times(self, index: int, condition: ConditionSpec) -> Gtk.Box:
        fields = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        start = Gtk.Entry(
            text=condition.start.isoformat(timespec="minutes")
            if condition.start
            else "",
            width_chars=5,
            max_width_chars=5,
            placeholder_text="HH:MM",
        )
        end = Gtk.Entry(
            text=condition.end.isoformat(timespec="minutes") if condition.end else "",
            width_chars=5,
            max_width_chars=5,
            placeholder_text="HH:MM",
        )
        start.update_property([Gtk.AccessibleProperty.LABEL], ["Start time"])
        end.update_property([Gtk.AccessibleProperty.LABEL], ["End time"])
        apply = Gtk.Button(label="Apply", tooltip_text="Apply the time window")

        def valid(*_: object) -> None:
            apply.set_sensitive(
                form.with_times(condition, start.get_text(), end.get_text()) is not None
            )

        def commit(*_: object) -> None:
            if updated := form.with_times(condition, start.get_text(), end.get_text()):
                self._set(index, updated)

        for entry in (start, end):
            entry.connect("changed", valid)
            entry.connect("activate", commit)
            fields.append(entry)
        apply.connect("clicked", commit)
        fields.append(apply)
        valid()
        return fields

    @staticmethod
    def _dropdown(
        name: str,
        values: Sequence[int],
        selected: int,
        suffix: str,
        commit: Callable[[int], None],
    ) -> Gtk.DropDown:
        widget = Gtk.DropDown.new_from_strings([f"{value}{suffix}" for value in values])
        widget.set_selected(values.index(selected))
        widget.update_property([Gtk.AccessibleProperty.LABEL], [name])
        widget.connect(
            "notify::selected", lambda item, _: commit(values[item.get_selected()])
        )
        return widget
