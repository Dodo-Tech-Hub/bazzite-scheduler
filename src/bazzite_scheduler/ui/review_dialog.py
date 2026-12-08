"""The review dialog: what an untrusted workflow does, per card in run order, before it may run (FR-056 to FR-059)."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from bazzite_scheduler.ui.model.review import (  # noqa: E402
    ASKS_A_PERSON,
    DELETES_PERMANENTLY,
    ReviewGroup,
    ReviewTouchView,
    ReviewView,
)

CALLOUT_ICONS = {
    DELETES_PERMANENTLY: "edit-delete-symbolic",
    "Runs on the host": "utilities-terminal-symbolic",
}
INTRO = "This workflow came from a file. These are the things it does and uses. It runs only after you trust it."


def _callout(text: str) -> Gtk.Box:
    """Icon and text, never color alone (FR-058)."""
    box = Gtk.Box(spacing=6, css_classes=["callout"])
    box.append(Gtk.Image(icon_name=CALLOUT_ICONS.get(text, "dialog-warning-symbolic")))
    box.append(Gtk.Label(label=text, xalign=0, css_classes=["heading"]))
    return box


def _touch_row(touch: ReviewTouchView) -> Gtk.Widget:
    box = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=4,
        margin_top=8,
        margin_bottom=8,
        margin_start=12,
        margin_end=12,
    )
    head = Gtk.Box(spacing=8)
    head.append(
        Gtk.Label(label=touch.label, xalign=0, hexpand=True, css_classes=["heading"])
    )
    if touch.operation:
        head.append(
            Gtk.Label(
                label=touch.operation,
                css_classes=["error"]
                if touch.callout == DELETES_PERMANENTLY
                else ["dim-label"],
            )
        )
    box.append(head)
    if touch.value:
        box.append(
            Gtk.Label(
                label=touch.value,
                xalign=0,
                wrap=True,
                selectable=True,
                css_classes=["monospace"] if touch.monospace else [],
            )
        )
    if touch.callout:
        box.append(_callout(touch.callout))
    if touch.hidden_callout:
        box.append(_callout(touch.hidden_callout))
    return Adw.PreferencesRow(child=box, activatable=False)


def _group(group: ReviewGroup) -> Adw.PreferencesGroup:
    flags = [
        t
        for t, on in (
            ("Runs on the host", group.runs_on_host),
            (ASKS_A_PERSON, group.needs_person),
            ("Disabled: does not run until it is enabled", group.disabled),
        )
        if on
    ]
    widget = Adw.PreferencesGroup(
        # Adw.PreferencesGroup has no use-markup switch, so the file's text is escaped.
        title=GLib.markup_escape_text(group.accessible_name),
        description=". ".join(flags),
    )
    widget.set_name(f"review-step-{group.number}")
    widget.update_property([Gtk.AccessibleProperty.LABEL], [group.accessible_name])
    for callout in group.callouts:
        widget.add(_callout(callout))
    if not group.touches:
        widget.add(Adw.ActionRow(title="Nothing else is touched", activatable=False))
    for touch in group.touches:
        widget.add(_touch_row(touch))
    return widget


class ReviewDialog(Adw.Dialog):
    """Name `review`. Cancel is focused first; only the Trust button calls `on_trust`."""

    def __init__(
        self,
        view: ReviewView,
        workflow_name: str,
        confirm_label: str,
        on_trust: Callable[[], None],
    ) -> None:
        super().__init__(title="Review Workflow", content_width=640, content_height=640)
        self.set_name("review")
        self.view = view
        self._on_trust = on_trust
        self.groups: list[Adw.PreferencesGroup] = []

        page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=18,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        page.append(Gtk.Label(label=INTRO, xalign=0, wrap=True))
        trigger = Adw.PreferencesGroup(title="When it runs")
        trigger.add(
            Adw.ActionRow(
                title=view.trigger_line,
                activatable=False,
                title_lines=0,
                use_markup=False,
            )
        )
        page.append(trigger)
        for group in view.groups:
            widget = _group(group)
            self.groups.append(widget)
            page.append(widget)
        if not view.groups:
            page.append(
                Adw.StatusPage(
                    title="This workflow has no actions", icon_name="emblem-ok-symbolic"
                )
            )

        self.cancel_button = Gtk.Button(label="Cancel")
        self.cancel_button.set_name("review-cancel")
        self.cancel_button.connect("clicked", lambda _b: self.close())
        self.trust_button = Gtk.Button(
            label=confirm_label, css_classes=["suggested-action"]
        )
        self.trust_button.set_name("review-trust")
        self.trust_button.update_property(
            [Gtk.AccessibleProperty.DESCRIPTION],
            [f"Marks {workflow_name} as trusted"],
        )
        self.trust_button.connect("clicked", self._trusted)
        buttons = Gtk.Box(
            spacing=12,
            halign=Gtk.Align.END,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        buttons.append(self.cancel_button)
        buttons.append(self.trust_button)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(
            Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        )
        toolbar.set_content(
            Gtk.ScrolledWindow(
                child=Adw.Clamp(child=page, maximum_size=620),
                hscrollbar_policy=Gtk.PolicyType.NEVER,
                vexpand=True,
            )
        )
        toolbar.add_bottom_bar(buttons)
        self.set_child(toolbar)
        self.set_default_widget(None)
        self.set_focus(self.cancel_button)

    def _trusted(self, _button: Gtk.Button) -> None:
        self.close()
        self._on_trust()


__all__ = ["ReviewDialog"]
