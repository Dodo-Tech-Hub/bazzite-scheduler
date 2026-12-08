"""Internet actions (contracts/actions.md rows 11 and 12)."""

from urllib.parse import urlsplit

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
