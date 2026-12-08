"""Run Shell Script (spec US4)."""

import pytest

from bazzite_scheduler.actions import shell
from bazzite_scheduler.actions.shell import (
    SHELL_SCRIPT,
    available_shells,
    sample_script,
)
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.model import ItemList, Kind, LogLevel
from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import HostCommand, HostResult
from tests.unit.actions.conftest import HOSTILE_VALUES, FakeRunContext, call, run_check

ITEMS = ItemList.of(Kind.TEXT, ["a b", "c"])


@pytest.mark.parametrize("name", ["bash", "sh", "zsh"])
def test_posix_shells_get_the_shell_name_as_dollar_zero(
    ctx: FakeRunContext, name: str
) -> None:
    call(SHELL_SCRIPT, ctx, ITEMS, shell=name, script="S", pass_input="arguments")
    sent = ctx.host_calls[0]
    assert (sent.program, sent.args, sent.stdin) == (
        name,
        ("-c", "S", name, "a b", "c"),
        None,
    )


@pytest.mark.parametrize("name", ["fish", "python3"])
def test_fish_and_python_take_items_straight_after_the_script(
    ctx: FakeRunContext, name: str
) -> None:
    call(SHELL_SCRIPT, ctx, ITEMS, shell=name, script="S", pass_input="arguments")
    assert ctx.host_calls[0].args == ("-c", "S", "a b", "c")


def test_stdin_gets_one_line_per_item_and_no_arguments(ctx: FakeRunContext) -> None:
    call(SHELL_SCRIPT, ctx, ITEMS, script="S")
    sent = ctx.host_calls[0]
    assert sent.stdin == "a b\nc\n" and sent.args == ("-c", "S", "bash")


def test_variables_come_only_as_environment_and_the_script_is_never_substituted(
    ctx: FakeRunContext,
) -> None:
    ctx.set_variable("name", "x; rm -rf ~")
    call(SHELL_SCRIPT, ctx, script='echo "${name}"')
    sent = ctx.host_calls[0]
    assert sent.env == {"BS_VAR_name": "x; rm -rf ~"}
    assert sent.args[1] == 'echo "${name}"'


def test_run_on_chooses_in_app_and_the_definition_always_says_host(
    ctx: FakeRunContext,
) -> None:
    call(SHELL_SCRIPT, ctx, script="S")
    call(SHELL_SCRIPT, ctx, script="S", run_on="app")
    assert [c.in_app for c in ctx.host_calls] == [False, True]
    assert SHELL_SCRIPT.runs_on_host


def test_stdout_lines_become_items_without_empty_lines(ctx: FakeRunContext) -> None:
    ctx.host_handler = lambda _: HostResult(0, "a\n\nb\n", "note\n")
    assert call(SHELL_SCRIPT, ctx, script="S") == ItemList.of(Kind.TEXT, ["a", "b"])
    assert ctx.messages(LogLevel.INFO)[-1] == "note"


def test_a_failure_logs_the_last_20_stderr_lines_and_fails_with_the_status(
    ctx: FakeRunContext,
) -> None:
    ctx.host_handler = lambda _: HostResult(
        3, "", "".join(f"e{n}\n" for n in range(30))
    )
    with pytest.raises(ActionError, match=r"The script ended with status 3\."):
        call(SHELL_SCRIPT, ctx, script="S")
    assert ctx.messages(LogLevel.WARNING) == [f"e{n}" for n in range(10, 30)]


def test_the_check_blocks_a_script_over_100000_bytes() -> None:
    assert run_check(SHELL_SCRIPT, script="x" * 100_000) == []
    [problem] = run_check(SHELL_SCRIPT, script="x" * 100_001)
    assert problem.blocks_run


def test_the_sample_matches_the_shell_and_pass_input() -> None:
    assert "read -r" in sample_script("bash", "stdin") and '"$@"' in sample_script(
        "zsh", "arguments"
    )
    assert "$argv" in sample_script(
        "fish", "arguments"
    ) and "sys.argv" in sample_script("python3", "arguments")
    default = next(f for f in SHELL_SCRIPT.settings if f.key == "script").default
    assert default == sample_script("bash", "stdin")


def test_available_shells_asks_the_bridge_once(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[HostCommand] = []

    def fake(command: HostCommand, **_: object) -> HostResult:
        seen.append(command)
        return HostResult(0, "bash\nsh\nstrange\npython3\n", "")

    monkeypatch.setattr(bridge, "run", fake)
    assert available_shells(True) == ["bash", "sh", "python3"]
    [command] = seen
    assert command.program == "sh" and command.in_app
    assert command.args[2:] == ("sh", *shell.SHELLS)
    assert "command -v" in command.args[1]


@pytest.mark.parametrize("value", HOSTILE_VALUES)
def test_hostile_items_stay_single_arguments_or_stdin_lines(
    ctx: FakeRunContext, value: str
) -> None:
    item = ItemList.of(Kind.TEXT, [value.replace("\n", " ")])
    call(SHELL_SCRIPT, ctx, item, script="S", pass_input="arguments")
    assert ctx.host_calls[0].args == ("-c", "S", "bash", item.values[0])
