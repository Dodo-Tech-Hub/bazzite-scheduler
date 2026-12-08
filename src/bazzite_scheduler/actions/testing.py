"""Hidden test actions: only registered with `BAZZITE_SCHEDULER_TEST_ACTIONS=1` (research R17)."""

from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    Description,
    FieldType,
    RunContext,
    SettingField,
    Settings,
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
