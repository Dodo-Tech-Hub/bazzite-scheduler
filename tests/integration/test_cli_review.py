"""Review before the first run of an untrusted workflow (spec US7, quickstart A6)."""

import json
import os
import pty
import select
import subprocess
import sys
import time

from bazzite_scheduler.storage.paths import state_home
from tests.integration.support import install_fixture, run_cli

WORKFLOW = "b2c3d4e5-0030-4000-8000-000000000030"
MESSAGE = (
    "bazzite-scheduler: This workflow must be reviewed before it runs. "
    "Open it in Bazzite Scheduler or run it in a terminal.\n"
)


def stored_trust() -> str:
    from bazzite_scheduler.storage.paths import data_home

    path = data_home() / "workflows" / f"{WORKFLOW}.json"
    trust: str = json.loads(path.read_text())["trust"]
    return trust


def in_terminal(answer: str) -> tuple[int, str]:
    """Run the CLI with stdin and stderr on a terminal; send `answer`; return (exit code, terminal text)."""
    master, slave = pty.openpty()
    process = subprocess.Popen(
        [sys.executable, "-m", "bazzite_scheduler", "run", WORKFLOW],
        stdin=slave,
        stderr=slave,
        stdout=subprocess.PIPE,
        text=True,
        env=os.environ.copy(),
    )
    os.close(slave)
    text = ""
    sent = False
    end = time.monotonic() + 20
    while time.monotonic() < end:
        ready, _, _ = select.select([master], [], [], 0.1)
        if ready:
            try:
                chunk = os.read(master, 4096).decode(errors="replace")
            except OSError:
                break
            text += chunk
            if "[y/N]" in text and not sent:
                os.write(master, f"{answer}\n".encode())
                sent = True
        if process.poll() is not None and not ready:
            break
    process.wait(10)
    os.close(master)
    return process.returncode, text


def test_no_interaction_exits_6_with_a_needs_review_record() -> None:
    install_fixture("untrusted-host.json")
    result = run_cli("run", WORKFLOW, "--no-interaction", "--json")
    assert result.returncode == 6
    record = json.loads(result.stdout)
    assert (record["result"], record["reason"]) == ("failed", "needs_review")
    assert record["actions"][0]["outcome"] == "not_run"  # nothing ran
    assert stored_trust() == "untrusted"
    plain = run_cli("run", WORKFLOW, "--no-interaction")
    assert plain.stderr == MESSAGE


def test_stdin_that_is_not_a_terminal_exits_6() -> None:
    install_fixture("untrusted-host.json")
    result = run_cli("run", WORKFLOW, stdin="y\n")
    assert result.returncode == 6
    assert result.stderr == MESSAGE
    assert stored_trust() == "untrusted"


def test_answer_n_shows_the_summary_and_exits_6() -> None:
    install_fixture("untrusted-host.json")
    code, text = in_terminal("n")
    assert code == 6
    assert "Run Test Command" in text and "on the host" in text
    assert "printf" in text and "hello" in text
    assert "Run this workflow? [y/N]" in text
    assert stored_trust() == "untrusted"
    assert not list((state_home() / "runs" / WORKFLOW).glob("*.json")) or all(
        json.loads(p.read_text())["reason"] == "needs_review"
        for p in (state_home() / "runs" / WORKFLOW).glob("*.json")
    )


def test_answer_y_runs_and_marks_the_stored_file_trusted() -> None:
    install_fixture("untrusted-host.json")
    code, text = in_terminal("y")
    assert code == 0, text
    assert stored_trust() == "trusted"
    again = run_cli("run", WORKFLOW)
    assert again.returncode == 0 and again.stdout == "hello\n"


def test_list_marks_untrusted_workflows() -> None:
    install_fixture("untrusted-host.json")
    line = next(
        row for row in run_cli("list").stdout.splitlines() if row.startswith(WORKFLOW)
    )
    assert line == f"{WORKFLOW}\tUntrusted host\tmanual\tuntrusted"
