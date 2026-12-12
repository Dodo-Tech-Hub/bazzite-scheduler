"""Scheduled workflow editor controls (004 FR-011 through FR-015)."""

import re
import threading
import time as system_time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import TriggerSettings, Trust  # noqa: E402
from bazzite_scheduler.host.bridge import HostError  # noqa: E402
from bazzite_scheduler.triggers import probes, systemd  # noqa: E402
from bazzite_scheduler.triggers.event_model import (  # noqa: E402
    ConditionSpec,
    parse_options,
    serialize_options,
)
from bazzite_scheduler.triggers.schedule import (  # noqa: E402
    Schedule,
    ScheduleKind,
    Weekday,
    summary,
)
from bazzite_scheduler.triggers.unit_sync import ScheduleState, WorkflowStatus  # noqa: E402
from bazzite_scheduler.triggers.units import unit_names  # noqa: E402
from bazzite_scheduler.ui.conditions_section import ConditionsSection  # noqa: E402
from bazzite_scheduler.ui.model import schedule_form as form  # noqa: E402
from bazzite_scheduler.ui.model.conditions_form import AUTOMATIC_SWITCHES  # noqa: E402
from bazzite_scheduler.ui.model.document import SetTriggerSettings  # noqa: E402
from bazzite_scheduler.ui.model.schedule_repair import diagnostics_text  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext  # noqa: E402

_KIND_LABELS = {
    ScheduleKind.ONCE: "Once",
    ScheduleKind.EVERY_MINUTES: "Every N minutes",
    ScheduleKind.EVERY_HOURS: "Every N hours",
    ScheduleKind.DAILY: "Every day",
    ScheduleKind.WEEKLY: "Weekly",
    ScheduleKind.MONTHLY: "Monthly",
    ScheduleKind.AT_LOGIN: "At login",
    ScheduleKind.AFTER_BOOT: "After the computer starts",
    ScheduleKind.ADVANCED: "Advanced",
}
_DAY_LABELS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
_STATE_LABELS = {
    ScheduleState.NEEDS_REVIEW: "Off until reviewed",
    ScheduleState.NEEDS_REPAIR: "Needs repair",
    ScheduleState.RUNNING: "Running",
    ScheduleState.PAUSED: "Paused",
    ScheduleState.FINISHED: "Finished",
}
_DST_HELP = "On the day the clocks go forward, this time does not exist and that run is skipped."


def _label(name: str) -> Gtk.Label:
    return Gtk.Label(name=name, xalign=0, wrap=True, use_markup=False)


def _list() -> Gtk.ListBox:
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    rows.add_css_class("boxed-list")
    return rows


def _combo(
    title: str, labels: Sequence[str], selected: int, change: Callable[[int], None]
) -> Adw.ComboRow:
    row = Adw.ComboRow(
        title=title, model=Gtk.StringList.new(list(labels)), selected=selected
    )

    def selection_changed(current: Adw.ComboRow, _: object) -> None:
        index = current.get_selected()
        if 0 <= index < len(labels):
            change(index)

    row.connect("notify::selected", selection_changed)
    return row


def _zone() -> ZoneInfo | None:
    try:
        with Path("/etc/localtime").open("rb") as data:
            return ZoneInfo.from_file(data)
    except OSError, ValueError:
        return None


def _parse_time(text: str) -> time | None:
    match = re.fullmatch(r"(\d{1,2}):(\d\d)(?:\s*(AM|PM))?", text.strip().upper())
    if match is None:
        return None
    hour, minute, period = match.groups()
    hours = int(hour)
    if period:
        if not 1 <= hours <= 12:
            return None
        hours = hours % 12 + (12 if period == "PM" else 0)
    try:
        return time(hours, int(minute))
    except ValueError:
        return None


