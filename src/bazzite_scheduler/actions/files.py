"""Files and Folders actions (contracts/actions.md rows 1 to 8)."""

import errno
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

from bazzite_scheduler.actions import clash, file_rules, trash
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    CheckInput,
    Description,
    FieldType,
    Option,
    PathOperation,
    Problem,
    RunContext,
    SettingField,
    Settings,
    Touch,
    TouchKind,
)
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel

CATEGORY = "Files and Folders"
READ = Touch(TouchKind.PATH, PathOperation.READ)
WRITE = Touch(TouchKind.PATH, PathOperation.WRITE)

KEEP_BOTH = Option("keep_both", "Keep both")
REPLACE = Option("replace", "Replace")
SKIP = Option("skip", "Skip")
FAIL = Option("fail", "Fail the run")


def if_exists_field(*options: Option) -> SettingField:
    return SettingField(
        key="if_exists",
        label="If the name exists",
        type=FieldType.CHOICE,
        default="keep_both",
        options=options,
    )


def text_of(settings: Settings, key: str) -> str:
    return str(settings[key])


def require_exists(path: str | Path) -> Path:
    found = Path(path)
    if not os.path.lexists(found):
        raise ActionError(f'"{found}" does not exist.')
    return found


def make_folder(path: Path) -> Path:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ActionError(
            f'The folder "{path}" cannot be created: {error.strerror}.'
        ) from error
    return path


def is_inside(path: Path, folder: Path) -> bool:
    """Is `path` the same as `folder` or below it (links resolved)?"""
    inner, outer = path.resolve(), folder.resolve()
    return inner == outer or outer in inner.parents


# 1. Get Specified Files


def _get_specified(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    picked = settings["items"]
    found: list[str] = []
    for value in [*items.values, *(picked if isinstance(picked, list) else [])]:
        path = require_exists(value)
        if str(path) not in found:
            found.append(str(path))
    ctx.log(f"Got {len(found)} item(s)")
    return ItemList.of(Kind.FILE, found)


GET_SPECIFIED = ActionDefinition(
    id="files.get-specified",
    version=1,
    name="Get Specified Files",
    category=CATEGORY,
    description=Description(
        summary="Starts with the files and folders you pick, after any files passed in.",
        input="Optional files.",
        result="The input files, then the picked items, without duplicates.",
        options="Items: the files and folders to add.",
    ),
    keywords=("pick", "choose", "select", "file", "folder"),
    accepts=frozenset({Kind.FILE}),
    input_optional=True,
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="items",
            label="Items",
            type=FieldType.PATH_LIST,
            default=[],
            required=True,
            touch=READ,
        ),
    ),
    run=_get_specified,
)


# 4 and 5. Copy and Move


def _destination(settings: Settings) -> Path:
    return Path(text_of(settings, "destination"))


def _check_not_into_itself(source: Path, folder: Path) -> None:
    if source.is_dir() and not source.is_symlink() and is_inside(folder, source):
        raise ActionError(f'"{source}" cannot be copied into itself.')


def _copy_one(source: Path, target: clash.Target, ctx: RunContext) -> None:
    with clash.Partial(target) as part:
        if source.is_dir() and not source.is_symlink():
            clash.copy_tree(source, part.path, ctx)
        elif source.is_symlink():
            os.symlink(os.readlink(source), part.path)
        else:
            clash.copy_file(source, part.path, ctx)


