"""Hidden test actions: only registered with `BAZZITE_SCHEDULER_TEST_ACTIONS=1` (research R17)."""

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    Description,
    FieldType,
    RunContext,
    SettingField,
    Settings,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.model import ItemList, Kind


def _emit_text(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    return ItemList.of(Kind.TEXT, str(settings["text"]).splitlines())


EMIT_TEXT = ActionDefinition(
    id="test.emit-text",
    version=1,
    name="Emit Text",
    category="Utilities",
    description=Description(summary="Outputs one text item per line."),
    accepts=frozenset(),
    input_optional=True,
    provides=Kind.TEXT,
    settings=(
        SettingField(
            key="text", label="Text", type=FieldType.MULTILINE_TEXT, default=""
        ),
    ),
    run=_emit_text,
)


STDERR_TAIL = 2000


def _run_command(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    listed = settings["arguments"]
    args = [str(a) for a in listed] if isinstance(listed, list) else []
    result = ctx.run_host(
        str(settings["program"]),
        [*args, *(str(v) for v in items.values)],
        env=ctx.script_env(),
    )
    if result.exit_status != 0:
        tail = result.stderr.strip()[-STDERR_TAIL:]
        detail = f" {tail}" if tail else ""
        raise ActionError(
            f"The program exited with status {result.exit_status}.{detail}"
        )
    return ItemList.of(Kind.TEXT, result.stdout.splitlines())


RUN_COMMAND = ActionDefinition(
    id="test.run-command",
    version=1,
    name="Run Test Command",
    category="Utilities",
    description=Description(
        summary="Runs a program on the host. Each input item is one more argument."
    ),
    accepts=frozenset({Kind.TEXT}),
    input_optional=True,
    provides=Kind.TEXT,
    settings=(
        SettingField(
            key="program",
            label="Program",
            type=FieldType.TEXT,
            default="",
            touch=Touch(TouchKind.COMMAND),
        ),
        SettingField(
            key="arguments",
            label="Arguments",
            type=FieldType.TEXT_LIST,
            default=[],
            touch=Touch(TouchKind.COMMAND),
        ),
    ),
    runs_on_host=True,
    run=_run_command,
)
