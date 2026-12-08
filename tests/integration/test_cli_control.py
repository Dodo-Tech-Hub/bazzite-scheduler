"""Stop, timeout, and one run at a time through the command line (FR-036, FR-069, FR-071)."""

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from bazzite_scheduler.storage.active import active_run
from tests.integration.support import install_fixture, run_cli

SLEEP = "b2c3d4e5-0020-4000-8000-000000000020"
TREE = "b2c3d4e5-0021-4000-8000-000000000021"
TIMEOUT = "b2c3d4e5-0022-4000-8000-000000000022"


def leftovers() -> list[int]:
    """Live `sleep 600` processes (zombies do not count)."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry / "cmdline").read_bytes().split(b"\0")[:2]
            state = (entry / "stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            continue
        if command == [b"sleep", b"600"] and state != "Z":
            found.append(int(entry.name))
    return found


def start(*args: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "bazzite_scheduler", "run", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=os.environ.copy(),
    )


def wait_active(workflow_id: str) -> str:
    end = time.monotonic() + 10
    while time.monotonic() < end:
        run_id = active_run(workflow_id)
        if run_id and leftovers():
            return run_id
        time.sleep(0.05)
    raise AssertionError("the run did not start")


@pytest.fixture(autouse=True)
def no_leftover() -> Iterator[None]:
    yield
    for pid in leftovers():
        os.kill(pid, signal.SIGKILL)


@pytest.mark.parametrize("name", ["SIGINT", "SIGTERM", "SIGHUP"])
def test_signals_stop_the_run(name: str) -> None:
    install_fixture("sleep-600.json")
    process = start(SLEEP)
    wait_active(SLEEP)
    begun = time.monotonic()
    process.send_signal(getattr(signal, name))
    _, stderr = process.communicate(timeout=10)
    assert process.returncode == 4
    assert time.monotonic() - begun < 10
    assert "The run was stopped." in stderr
    time.sleep(0.2)
    assert leftovers() == []


def test_a_term_ignoring_tree_is_killed_after_five_seconds() -> None:
    install_fixture("sleep-tree.json")
    process = start(TREE)
    wait_active(TREE)
    begun = time.monotonic()
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=12)
    assert process.returncode == 4
    assert time.monotonic() - begun < 10
    time.sleep(0.2)
    assert leftovers() == []


def test_timeout_exits_5_and_records_timed_out() -> None:
    install_fixture("timeout-2s.json")
    begun = time.monotonic()
    result = run_cli("run", TIMEOUT, "--json")
    assert result.returncode == 5
    assert time.monotonic() - begun < 9
    record = json.loads(result.stdout)
    assert (record["result"], record["reason"]) == ("failed", "timed_out")
    time.sleep(0.2)
    assert leftovers() == []
    plain = run_cli("run", TIMEOUT)
    assert "The run took longer than 2 seconds and was stopped." in plain.stderr


def test_a_second_run_exits_7_with_a_skipped_record() -> None:
    install_fixture("sleep-600.json")
    first = start(SLEEP)
    wait_active(SLEEP)
    second = run_cli("run", SLEEP, "--json")
    assert second.returncode == 7
    record = json.loads(second.stdout)
    assert (record["result"], record["reason"]) == ("skipped", "already_running")
    plain = run_cli("run", SLEEP)
    assert plain.stderr == 'bazzite-scheduler: "Sleep 600" is already running.\n'
    first.send_signal(signal.SIGTERM)
    first.communicate(timeout=10)
    assert first.returncode == 4


def test_stop_command() -> None:
    install_fixture("sleep-600.json")
    idle = run_cli("stop", SLEEP)
    assert (idle.returncode, idle.stdout) == (0, '"Sleep 600" is not running.\n')
    process = start(SLEEP)
    wait_active(SLEEP)
    stopped = run_cli("stop", SLEEP)
    assert (stopped.returncode, stopped.stdout) == (
        0,
        'Stopped the run of "Sleep 600".\n',
    )
    process.communicate(timeout=10)
    assert process.returncode == 4


def test_stop_json_and_unknown_id() -> None:
    install_fixture("sleep-600.json")
    result = run_cli("stop", SLEEP, "--json")
    assert json.loads(result.stdout) == {
        "workflow_id": SLEEP,
        "was_running": False,
        "stopped": False,
    }
    process = start(SLEEP)
    wait_active(SLEEP)
    result = run_cli("stop", SLEEP, "--json")
    assert json.loads(result.stdout) == {
        "workflow_id": SLEEP,
        "was_running": True,
        "stopped": True,
    }
    process.communicate(timeout=10)
    missing = run_cli("stop", "b2c3d4e5-0099-4000-8000-000000000099")
    assert missing.returncode == 3
    assert missing.stderr == (
        "bazzite-scheduler: No workflow with the id b2c3d4e5-0099-4000-8000-000000000099.\n"
    )
