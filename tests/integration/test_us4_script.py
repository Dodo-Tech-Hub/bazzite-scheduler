"""Quickstart A4: a script gets values only as arguments (spec 002 US4)."""

import json
import os
from pathlib import Path

from bazzite_scheduler.storage.paths import state_home
from tests.integration.support import install_fixture_for_home, run_cli

ARGS = "c3d4e5f6-0002-4000-8000-000000000010"
EXIT3 = "c3d4e5f6-0002-4000-8000-000000000011"


def test_hostile_file_names_arrive_as_exact_arguments() -> None:
    home = Path(os.environ["HOME"])
    for name in ("a b.txt", "x;rm -rf ~.txt"):
        (home / name).write_text("")
    install_fixture_for_home("us4-args.json", "002")
    result = run_cli("run", ARGS)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{home}/a b.txt\n{home}/x;rm -rf ~.txt\n"
    assert sorted(p.name for p in home.iterdir()) == ["a b.txt", "x;rm -rf ~.txt"]


def test_a_failing_script_exits_1_with_its_status_and_logs_stderr() -> None:
    install_fixture_for_home("us4-exit3.json", "002")
    result = run_cli("run", EXIT3)
    assert result.returncode == 1
    assert "The script ended with status 3." in result.stderr
    [record] = (state_home() / "runs" / EXIT3).glob("*.json")
    assert "oops" in json.dumps(json.loads(record.read_text(encoding="utf-8")))
