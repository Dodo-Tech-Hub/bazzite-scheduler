"""The active-run registry (FR-069, research R10)."""

import fcntl
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from bazzite_scheduler.storage.active import (
    RunLock,
    active_run,
    request_stop,
    wait_until_free,
)
from bazzite_scheduler.storage.paths import runtime_dir
from tests.unit.builders import STAMP, new_id


def test_lock_is_held_and_names_the_run() -> None:
    workflow, run = new_id(), new_id()
    lock = RunLock(workflow)
    assert active_run(workflow) is None
    assert lock.acquire(run, STAMP)
    assert active_run(workflow) == run
    data = json.loads((runtime_dir() / f"{workflow}.lock").read_text())
    assert data == {"run_id": run, "started": STAMP}
    lock.release()
    assert active_run(workflow) is None


def test_second_take_fails_until_released() -> None:
    workflow = new_id()
    first, second = RunLock(workflow), RunLock(workflow)
    assert first.acquire(new_id(), STAMP)
    assert not second.acquire(new_id(), STAMP)
    first.release()
    assert second.acquire(new_id(), STAMP)
    second.release()


def test_wait_retries_in_small_steps() -> None:
    workflow = new_id()
    first, second = RunLock(workflow), RunLock(workflow)
    assert first.acquire(new_id(), STAMP)
    started = time.monotonic()
    assert not second.acquire(new_id(), STAMP, wait=0.3)
    assert 0.25 <= time.monotonic() - started < 1.0
    first.release()


def test_the_kernel_releases_the_lock_when_the_holder_dies(tmp_path: Path) -> None:
    workflow = new_id()
    code = (
        "import sys, time\n"
        "from bazzite_scheduler.storage.active import RunLock\n"
        f"assert RunLock({workflow!r}).acquire('r1', 'now')\n"
        "print('held', flush=True)\n"
        "time.sleep(600)\n"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=os.environ
    )
    assert child.stdout is not None and child.stdout.readline().strip() == "held"
    assert active_run(workflow) == "r1"
    assert not RunLock(workflow).acquire("r2", STAMP)
    child.kill()
    child.wait()
    assert active_run(workflow) is None
    again = RunLock(workflow)
    assert again.acquire("r2", STAMP)
    again.release()


def test_stop_request_matches_only_its_run() -> None:
    workflow, run = new_id(), new_id()
    lock = RunLock(workflow)
    assert lock.acquire(run, STAMP)
    assert not lock.stop_requested(run)
    request_stop(workflow, "some-older-run")
    assert not lock.stop_requested(run)
    request_stop(workflow, run)
    assert lock.stop_requested(run)
    lock.release()
    assert not (runtime_dir() / f"{workflow}.stop").exists()


def test_a_new_run_removes_an_old_stop_request() -> None:
    workflow = new_id()
    request_stop(workflow, "old")
    lock = RunLock(workflow)
    assert lock.acquire("new", STAMP)
    assert not lock.stop_requested("old")
    lock.release()


def test_wait_until_free() -> None:
    workflow = new_id()
    lock = RunLock(workflow)
    assert wait_until_free(workflow, 0.1)
    assert lock.acquire(new_id(), STAMP)
    assert not wait_until_free(workflow, 0.2)
    lock.release()
    assert wait_until_free(workflow, 0.2)


def test_short_probe_never_blocks_a_start() -> None:
    workflow = new_id()
    lock = RunLock(workflow)  # creates the folder
    probe = os.open(lock.path, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(probe, fcntl.LOCK_SH)
    threading.Timer(0.15, lambda: fcntl.flock(probe, fcntl.LOCK_UN)).start()
    assert lock.acquire(new_id(), STAMP, wait=0.5)
    lock.release()
    os.close(probe)


def test_modes() -> None:
    workflow = new_id()
    lock = RunLock(workflow)
    assert lock.acquire(new_id(), STAMP)
    request_stop(workflow, "x")
    assert stat.S_IMODE(runtime_dir().stat().st_mode) == 0o700
    for suffix in (".lock", ".stop"):
        assert (
            stat.S_IMODE((runtime_dir() / f"{workflow}{suffix}").stat().st_mode)
            == 0o600
        )
    lock.release()


def test_a_runtime_folder_that_is_not_private_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    folder = runtime_dir()
    folder.mkdir(mode=0o777)
    folder.chmod(0o777)  # another user could have made it first
    with pytest.raises(PermissionError, match="not private to you"):
        RunLock(new_id())
    folder.chmod(0o700)
    assert RunLock(new_id()).acquire(new_id(), STAMP)


def test_a_symlinked_lock_file_is_not_followed(tmp_path: Path) -> None:
    workflow = new_id()
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    lock = RunLock(workflow)
    lock.path.symlink_to(victim)
    with pytest.raises(OSError):
        lock.acquire(new_id(), STAMP)
    assert victim.read_text() == "keep me"


@pytest.mark.parametrize("bad", ["../x", "a/b", "wf-1", "", "A" * 36, "x\x00y"])
def test_a_workflow_id_that_is_not_a_uuid_never_reaches_a_file_name(bad: str) -> None:
    with pytest.raises(ValueError):
        RunLock(bad)
    with pytest.raises(ValueError):
        active_run(bad)
    with pytest.raises(ValueError):
        request_stop(bad, new_id())
