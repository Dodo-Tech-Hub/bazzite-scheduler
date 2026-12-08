"""One notification path: the type and the command that sends it (research R19, R22).

The sender itself is `ui/notifications.py`; code without `gi` runs the hidden `notify` command in the app.
"""

import json
import sys
from dataclasses import dataclass
from typing import Any

from bazzite_scheduler.host.bridge import HostCommand

ACTIONS = frozenset({"app.show-run", "app.stop-run", "app.answer-run"})


@dataclass(frozen=True)
class NotificationAction:
    action: str
    target: str


@dataclass(frozen=True)
class NotificationButton:
    label: str
    action: str
    target: str


@dataclass(frozen=True)
class Notification:
    id: str
    title: str
    body: str
    default_action: NotificationAction | None = None
    buttons: tuple[NotificationButton, ...] = ()


def to_dict(notification: Notification) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": notification.id,
        "title": notification.title,
        "body": notification.body,
    }
    if notification.default_action is not None:
        data["default_action"] = {
            "action": notification.default_action.action,
            "target": notification.default_action.target,
        }
    if notification.buttons:
        data["buttons"] = [
            {"label": b.label, "action": b.action, "target": b.target}
            for b in notification.buttons
        ]
    return data


def from_dict(data: Any) -> Notification:
    """Build a Notification from the JSON of the hidden command; ValueError when it is not valid."""
    if not isinstance(data, dict):
        raise ValueError("The notification must be a JSON object.")
    for key in ("id", "title", "body"):
        if not isinstance(data.get(key), str):
            raise ValueError(f'"{key}" must be a string.')
    extra = set(data) - {"id", "title", "body", "default_action", "buttons"}
    if extra:
        raise ValueError(f'Unknown field "{sorted(extra)[0]}".')
    default = data.get("default_action")
    if default is not None:
        default = NotificationAction(*_action(default, ("action", "target")))
    buttons = tuple(
        NotificationButton(*_action(b, ("label", "action", "target")))
        for b in data.get("buttons", [])
    )
    return Notification(data["id"], data["title"], data["body"], default, buttons)


def _action(data: Any, keys: tuple[str, ...]) -> list[str]:
    if not isinstance(data, dict) or set(data) != set(keys):
        raise ValueError(f"An action needs exactly: {', '.join(keys)}.")
    if not all(isinstance(data[k], str) for k in keys):
        raise ValueError("Action fields must be strings.")
    if data["action"] not in ACTIONS:
        raise ValueError(f'Unknown action "{data["action"]}".')
    return [data[k] for k in keys]


def command(notification: Notification) -> HostCommand:
    """The command that sends `notification` from inside the app (run it with `in_app`)."""
    return HostCommand(
        sys.executable,
        ("-m", "bazzite_scheduler", "notify"),
        stdin=json.dumps(to_dict(notification)),
        in_app=True,
    )
