"""Notifications and Dialogs actions (contracts/actions.md rows 16 to 18)."""

from bazzite_scheduler.engine import notifications
from bazzite_scheduler.engine.contract import (
    ActionDefinition,
    CheckInput,
    Description,
    FieldType,
    Option,
    Problem,
    RunContext,
    SettingField,
    Settings,
    StopRun,
)
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from bazzite_scheduler.engine.questions import Question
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


# 17 and 18. Questions


def _confirm(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    proceed_label = str(settings["continue_label"])
    stop_label = str(settings["stop_label"])
    if ctx.can_ask:
        answer = ctx.ask(
            Question(
                title=ctx.workflow_name,
                message=str(settings["message"]),
                kind="confirm",
                continue_label=proceed_label,
                stop_label=stop_label,
            )
        )
        proceed = answer.proceed
    else:
        proceed = settings.get("default_answer") == "continue"
        ctx.log("Nobody can answer, so the default answer was used.")
    if not proceed:
        raise StopRun(f"{stop_label} was chosen.")
    return items


CONFIRM = ActionDefinition(
    id="dialogs.confirm",
    version=1,
    name="Ask for Confirmation",
    category=CATEGORY,
    description=Description(
        summary="Asks whether to go on. Stop ends the run.",
        input="Anything. It is passed on unchanged.",
        result="The same items.",
        options="Message and the two button texts. Default answer: what happens when nobody can answer.",
    ),
    keywords=("question", "confirm", "dialog", "prompt", "yes", "no"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.ANY,
    needs_person=True,
    can_show_when_run=False,
    settings=(
        SettingField(
            key="message",
            label="Message",
            type=FieldType.TEXT,
            default="",
            required=True,
        ),
        SettingField(
            key="continue_label",
            label="Continue button text",
            type=FieldType.TEXT,
            default="Continue",
            required=True,
        ),
        SettingField(
            key="stop_label",
            label="Stop button text",
            type=FieldType.TEXT,
            default="Cancel",
            required=True,
        ),
        SettingField(
            key="default_answer",
            label="Default answer",
            type=FieldType.CHOICE,
            default="stop",
            options=(Option("stop", "Stop"), Option("continue", "Continue")),
            shown_when=("if_nobody_can_answer", "use_default"),
        ),
    ),
    run=_confirm,
)


def _ask_text(items: ItemList, settings: Settings, ctx: RunContext) -> ItemList:
    default = str(settings["default_answer"])
    if ctx.can_ask:
        hidden = bool(settings["hide_typing"])
        answer = ctx.ask(
            Question(
                title=ctx.workflow_name,
                message=str(settings["question"]),
                kind="text",
                continue_label="OK",
                stop_label="Cancel",
                default_text=default,
                require_answer=bool(settings["require_answer"]),
                hide_typing=hidden,
            )
        )
        if hidden:
            ctx.mark_secret(answer.text)
        if not answer.proceed:
            raise StopRun("Cancel was chosen.")
        text = answer.text
    else:
        text = default
        ctx.log("Nobody can answer, so the default answer was used.")
    return ItemList.of(Kind.TEXT, [text])


def _check_ask_text(check: CheckInput) -> list[Problem]:
    settings = check.settings
    if (
        settings.get("if_nobody_can_answer") == "use_default"
        and not settings.get("default_answer")
        and settings.get("require_answer")
    ):
        return [
            Problem(
                "Nobody can answer this question when the workflow runs on its own.",
                blocks_run=False,
            )
        ]
    return []


ASK_TEXT = ActionDefinition(
    id="dialogs.ask-text",
    version=1,
    name="Ask for Text",
    category=CATEGORY,
    description=Description(
        summary="Asks for a line of text and passes it on.",
        input="Anything. It is ignored.",
        result="The answer as one text item.",
        options="Question, Default answer, Require an answer, and Hide typing for secrets.",
    ),
    keywords=("question", "input", "prompt", "password", "answer"),
    accepts=frozenset({Kind.ANY}),
    input_optional=True,
    provides=Kind.TEXT,
    needs_person=True,
    can_show_when_run=False,
    settings=(
        SettingField(
            key="question",
            label="Question",
            type=FieldType.TEXT,
            default="",
            required=True,
        ),
        SettingField(
            key="default_answer",
            label="Default answer",
            type=FieldType.TEXT,
            default="",
        ),
        SettingField(
            key="require_answer",
            label="Require an answer",
            type=FieldType.SWITCH,
            default=True,
        ),
        SettingField(
            key="hide_typing", label="Hide typing", type=FieldType.SWITCH, default=False
        ),
    ),
    check=_check_ask_text,
    run=_ask_text,
)
