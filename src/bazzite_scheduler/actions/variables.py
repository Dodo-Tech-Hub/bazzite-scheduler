"""Variables actions (contracts/actions.md rows 22 and 23)."""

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

CATEGORY = "Variables"


def _set(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    ctx.set_variable(str(settings["variable"]), items)
    ctx.log(f'Stored {len(items.values)} item(s) in "{settings["variable"]}"')
    return items


SET = ActionDefinition(
    id="variables.set",
    version=1,
    name="Set Value of Variable",
    category=CATEGORY,
    description=Description(
        summary="Stores the input in a variable for later actions.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="Variable: the variable to fill.",
    ),
    keywords=("store", "save", "remember", "variable"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    settings=(
        SettingField(
            key="variable",
            label="Variable",
            type=FieldType.VARIABLE,
            default="",
            required=True,
        ),
    ),
    run=_set,
)


def _merge(first: ItemList, second: ItemList) -> ItemList:
    kinds = {i.kind for i in (first, second) if i.values}
    if len(kinds) <= 1:
        kind = kinds.pop() if kinds else Kind.ANY
    elif Kind.TEXT in kinds:
        kind = Kind.TEXT  # file and url become text, like the 001 kind rules
    else:
        names = " and ".join(sorted(k.value for k in kinds))
        raise ActionError(
            f"The input and the variable hold different kinds of items ({names})."
        )
    return ItemList(kind, (*first.values, *second.values))


def _get(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    name = str(settings["variable"])
    value = ctx.get_variable(name)
    stored = value.items
    if stored is None or not stored.values:
        if not value.text:
            raise ActionError(f'The variable "{name}" has no value.')
        stored = ItemList.of(Kind.TEXT, [value.text])
    return _merge(items, stored) if settings["add_to_input"] else stored


GET = ActionDefinition(
    id="variables.get",
    version=1,
    name="Get Value of Variable",
    category=CATEGORY,
    description=Description(
        summary="Gets what a variable holds.",
        input="Anything. It is replaced, or added to when Add to input is on.",
        result="The items of the variable.",
        options="Variable: the variable to read. Add to input: keeps the input and adds the variable's items.",
    ),
    keywords=("read", "recall", "variable", "value"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    settings=(
        SettingField(
            key="variable",
            label="Variable",
            type=FieldType.VARIABLE,
            default="",
            required=True,
        ),
        SettingField(
            key="add_to_input",
            label="Add to input",
            type=FieldType.SWITCH,
            default=False,
        ),
    ),
    run=_get,
)
