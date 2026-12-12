"""Conditions editor defaults, limits, and local time validation."""

from datetime import time

from bazzite_scheduler.triggers.event_model import AutomaticOptions, ConditionKind
from bazzite_scheduler.triggers.probes import Capabilities
from bazzite_scheduler.triggers.schedule import Weekday
from bazzite_scheduler.ui.model import conditions_form as form


def test_condition_menu_contains_every_kind_once() -> None:
    kinds = [kind for _, group in form.GROUPS for kind, _ in group]
    assert len(kinds) == len(set(kinds)) == 17
    assert set(kinds) == set(ConditionKind)
    assert form.TITLE == "Only if all of these are true"


def test_condition_edits_preserve_options_and_limit_rows() -> None:
    options = AutomaticOptions(ask_before_running=True, notify_when_run=True)
    for _ in range(12):
        options = form.add_condition(options, ConditionKind.PLUGGED_IN)
    assert len(options.conditions) == 10
    options = form.change_condition(
        options, 0, form.default_condition(ConditionKind.ON_WIFI)
    )
    assert options.conditions[0].kind is ConditionKind.ON_WIFI
    options = form.remove_condition(options, 0)
    assert len(options.conditions) == 9
    assert options.ask_before_running and options.notify_when_run


def test_weekdays_start_on_monday_and_never_become_empty() -> None:
    condition = form.default_condition(ConditionKind.WEEKDAYS)
    assert condition.days == tuple(Weekday)[:5]
    condition = form.with_day(condition, Weekday.SUN, True)
    for day in (Weekday.TUE, Weekday.WED, Weekday.THU, Weekday.FRI):
        condition = form.with_day(condition, day, False)
    assert condition.days == (Weekday.MON, Weekday.SUN)
    condition = form.with_day(condition, Weekday.SUN, False)
    assert form.with_day(condition, Weekday.MON, False) == condition


def test_time_window_rejects_invalid_values_and_explains_overnight_days() -> None:
    condition = form.default_condition(ConditionKind.TIME_BETWEEN)
    assert form.with_times(condition, "09:00", "09:00") is None
    assert form.with_times(condition, "24:00", "07:00") is None
    overnight = form.with_times(condition, "22:00", "07:00")
    assert overnight is not None
    assert (overnight.start, overnight.end) == (time(22), time(7))
    assert form.overnight_days_note(AutomaticOptions((overnight,))) is None
    days = form.default_condition(ConditionKind.WEEKDAYS)
    assert (
        form.overnight_days_note(AutomaticOptions((overnight, days)))
        == form.OVERNIGHT_DAYS
    )


def test_unavailable_conditions_have_a_warning() -> None:
    caps = Capabilities(False, False, False, False, "none", "gaming")
    for kind in (
        ConditionKind.PLUGGED_IN,
        ConditionKind.ON_WIFI,
        ConditionKind.USER_IDLE,
        ConditionKind.GAME_RUNNING,
    ):
        assert form.capability_note(form.default_condition(kind), caps)
    assert (
        form.capability_note(
            form.default_condition(ConditionKind.NETWORK_CONNECTED), caps
        )
        is None
    )
