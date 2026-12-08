"""Quickstart A5: variables, nested workflows, Loop, and Pause (spec 002 US5)."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from bazzite_scheduler.storage.active import active_run
from bazzite_scheduler.storage.paths import state_home
from tests.integration.support import install_fixture_for_home, run_cli

PREFIX = "c3d4e5f6-0002-4000-8000-0000000000"
VARIABLES, CHILD, LOOP, SELF = (
    f"{PREFIX}20",
    f"{PREFIX}21",
    f"{PREFIX}22",
    f"{PREFIX}23",
)
CYCLE_A, CYCLE_B, PAUSE = f"{PREFIX}24", f"{PREFIX}25", f"{PREFIX}26"


def record_text(workflow_id: str) -> str:
    [record] = (state_home() / "runs" / workflow_id).glob("*.json")
    return json.dumps(json.loads(record.read_text(encoding="utf-8")))


def test_variables_and_a_nested_workflow() -> None:
    home = Path(os.environ["HOME"])
    for name in ("a.txt", "b.txt"):
        (home / name).write_text("")
    install_fixture_for_home("us5-child.json", "002")
    install_fixture_for_home("us5-variables.json", "002")
    result = run_cli("run", VARIABLES)
    assert result.returncode == 0, result.stderr
    assert (
        result.stdout == f"{home}/a.txt\n{home}/b.txt\n"
    )  # the list stored before the child renamed
    assert (home / "a-done.txt").exists() and (home / "b-done.txt").exists()
    assert "Rename child" in record_text(VARIABLES)


def test_a_loop_runs_three_passes() -> None:
    install_fixture_for_home("us5-loop3.json", "002")
    result = run_cli("run", LOOP)
    assert result.returncode == 0, result.stderr
    text = record_text(LOOP)
    assert "Pass 2" in text and "Pass 3" in text and "Pass 4" not in text


def test_a_workflow_that_calls_itself_is_not_valid() -> None:
    install_fixture_for_home("us5-self.json", "002")
    assert run_cli("run", SELF).returncode == 3


def test_a_cycle_fails_before_any_nested_action() -> None:
    install_fixture_for_home("us5-cycle-a.json", "002")
    install_fixture_for_home("us5-cycle-b.json", "002")
    result = run_cli("run", CYCLE_A)
    assert result.returncode == 1
    assert "starts a loop" in result.stderr


def test_a_ten_minute_pause_stops_within_a_second() -> None:
    install_fixture_for_home("us5-pause.json", "002")
    process = subprocess.Popen(
        [sys.executable, "-m", "bazzite_scheduler", "run", PAUSE],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    end = time.monotonic() + 10
    while not active_run(PAUSE) and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.3)
    begun = time.monotonic()
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=10)
    assert process.returncode == 4
    assert time.monotonic() - begun < 1
