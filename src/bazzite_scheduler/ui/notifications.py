"""Sends one desktop notification through Gio (research R22); the only `gi` import of the notification path."""

from typing import Any

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from bazzite_scheduler.engine import notifications  # noqa: E402

APP_ID = "io.github.dodotechhub.bazzitescheduler"


def _target(target: str) -> Any:
    return GLib.Variant("s", target)


def send(
    notification: notifications.Notification,
    application: Gio.Application | None = None,
) -> bool:
    """Show `notification`; False when the desktop would not take it.

    The running app passes itself, so button actions reach its own `app.*` actions; the hidden `notify` command passes nothing and uses a short-lived application.
    """
    try:
        if application is None:
            application = Gio.Application.new(APP_ID, Gio.ApplicationFlags.NON_UNIQUE)
            application.register(None)
        message = Gio.Notification.new(notification.title)
        message.set_body(notification.body)
        if notification.default_action is not None:
            message.set_default_action_and_target(
                notification.default_action.action,
                _target(notification.default_action.target),
            )
        for button in notification.buttons:
            message.add_button_with_target(
                button.label, button.action, _target(button.target)
            )
        application.send_notification(notification.id, message)
    except GLib.Error:
        return False
    return True


def withdraw(application: Gio.Application, notification_id: str) -> None:
    """Remove a notification that is no longer true (the running one after the run ended)."""
    application.withdraw_notification(notification_id)


def running(
    workflow_id: str, name: str, run_id: str | None
) -> notifications.Notification:
    """Shown while a run goes on and the window is not focused: Stop and Show Run buttons (001 research R22)."""
    target = f"{workflow_id}/{run_id}" if run_id else workflow_id
    return notifications.Notification(
        id=f"running-{workflow_id}",
        title=name,
        body="Running",
        default_action=notifications.NotificationAction("app.show-run", target),
        buttons=(
            notifications.NotificationButton("Stop", "app.stop-run", workflow_id),
            notifications.NotificationButton("Show Run", "app.show-run", target),
        ),
    )


def run_ended(
    workflow_id: str, name: str, run_id: str | None, result: str, text: str
) -> notifications.Notification:
    """The notification of a finished editor run (FR-054, 001 research R22): ids `failed-`, `skipped-`, else `finished-<workflow id>`."""
    prefix = result if result in ("failed", "skipped") else "finished"
    target = f"{workflow_id}/{run_id}" if run_id else workflow_id
    return notifications.Notification(
        id=f"{prefix}-{workflow_id}",
        title=name,
        body=text,
        default_action=notifications.NotificationAction("app.show-run", target),
        buttons=(notifications.NotificationButton("Show Run", "app.show-run", target),),
    )


def run(data: dict[str, Any]) -> int:
    """The hidden `notify` command: exit 0 sent, 2 bad input, 3 not sent."""
    try:
        notification = notifications.from_dict(data)
    except ValueError:
        return 2
    return 0 if send(notification) else 3
