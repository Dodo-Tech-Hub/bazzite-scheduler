from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.events import EventSink
from bazzite_scheduler.engine.model import (
    ItemList,
    Kind,
    RunResult,
    Trigger,
    Variable,
    Workflow,
)
from bazzite_scheduler.engine.runner import Runner, RunSummary
from tests.unit.builders import make_action, make_workflow, new_id
from tests.unit.fake_actions import logging_setting, make_definition, make_registry


def run(
    workflow: Workflow,
    *definitions: ActionDefinition,
    overrides: dict[str, str] | None = None,
    seen: list[events.Event] | None = None,
) -> RunSummary:
    return Runner(make_registry(*definitions)).run(
        workflow,
        run_id=new_id(),
        trigger=Trigger.COMMAND_LINE,
        working_dir=Path.home(),
        sink=EventSink([seen.append] if seen is not None else []),
        overrides=overrides or {},
    )


def test_settings_are_substituted_just_before_each_action() -> None:
    def setter(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.set_variable("who", "later")
        return items

    workflow = make_workflow(
        actions=[
            make_action("test.log", {"text": "${who}"}),
            make_action("test.set"),
            make_action("test.log", {"text": "${who}"}),
        ],
        variables=[Variable("who", "first", False)],
    )
    summary = run(workflow, logging_setting(), make_definition("test.set", run=setter))
    assert [e.message for e in summary.log] == ["setting=first", "setting=later"]


def test_get_set_and_script_env() -> None:
    seen: list[object] = []

    def use(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.set_variable("list", ItemList.of(Kind.TEXT, ["a", "b"]))
        seen.append(ctx.get_variable("list").text)
        seen.append(ctx.get_variable("who").text)
        seen.append(ctx.script_env()["BS_VAR_who"])
        try:
            ctx.set_variable("nope", "x")
        except KeyError:
            seen.append("keyerror")
        return items

    workflow = make_workflow(
        actions=[make_action("test.use")],
        variables=[Variable("who", "W", False), Variable("list", "", False)],
    )
    summary = run(workflow, make_definition("test.use", run=use))
    assert summary.result is RunResult.SUCCEEDED
    assert seen == ["a\nb", "W", "W", "keyerror"]


def test_overrides_apply_to_one_run_and_leave_the_workflow_alone() -> None:
    workflow = make_workflow(
        actions=[make_action("test.log", {"text": "${who}"})],
        variables=[Variable("who", "first", False)],
    )
    summary = run(workflow, logging_setting(), overrides={"who": "Deck"})
    assert [e.message for e in summary.log] == ["setting=Deck"]
    assert workflow.variables[0].value == "first"


def test_builtins_are_available() -> None:
    workflow = make_workflow(
        actions=[make_action("test.log", {"text": "${home}|${year}"})]
    )
    summary = run(workflow, logging_setting())
    assert summary.log[0].message.startswith(f"setting={Path.home()}|20")


def test_secret_values_never_reach_events_or_the_record() -> None:
    def leak(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log(f"token is {settings['text']}")
        raise_message = f"bad {settings['text']}"
        from bazzite_scheduler.engine.contract import ActionError

        raise ActionError(raise_message)

    definition = make_definition(
        "test.leak",
        settings=(SettingField("text", "Text", FieldType.TEXT, ""),),
        run=leak,
    )
    workflow = make_workflow(
        actions=[make_action("test.leak", {"text": "${secret}"})],
        variables=[Variable("secret", "s3cr3t", True)],
    )
    seen: list[events.Event] = []
    summary = run(workflow, definition, seen=seen)
    everything = repr(seen) + repr(summary)
    assert "s3cr3t" not in everything
    assert "[hidden]" in everything
    assert summary.message is not None
    assert "[hidden]" in summary.message


def test_secret_text_settings_are_masked() -> None:
    definition = make_definition(
        "test.key",
        settings=(SettingField("key", "Key", FieldType.TEXT, "", secret=True),),
        run=lambda items, settings, ctx: (ctx.log(f"key={settings['key']}"), items)[1],
    )
    workflow = make_workflow(actions=[make_action("test.key", {"key": "abc123"})])
    summary = run(workflow, definition)
    assert [e.message for e in summary.log] == ["key=[hidden]"]


def test_mark_secret_masks_a_run_time_value_from_then_on() -> None:
    def mark(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
        ctx.log("before runtime-secret")
        ctx.mark_secret("runtime-secret")
        ctx.log("after runtime-secret")
        return items

    workflow = make_workflow(actions=[make_action("test.mark")])
    summary = run(workflow, make_definition("test.mark", run=mark))
    assert [e.message for e in summary.log] == [
        "before runtime-secret",
        "after [hidden]",
    ]
