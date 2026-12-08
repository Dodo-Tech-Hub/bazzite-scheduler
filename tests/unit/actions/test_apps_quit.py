"""Quit Application (spec US3)."""

import json

import pytest

from bazzite_scheduler.actions.apps import QUIT, escape_unit, unit_pattern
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


def test_unit_names_escape_dashes() -> None:
    assert escape_unit("org.my-app.Main") == r"org.my\x2dapp.Main"


@pytest.mark.parametrize(
    ("unit", "matches"),
    [
        ("app-gnome-org.gnome.Calculator-4242.scope", True),
        ("app-flatpak-org.gnome.Calculator-4242.scope", True),
        ("app-glib-org.gnome.Calculator-4242.scope", True),
        ("app-kde-org.gnome.Calculator-4242.scope", True),
        ("app-org.gnome.Calculator-4242.scope", True),
        ("app-org.gnome.Calculator@a1b2.service", True),
        ("app-gnome-org.gnome.CalculatorX-4242.scope", False),
        ("app-gnome-org.gnome.Calculator.Extra-4242.scope", False),
        ("app-gnome-orgXgnomeXCalculator-4242.scope", False),
        ("app-other-org.gnome.Calculator-4242.scope", False),
    ],
)
def test_unit_pattern(unit: str, matches: bool) -> None:
    assert bool(unit_pattern("org.gnome.Calculator.desktop").match(unit)) is matches


def test_a_hostile_id_is_regex_quoted() -> None:
    assert not unit_pattern(".*").match("app-gnome-anything-1.scope")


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
