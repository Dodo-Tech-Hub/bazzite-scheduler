"""The active-run registry: one lock file per workflow in the runtime folder (research R10)."""

import contextlib
import fcntl
import json
import os
import stat
import time
from pathlib import Path

from bazzite_scheduler.engine.model import is_uuid
from bazzite_scheduler.storage.atomic import make_dir, write_atomic
from bazzite_scheduler.storage.paths import runtime_dir

RETRY_STEP = 0.05


def _checked(workflow_id: str) -> str:
    """The id is part of a file name in the runtime folder, so only a real workflow id (a UUID) may reach it."""
    if not is_uuid(workflow_id):
        raise ValueError("Not a workflow id.")
    return workflow_id


def _folder(root: Path | None) -> Path:
    folder = root or runtime_dir()
    make_dir(folder)
    # The fallback lives in a shared /tmp: another user could have made the folder first.
    info = os.lstat(folder)
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise PermissionError(f"The folder {folder} is not private to you.")
    return folder


class RunLock:
    """Holds `<workflow-id>.lock` with `flock` for the whole run; the kernel frees it on death."""

    def __init__(self, workflow_id: str, root: Path | None = None) -> None:
        self.path = _folder(root) / f"{_checked(workflow_id)}.lock"
        self.stop_path = self.path.with_suffix(".stop")
        self._descriptor: int | None = None

    def acquire(self, run_id: str, started: str, *, wait: float = 0.0) -> bool:
        """Take the lock, retrying every 50 ms for up to `wait` seconds."""
        descriptor = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    os.close(descriptor)
                    return False
                time.sleep(RETRY_STEP)
        os.fchmod(descriptor, 0o600)
        os.ftruncate(descriptor, 0)
        os.write(
            descriptor, json.dumps({"run_id": run_id, "started": started}).encode()
        )
        self._descriptor = descriptor
        self.stop_path.unlink(missing_ok=True)
        return True

    def release(self) -> None:
        if self._descriptor is not None:
            self.stop_path.unlink(missing_ok=True)
            os.close(self._descriptor)  # closing drops the flock
            self._descriptor = None

    def stop_requested(self, run_id: str) -> bool:
        """True when a stop request names this run (a request for an older run is ignored)."""
        try:
            return self.stop_path.read_text(encoding="utf-8").strip() == run_id
        except OSError:
            return False


def active_run(workflow_id: str, root: Path | None = None) -> str | None:
    """The run id that holds the lock, in any process, or None.

    ponytail: probes with a shared lock, so a start may briefly see it taken, `start_run` retries for 0.5 s.
    """
    path = _folder(root) / f"{_checked(workflow_id)}.lock"
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return _holder(descriptor)
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        return None
    finally:
        os.close(descriptor)


def _holder(descriptor: int) -> str:
    for _ in range(10):  # the holder writes its run id just after taking the lock
        data = os.pread(descriptor, 4096, 0)
        with contextlib.suppress(ValueError, KeyError):
            return str(json.loads(data)["run_id"])
        time.sleep(0.02)
    return ""


def request_stop(workflow_id: str, run_id: str, root: Path | None = None) -> None:
    write_atomic(_folder(root) / f"{_checked(workflow_id)}.stop", run_id.encode())


def wait_until_free(workflow_id: str, timeout: float, root: Path | None = None) -> bool:
    """Wait for the run to end; True when no run holds the lock any more.

    ponytail: polls every 50 ms, a blocking `flock` cannot time out without signals.
    """
    end = time.monotonic() + timeout
    while active_run(workflow_id, root) is not None:
        if time.monotonic() >= end:
            return False
        time.sleep(RETRY_STEP)
    return True
