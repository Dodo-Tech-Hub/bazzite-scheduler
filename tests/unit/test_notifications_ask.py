"""The shared notification command accepts the run confirmation action."""

import pytest

from bazzite_scheduler.engine.notifications import (
    Notification,
    NotificationButton,
    from_dict,
    to_dict,
)


def test_ask_notification_round_trips() -> None:
    workflow_id = "00700000-0000-4000-8000-000000000001"
    notice = Notification(
        f"ask-{workflow_id}",
        "Run workflow?",
        "Charger connected",
        buttons=(NotificationButton("Run", "app.answer-run", "0" * 32 + ":run"),),
    )

    assert from_dict(to_dict(notice)) == notice


def test_notification_rejects_an_unknown_action() -> None:
    notice = Notification(
        "ask-test",
        "Run workflow?",
        "Charger connected",
        buttons=(NotificationButton("Run", "app.unknown", "test"),),
    )

    with pytest.raises(ValueError, match="Unknown action"):
        from_dict(to_dict(notice))
