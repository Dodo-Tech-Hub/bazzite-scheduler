"""Hostile values stay single argv entries or JSON strings in every host command (spec SC-003)."""

import json
import sys

import pytest

from bazzite_scheduler.actions import shell
from bazzite_scheduler.actions.apps import LAUNCH, QUIT
from bazzite_scheduler.actions.dialogs import NOTIFICATION
from bazzite_scheduler.actions.internet import OPEN_URL
from bazzite_scheduler.actions.shell import SHELL_SCRIPT
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.engine.questions import Question
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult
from tests.unit.actions.conftest import HOSTILE_VALUES, FakeRunContext, call

VALUES = [v for v in HOSTILE_VALUES if v]


@pytest.mark.parametrize("value", VALUES)
def test_open_url_launch_and_script(ctx: FakeRunContext, value: str) -> None:
    flat = value.replace("\n", " ")
    call(OPEN_URL, ctx, addresses=[f"https://x.example/{flat}"])
    call(LAUNCH, ctx, ItemList.of(Kind.FILE, [flat]), app=flat, open_files=True)
    call(
        SHELL_SCRIPT,
        ctx,
        ItemList.of(Kind.TEXT, [flat]),
        script=value,
        pass_input="arguments",
    )
    assert ctx.host_calls[0].args == ("open", f"https://x.example/{flat}")
    assert ctx.host_calls[1].args[-2:] == (flat, flat)
    assert ctx.host_calls[2].args == ("-c", value, "bash", flat)


@pytest.mark.parametrize("value", VALUES)
def test_quit_never_puts_the_id_in_a_command_line_as_code(
    ctx: FakeRunContext, value: str
) -> None:
    ctx.host_handler = lambda _: HostResult(0, "[]", "")
    call(QUIT, ctx, app=value)
    assert [c.args[:2] for c in ctx.host_calls] == [("--user", "list-units")]
    assert all(value not in c.args for c in ctx.host_calls)


@pytest.mark.parametrize("value", VALUES)
def test_notification_and_question_are_json(ctx: FakeRunContext, value: str) -> None:
    call(NOTIFICATION, ctx, title=value or "t", message=value)
    sent = ctx.host_calls[0]
    assert (
        sent.args == ("-m", "bazzite_scheduler", "notify")
        and sent.program == sys.executable
    )
    assert json.loads(sent.stdin or "")["body"] == value
    question = Question(title=value, message=value, default_text=value)
    assert json.loads(question.to_json())["message"] == value


@pytest.mark.parametrize("value", VALUES)
def test_available_shells_has_constant_text_only(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    seen: list[HostCommand] = []

    def fake(command: HostCommand, **_: object) -> HostResult:
        seen.append(command)
        return HostResult(0, "", "")

    monkeypatch.setattr(bridge, "run", fake)
    shell.available_shells(False)
    assert value not in seen[0].args
