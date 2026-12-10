"""An unavailable condition blocks a run and explains why."""

from dataclasses import replace

from bazzite_scheduler.host.bridge import HostUnreachable
from bazzite_scheduler.triggers.conditions import evaluate
from bazzite_scheduler.triggers.event_model import ConditionKind, ConditionSpec
from tests.unit.triggers.test_conditions_evaluate import CAPS, Readings


def test_missing_capabilities_are_reported() -> None:
    conditions = [
        ConditionSpec(ConditionKind.PLUGGED_IN),
        ConditionSpec(ConditionKind.ON_WIFI),
        ConditionSpec(ConditionKind.USER_ACTIVE),
        ConditionSpec(ConditionKind.NO_GAME_RUNNING),
    ]
    caps = replace(
        CAPS, has_battery=False, has_wifi=False, has_steam=False, idle_source="none"
    )
    assert evaluate(conditions, Readings(caps=caps)) == [
        f"{name} (cannot be checked on this computer)"
        for name in ("Plugged in", "On Wi-Fi", "User is active", "No game is running")
    ]


def test_host_failure_does_not_abort_evaluation() -> None:
    class BrokenApps(Readings):
        def __getattribute__(self, name: str) -> object:
            if name == "apps":
                raise HostUnreachable()
            return super().__getattribute__(name)

    conditions = [
        ConditionSpec(ConditionKind.APP_NOT_RUNNING, app_id="test.App", app_name="App"),
        ConditionSpec(ConditionKind.ON_BATTERY),
    ]
    assert evaluate(conditions, BrokenApps()) == [
        "App is not running (cannot be checked on this computer)",
        "On battery",
    ]
