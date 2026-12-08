"""Sends one desktop notification through Gio (research R22); the only `gi` import of the notification path."""

from typing import Any

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from bazzite_scheduler.engine import notifications  # noqa: E402

APP_ID = "io.github.dodotechhub.bazzitescheduler"


def _target(target: str) -> Any:
    return GLib.Variant("s", target)


def send(notification: notifications.Notification) -> bool:
    """Show `notification`; False when the desktop would not take it."""
    application = Gio.Application.new(APP_ID, Gio.ApplicationFlags.NON_UNIQUE)
    try:
        application.register(None)
        message = Gio.Notification.new(notification.title)
        message.set_body(notification.body)
        if notification.default_action is not None:
            message.set_default_action_and_target_value(
                notification.default_action.action,
                _target(notification.default_action.target),
            )
        for button in notification.buttons:
            message.add_button_with_target_value(
                button.label, button.action, _target(button.target)
            )
        application.send_notification(notification.id, message)
    except GLib.Error:
        return False
    return True


def run(data: dict[str, Any]) -> int:
    """The hidden `notify` command: exit 0 sent, 2 bad input, 3 not sent."""
    try:
        notification = notifications.from_dict(data)
    except ValueError:
        return 2
    return 0 if send(notification) else 3
