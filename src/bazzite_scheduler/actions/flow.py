"""Flow Control actions: Pause, Loop, Run Workflow (contracts/actions.md rows 19 to 21)."""

from time import monotonic, sleep

from bazzite_scheduler.actions import clash
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    CheckInput,
    Description,
    FieldType,
    Option,
    Problem,
    RepeatRun,
    RunContext,
    SettingField,
    Settings,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.questions import Question

CATEGORY = "Flow Control"
UNITS = {"seconds": 1, "minutes": 60, "hours": 3600}
SLICE = 0.25
LOOP_ID = "flow.loop"


# 19. Pause


def _pause(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    seconds = int(str(settings["wait"])) * UNITS[str(settings["unit"])]
    end = monotonic() + seconds
    while (left := end - monotonic()) > 0:
        if ctx.stop_requested():
            raise clash.stopped()
        sleep(min(SLICE, left))
    return items


def _check_pause(check: CheckInput) -> list[Problem]:
    seconds = int(str(check.settings["wait"])) * UNITS[str(check.settings["unit"])]
    if seconds > check.workflow.timeout_seconds:
        return [
            Problem("The run will time out before this pause ends.", blocks_run=False)
        ]
    return []


PAUSE = ActionDefinition(
    id="flow.pause",
    version=1,
    name="Pause",
    category=CATEGORY,
    description=Description(
        summary="Waits before the next action.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="Wait and Unit: how long to wait.",
    ),
    keywords=("wait", "delay", "sleep", "timer"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    settings=(
        SettingField(
            key="wait",
            label="Wait",
            type=FieldType.NUMBER,
            default=5,
            integer=True,
            minimum=0,
        ),
        SettingField(
            key="unit",
            label="Unit",
            type=FieldType.CHOICE,
            default="seconds",
            options=(
                Option("seconds", "seconds"),
                Option("minutes", "minutes"),
                Option("hours", "hours"),
            ),
        ),
    ),
    check=_check_pause,
    run=_pause,
)


# 20. Loop


def _loop(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    if settings["repeat"] == "times":
        again = ctx.pass_number < max(1, int(str(settings["times"])))
    elif ctx.can_ask:
        again = ctx.ask(
            Question(
                title=ctx.workflow_name,
                message="Run the actions above again?",
                kind="confirm",
                continue_label="Continue",
                stop_label="Stop",
            )
        ).proceed
    else:
        again = settings.get("default_answer") == "continue"
    if not again:
        return items
    raise RepeatRun(items if settings["next_input"] == "results" else ctx.run_input)


def _check_loop(check: CheckInput) -> list[Problem]:
    problems: list[Problem] = []
    earlier = [
        a for a in check.workflow.actions[: check.index] if a.definition == LOOP_ID
    ]
    if earlier:
        problems.append(Problem("A workflow can have only one Loop."))
    if (
        check.settings.get("repeat") == "times"
        and int(str(check.settings["times"])) < 1
    ):
        problems.append(
            Problem("Times is less than 1, so the actions run once.", blocks_run=False)
        )
    return problems


LOOP = ActionDefinition(
    id=LOOP_ID,
    version=1,
    name="Loop",
    category=CATEGORY,
    description=Description(
        summary="Runs the actions again from the top.",
        input="Anything. It is passed on, or used again on the next pass.",
        result="The same items.",
        options="Repeat: a number of times, or ask each time. Next pass uses: the current results or the original input.",
    ),
    keywords=("repeat", "again", "times", "cycle"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    needs_person_when=("repeat", "ask"),
    settings=(
        SettingField(
            key="repeat",
            label="Repeat",
            type=FieldType.CHOICE,
            default="times",
            options=(
                Option("times", "A number of times"),
                Option("ask", "Ask to continue each time"),
            ),
        ),
        SettingField(
            key="times",
            label="Times",
            type=FieldType.NUMBER,
            default=2,
            integer=True,
            shown_when=("repeat", "times"),
        ),
        SettingField(
            key="next_input",
            label="Next pass uses",
            type=FieldType.CHOICE,
            default="results",
            options=(
                Option("results", "Current results"),
                Option("original", "Original input"),
            ),
        ),
        SettingField(
            key="default_answer",
            label="Default answer",
            type=FieldType.CHOICE,
            default="stop",
            options=(Option("stop", "Stop"), Option("continue", "Continue")),
            shown_when=("repeat", "ask"),
        ),
    ),
    check=_check_loop,
    run=_loop,
)


# 21. Run Workflow


def _run_workflow(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    target = str(settings["workflow"])
    if settings["give_items"] == "each":
        results = [
            ctx.run_workflow(target, ItemList.of(items.kind, [value]))
            for value in items.values
        ]
    else:
        results = [ctx.run_workflow(target, items)]
    if settings["output"] == "input":
        return items
    kinds = {r.kind for r in results if r.values}
    if len(kinds) > 1:
        raise ActionError("The workflow gave different kinds of items.")
    kind = kinds.pop() if kinds else Kind.ANY
    return ItemList(kind, tuple(v for r in results for v in r.values))


def _check_run_workflow(check: CheckInput) -> list[Problem]:
    if check.settings.get("workflow") == check.workflow.id:
        return [Problem("This workflow calls itself.")]
    return []


RUN_WORKFLOW = ActionDefinition(
    id="flow.run-workflow",
    version=1,
    name="Run Workflow",
    category=CATEGORY,
    description=Description(
        summary="Runs another workflow and uses what it gives back.",
        input="Anything. It is given to the other workflow.",
        result="The other workflow's results, or the input unchanged.",
        options="Workflow, Give items (all at once or one at a time), and Output.",
    ),
    keywords=("call", "nested", "subroutine", "reuse"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    settings=(
        SettingField(
            key="workflow",
            label="Workflow",
            type=FieldType.WORKFLOW,
            default="",
            required=True,
            touch=Touch(TouchKind.WORKFLOW),
        ),
        SettingField(
            key="give_items",
            label="Give items",
            type=FieldType.CHOICE,
            default="all",
            options=(Option("all", "All at once"), Option("each", "One at a time")),
        ),
        SettingField(
            key="output",
            label="Output",
            type=FieldType.CHOICE,
            default="results",
            options=(
                Option("results", "The workflow's results"),
                Option("input", "This action's input"),
            ),
        ),
    ),
    check=_check_run_workflow,
    run=_run_workflow,
)
