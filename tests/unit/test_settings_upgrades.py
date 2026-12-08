"""Settings upgrades between definition versions (FR-018)."""

import json

import pytest

from bazzite_scheduler.engine.checks import IssueCode, check
from bazzite_scheduler.engine.contract import FieldType, SettingField
from bazzite_scheduler.engine.launch import open_workflow
from bazzite_scheduler.engine.model import SettingValue
from bazzite_scheduler.engine.registry import RegistryError
from bazzite_scheduler.storage.workflows import WorkflowStore
from tests.unit.builders import make_action, make_workflow
from tests.unit.fake_actions import make_definition, make_registry

TEXT = SettingField("text", "Text", FieldType.TEXT, "")
NEW = SettingField("greeting", "Greeting", FieldType.TEXT, "")


def one_to_two(settings: dict[str, SettingValue]) -> dict[str, SettingValue]:
    return {**settings, "step2": "added"}


def two_to_three(settings: dict[str, SettingValue]) -> dict[str, SettingValue]:
    return {"greeting": settings["text"], "step2": settings["step2"]}


def v3(**more: object) -> object:
    fields = (
        TEXT,
        NEW,
        SettingField("step2", "Step", FieldType.TEXT, ""),
    )
    return make_definition(
        "test.up",
        version=3,
        settings=fields,
        upgrades={1: one_to_two, 2: two_to_three},
        **more,
    )


def test_registry_fails_when_a_step_is_missing() -> None:
    with pytest.raises(
        RegistryError, match=r"test\.up: there is no upgrade from version 2"
    ):
        make_registry(make_definition("test.up", version=3, upgrades={1: one_to_two}))
    make_registry(make_definition("test.up", version=1))  # version 1 needs none


def test_open_workflow_applies_the_steps_in_order_in_memory_only() -> None:
    definition = v3()
    workflow = make_workflow(
        [make_action("test.up", {"text": "hi"}, definition_version=1)]
    )
    store = WorkflowStore()
    store.save(workflow)
    before = store.path(workflow.id).read_bytes()
    opened = open_workflow(workflow.id, make_registry(definition), store)  # type: ignore[arg-type]
    (action,) = opened.actions
    assert action.definition_version == 3
    assert dict(action.settings) == {"greeting": "hi", "step2": "added"}
    assert (
        store.path(workflow.id).read_bytes() == before
    )  # the file changes at the next save
    assert json.loads(before)["actions"][0]["definition_version"] == 1


def test_a_current_action_is_left_alone() -> None:
    definition = v3()
    workflow = make_workflow(
        [make_action("test.up", {"greeting": "yo", "step2": "x"}, definition_version=3)]
    )
    store = WorkflowStore()
    store.save(workflow)
    opened = open_workflow(workflow.id, make_registry(definition), store)  # type: ignore[arg-type]
    assert dict(opened.actions[0].settings) == {"greeting": "yo", "step2": "x"}


def test_an_action_newer_than_its_definition_is_too_new() -> None:
    workflow = make_workflow([make_action("test.up", definition_version=9)])
    issues = check(workflow, make_registry(v3()))  # type: ignore[arg-type]
    assert [i.code for i in issues] == [IssueCode.ACTION_TOO_NEW]
    assert issues[0].blocks_run
