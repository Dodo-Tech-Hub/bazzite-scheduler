"""The host bridge: the only module that starts processes (contracts/host-bridge.md, research R13)."""

import configparser
import contextlib
import fcntl
import os
import re
import selectors
import signal
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

FLATPAK_INFO = Path("/.flatpak-info")
OUTPUT_LIMIT = 16 * 1024 * 1024
TERM_GRACE = 5.0  # seconds between SIGTERM and SIGKILL
KILL_WAIT = 1.0  # seconds to wait after SIGKILL before giving up
DRAIN = 1.0  # seconds to read the pipes after the program exited
NOT_FOUND = 127
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class HostError(Exception):
    """Base of every bridge failure; `str()` is a plain sentence."""


class HostUnreachable(HostError):  # noqa: N818
    def __str__(self) -> str:
        return "Bazzite Scheduler cannot reach the host system."


class ProgramNotFound(HostError):  # noqa: N818
    def __init__(self, program: str) -> None:
        super().__init__(program)
        self.program = program

    def __str__(self) -> str:
        return f'The program "{self.program}" was not found on the host system.'


class OutputTooLarge(HostError):  # noqa: N818
    def __str__(self) -> str:
        return "The program wrote more than 16 MiB of output."


class HostTimeout(HostError):  # noqa: N818
    def __init__(self, seconds: float, by_deadline: bool = False) -> None:
        super().__init__(seconds)
        self.seconds = seconds
        self.by_deadline = by_deadline  # the run's limit, not the command's own

    def __str__(self) -> str:
        return f"The program took longer than {self.seconds:g} seconds."


class HostStopped(HostError):  # noqa: N818
    def __str__(self) -> str:
        return "The program was stopped."


@dataclass(frozen=True)
class HostCommand:
    program: str
    args: Sequence[str] = ()
    env: Mapping[str, str] = field(default_factory=dict)
    cwd: Path | None = None
    stdin: str | None = None
    timeout: float | None = None
    in_app: bool = False

    def __post_init__(self) -> None:
        for text in (self.program, *self.args, str(self.cwd or "")):
            if "\0" in text:
                raise ValueError(
                    "The program, its arguments, and its folder cannot contain a NUL byte."
                )
        for name, value in self.env.items():
            if not ENV_NAME.match(name):
                raise ValueError(f"Invalid environment variable name: {name!r}")
            if "\0" in value:
                raise ValueError(f"Environment variable {name} contains NUL")


@dataclass(frozen=True)
class HostResult:
    exit_status: int
    stdout: str
    stderr: str


def in_flatpak() -> bool:
    return FLATPAK_INFO.exists()


def can_reach_host() -> bool:
    if not in_flatpak():
        return True
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    try:
        parser.read(FLATPAK_INFO, encoding="utf-8")
    except OSError, configparser.Error:
        return False
    policy = "Session Bus Policy"
    return parser.get(policy, "org.freedesktop.Flatpak", fallback="") in {"talk", "own"}


def prologue(fd: int) -> str:
    """Constant script text: finds the program, reports the host PID on `fd`, then runs it."""
    return (
        'command -v -- "$1" >/dev/null 2>&1 || exit 127; '
        f'echo "$$" >&{fd}; exec {fd}>&-; exec "$@"'
    )


def kill_command(pid: int, name: str) -> list[str]:
    return ["flatpak-spawn", "--host", "kill", f"-{name}", "--", f"-{pid}"]


def run(
    command: HostCommand,
    *,
    stop: threading.Event | None = None,
    deadline: float | None = None,
) -> HostResult:
    if stop is not None and stop.is_set():
        raise HostStopped
    if command.in_app or not in_flatpak():
        return _Process(command, stop, deadline).run()
    if not can_reach_host():
        raise HostUnreachable
    return _Process(command, stop, deadline, flatpak=True).run()