@clash.plain_errors
def _copy(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    folder = make_folder(_destination(settings))
    done: list[str] = []
    for value in items.values:
        source = require_exists(value)
        _check_not_into_itself(source, folder)
        target = clash.decide(
            folder,
            source.name,
            text_of(settings, "if_exists"),
            folder_item=source.is_dir(),
        )
        if target is None:
            ctx.log(f'Skipped "{source}": the name exists')
            continue
        _copy_one(source, target, ctx)
        ctx.log(f'Copied "{source}" to "{target.path}"')
        done.append(str(target.path))
    return ItemList.of(Kind.FILE, done)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


@clash.plain_errors
def _move(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    folder = make_folder(_destination(settings))
    done: list[str] = []
    for value in items.values:
        source = require_exists(value)
        _check_not_into_itself(source, folder)
        target = clash.decide(
            folder,
            source.name,
            text_of(settings, "if_exists"),
            folder_item=source.is_dir(),
        )
        if target is None:
            ctx.log(f'Skipped "{source}": the name exists')
            continue
        if target.path == source:
            done.append(str(source))
            continue
        try:
            if target.trash_existing and os.path.lexists(target.path):
                from bazzite_scheduler.actions import trash

                trash.move_to_trash(target.path)
            os.rename(source, target.path)
        except OSError as error:
            if error.errno != errno.EXDEV:
                raise ActionError(
                    f'"{source}" cannot be moved: {error.strerror}.'
                ) from error
            _copy_one(source, clash.Target(target.path), ctx)
            _remove(source)  # only after the copy is complete
        ctx.log(f'Moved "{source}" to "{target.path}"')
        done.append(str(target.path))
    return ItemList.of(Kind.FILE, done)


def _copy_move_settings() -> tuple[SettingField, ...]:
    return (
        SettingField(
            key="destination",
            label="To folder",
            type=FieldType.FOLDER,
            default="",
            required=True,
            touch=WRITE,
        ),
        if_exists_field(KEEP_BOTH, REPLACE, SKIP, FAIL),
    )


COPY = ActionDefinition(
    id="files.copy",
    version=1,
    name="Copy Files",
    category=CATEGORY,
    description=Description(
        summary="Copies the files and folders to another folder.",
        input="Files and folders.",
        result="The copies.",
        options="To folder: where the copies go. If the name exists: what to do when the name is taken.",
    ),
    keywords=("duplicate", "backup", "file"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=_copy_move_settings(),
    input_touch=READ,
    run=_copy,
)

MOVE = ActionDefinition(
    id="files.move",
    version=1,
    name="Move Files",
    category=CATEGORY,
    description=Description(
        summary="Moves the files and folders to another folder.",
        input="Files and folders.",
        result="The files and folders at their new place.",
        options="To folder: where they go. If the name exists: what to do when the name is taken.",
    ),
    keywords=("relocate", "file"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=_copy_move_settings(),
    input_touch=Touch(TouchKind.PATH, PathOperation.MOVE),
    run=_move,
)


# 8. Create Archive


def _arc_names(paths: list[Path]) -> list[str]:
    names = [p.name for p in paths]
    result: list[str] = []
    for path, name in zip(paths, names, strict=True):
        candidate = name
        if names.count(name) > 1:
            candidate = f"{path.parent.name}/{name}"
        number = 2
        stem, extension = os.path.splitext(candidate)
        while candidate in result:
            candidate = f"{stem} ({number}){extension}"
            number += 1
        result.append(candidate)
    return result


def _add_file(archive: zipfile.ZipFile, path: Path, arc: str, ctx: RunContext) -> None:
    info = zipfile.ZipInfo.from_file(path, arc)
    info.compress_type = zipfile.ZIP_DEFLATED
    with open(path, "rb") as reader, archive.open(info, "w") as writer:
        while True:
            if ctx.stop_requested():
                raise clash.stopped()
            chunk = reader.read(clash.CHUNK)
            if not chunk:
                break
            writer.write(chunk)


def _add_item(archive: zipfile.ZipFile, path: Path, arc: str, ctx: RunContext) -> None:
    if not path.is_dir():
        _add_file(archive, path, arc, ctx)
        return
    archive.mkdir(arc)
    for root, folders, files in os.walk(path, followlinks=False):
        relative = Path(root).relative_to(path)
        for name in sorted(folders):
            if ctx.stop_requested():
                raise clash.stopped()
            child = Path(root) / name
            if not child.is_symlink():
                archive.mkdir(f"{arc}/{relative / name}")
        for name in sorted(files):
            _add_file(archive, Path(root) / name, f"{arc}/{relative / name}", ctx)


@clash.plain_errors
def _archive(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    if not items.values:
        ctx.log(
            "There is nothing to archive, so no archive was made.", LogLevel.WARNING
        )
        return ItemList.empty()
    paths = [require_exists(v) for v in items.values]
    name = text_of(settings, "name")
    if not name.lower().endswith(".zip"):
        name += ".zip"
    clash.validate_name(name, paths[0])
    if text_of(settings, "save_in") == "folder":
        folder = make_folder(Path(text_of(settings, "folder")))
    else:
        folder = paths[0].parent
    target = clash.decide(folder, name, text_of(settings, "if_exists"))
    if target is None:
        ctx.log(f'Skipped "{folder / name}": the name exists')
        return ItemList.empty()
    with (
        clash.Partial(target) as part,
        zipfile.ZipFile(part.path, "w", zipfile.ZIP_DEFLATED) as archive,
    ):
        for path, arc in zip(paths, _arc_names(paths), strict=True):
            _add_item(archive, path, arc, ctx)
            ctx.log(f'Added "{path}"')
    ctx.log(f'Made the archive "{target.path}"')
    return ItemList.of(Kind.FILE, [str(target.path)])


ARCHIVE = ActionDefinition(
    id="files.archive",
    version=1,
    name="Create Archive",
    category=CATEGORY,
    description=Description(
        summary="Puts the files and folders into one zip archive.",
        input="Files and folders.",
        result="The archive file.",
        options="Archive name: the name without .zip. Save in: where the archive goes.",
    ),
    keywords=("zip", "compress", "backup"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="name",
            label="Archive name",
            type=FieldType.TEXT,
            default="Archive",
            required=True,
        ),
        SettingField(
            key="save_in",
            label="Save in",
            type=FieldType.CHOICE,
            default="first_item_folder",
            options=(
                Option("first_item_folder", "Same folder as the first item"),
                Option("folder", "A folder"),
            ),
        ),
        SettingField(
            key="folder",
            label="Folder",
            type=FieldType.FOLDER,
            default="",
            required=True,
            touch=WRITE,
            shown_when=("save_in", "folder"),
        ),
        if_exists_field(KEEP_BOTH, REPLACE, SKIP, FAIL),
    ),
    input_touch=READ,
    run=_archive,
)


# 2. Get Folder Contents


def _list_folder(
    folder: Path, subfolders: bool, hidden: bool, ctx: RunContext
) -> list[str]:
    found: list[str] = []
    if not subfolders:
        with os.scandir(folder) as entries:
            names = sorted((e.name for e in entries), key=str.casefold)
        return [str(folder / n) for n in names if hidden or not n.startswith(".")]
    for root, folders, names in os.walk(folder, followlinks=False):
        if ctx.stop_requested():
            raise clash.stopped()
        folders[:] = sorted(
            (f for f in folders if hidden or not f.startswith(".")), key=str.casefold
        )
        found.extend(str(Path(root) / n) for n in folders)
        found.extend(
            str(Path(root) / n)
            for n in sorted(names, key=str.casefold)
            if hidden or not n.startswith(".")
        )
    return found


@clash.plain_errors
def _get_folder_contents(
    items: ItemList, settings: Settings, ctx: RunContext
) -> ItemList:
    result: list[str] = []
    for value in items.values:
        path = require_exists(value)
        if not path.is_dir():
            ctx.log(f'"{path}" is not a folder, so it was skipped.', LogLevel.WARNING)
            continue
        result.extend(
            _list_folder(
                path, bool(settings["subfolders"]), bool(settings["hidden"]), ctx
            )
        )
    ctx.log(f"Found {len(result)} item(s)")
    return ItemList.of(Kind.FILE, result)


GET_FOLDER_CONTENTS = ActionDefinition(
    id="files.get-folder-contents",
    version=1,
    name="Get Folder Contents",
    category=CATEGORY,
    description=Description(
        summary="Lists what is inside the folders.",
        input="Folders.",
        result="The files and folders inside, in name order.",
        options="Include subfolders and Include hidden items.",
    ),
    keywords=("list", "folder", "directory", "browse"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="subfolders",
            label="Include subfolders",
            type=FieldType.SWITCH,
            default=False,
        ),
        SettingField(
            key="hidden",
            label="Include hidden items",
            type=FieldType.SWITCH,
            default=False,
        ),
    ),
    input_touch=READ,
    run=_get_folder_contents,
)


# 3. Filter Files


def _rules_of(settings: Settings | dict[str, object]) -> list[str]:
    rules = settings["rules"]
    return [str(r) for r in rules] if isinstance(rules, list) else []


def _filter(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    rules = [file_rules.parse(r) for r in _rules_of(settings)]
    combine = all if settings["match"] == "all" else any
    started = time.time()
    kept: list[str] = []
    for value in items.values:
        path = Path(value)
        try:
            info = os.stat(path)
        except OSError:
            ctx.log(f'"{path}" is gone, so it was dropped.', LogLevel.WARNING)
            continue
        if combine(file_rules.matches(r, path, info, started) for r in rules):
            kept.append(value)
    ctx.log(f"{len(kept)} of {len(items.values)} item(s) match")
    return ItemList.of(Kind.FILE, kept)


def _check_filter(check: CheckInput) -> list[Problem]:
    rules = _rules_of(check.settings)
    if not rules:
        return [Problem("Add at least one rule.")]
    problems: list[Problem] = []
    for rule in rules:
        try:
            file_rules.parse(rule)
        except file_rules.RuleError as error:
            problems.append(Problem(str(error)))
    return problems


FILTER = ActionDefinition(
    id="files.filter",
    version=1,
    name="Filter Files",
    category=CATEGORY,
    description=Description(
        summary="Keeps only the files and folders that fit the rules.",
        input="Files and folders.",
        result="The items that fit, in the same order.",
        options="Match: all rules or any rule. Rules: name, extension, kind, size, or modified.",
    ),
    keywords=("find", "search", "select", "where"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="match",
            label="Match",
            type=FieldType.CHOICE,
            default="all",
            options=(Option("all", "All rules"), Option("any", "Any rule")),
        ),
        SettingField(
            key="rules",
            label="Rules",
            type=FieldType.FILE_RULES,
            default=[],
            required=True,
        ),
    ),
    input_touch=READ,
    check=_check_filter,
    run=_filter,
)


# 6. Rename Files


def _title_case(text: str) -> str:
    return text.title()


def _new_stem(
    stem: str, extension: str, settings: Settings, count: int
) -> tuple[str, str]:
    """The new (stem, extension) for one item; `count` is the item's place for numbering."""
    match settings["mode"]:
        case "add_text":
            text = str(settings["text"])
            return (
                text + stem if settings["add_where"] == "before" else stem + text
            ), extension
        case "replace_text":
            pattern = re.compile(
                re.escape(str(settings["find"])),
                0 if settings["match_case"] else re.IGNORECASE,
            )
            new = str(settings["replace_with"])
            if pattern.search(stem) or not pattern.search(stem + extension):
                return pattern.sub(lambda _: new, stem), extension
            return pattern.sub(lambda _: new, stem + extension), ""
        case "change_case":
            case = settings["case"]
            change = {"lower": str.lower, "upper": str.upper, "title": _title_case}[
                str(case)
            ]
            return change(stem), extension
        case _:
            number = str(int(str(settings["start_at"])) + count).zfill(
                int(str(settings["digits"]))
            )
            base = str(settings["base_name"])
            joined = (
                f"{number} {base}"
                if settings["number_where"] == "before"
                else f"{base} {number}"
            )
            return joined, extension


@clash.plain_errors
def _rename(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    done: list[str] = []
    for count, value in enumerate(items.values):
        if ctx.stop_requested():
            raise clash.stopped()
        source = require_exists(value)
        folder_item = source.is_dir() and not source.is_symlink()
        stem, extension = (
            (source.name, "") if folder_item else os.path.splitext(source.name)
        )
        stem, extension = _new_stem(stem, extension, settings, count)
        name = clash.validate_name(stem + extension, source)
        if name == source.name:
            done.append(str(source))
            continue
        target = clash.decide(
            source.parent, name, text_of(settings, "if_exists"), folder_item=folder_item
        )
        if target is None:
            ctx.log(f'Skipped "{source}": the name "{name}" exists')
            continue
        os.rename(source, target.path)
        ctx.log(f'Renamed "{source}" to "{target.path.name}"')
        done.append(str(target.path))
    return ItemList.of(Kind.FILE, done)


def _mode_field(key: str, label: str, mode: str, **more: object) -> SettingField:
    return SettingField(key=key, label=label, shown_when=("mode", mode), **more)  # type: ignore[arg-type]


RENAME = ActionDefinition(
    id="files.rename",
    version=1,
    name="Rename Files",
    category=CATEGORY,
    description=Description(
        summary="Gives the files and folders new names.",
        input="Files and folders.",
        result="The renamed items.",
        options="Mode: add text, replace text, change case, or number in order.",
    ),
    keywords=("name", "batch", "case", "number"),
    accepts=frozenset({Kind.FILE}),
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="mode",
            label="Mode",
            type=FieldType.CHOICE,
            default="add_text",
            options=(
                Option("add_text", "Add text"),
                Option("replace_text", "Replace text"),
                Option("change_case", "Change case"),
                Option("number", "Number in order"),
            ),
        ),
        _mode_field(
            "text", "Text", "add_text", type=FieldType.TEXT, default="", required=True
        ),
        _mode_field(
            "add_where",
            "Where",
            "add_text",
            type=FieldType.CHOICE,
            default="after",
            options=(Option("before", "Before name"), Option("after", "After name")),
        ),
        _mode_field(
            "find",
            "Find",
            "replace_text",
            type=FieldType.TEXT,
            default="",
            required=True,
        ),
        _mode_field(
            "replace_with",
            "Replace with",
            "replace_text",
            type=FieldType.TEXT,
            default="",
        ),
        _mode_field(
            "match_case",
            "Match case",
            "replace_text",
            type=FieldType.SWITCH,
            default=False,
        ),
        _mode_field(
            "case",
            "To",
            "change_case",
            type=FieldType.CHOICE,
            default="lower",
            options=(
                Option("lower", "lower case"),
                Option("upper", "UPPER CASE"),
                Option("title", "Title Case"),
            ),
        ),
        _mode_field(
            "base_name",
            "Base name",
            "number",
            type=FieldType.TEXT,
            default="",
            required=True,
        ),
        _mode_field(
            "start_at",
            "Start at",
            "number",
            type=FieldType.NUMBER,
            default=1,
            integer=True,
            minimum=0,
        ),
        _mode_field(
            "digits",
            "Digits",
            "number",
            type=FieldType.NUMBER,
            default=2,
            integer=True,
            minimum=1,
            maximum=9,
        ),
        _mode_field(
            "number_where",
            "Where",
            "number",
            type=FieldType.CHOICE,
            default="after",
            options=(Option("after", "After name"), Option("before", "Before name")),
        ),
        if_exists_field(KEEP_BOTH, SKIP, FAIL),
    ),
    input_touch=Touch(TouchKind.PATH, PathOperation.MOVE),
    run=_rename,
)


# 7. Move to Trash


@clash.plain_errors
def _trash(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    for value in items.values:
        if ctx.stop_requested():
            raise clash.stopped()
        path = Path(value)
        if not os.path.lexists(path):
            ctx.log(f'"{path}" is already gone, so it was skipped.', LogLevel.WARNING)
            continue
        if settings["permanently"]:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
            ctx.log(f'Deleted "{path}" for good')
        else:
            ctx.log(f'Moved "{path}" to the trash as "{trash.move_to_trash(path)}"')
    return ItemList.empty()


def _check_trash(check: CheckInput) -> list[Problem]:
    if check.settings.get("permanently"):
        return [
            Problem(
                "Files will be deleted for good and cannot be restored.",
                blocks_run=False,
            )
        ]
    return []


TRASH = ActionDefinition(
    id="files.trash",
    version=1,
    name="Move to Trash",
    category=CATEGORY,
    description=Description(
        summary="Moves the files and folders to the trash, so you can restore them.",
        input="Files and folders.",
        result="Nothing.",
        options="Delete permanently instead: removes them for good.",
    ),
    keywords=("delete", "remove", "clean", "bin"),
    accepts=frozenset({Kind.FILE}),
    provides=None,
    settings=(
        SettingField(
            key="permanently",
            label="Delete permanently instead",
            type=FieldType.SWITCH,
            default=False,
        ),
    ),
    input_touch=Touch(
        TouchKind.PATH,
        PathOperation.MOVE_TO_TRASH,
        when=("permanently", True, PathOperation.DELETE_PERMANENTLY),
    ),
    check=_check_trash,
    run=_trash,
)
