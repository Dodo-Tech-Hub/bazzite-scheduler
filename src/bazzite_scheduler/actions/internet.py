"""Internet actions (contracts/actions.md rows 11 and 12)."""

import contextlib
import http.client
import os
import socket
import ssl
import threading
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from bazzite_scheduler import __version__
from bazzite_scheduler.actions import clash
from bazzite_scheduler.actions.files import (
    FAIL,
    KEEP_BOTH,
    REPLACE,
    SKIP,
    WRITE,
    if_exists_field,
    make_folder,
    text_of,
)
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

CATEGORY = "Internet"
OPEN_SCHEMES = frozenset({"https", "http", "steam"})
ADDRESS = Touch(TouchKind.ADDRESS)


def _open_url(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    typed = settings["addresses"]
    addresses = [*items.values, *(typed if isinstance(typed, list) else [])]
    for address in addresses:
        if urlsplit(address).scheme.lower() not in OPEN_SCHEMES:
            raise ActionError(
                f'Only https, http, and steam addresses can be opened: "{address}".'
            )
    if addresses and not ctx.desktop_available:
        raise ActionError(
            "No desktop session is open, so the address cannot be opened."
        )
    for address in addresses:
        if ctx.stop_requested():
            raise ActionError("The action was stopped.")
        result = ctx.run_host("gio", ["open", address], in_app=True)
        if result.exit_status != 0:
            raise ActionError(f'The address "{address}" could not be opened.')
        ctx.log(f'Opened "{address}"')
    return items


OPEN_URL = ActionDefinition(
    id="internet.open-url",
    version=1,
    name="Open URL",
    category=CATEGORY,
    description=Description(
        summary="Opens web or Steam addresses with the desktop's default app.",
        input="Optional addresses, opened before the ones set here.",
        result="The same addresses.",
        options="Addresses: more addresses to open. Only https, http, and steam are allowed.",
    ),
    keywords=("web", "browser", "link", "website", "steam"),
    accepts=frozenset({Kind.URL}),
    input_optional=True,
    provides=Kind.URL,
    settings=(
        SettingField(
            key="addresses",
            label="Addresses",
            type=FieldType.TEXT_LIST,
            default=[],
            touch=ADDRESS,
        ),
    ),
    run=_open_url,
)


# 12. Download URLs

MAX_REDIRECTS = 10
REDIRECTS = frozenset({301, 302, 303, 307, 308})
TIMEOUT = 30
BLOCK = 64 * 1024
PROGRESS = 10 * 1024 * 1024
WATCH_SECONDS = 0.25


def _only_https(address: str) -> ActionError:
    return ActionError(f'Only https:// addresses can be downloaded: "{address}".')


def _file_name(response: http.client.HTTPResponse, address: str) -> str:
    name = response.headers.get_filename() or unquote(
        os.path.basename(urlsplit(address).path)
    )
    name = os.path.basename(name.replace("\\", "/")).strip()
    return name if name not in ("", ".", "..") else "download"


def _watch(
    ctx: RunContext, connection: http.client.HTTPSConnection, done: threading.Event
) -> None:
    """Ends a blocked read at once when the run is stopped."""
    while not done.wait(WATCH_SECONDS):
        if ctx.stop_requested():
            if connection.sock is not None:
                with contextlib.suppress(OSError):
                    connection.sock.shutdown(socket.SHUT_RDWR)
            return


def _open(
    address: str, ctx: RunContext
) -> tuple[http.client.HTTPSConnection, http.client.HTTPResponse, str]:
    """Connect and follow redirects ourselves, only ever to https."""
    context = ssl.create_default_context()
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(address)
        if parts.scheme.lower() != "https" or not parts.hostname:
            raise _only_https(address)
        connection = http.client.HTTPSConnection(
            parts.hostname, parts.port, context=context, timeout=TIMEOUT
        )
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        try:
            connection.request(
                "GET", target, headers={"User-Agent": f"BazziteScheduler/{__version__}"}
            )
            response = connection.getresponse()
        except (OSError, http.client.HTTPException) as error:
            connection.close()
            raise ActionError(
                f'"{address}" could not be downloaded: {error}.'
            ) from error
        if response.status in REDIRECTS:
            location = response.getheader("Location")
            connection.close()
            if not location:
                raise ActionError(
                    f'"{address}" answered with status {response.status}.'
                )
            address = urljoin(address, location)
            continue
        if response.status != 200:
            connection.close()
            raise ActionError(f'"{address}" answered with status {response.status}.')
        return connection, response, address
    raise ActionError(f'"{address}" redirected too many times.')


def _fetch(address: str, folder: Path, if_exists: str, ctx: RunContext) -> Path | None:
    connection, response, final = _open(address, ctx)
    done = threading.Event()
    watcher = threading.Thread(target=_watch, args=(ctx, connection, done), daemon=True)
    watcher.start()
    try:
        name = clash.validate_name(_file_name(response, final), final)
        target = clash.decide(folder, name, if_exists)
        if target is None:
            ctx.log(f'Skipped "{folder / name}": the name exists')
            return None
        total = 0
        with clash.Partial(target) as part, open(part.path, "wb") as writer:
            while True:
                if ctx.stop_requested():
                    raise clash.stopped()
                try:
                    chunk = response.read(BLOCK)
                except (OSError, http.client.HTTPException) as error:
                    if ctx.stop_requested():
                        raise clash.stopped() from error
                    raise ActionError(
                        f'"{address}" could not be downloaded: {error}.'
                    ) from error
                if not chunk:
                    break
                writer.write(chunk)
                if total // PROGRESS != (total + len(chunk)) // PROGRESS:
                    ctx.log(f"Downloaded {(total + len(chunk)) // 1_000_000} MB so far")
                total += len(chunk)
        ctx.log(f'Downloaded "{address}" to "{target.path}"')
        return target.path
    finally:
        done.set()
        connection.close()


@clash.plain_errors
def _download(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    folder = make_folder(Path(text_of(settings, "save_in")))
    saved: list[str] = []
    for address in items.values:
        path = _fetch(address, folder, text_of(settings, "if_exists"), ctx)
        if path is not None:
            saved.append(str(path))
    return ItemList.of(Kind.FILE, saved)


# ponytail: no proxy support, https_proxy is ignored; add HTTPSConnection.set_tunnel from the environment if a user needs one
DOWNLOAD = ActionDefinition(
    id="internet.download",
    version=1,
    name="Download URLs",
    category=CATEGORY,
    description=Description(
        summary="Downloads the web addresses (https only) into a folder.",
        input="Web addresses.",
        result="The downloaded files.",
        options="Save in: the folder. If the name exists: what to do when the name is taken.",
    ),
    keywords=("fetch", "get", "save", "web", "file"),
    accepts=frozenset({Kind.URL}),
    provides=Kind.FILE,
    settings=(
        SettingField(
            key="save_in",
            label="Save in",
            type=FieldType.FOLDER,
            default="${downloads_folder}",
            required=True,
            touch=WRITE,
        ),
        if_exists_field(KEEP_BOTH, REPLACE, SKIP, FAIL),
    ),
    input_touch=ADDRESS,
    run=_download,
)