class _Process:
    """One supervised program, started directly or through `flatpak-spawn`."""

    def __init__(
        self,
        command: HostCommand,
        stop: threading.Event | None,
        deadline: float | None,
        *,
        flatpak: bool = False,
    ) -> None:
        self.command = command
        self.stop = stop
        self.deadline = deadline
        self.flatpak = flatpak
        self.host_pid: int | None = None
        self.pid_text = b""
        self.out = bytearray()
        self.err = bytearray()
        self.proc: subprocess.Popen[bytes]

    def _start(self) -> int | None:
        command = self.command
        cwd = command.cwd or Path.home()
        if not cwd.is_dir():
            raise FileNotFoundError(f"The folder {cwd} does not exist.")
        stdin = subprocess.DEVNULL if command.stdin is None else subprocess.PIPE
        if not self.flatpak:
            argv = [command.program, *command.args]
            try:
                self.proc = subprocess.Popen(  # noqa: S603
                    argv,
                    stdin=stdin,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=os.environ | dict(command.env),
                    cwd=cwd,
                    start_new_session=True,
                )
            except (FileNotFoundError, PermissionError) as error:
                raise ProgramNotFound(command.program) from error
            return None
        read_end, first = os.pipe()
        # ponytail: a low number keeps dash happy (one-digit redirections), the Fedora host sh is bash
        write_end = fcntl.fcntl(first, fcntl.F_DUPFD_CLOEXEC, 3)
        os.close(first)
        argv = [
            "flatpak-spawn",
            "--host",
            "--watch-bus",
            f"--forward-fd={write_end}",
            f"--directory={cwd}",
            *(f"--env={k}={v}" for k, v in command.env.items()),
            "sh",
            "-c",
            prologue(write_end),
            "bazzite-scheduler-host",
            command.program,
            *command.args,
        ]
        try:
            self.proc = subprocess.Popen(  # noqa: S603
                argv,
                stdin=stdin,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                pass_fds=(write_end,),
                start_new_session=True,
            )
        except OSError as error:
            os.close(read_end)
            raise HostUnreachable from error
        finally:
            os.close(write_end)
        return read_end

    def _signal(self, name: str) -> None:
        number = getattr(signal, f"SIG{name}")
        if self.flatpak and self.host_pid is not None:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                subprocess.run(  # noqa: S603
                    kill_command(self.host_pid, name),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=TERM_GRACE,
                    check=False,
                )
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.proc.pid, number)

    def _feed(self) -> None:
        stdin = self.proc.stdin
        assert stdin is not None  # noqa: S101
        try:
            stdin.write((self.command.stdin or "").encode())
            stdin.close()
        except BrokenPipeError, OSError:
            pass

    def run(self) -> HostResult:
        pid_fd = self._start()
        try:
            if self.command.stdin is not None:
                threading.Thread(target=self._feed, daemon=True).start()
            return self._supervise(pid_fd)
        finally:
            if pid_fd is not None:
                os.close(pid_fd)
            for stream in (self.proc.stdout, self.proc.stderr):
                if stream is not None:
                    stream.close()

    def _supervise(self, pid_fd: int | None) -> HostResult:
        proc = self.proc
        assert proc.stdout is not None and proc.stderr is not None  # noqa: S101
        selector = selectors.DefaultSelector()
        buffers = {proc.stdout.fileno(): self.out, proc.stderr.fileno(): self.err}
        for fd in buffers:
            selector.register(fd, selectors.EVENT_READ)
        if pid_fd is not None:
            selector.register(pid_fd, selectors.EVENT_READ)
        started = time.monotonic()
        own_limit = (
            None if self.command.timeout is None else started + self.command.timeout
        )
        problem: HostError | None = None
        problem_at = 0.0
        killed = False
        exited_at: float | None = None
        while True:
            now = time.monotonic()
            if problem is None:
                if self.stop is not None and self.stop.is_set():
                    problem = HostStopped()
                elif own_limit is not None and now >= own_limit:
                    problem = HostTimeout(self.command.timeout or 0)
                elif self.deadline is not None and now >= self.deadline:
                    problem = HostTimeout(now - started, by_deadline=True)
                if problem is not None:
                    problem_at = now
                    self._signal("TERM")
            elif not killed and now - problem_at >= TERM_GRACE:
                killed = True
                self._signal("KILL")
            if exited_at is None and proc.poll() is not None:
                exited_at = now
            if exited_at is not None:
                if problem is not None:
                    # ponytail: stragglers get SIGKILL at once after the main program left, no grace
                    if not killed:
                        self._signal("KILL")
                    break
                if now - exited_at >= DRAIN or not buffers:
                    break
            elif killed and now - problem_at >= TERM_GRACE + KILL_WAIT:
                break
            for key, _ in selector.select(0.1):
                fd = key.fd
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    data = b""
                if fd == pid_fd:
                    self.pid_text += data
                    if b"\n" in self.pid_text and self.host_pid is None:
                        self.host_pid = int(self.pid_text.split(b"\n")[0])
                    if not data:
                        selector.unregister(fd)
                    continue
                if not data:
                    selector.unregister(fd)
                    del buffers[fd]
                    continue
                buffers[fd].extend(data)
                if len(buffers[fd]) > OUTPUT_LIMIT and problem is None:
                    problem = OutputTooLarge()
                    problem_at = now
                    self._signal("TERM")
        if problem is not None:
            raise problem
        return self._result(pid_fd)

    def _result(self, pid_fd: int | None) -> HostResult:
        code = self.proc.returncode
        if pid_fd is not None and self.host_pid is None:
            ready = selectors.DefaultSelector()
            ready.register(pid_fd, selectors.EVENT_READ)
            if ready.select(0):
                self.pid_text += os.read(pid_fd, 64)
            if b"\n" not in self.pid_text:
                if code == NOT_FOUND:
                    raise ProgramNotFound(self.command.program)
                raise HostUnreachable
        status = 128 - code if code < 0 else code
        return HostResult(
            status,
            self.out.decode("utf-8", errors="replace"),
            self.err.decode("utf-8", errors="replace"),
        )
