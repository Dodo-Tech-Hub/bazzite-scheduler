"""Text actions (contracts/actions.md rows 9 and 10)."""

from pathlib import Path

from bazzite_scheduler.actions import clash
from bazzite_scheduler.actions.files import (
    FAIL,
    KEEP_BOTH,
    REPLACE,
    SKIP,
    WRITE,
    make_folder,
    text_of,
)
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    Description,
    FieldType,
    Option,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.model import ItemList, Kind

CATEGORY = "Text"


@clash.plain_errors
def _new_file(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    name = clash.validate_name(
        text_of(settings, "file_name"), text_of(settings, "save_in")
    )
    folder = make_folder(Path(text_of(settings, "save_in")))
    text = "".join(f"{value}\n" for value in items.values)
    target = clash.decide(folder, name, text_of(settings, "if_exists"))
    if target is None:
        ctx.log(f'Skipped "{folder / name}": the name exists')
        return ItemList.empty()
    if target.append:
        with open(target.path, "a", encoding="utf-8") as handle:
            handle.write(text)
        ctx.log(f'Added {len(items.values)} line(s) to "{target.path}"')
    else:
        with clash.Partial(target) as part:
            part.path.write_text(text, encoding="utf-8")
        ctx.log(f'Wrote "{target.path}"')
    return ItemList.of(Kind.FILE, [str(target.path)])


NEW_FILE = ActionDefinition(
    id="text.new-file",
    version=1,
    name="New Text File",
    category=CATEGORY,
    description=Description(
        summary="Writes the input items into a new text file, one per line.",
        input="Optional text items.",
        result="The text file.",
        options="File name and Save in: where the file goes. If the name exists: what to do when the name is taken.",
    ),
    keywords=("write", "save", "create", "note"),
    accepts=frozenset({Kind.TEXT}),
    input_optional=True,
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="file_name",
            label="File name",
            type=FieldType.TEXT,
            default="",
            required=True,
        ),
        SettingField(
            key="save_in",
            label="Save in",
            type=FieldType.FOLDER,
            default="${documents_folder}",
            required=True,
            touch=WRITE,
        ),
        SettingField(
            key="if_exists",
            label="If the name exists",
            type=FieldType.CHOICE,
            default="keep_both",
            options=(
                KEEP_BOTH,
                REPLACE,
                Option("append", "Append to the file"),
                SKIP,
                FAIL,
            ),
        ),
    ),
    run=_new_file,
)
