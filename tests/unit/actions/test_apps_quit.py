"""Quit Application (spec US3)."""

import json

import pytest

from bazzite_scheduler.actions.apps import QUIT
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.host.bridge import HostResult
from tests.unit.actions.conftest import FakeRunContext, HostCall, call, run_check

UNIT = r"app-gnome-org.gnome.Calculator-4242.scope"


def listing(*units: str) -> HostResult:
    return HostResult(0, json.dumps([{"unit": u} for u in units]), "")


def script(ctx: FakeRunContext, units: list[str], active: list[str]) -> None:
    """`active` is what each is-active poll answers, in turn (the last repeats)."""

    def handle(host: HostCall) -> HostResult:
        if "list-units" in host.args:
            return listing(*units)
        if "is-active" in host.args:
            answer = active.pop(0) if len(active) > 1 else active[0]
            return HostResult(0, answer, "")
        return HostResult(0, "", "")

    ctx.host_handler = handle


def test_quit_matches_only_the_exact_unescaped_id(ctx: FakeRunContext) -> None:
    target = r"app-gnome-org.my\x2dapp.Main-1.scope"
    script(ctx, [target, r"app-kde-org.my\x2dapp.Main.More-2.scope"], ["inactive"])

    call(QUIT, ctx, app="org.my-app.Main.desktop")

    kill = next(c for c in ctx.host_calls if "kill" in c.args)
    assert kill.args[-1:] == (target,)


def test_quit_does_not_interpret_the_app_id_as_a_pattern(ctx: FakeRunContext) -> None:
    script(ctx, [UNIT], ["inactive"])
    call(QUIT, ctx, app=".*")
    assert all("kill" not in command.args for command in ctx.host_calls)


def test_not_running_succeeds(ctx: FakeRunContext) -> None:
    script(ctx, ["app-gnome-other-1.scope"], ["inactive"])
    given = ItemList.of(Kind.TEXT, ["x"])
    assert call(QUIT, ctx, given, app="org.gnome.Calculator") == given
    assert any("was not running" in m for m in ctx.messages())
    assert all("kill" not in c.args for c in ctx.host_calls)


def test_ask_sends_sigterm_and_waits_until_inactive(
    ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bazzite_scheduler.actions.apps.sleep", lambda _: None)
    script(ctx, [UNIT], ["active", "active", "inactive"])
    call(QUIT, ctx, app="org.gnome.Calculator")
    kill = next(c for c in ctx.host_calls if "kill" in c.args)
    assert kill.program == "systemctl"
    assert kill.args == ("--user", "kill", "--signal=SIGTERM", "--", UNIT)
    assert sum("is-active" in c.args for c in ctx.host_calls) == 3


def test_force_sends_sigkill(ctx: FakeRunContext) -> None:
    script(ctx, [UNIT], ["inactive"])
    call(QUIT, ctx, app="org.gnome.Calculator", how="force")
    assert any("--signal=SIGKILL" in c.args for c in ctx.host_calls)


def test_still_active_after_the_wait_fails_in_ask_mode(
    ctx: FakeRunContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks = iter([0.0, 0.0, 99.0, 99.0, 99.0])
    monkeypatch.setattr("bazzite_scheduler.actions.apps.monotonic", lambda: next(ticks))
    monkeypatch.setattr("bazzite_scheduler.actions.apps.sleep", lambda _: None)
    script(ctx, [UNIT], ["active"])
    with pytest.raises(ActionError, match=r"The app did not quit\."):
        call(QUIT, ctx, app="org.gnome.Calculator", wait=1)


def test_the_apps_own_id_is_refused_and_blocked_by_the_check(
    ctx: FakeRunContext,
) -> None:
    own = "io.github.dodotechhub.bazzitescheduler"
    with pytest.raises(ActionError, match="cannot quit itself"):
        call(QUIT, ctx, app=own)
    assert not ctx.host_calls
    [problem] = run_check(QUIT, app=own + ".desktop")
    assert problem.blocks_run
    assert run_check(QUIT, app="org.gnome.Calculator") == []
