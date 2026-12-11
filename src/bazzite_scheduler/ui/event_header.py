"""Event trigger controls for the workflow canvas."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Literal

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

from bazzite_scheduler.engine.model import TriggerSettings, Trust  # noqa: E402
from bazzite_scheduler.triggers import probes  # noqa: E402
from bazzite_scheduler.triggers.event_model import (  # noqa: E402
    ConditionSpec,
    EventKind,
    EventSettings,
    EventSpec,
    check,
    event_label,
    parse_options,
    serialize_options,
)
from bazzite_scheduler.triggers.unit_sync import WorkflowStatus  # noqa: E402
from bazzite_scheduler.ui import event_pickers  # noqa: E402
from bazzite_scheduler.ui.conditions_section import ConditionsSection  # noqa: E402
from bazzite_scheduler.ui.model import event_form as form  # noqa: E402
from bazzite_scheduler.ui.model.conditions_form import AUTOMATIC_SWITCHES  # noqa: E402
from bazzite_scheduler.ui.model.document import SetTriggerSettings  # noqa: E402
from bazzite_scheduler.ui.types import EditorContext  # noqa: E402

_APP_KINDS = {EventKind.APP_OPENED, EventKind.APP_CLOSED}
_GAME_KINDS = {EventKind.GAME_STARTED, EventKind.GAME_CLOSED}
_WIFI_KINDS = {EventKind.WIFI_JOINED, EventKind.WIFI_LEFT}
_DRIVE_KINDS = {EventKind.STORAGE_CONNECTED, EventKind.STORAGE_REMOVED}
_BLUETOOTH_KINDS = {EventKind.BLUETOOTH_CONNECTED, EventKind.BLUETOOTH_DISCONNECTED}


def _choice(
    event: EventSpec,
) -> tuple[str, str | None, event_pickers.Choice | None] | None:
    if event.kind in _APP_KINDS:
        return (
            "Choose app",
            None,
            (event.app_id, event.app_name) if event.app_id and event.app_name else None,
        )
    if event.kind in _GAME_KINDS:
        return (
            "Choose game",
            "Any game",
            (event.game_id, event.game_name)
            if event.game_id and event.game_name
            else None,
        )
    if event.kind in _WIFI_KINDS:
        return (
            "Choose Wi-Fi",
            "Any Wi-Fi",
            (event.network, event.network) if event.network else None,
        )
    if event.kind in _DRIVE_KINDS:
        return (
            "Choose drive",
            "Any drive",
            (event.drive.uuid, event.drive.label or event.drive.uuid)
            if event.drive
            else None,
        )
    if event.kind in _BLUETOOTH_KINDS:
        return (
            "Choose device",
            "Any device",
            (event.device.address, event.device.name or event.device.address)
            if event.device
            else None,
        )
    return None


def _combo(
    title: str, labels: Sequence[str], selected: int, change: Callable[[int], None]
) -> Adw.ComboRow:
    row = Adw.ComboRow(
        title=title, model=Gtk.StringList.new(list(labels)), selected=selected
    )
    row.connect("notify::selected", lambda widget, _: change(widget.get_selected()))
    return row


class EventHeader(Gtk.Box):  # type: ignore[misc]
    def __init__(self, context: EditorContext) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.context = context
        self._caps = probes.capabilities()
        self._shown: tuple[TriggerSettings, Trust, bool] | None = None
        self._status: WorkflowStatus | None = None
        self.refresh()

    def refresh(self) -> None:
        document = self.context.document
        workflow = document.workflow
        trigger = workflow.trigger
        snapshot = (trigger, workflow.trust, document.read_only)
        if snapshot == self._shown:
            return
        self._shown = snapshot
        while (child := self.get_first_child()) is not None:
            self.remove(child)

        settings = form.settings_for(trigger, self._caps)
        editable = not document.read_only
        rows = Adw.PreferencesGroup()
        self.append(rows)
        enabled = Adw.SwitchRow(title="Run on events", active=bool(trigger.enabled))
        candidate = self._complete(form.with_settings(trigger, settings))
        issues = check(replace(workflow, trigger=candidate), self._caps)
        enabled.set_sensitive(
            editable
            and workflow.trust is Trust.TRUSTED
            and (bool(trigger.enabled) or not issues)
        )
        if workflow.trust is Trust.UNTRUSTED:
            enabled.set_subtitle("Off until reviewed")
        elif issues:
            enabled.set_subtitle(issues[0].message)
        enabled.connect(
            "notify::active",
            lambda row, _: self._commit(
                replace(candidate, enabled=bool(row.get_active()))
            ),
        )
        rows.add(enabled)

        group = Adw.PreferencesGroup(title="Run when")
        group.set_sensitive(editable)
        self.append(group)
        for index, event in enumerate(settings.events):
            if index:
                group.add(Adw.ActionRow(title="or"))
            group.add(self._event_row(index, event, len(settings.events) > 1))

        add = event_pickers.grouped_menu("Add event", form.EVENT_GROUPS, self._add)
        add.set_sensitive(editable and len(settings.events) < form.MAX_EVENTS)
        self.append(add)
        conditions = ConditionsSection(
            parse_options(trigger.extra), self._caps, self._set_conditions
        )
        conditions.set_sensitive(editable)
        self.append(conditions)

        options = Adw.PreferencesGroup(title="More options")
        options.set_sensitive(editable)
        self.append(options)
        options.add(
            _combo(
                "If still running",
                ["Skip the new run", "Run after the current one"],
                int(settings.if_running == "queue"),
                self._set_overlap,
            )
        )
        options.add(
            _combo(
                "Cooldown",
                ["Off", *(f"{value} min" for value in form.COOLDOWNS[1:])],
                form.COOLDOWNS.index(settings.cooldown_minutes),
                self._set_cooldown,
            )
        )
        notice = Adw.SwitchRow(
            title="Notify on failure", active=trigger.notify_on_failure is not False
        )
        notice.connect(
            "notify::active",
            lambda row, _: self._commit(
                replace(trigger, notify_on_failure=bool(row.get_active()))
            ),
        )
        options.add(notice)
        for key, label in AUTOMATIC_SWITCHES:
            option = Adw.SwitchRow(title=label, active=bool(trigger.extra.get(key)))
            option.connect(
                "notify::active",
                lambda row, _, name=key: self._set_option(name, row.get_active()),
            )
            options.add(option)

        self._diagnostics = Gtk.Label(xalign=0, wrap=True, use_markup=False)
        diagnostics = Gtk.Expander(label="Diagnostics", child=self._diagnostics)
        self.append(diagnostics)
        self.set_status(self._status)

    def set_status(self, status: WorkflowStatus | None) -> None:
        self._status = status
        hits = status.cooldown_hits if status is not None else None
        details = [f"Skipped by cooldown: {hits}"] if hits is not None else []
        if status is not None and status.problems:
            details.extend(status.problems)
        if status is not None and status.reason:
            details.append(status.reason)
        self._diagnostics.set_text("\n".join(details) or "No watcher diagnostics yet.")

    def _event_row(
        self, index: int, event: EventSpec, can_remove: bool
    ) -> Adw.ActionRow:
        row = Adw.ActionRow(title=event_label(event), use_markup=False)
        if note := form.capability_note(event, self._caps):
            row.set_subtitle(note)
        if event.kind in {EventKind.BATTERY_BELOW, EventKind.BATTERY_ABOVE}:
            self._dropdown(
                row,
                "Battery level",
                form.PERCENTAGES,
                event.percent or 20,
                "%",
                lambda value: self._replace(index, replace(event, percent=value)),
            )
        elif event.kind in {EventKind.IDLE, EventKind.BACK_FROM_IDLE}:
            self._dropdown(
                row,
                "Idle duration",
                form.IDLE_MINUTES,
                event.minutes or 5,
                " min",
                lambda value: self._replace(index, replace(event, minutes=value)),
            )
            if event.kind is EventKind.IDLE:
                title = "Count as idle even when an app keeps the screen awake"
                check_box = Gtk.CheckButton(
                    active=event.ignore_inhibitors, tooltip_text=title
                )
                check_box.update_property([Gtk.AccessibleProperty.LABEL], [title])
                check_box.connect(
                    "toggled",
                    lambda button: self._replace(
                        index, replace(event, ignore_inhibitors=button.get_active())
                    ),
                )
                row.add_suffix(check_box)
        elif event.kind is EventKind.SESSION_STARTED:
            items: tuple[Literal["desktop"], Literal["gaming"]] = ("desktop", "gaming")
            choose = Gtk.DropDown.new_from_strings(["Desktop Mode", "Gaming Mode"])
            choose.set_selected(int(event.session == "gaming"))
            choose.update_property([Gtk.AccessibleProperty.LABEL], ["Session"])
            choose.connect(
                "notify::selected",
                lambda widget, _: self._replace(
                    index, replace(event, session=items[widget.get_selected()])
                ),
            )
            row.add_suffix(choose)
        elif data := _choice(event):
            prompt, any_label, current = data
            row.add_suffix(
                event_pickers.picker(
                    current[1] if current else any_label or prompt,
                    lambda: event_pickers.choices_for(event.kind),
                    lambda choice: self._replace(
                        index,
                        event_pickers.choose_value(event, choice),
                    ),
                    any_label=any_label,
                    current=current,
                )
            )
        remove = Gtk.Button(
            icon_name="list-remove-symbolic",
            tooltip_text="Remove event",
            valign=Gtk.Align.CENTER,
        )
        remove.update_property([Gtk.AccessibleProperty.LABEL], ["Remove event"])
        remove.set_sensitive(can_remove)
        remove.connect("clicked", lambda _: self._remove(index))
        row.add_suffix(remove)
        return row

    def _dropdown(
        self,
        row: Adw.ActionRow,
        title: str,
        values: Sequence[int],
        selected: int,
        suffix: str,
        change: Callable[[int], None],
    ) -> None:
        widget = Gtk.DropDown.new_from_strings([f"{value}{suffix}" for value in values])
        widget.set_selected(values.index(selected))
        widget.update_property([Gtk.AccessibleProperty.LABEL], [title])
        widget.connect(
            "notify::selected",
            lambda dropdown, _: change(values[dropdown.get_selected()]),
        )
        row.add_suffix(widget)

    def _complete(self, trigger: TriggerSettings) -> TriggerSettings:
        extra = {**trigger.extra, **serialize_options(parse_options(trigger.extra))}
        return replace(
            trigger,
            notify_on_failure=trigger.notify_on_failure is not False,
            enabled=bool(trigger.enabled),
            extra=extra,
        )

    def _commit(self, trigger: TriggerSettings) -> None:
        workflow = self.context.document.workflow
        trigger = self._complete(trigger)
        if trigger.enabled and (
            workflow.trust is not Trust.TRUSTED
            or check(replace(workflow, trigger=trigger), self._caps)
        ):
            trigger = replace(trigger, enabled=False)
        if trigger != workflow.trigger:
            self.context.edit(SetTriggerSettings(trigger))
        self.refresh()

    def _edit_settings(self, edit: Callable[[EventSettings], EventSettings]) -> None:
        trigger = self.context.document.workflow.trigger
        self._commit(
            form.with_settings(trigger, edit(form.settings_for(trigger, self._caps)))
        )

    def _add(self, kind: EventKind) -> None:
        self._edit_settings(lambda settings: form.add_event(settings, kind))

    def _remove(self, index: int) -> None:
        self._edit_settings(lambda settings: form.remove_event(settings, index))

    def _replace(self, index: int, event: EventSpec) -> None:
        self._edit_settings(
            lambda settings: replace(
                settings,
                events=(*settings.events[:index], event, *settings.events[index + 1 :]),
            )
        )

    def _set_overlap(self, index: int) -> None:
        self._edit_settings(
            lambda settings: replace(settings, if_running="queue" if index else "skip")
        )

    def _set_cooldown(self, index: int) -> None:
        self._edit_settings(
            lambda settings: replace(settings, cooldown_minutes=form.COOLDOWNS[index])
        )

    def _set_option(self, name: str, active: bool) -> None:
        trigger = self.context.document.workflow.trigger
        self._commit(replace(trigger, extra={**trigger.extra, name: bool(active)}))

    def _set_conditions(self, conditions: tuple[ConditionSpec, ...]) -> None:
        trigger = self.context.document.workflow.trigger
        options = replace(parse_options(trigger.extra), conditions=conditions)
        self._commit(
            replace(trigger, extra={**trigger.extra, **serialize_options(options)})
        )
