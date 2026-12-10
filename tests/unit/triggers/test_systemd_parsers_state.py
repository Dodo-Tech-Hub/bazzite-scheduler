from datetime import UTC, datetime
from pathlib import Path

from bazzite_scheduler.triggers.systemd import (
    TimerInfo,
    parse_is_enabled,
    parse_list_timers,
    parse_show,
)

CAPTURES = Path(__file__).parents[2] / "fixtures" / "systemd"


def test_list_timers_capture() -> None:
    assert parse_list_timers((CAPTURES / "list_timers.json").read_text()) == {
        "bs-spike-delay.timer": TimerInfo(
            datetime(2026, 12, 9, 10, 0, 9, 949644, tzinfo=UTC), None
        ),
        "bs-spike-once.timer": TimerInfo(
            None, datetime(2026, 12, 9, 9, 56, 19, 847167, tzinfo=UTC)
        ),
    }
    assert parse_list_timers("[]") == {}


def test_show_capture_and_second_unit() -> None:
    timer = (CAPTURES / "show_timer.txt").read_text()
    service = "Id=bs-spike-delay.service\nActiveState=inactive\nResult=success\n"
    assert parse_show(f"{timer}\n{service}") == {
        "bs-spike-delay.timer": {
            "Id": "bs-spike-delay.timer",
            "ActiveState": "active",
            "SubState": "waiting",
            "UnitFileState": "enabled",
            "NextElapseUSecRealtime": "@1796810409",
            "LastTriggerUSec": "",
            "Result": "success",
        },
        "bs-spike-delay.service": {
            "Id": "bs-spike-delay.service",
            "ActiveState": "inactive",
            "Result": "success",
        },
    }


def test_is_enabled_preserves_unit_order_and_states() -> None:
    units = ["first.timer", "second.service", "third.timer"]
    assert parse_is_enabled(units, "enabled\ndisabled\nnot-found\n") == {
        "first.timer": "enabled",
        "second.service": "disabled",
        "third.timer": "not-found",
    }
