"""Host commands through the command line (spec US1.4, US5.1 to US5.3 and US5.5, SC-004)."""

import json
import sys

import pytest

from tests.integration.support import FIXTURES, install_data, install_fixture, run_cli

HOSTILE = [
    "a b", '"quoted"', "$(id)", "line1", "line2", "`id`", "a;b", "'s'", "-n",
    "--help", "*", "~", "$HOME", "; rm -rf ~", "a&&b", "a|b", "\\n", "  pad  ",
    "ü✓", "%s", "--",
]  # fmt: skip


def test_hostile_arguments_arrive_one_by_one() -> None:
    workflow = install_fixture("hostile-arg.json")
    result = run_cli("run", workflow)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == HOSTILE


def test_each_input_item_is_one_more_argument() -> None:
    workflow = install_fixture("twenty-emit.json")
    result = run_cli("run", workflow)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == HOSTILE


def test_exit_1_fails_at_that_action() -> None:
    workflow = install_fixture("exit-1.json")
    result = run_cli("run", workflow, "--json")
    assert result.returncode == 1
    record = json.loads(result.stdout)
    assert record["result"] == "failed" and record["reason"] == "action_failed"
    assert [a["outcome"] for a in record["actions"]] == [
        "succeeded",
        "failed",
        "not_run",
    ]
    assert "oops" in record["actions"][1]["message"]
    plain = run_cli("run", workflow)
    assert plain.returncode == 1
    assert plain.stderr.startswith(
        'bazzite-scheduler: Action 2 "Run Test Command" failed:'
    )
    assert "exited with status 1" in plain.stderr


def test_environment_value_is_exact() -> None:
    workflow = install_fixture("env-passthrough.json")
    result = run_cli("run", workflow)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "a b;$(id)\n"


def test_missing_program() -> None:
    workflow = install_fixture("missing-program.json")
    result = run_cli("run", workflow)
    assert result.returncode == 1
    assert "was not found on the host system." in result.stderr


def test_outside_flatpak_the_direct_path_is_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    workflow = install_fixture("printenv-flatpak-id.json")
    result = run_cli("run", workflow)
    assert result.returncode == 1  # printenv exits 1 for an unset variable
    assert "exited with status 1" in result.stderr


def test_big_output_fails_the_run() -> None:
    workflow = install_fixture("big-output.json")
    result = run_cli("run", workflow)
    assert result.returncode == 1
    assert "more than 16 MiB" in result.stderr


def test_failing_program_message_keeps_the_last_2000_characters() -> None:
    code = "import sys; sys.stderr.write('A' * 3000 + 'END')"
    data = json.loads((FIXTURES / "v1" / "exit-1.json").read_text())
    data["id"] = "b2c3d4e5-0009-4000-8000-000000000009"
    data["actions"] = [data["actions"][1]]
    data["actions"][0]["settings"] = {
        "program": sys.executable,
        "arguments": ["-c", code + "; sys.exit(2)"],
    }
    result = run_cli("run", install_data(data), "--json")
    message = json.loads(result.stdout)["actions"][0]["message"]
    assert message.endswith("A" * 1990 + "END")
    assert "A" * 2001 not in message
