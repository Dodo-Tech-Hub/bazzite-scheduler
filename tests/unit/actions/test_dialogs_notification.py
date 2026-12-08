"""Display Notification (spec US1)."""

import json
import sys

import pytest

from bazzite_scheduler.actions.dialogs import NOTIFICATION
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from bazzite_scheduler.host.bridge import HostError, HostResult
from tests.unit.actions.conftest import HOSTILE_VALUES, FakeRunContext, call


def test_sends_json_on_stdin_inside_the_app(ctx: FakeRunContext) -> None:
    ctx.action_index = 3
    given = ItemList.of(Kind.TEXT, ["x"])
    assert call(NOTIFICATION, ctx, given, title="T", message="M") == given
    sent = ctx.host_calls[0]
    assert sent.program == sys.executable
    assert sent.args == ("-m", "bazzite_scheduler", "notify")
    assert sent.in_app
    body = json.loads(sent.stdin or "")
    assert body["id"] == "action-run-1-3"
    assert (body["title"], body["body"]) == ("T", "M")


def test_empty_title_becomes_the_workflow_name(ctx: FakeRunContext) -> None:
    call(NOTIFICATION, ctx, title="", message="M")
    assert json.loads(ctx.host_calls[0].stdin or "")["title"] == "Test workflow"


def test_failures_warn_and_pass_input_on(ctx: FakeRunContext) -> None:
    given = ItemList.of(Kind.TEXT, ["x"])
    ctx.host_handler = lambda _: HostResult(3, "", "")
    assert call(NOTIFICATION, ctx, given) == given
    assert ctx.messages(LogLevel.WARNING)

    def boom(_: object) -> HostResult:
        raise HostError("no host")

    ctx.host_handler = boom
    assert call(NOTIFICATION, ctx, given) == given
    assert len(ctx.messages(LogLevel.WARNING)) == 2


@pytest.mark.parametrize("value", HOSTILE_VALUES)
def test_hostile_values_stay_inside_the_json(ctx: FakeRunContext, value: str) -> None:
    call(NOTIFICATION, ctx, title=value or "t", message=value)
    sent = ctx.host_calls[0]
    assert sent.args == ("-m", "bazzite_scheduler", "notify")
    assert json.loads(sent.stdin or "")["body"] == value
