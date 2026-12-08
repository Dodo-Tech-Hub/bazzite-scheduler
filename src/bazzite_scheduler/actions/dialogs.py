"""Notifications and Dialogs actions (contracts/actions.md rows 16 to 18)."""

from bazzite_scheduler.engine import notifications
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    Description,
    FieldType,
    RunContext,
    SettingField,
    Settings,
)
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from bazzite_scheduler.host.bridge import HostError

CATEGORY = "Notifications and Dialogs"


def _notification(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    title = str(settings["title"]) or ctx.workflow_name
    message = notifications.Notification(
        f"action-{ctx.run_id}-{ctx.action_index}", title, str(settings["message"])
    )
    command = notifications.command(message)
    try:
        result = ctx.run_host(
            command.program, command.args, stdin=command.stdin, in_app=True
        )
        if result.exit_status != 0:
            ctx.log(
                f"The notification was not shown (status {result.exit_status}).",
                LogLevel.WARNING,
            )
    except (HostError, OSError) as error:
        ctx.log(f"The notification was not shown: {error}", LogLevel.WARNING)
    return items  # a notification never fails the run (FR-015)


NOTIFICATION = ActionDefinition(
    id="dialogs.notification",
    version=1,
    name="Display Notification",
    category=CATEGORY,
    description=Description(
        summary="Shows a desktop notification.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="Title and Message: the text shown. An empty title shows the workflow name.",
    ),
    keywords=("alert", "message", "notify", "toast"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    settings=(
        SettingField(key="title", label="Title", type=FieldType.TEXT, default=""),
        SettingField(key="message", label="Message", type=FieldType.TEXT, default=""),
    ),
    run=_notification,
)
