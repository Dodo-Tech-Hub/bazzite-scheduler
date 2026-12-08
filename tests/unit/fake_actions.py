"""Throwaway action definitions for tests (never part of the shipped library)."""

import threading
import time
from collections.abc import Callable
from typing import Any

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    Description,
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.registry import Registry

RunFunction = Callable[[ItemList, Settings, RunContext], ItemList]


def passthrough(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    return items


def make_definition(id: str = "test.fake", **overrides: Any) -> ActionDefinition:
    values: dict[str, Any] = {
        "id": id,
        "version": 1,
        "name": "Fake",
        "category": "Testing",
        "description": Description(summary="A fake action."),
        "accepts": frozenset({Kind.ANY}),
        "input_optional": True,
        "provides": Kind.ANY,
        "settings": (),
        "run": passthrough,
    }
    values.update(overrides)
    return ActionDefinition(**values)


def make_registry(*definitions: ActionDefinition) -> Registry:
    return Registry(definitions)


def any_in_any_out(id: str = "test.any") -> ActionDefinition:
    return make_definition(id, name="Any In Any Out")


def raising(message: str = "It broke.", id: str = "test.raise") -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        raise ActionError(message)

    return make_definition(id, name="Raises", run=run)


def crashing(id: str = "test.crash") -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        raise RuntimeError("secret internal detail")

    return make_definition(id, name="Crashes", run=run)


def logging_setting(key: str = "text", id: str = "test.log") -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log(f"setting={settings[key]}")
        return items

    return make_definition(
        id,
        name="Logs A Setting",
        settings=(
            SettingField(key=key, label="Text", type=FieldType.TEXT, default=""),
        ),
        run=run,
    )


def sleeping_until_stopped(id: str = "test.sleep") -> ActionDefinition:
    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        while not ctx.stop_requested():
            time.sleep(0.01)
        return items

    return make_definition(id, name="Sleeps Until Stopped", run=run)


def ignoring_stop(seconds: float, id: str = "test.ignore-stop") -> ActionDefinition:
    release = threading.Event()

    def run(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        release.wait(seconds)
        return items

    return make_definition(id, name="Ignores Stop", run=run)


def needing_a_person(id: str = "test.person") -> ActionDefinition:
    return make_definition(id, name="Needs A Person", needs_person=True)
