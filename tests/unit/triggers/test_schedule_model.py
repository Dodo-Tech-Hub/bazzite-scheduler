from datetime import time

import pytest

from bazzite_scheduler.triggers.schedule import (
    Schedule,
    ScheduleKind,
    Weekday,
    default_schedule,
    parse_schedule,
    serialize_schedule,
)


def test_daily_default_matches_the_saved_format() -> None:
    raw = {
        "kind": "daily",
        "time": "08:00",
        "catch_up": True,
        "random_delay_minutes": 0,
        "if_running": "skip",
    }
    assert serialize_schedule(default_schedule()) == raw
    assert parse_schedule(raw) == Schedule(ScheduleKind.DAILY, time=time(8))


def test_weekly_round_trip_preserves_options_and_sorts_days() -> None:
    raw = {
        "kind": "weekly",
        "time": "18:05",
        "weekdays": ["fri", "mon"],
        "catch_up": False,
        "random_delay_minutes": 15,
        "if_running": "queue",
    }
    schedule = parse_schedule(raw)
    assert schedule.weekdays == (Weekday.MON, Weekday.FRI)
    assert serialize_schedule(schedule) == {**raw, "weekdays": ["mon", "fri"]}
    assert parse_schedule(serialize_schedule(schedule)) == schedule


@pytest.mark.parametrize(
    "changes",
    [
        {"time": "0800"},
        {"time": "08:01:30"},
        {"date": "2027-02-30"},
        {"catch_up": 1},
        {"random_delay_minutes": True},
        {"if_running": "other"},
        {"weekdays": []},
        {"weekdays": "mon"},
        {"unexpected": 1},
    ],
)
def test_malformed_fields_are_not_silently_discarded(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        parse_schedule({**serialize_schedule(default_schedule()), **changes})


def test_schedule_has_no_legacy_power_option() -> None:
    schedule = default_schedule()
    raw = serialize_schedule(schedule)
    assert not hasattr(schedule, "only_on_ac_power")
    assert "only_on_ac_power" not in raw
    assert parse_schedule(raw) == schedule
    with pytest.raises(ValueError):
        parse_schedule({**raw, "only_on_ac_power": True})
