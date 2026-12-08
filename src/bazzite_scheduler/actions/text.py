"""Text actions (contracts/actions.md rows 9 and 10)."""

from pathlib import Path

from bazzite_scheduler.actions import clash
from bazzite_scheduler.actions.files import (
    FAIL,
    KEEP_BOTH,
    READ,
    REPLACE,
    SKIP,
    WRITE,
    make_folder,
    require_exists,
    text_of,
)
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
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


# 10. Read Text File

MAX_READ_BYTES = 10_000_000


@clash.plain_errors
def _read_file(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    lines: list[str] = []
    whole: list[str] = []
    for value in items.values:
        path = require_exists(value)
        if path.is_dir():
            raise ActionError(f'"{path}" is a folder.')
        if path.stat().st_size > MAX_READ_BYTES:
            raise ActionError(f'"{path}" is larger than 10 MB.')
        try:
            body = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError as error:
            raise ActionError(f'"{path}" is not UTF-8 text.') from error
        whole.append(body)
        lines.extend(body.splitlines())
    ctx.log(f"Read {len(items.values)} file(s)")
    return ItemList.of(Kind.TEXT, whole if settings["output"] == "file" else lines)


READ_FILE = ActionDefinition(
    id="text.read-file",
    version=1,
    name="Read Text File",
    category=CATEGORY,
    description=Description(
        summary="Reads the text of the files.",
        input="Text files, up to 10 MB each.",
        result="One item per line, or one item per file.",
        options="Output: lines or whole files.",
    ),
    keywords=("open", "contents", "lines", "load"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.TEXT,
    settings=(
        SettingField(
            key="output",
            label="Output",
            type=FieldType.CHOICE,
            default="lines",
            options=(
                Option("lines", "One item per line"),
                Option("file", "One item per file"),
            ),
        ),
    ),
    input_touch=READ,
    run=_read_file,
)
