"""Shared registry and helpers for the canvas model tests."""

from datetime import UTC, datetime
from typing import Any

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    Description,
    FieldType,
    SettingField,
)
from bazzite_scheduler.engine.model import ItemList, Kind, RunResult, Trigger, Workflow
from bazzite_scheduler.ui.model.canvas import CardView, build_cards
from bazzite_scheduler.ui.model.run_session import RunSession
from tests.unit.builders import make_action
from tests.unit.fake_actions import make_definition, make_registry

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


def definition(
    name: str, accepts: set[Kind], provides: Kind | None, **extra: Any
) -> ActionDefinition:
    values: dict[str, Any] = {"input_optional": False, **extra}
    return make_definition(
        f"test.{name}",
        name=name.title(),
        category="Text",
        accepts=frozenset(accepts),
        provides=provides,
        **values,
    )


REGISTRY = make_registry(
    definition("text-out", set(), Kind.TEXT, input_optional=True),
    definition("url-out", set(), Kind.URL, input_optional=True),
    definition("file-out", set(), Kind.FILE, input_optional=True),
    definition("any-out", set(), Kind.ANY, input_optional=True),
    definition("none-out", set(), None, input_optional=True),
    definition("file-in", {Kind.FILE}, Kind.FILE),
    definition("text-in", {Kind.TEXT}, Kind.TEXT),
    definition("file-or-url-in", {Kind.FILE, Kind.URL}, Kind.FILE),
    definition(
        "needs-setting",
        set(),
        Kind.TEXT,
        input_optional=True,
        can_show_when_run=False,
        settings=(SettingField("name", "Name", FieldType.TEXT, "", required=True),),
        description=Description(summary="Needs a name."),
    ),
)


def cards_for(
    *names: str, session: RunSession | None = None, **overrides: Any
) -> list[CardView]:
    from tests.unit.builders import make_workflow

    actions = [make_action(f"test.{n}", **overrides) for n in names]
    return build_cards(
        make_workflow(actions=actions), REGISTRY, session or RunSession()
    )


def workflow_of(*names: str) -> Workflow:
    from tests.unit.builders import make_workflow

    return make_workflow(actions=[make_action(f"test.{n}") for n in names])


def started(session: RunSession, total: int) -> None:
    session.begin()
    session.apply(events.RunStarted("r", NOW, "w", "n", Trigger.EDITOR, total))


def finish(session: RunSession, result: RunResult = RunResult.SUCCEEDED) -> None:
    session.apply(events.RunFinished("r", NOW, result, None, None, NOW, None))


def action_started(session: RunSession, index: int, name: str = "x") -> None:
    session.apply(events.ActionStarted("r", NOW, index, f"id{index}", name, 0))


def action_finished(session: RunSession, index: int, ms: int = 1300) -> None:
    session.apply(events.ActionFinished("r", NOW, index, ms, ItemList.empty()))