class ScheduleHeader(Gtk.Box):  # type: ignore[misc]
    def __init__(self, context: EditorContext) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.context = context
        self._stored = context.document.workflow.trigger
        self._draft = form.form_for_trigger(self._stored)
        self._clock_24h = form.locale_clock_24h()
        self._status: WorkflowStatus | None = None
        self._timer = 0
        self._revision = 0
        self._diagnostics_revision = 0
        self._busy = False
        self._pending = False
        self._save_draft = False
        self._enable_after_validation = False
        self._closed = False
        self._updating = False
        self._clock_requested = False
        self._read_only = context.document.read_only
        self._time_row: Adw.EntryRow | None = None

        rows = _list()
        self.append(rows)
        self._switch = Adw.SwitchRow(title="Run on schedule", name="schedule-enabled")
        self._switch.connect("notify::active", self._enabled_changed)
        rows.append(self._switch)
        self._edit_button = Gtk.Button(
            label="Edit Schedule",
            halign=Gtk.Align.START,
        )
        self._edit_button.connect("clicked", self._toggle_details)
        self.append(self._edit_button)
        self._summary = _label("schedule-summary")
        self._next = _label("schedule-next-run")
        self.append(self._summary)
        self.append(self._next)

        self._error = _label("schedule-validity")
        self.append(self._error)
        self._details = Gtk.Revealer()
        self.append(self._details)
        self._expanded = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scroll = Gtk.ScrolledWindow(
            child=self._expanded,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            max_content_height=400,
            propagate_natural_height=True,
        )
        self._details.set_child(scroll)

        self._fields = _list()
        self._expanded.append(self._fields)
        self._preview = _label("schedule-preview")
        self._notes = _label("schedule-notes")
        self._expanded.append(self._preview)
        self._expanded.append(self._notes)
        self._help = _label("schedule-help")
        self._help.set_text(_DST_HELP)
        self._help.add_css_class("dim-label")
        self._expanded.append(self._help)
        self._conditions = ConditionsSection(
            parse_options(self._stored.extra),
            probes.capabilities(),
            self._set_conditions,
        )
        self._expanded.append(self._conditions)
        self._options_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._expanded.append(self._options_host)
        self._build_diagnostics()
        self._rebuild()
        self.refresh()

    def expand(self) -> None:
        if self._closed:
            return
        if not self._details.get_reveal_child():
            self._details.set_reveal_child(True)
            self._edit_button.set_label("Hide Schedule")
            self._queue_validation()
        if not self._clock_requested:
            self._clock_requested = True
            # ponytail: use the Settings portal, then the locale fallback when the portal key is unavailable (research S16).
            Gio.bus_get(Gio.BusType.SESSION, None, self._read_clock)

    def _toggle_details(self, _button: Gtk.Button) -> None:
        if self._details.get_reveal_child():
            self._details.set_reveal_child(False)
            self._edit_button.set_label("Edit Schedule")
        else:
            self.expand()

    def close(self) -> None:
        self._closed = True
        self._cancel_validation()

    def refresh(self) -> None:
        if self._closed:
            return
        document = self.context.document
        trigger = document.workflow.trigger
        became_editable = self._read_only and not document.read_only
        self._read_only = document.read_only
        changed = trigger.schedule != self._stored.schedule
        self._stored = trigger
        if changed:
            self._cancel_validation()
            self._save_draft = False
            self._enable_after_validation = False
            self._draft = form.form_for_trigger(trigger)
            self._rebuild()
            self._show_result(form.ScheduleFormResult())
            if self._details.get_reveal_child():
                self._queue_validation()
            if self._diagnostics.get_expanded():
                self._load_diagnostics()
        self._updating = True
        self._switch.set_active(self._enable_after_validation or bool(trigger.enabled))
        self._notify.set_active(form.notify_on_failure_enabled(trigger))
        for key, row in self._automatic_switches.items():
            row.set_active(trigger.extra.get(key) is True)
        self._conditions.refresh(parse_options(trigger.extra))
        self._updating = False
        self._switch.set_sensitive(
            not document.read_only and document.workflow.trust is Trust.TRUSTED
        )
        self._fields.set_sensitive(not document.read_only)
        self._conditions.set_sensitive(not document.read_only)
        self._options_host.set_sensitive(not document.read_only)
        if became_editable and (self._save_draft or self._enable_after_validation):
            self._queue_validation()
        self._update_status()

    def set_status(self, status: WorkflowStatus | None) -> None:
        if self._closed or self._status == status:
            return
        self._status = status
        self._update_status()
        if self._diagnostics.get_expanded():
            self._load_diagnostics()

    def _update_status(self) -> None:
        workflow = self.context.document.workflow
        status = self._status
        message = ""
        if workflow.trust != Trust.TRUSTED:
            message = "Off until reviewed"
        elif not self._stored.enabled:
            message = "Paused"
        elif status is not None and status.workflow_id == workflow.id:
            timer = systemd.TimerInfo(status.next, status.last_trigger)
            message = (
                _STATE_LABELS.get(status.state)
                or form.next_run_line(
                    form.form_for_trigger(self._stored),
                    timer,
                    datetime.now().astimezone(),
                    self._clock_24h,
                )
                or ""
            )
        self._set_line(self._next, message)

    @staticmethod
    def _set_line(label: Gtk.Label, text: str) -> None:
        label.set_text(text)
        label.set_visible(bool(text))

    def _rebuild(self) -> None:
        draft = self._draft
        self._time_row = None
        while (child := self._fields.get_first_child()) is not None:
            self._fields.remove(child)
        kind = _combo(
            "Schedule kind",
            tuple(_KIND_LABELS.values()),
            list(ScheduleKind).index(draft.kind),
            self._kind_changed,
        )
        kind.set_name("schedule-kind")
        self._fields.append(kind)
        for field in form.visible_fields(draft.kind):
            self._add_field(field)
        self._rebuild_options()
        self._set_line(self._summary, self._draft_summary())

    def _draft_summary(self) -> str:
        if self._draft.kind == ScheduleKind.ADVANCED:
            return ""
        return summary(self._draft, self._clock_24h) or ""

    def _clock_text(self, value: time) -> str:
        if self._clock_24h:
            return value.isoformat(timespec="minutes")
        return f"{value.hour % 12 or 12}:{value.minute:02d} {'AM' if value.hour < 12 else 'PM'}"

    def _add_field(self, field: str) -> None:
        draft = self._draft
        match field:
            case "date":
                row = Adw.ActionRow(title="Date")
                picker = Gtk.Calendar()
                if draft.date is not None:
                    day = draft.date
                    picker.select_day(
                        GLib.DateTime.new_local(day.year, day.month, day.day, 12, 0, 0)
                    )
                popover = Gtk.Popover(child=picker)
                button = Gtk.MenuButton(
                    label=draft.date.isoformat() if draft.date else "Pick a date",
                    popover=popover,
                    valign=Gtk.Align.CENTER,
                    name="schedule-date",
                )
                button.update_property(
                    [Gtk.AccessibleProperty.LABEL], ["Schedule date"]
                )

                def select_date(calendar: Gtk.Calendar) -> None:
                    value = calendar.get_date()
                    day = datetime(
                        value.get_year(), value.get_month(), value.get_day_of_month()
                    ).date()
                    button.set_label(day.isoformat())
                    self._change(replace(self._draft, date=day))

                picker.connect("day-selected", select_date)
                row.add_suffix(button)
                self._fields.append(row)
            case "time":
                self._time_row = self._entry(
                    "Time",
                    "schedule-time",
                    self._clock_text(draft.time) if draft.time is not None else "",
                    lambda new: self._change(
                        replace(self._draft, time=_parse_time(new))
                    ),
                )
            case "expression":
                self._entry(
                    "Calendar expression",
                    "schedule-expression",
                    draft.expression or "",
                    lambda new: self._change(replace(self._draft, expression=new)),
                )
            case "weekdays":
                row = Adw.ActionRow(title="Days of the week")
                buttons = Gtk.Box(spacing=3, valign=Gtk.Align.CENTER)
                for weekday, title in zip(Weekday, _DAY_LABELS, strict=True):
                    button = Gtk.ToggleButton(
                        label=title[:2], active=weekday in draft.weekdays
                    )
                    button.update_property([Gtk.AccessibleProperty.LABEL], [title])
                    button.connect("toggled", self._weekday_changed, weekday)
                    buttons.append(button)
                row.add_suffix(buttons)
                self._fields.append(row)
            case "interval":
                minutes = draft.kind == ScheduleKind.EVERY_MINUTES
                choices = (
                    (1, 2, 5, 10, 15, 20, 30) if minutes else (1, 2, 3, 4, 6, 8, 12)
                )
                selected = (
                    choices.index(draft.interval or 1)
                    if draft.interval in choices
                    else 0
                )
                self._fields.append(
                    _combo(
                        "Minutes" if minutes else "Hours",
                        [str(value) for value in choices],
                        selected,
                        lambda idx: self._change(
                            replace(self._draft, interval=choices[idx])
                        ),
                    )
                )
            case "day_of_month":
                names = [str(value) for value in range(1, 32)] + ["Last day"]
                selected = (
                    31
                    if draft.day_of_month == "last"
                    else (draft.day_of_month or 1) - 1
                )
                self._fields.append(
                    _combo(
                        "Day of the month",
                        names,
                        selected,
                        lambda idx: self._change(
                            replace(
                                self._draft,
                                day_of_month="last" if idx == 31 else idx + 1,
                            )
                        ),
                    )
                )
            case "delay_minutes":
                row = Adw.ActionRow(title="Delay after start in minutes")
                spin = Gtk.SpinButton.new_with_range(0, 60, 1)
                spin.set_valign(Gtk.Align.CENTER)
                spin.set_value(draft.delay_minutes or 0)
                spin.update_property(
                    [Gtk.AccessibleProperty.LABEL], ["Delay after start in minutes"]
                )
                spin.connect(
                    "value-changed",
                    lambda widget: self._change(
                        replace(self._draft, delay_minutes=widget.get_value_as_int())
                    ),
                )
                row.add_suffix(spin)
                self._fields.append(row)

    def _entry(
        self, title: str, name: str, text: str, change: Callable[[str], None]
    ) -> Adw.EntryRow:
        row = Adw.EntryRow(title=title, name=name, text=text)
        row.connect("changed", lambda current: change(current.get_text()))
        self._fields.append(row)
        return row

    def _rebuild_options(self) -> None:
        draft = self._draft
        expanded = getattr(self, "_options", None)
        was_expanded = expanded is not None and expanded.get_expanded()
        if (child := self._options_host.get_first_child()) is not None:
            self._options_host.remove(child)
        rows = _list()
        self._options_host.append(rows)
        self._options = Adw.ExpanderRow(title="More options", expanded=was_expanded)
        rows.append(self._options)
        fields = form.option_fields(draft.kind)
        if "catch_up" in fields:
            catch_up = Adw.SwitchRow(
                title="Catch up missed runs", active=draft.catch_up
            )
            catch_up.connect(
                "notify::active",
                lambda row, _: self._change(
                    replace(self._draft, catch_up=row.get_active())
                ),
            )
            self._options.add_row(catch_up)
        if "random_delay_minutes" in fields:
            choices = form.RANDOM_DELAY_CHOICES
            delay = (
                choices.index(draft.random_delay_minutes)
                if draft.random_delay_minutes in choices
                else 0
            )
            self._options.add_row(
                _combo(
                    "Random delay",
                    ["None", *(f"Up to {value} min" for value in choices[1:])],
                    delay,
                    lambda idx: self._change(
                        replace(self._draft, random_delay_minutes=choices[idx])
                    ),
                )
            )

        row = Adw.ActionRow(title="If still running")
        buttons = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        primary = None
        for value, label in form.IF_RUNNING_CHOICES:
            button = Gtk.CheckButton(label=label, active=value == draft.if_running)
            if primary is None:
                primary = button
            else:
                button.set_group(primary)
            button.connect("toggled", self._overlap_changed, value)
            buttons.append(button)
        row.add_suffix(buttons)
        self._options.add_row(row)
        self._notify = Adw.SwitchRow(
            title=form.NOTIFY_ON_FAILURE_LABEL,
            active=form.notify_on_failure_enabled(self._stored),
        )
        self._notify.connect("notify::active", self._notify_changed)
        self._options.add_row(self._notify)
        self._automatic_switches: dict[str, Adw.SwitchRow] = {}
        for key, title in AUTOMATIC_SWITCHES:
            option = Adw.SwitchRow(
                title=title, active=self._stored.extra.get(key) is True
            )
            option.connect(
                "notify::active",
                lambda row, _, name=key: self._set_automatic_option(
                    name, row.get_active()
                ),
            )
            self._options.add_row(option)
            self._automatic_switches[key] = option

    def _kind_changed(self, index: int) -> None:
        self._change(
            form.with_kind(
                self._draft, list(ScheduleKind)[index], datetime.now().astimezone()
            )
        )
        self._rebuild()

    def _weekday_changed(self, button: Gtk.ToggleButton, day: Weekday) -> None:
        values = set(self._draft.weekdays)
        if button.get_active():
            values.add(day)
        else:
            values.discard(day)
        self._change(
            replace(
                self._draft, weekdays=tuple(item for item in Weekday if item in values)
            )
        )

    def _overlap_changed(self, button: Gtk.CheckButton, value: str) -> None:
        if button.get_active():
            self._change(
                replace(self._draft, if_running="queue" if value == "queue" else "skip")
            )

    def _enabled_changed(self, row: Adw.SwitchRow, _: object) -> None:
        if self._updating:
            return
        active = bool(row.get_active())
        if active and self._stored.schedule is None:
            self._enable_after_validation = True
            self.expand()
            self._queue_validation()
        else:
            self._enable_after_validation = False
            self._commit(replace(self._stored, enabled=active))
        self._update_status()

    def _notify_changed(self, row: Adw.SwitchRow, _: object) -> None:
        if not self._updating:
            self._commit(
                replace(self._stored, notify_on_failure=bool(row.get_active()))
            )

    def _set_automatic_option(self, name: str, enabled: bool) -> None:
        if not self._updating:
            self._commit(
                replace(self._stored, extra={**self._stored.extra, name: bool(enabled)})
            )

    def _set_conditions(self, conditions: tuple[ConditionSpec, ...]) -> None:
        options = replace(parse_options(self._stored.extra), conditions=conditions)
        self._commit(
            replace(
                self._stored, extra={**self._stored.extra, **serialize_options(options)}
            )
        )

    def _commit(self, trigger: TriggerSettings) -> None:
        old = self._stored
        if old == trigger:
            return
        self._stored = trigger
        if not self.context.edit(SetTriggerSettings(trigger)):
            self._stored = old
            self.refresh()
        elif old.schedule != trigger.schedule and self._diagnostics.get_expanded():
            self._load_diagnostics()

    def _change(self, draft: Schedule) -> None:
        if (
            self._closed
            or self._updating
            or self.context.document.read_only
            or self._draft == draft
        ):
            return
        self._draft = draft
        self._save_draft = True
        self._queue_validation()

    def _cancel_validation(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._revision += 1
        self._pending = False

    def _queue_validation(self) -> None:
        self._cancel_validation()
        self._set_line(self._error, "")
        self._set_line(self._preview, "")
        self._set_line(self._notes, "")
        self._set_line(self._summary, self._draft_summary())
        self._timer = GLib.timeout_add(300, self._start_validation)

    def _start_validation(self) -> bool:
        self._timer = 0
        if self._busy:
            self._pending = True
            return False
        self._busy = True
        self._pending = False
        revision, draft, clock_24h = self._revision, self._draft, self._clock_24h

        def worker() -> None:
            zone = _zone()
            now = datetime.now(zone).astimezone(zone)
            result = form.check_draft(draft, now, clock_24h, zone)
            GLib.idle_add(self._finish_validation, revision, result)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def _finish_validation(
        self, revision: int, result: form.ScheduleFormResult
    ) -> bool:
        self._busy = False
        if self._closed:
            return False
        if revision == self._revision:
            self._show_result(result)
            trigger = result.trigger_for_save(
                self._stored, enable=self._enable_after_validation
            )
            if trigger is not None and (
                self._save_draft or self._enable_after_validation
            ):
                if not self.context.document.read_only:
                    self._save_draft = False
                    self._enable_after_validation = False
                    self._commit(trigger)
            elif self._enable_after_validation:
                self._enable_after_validation = False
                self.refresh()
        if self._pending:
            self._start_validation()
        return False

    def _show_result(self, result: form.ScheduleFormResult) -> None:
        self._set_line(self._error, result.error or result.validity or "")
        self._set_line(self._summary, result.summary or self._draft_summary())
        system_time.tzset()
        now = datetime.now().astimezone()
        preview = "\n".join(
            form.format_run_time(
                value, now.replace(tzinfo=value.tzinfo), self._clock_24h
            )
            for value in (upcoming.astimezone() for upcoming in result.next_times)
        )
        self._set_line(self._preview, f"Upcoming runs\n{preview}" if preview else "")
        self._set_line(self._notes, "\n".join(result.notes))

    def _read_clock(self, _: object, result: Gio.AsyncResult) -> None:
        if self._closed:
            return
        try:
            connection = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        connection.call(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Settings",
            "Read",
            GLib.Variant("(ss)", ("org.gnome.desktop.interface", "clock-format")),
            GLib.VariantType.new("(v)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self._apply_clock,
        )

    def _apply_clock(
        self, connection: Gio.DBusConnection, result: Gio.AsyncResult
    ) -> None:
        if self._closed:
            return
        try:
            setting = connection.call_finish(result).unpack()[0]
        except GLib.Error:
            return
        if setting in ("12h", "24h") and (setting == "24h") != self._clock_24h:
            self._clock_24h = setting == "24h"
            if self._time_row is not None and self._draft.time is not None:
                self._updating = True
                self._time_row.set_text(self._clock_text(self._draft.time))
                self._updating = False
            self._queue_validation()
            self._update_status()

    def _build_diagnostics(self) -> None:
        rows = _list()
        self._expanded.append(rows)
        self._diagnostics = Adw.ExpanderRow(title="Managed by systemd")
        rows.append(self._diagnostics)
        detail = Adw.ActionRow()
        self._diagnostic_text = _label("schedule-diagnostics")
        detail.set_child(self._diagnostic_text)
        self._diagnostics.add_row(detail)
        copy = Gtk.Button(label="Copy diagnostics", valign=Gtk.Align.CENTER)
        copy.connect(
            "clicked",
            lambda _: self.get_clipboard().set(self._diagnostic_text.get_text()),
        )
        copy_row = Adw.ActionRow()
        copy_row.add_suffix(copy)
        self._diagnostics.add_row(copy_row)
        self._diagnostics.connect(
            "notify::expanded",
            lambda row, _: self._load_diagnostics() if row.get_expanded() else None,
        )

    def _load_diagnostics(self) -> None:
        workflow = self.context.document.workflow
        names = unit_names(workflow.id, form.form_for_trigger(self._stored).kind)
        self._diagnostics_revision += 1
        revision = self._diagnostics_revision
        status = self._status
        self._diagnostic_text.set_text(diagnostics_text(names, workflow.trust, status))

        def worker() -> None:
            try:
                states = systemd.show(names)
                report = diagnostics_text(names, workflow.trust, status, states)
            except HostError as error:
                report = diagnostics_text(
                    names, workflow.trust, status, error=str(error)
                )
            GLib.idle_add(self._finish_diagnostics, revision, report)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_diagnostics(self, revision: int, report: str) -> bool:
        if not self._closed and revision == self._diagnostics_revision:
            self._diagnostic_text.set_text(report)
        return False
