"""The Notification type and the command that sends it (research R19, R22)."""

import json
import sys

import pytest

from bazzite_scheduler.engine.notifications import (
    Notification,
    NotificationAction,
    NotificationButton,
    command,
    from_dict,
    to_dict,
)

FULL = Notification(
    "failed-w1",
    "Backup failed",
    "Action 2 failed.",
    NotificationAction("app.show-run", "w1/r1"),
    (
        NotificationButton("Show", "app.show-run", "w1/r1"),
        NotificationButton("Stop", "app.stop-run", "w1"),
    ),
)


def test_command_runs_the_hidden_notify_command_in_the_app() -> None:
    built = command(FULL)
    assert built.in_app is True
    assert built.program == sys.executable
    assert tuple(built.args) == ("-m", "bazzite_scheduler", "notify")
    assert json.loads(built.stdin or "") == to_dict(FULL)


def test_json_round_trip() -> None:
    assert from_dict(json.loads(json.dumps(to_dict(FULL)))) == FULL
    minimal = Notification("id", "t", "b")
    assert to_dict(minimal) == {"id": "id", "title": "t", "body": "b"}
    assert from_dict(to_dict(minimal)) == minimal


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"id": "x", "title": "t"},
        {"id": "x", "title": "t", "body": 5},
        {"id": "x", "title": "t", "body": "b", "colour": 1},
        {"id": "x", "title": "t", "body": "b", "buttons": [{"label": "L"}]},
        {
            "id": "x",
            "title": "t",
            "body": "b",
            "buttons": [{"label": "L", "action": "app.quit", "target": "t"}],
        },
        {
            "id": "x",
            "title": "t",
            "body": "b",
            "default_action": {"action": "app.show-run"},
        },
    ],
)
def test_bad_json_is_a_value_error(bad: object) -> None:
    with pytest.raises(ValueError):
        from_dict(bad)
