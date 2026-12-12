"""RunWith supplies event variables and can wait for a running workflow."""

from unittest.mock import patch

import pytest

from bazzite_scheduler.engine.contract import RunContext, Settings
from bazzite_scheduler.engine.hooks import RunWith
from bazzite_scheduler.engine.launch import start_run
from bazzite_scheduler.engine.model import NO_ITEMS, ItemList, Reason, Trigger
from tests.unit.fake_actions import make_definition, make_registry
from tests.unit.test_launch_hooks import Hooks, go, stored


def test_run_with_defaults() -> None:
    decision = RunWith(NO_ITEMS)
    assert decision.variables == {}
    assert decision.wait is False


def test_run_with_sets_event_variables() -> None:
    seen: list[str] = []

    def read(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        seen.append(ctx.get_variable("event_name").text)
        return items

    outcome = start_run(
        stored(),
        registry=make_registry(make_definition("test.echo", run=read)),
        trigger=Trigger.FOLDER_CHANGE,
        hooks=Hooks(RunWith(NO_ITEMS, {"event_name": "Charger connected"})),
    )

    assert outcome.exit_code == 0
    assert seen == ["Charger connected"]


@pytest.mark.parametrize("name", ["home", "event_unknown"])
def test_run_with_rejects_other_variables(name: str) -> None:
    outcome, received = go(stored(), Hooks(RunWith(NO_ITEMS, {name: "wrong"})))

    assert received == []
    assert outcome.exit_code == 3
    assert outcome.record is not None
    assert outcome.record.reason is Reason.NOT_VALID


def test_run_with_wait_uses_workflow_timeout() -> None:
    with patch(
        "bazzite_scheduler.engine.launch.RunLock.acquire", return_value=False
    ) as acquire:
        outcome, _ = go(stored(), Hooks(RunWith(NO_ITEMS, wait=True)))

    assert outcome.record is not None
    assert acquire.call_args.kwargs["wait"] == outcome.record.timeout_seconds + 15
