"""Files and Folders actions (contracts/actions.md rows 1 to 8)."""

import errno
import os
import shutil
import zipfile
from pathlib import Path

from bazzite_scheduler.actions import clash
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    ActionError,
    Description,
    FieldType,
    Option,
    PathOperation,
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
    archive.mkdir(zipfile.ZipInfo.from_file(path, arc + "/"))
    for root, folders, files in os.walk(path, followlinks=False):
        relative = Path(root).relative_to(path)
        for name in sorted(folders):
            if ctx.stop_requested():
                raise clash.stopped()
            child = Path(root) / name
            if not child.is_symlink():
                archive.mkdir(
                    zipfile.ZipInfo.from_file(child, f"{arc}/{relative / name}/")
                )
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
