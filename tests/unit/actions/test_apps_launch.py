"""Launch Application (spec US3)."""

import pytest

from bazzite_scheduler.actions.apps import LAUNCH
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind
from bazzite_scheduler.host.bridge import HostResult
from tests.unit.actions.conftest import HOSTILE_VALUES, FakeRunContext, call, run_check

WRAPPER = ("-c", 'exec "$@" >/dev/null 2>&1', "sh", "gtk-launch")


def test_an_app_starts_with_gtk_launch_on_the_host(ctx: FakeRunContext) -> None:
    given = ItemList.of(Kind.TEXT, ["x"])
    assert call(LAUNCH, ctx, given, app="org.gnome.Calculator") == given
    sent = ctx.host_calls[0]
    assert sent.program == "sh" and not sent.in_app
    assert sent.args == (*WRAPPER, "org.gnome.Calculator")


def test_files_are_passed_only_for_file_input_with_open_files_on(
    ctx: FakeRunContext,
) -> None:
    files = ItemList.of(Kind.FILE, ["/a b", "/c"])
    call(LAUNCH, ctx, files, app="x", open_files=True)
    call(LAUNCH, ctx, files, app="x")
    call(LAUNCH, ctx, ItemList.of(Kind.TEXT, ["/a"]), app="x", open_files=True)
    assert [c.args[len(WRAPPER) :] for c in ctx.host_calls] == [
        ("x", "/a b", "/c"),
        ("x",),
        ("x",),
    ]


def test_a_steam_game_goes_through_steam(ctx: FakeRunContext) -> None:
    call(LAUNCH, ctx, launch="steam_game", steam_app_id="1245620")
    assert ctx.host_calls[0].args == (*WRAPPER, "steam", "steam://rungameid/1245620")


def test_status_127_names_gtk_launch_and_others_name_the_app(
    ctx: FakeRunContext,
) -> None:
    ctx.host_handler = lambda _: HostResult(127, "", "")
    with pytest.raises(ActionError, match="gtk-launch"):
        call(LAUNCH, ctx, app="x")
    ctx.host_handler = lambda _: HostResult(1, "", "")
    with pytest.raises(ActionError, match=r'The app "gone\.app" could not be started'):
        call(LAUNCH, ctx, app="gone.app")
    with pytest.raises(ActionError, match="Steam could not be started"):
        call(LAUNCH, ctx, launch="steam_game", steam_app_id="5")


@pytest.mark.parametrize("value", ["abc", "12 3", "", "12345678901", "1;rm"])
def test_a_bad_steam_id_fails_at_run_time(ctx: FakeRunContext, value: str) -> None:
    with pytest.raises(ActionError):
        call(LAUNCH, ctx, launch="steam_game", steam_app_id=value)
    assert not ctx.host_calls


@pytest.mark.parametrize(
    ("value", "problems"), [("12", 0), ("${id}", 0), ("abc", 1), ("", 1)]
)
def test_the_check_blocks_a_bad_steam_id(value: str, problems: int) -> None:
    found = run_check(LAUNCH, launch="steam_game", steam_app_id=value)
    assert len(found) == problems and all(p.blocks_run for p in found)
    assert run_check(LAUNCH, launch="app", steam_app_id="abc") == []


def test_fields_are_shown_by_launch() -> None:
    shown = {f.key: f.shown_when for f in LAUNCH.settings}
    assert shown["app"] == ("launch", "app") and shown["open_files"] == (
        "launch",
        "app",
    )
    assert shown["steam_app_id"] == ("launch", "steam_game")
    assert LAUNCH.runs_on_host


@pytest.mark.parametrize("value", HOSTILE_VALUES[:-1])
def test_hostile_values_stay_single_arguments(ctx: FakeRunContext, value: str) -> None:
    call(LAUNCH, ctx, ItemList.of(Kind.FILE, [value]), app=value, open_files=True)
    assert ctx.host_calls[0].args[len(WRAPPER) :] == (value, value)
