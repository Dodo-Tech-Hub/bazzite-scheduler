"""The direct path of the host bridge with real processes (FR-061 to FR-066)."""

import json
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import (
    HostCommand,
    HostStopped,
    HostTimeout,
    OutputTooLarge,
    ProgramNotFound,
    run,
)

HOSTILE = [
    "a b",
    '"quoted"',
    "'single'",
    "$(id)",
    "`id`",
    "a;b",
    "a&&b",
    "a|b",
    "line1\nline2",
    "-n",
    "--help",
    "-",
    "--",
    "*",
    "~",
    "$HOME",
    "${HOME}",
    "\\n",
    "a\tb",
    "  leading and trailing  ",
    "; rm -rf ~",
    "ünï©ode ✓",
    "%s %d",
]


def is_gone(pid: int) -> bool:
    """True when the process is gone or only a zombie nobody reaped yet."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except FileNotFoundError, ProcessLookupError:
        return True


def python(code: str, *args: str, **fields: object) -> HostCommand:
    return HostCommand(sys.executable, ("-c", code, *args), **fields)  # type: ignore[arg-type]


def test_at_least_twenty_hostile_values_arrive_as_one_argument_each() -> None:
    assert len(HOSTILE) >= 20
    result = run(python("import sys, json; print(json.dumps(sys.argv[1:]))", *HOSTILE))
    assert result.exit_status == 0
    assert json.loads(result.stdout) == HOSTILE


def test_program_name_is_not_split() -> None:
    with pytest.raises(ProgramNotFound):
        run(HostCommand("echo hi"))


def test_env_values_arrive_exactly() -> None:
    value = "a b;$(id)\n`x`"
    result = run(
        python("import os; print(os.environ['BS_X'], end='')", env={"BS_X": value})
    )
    assert result.stdout == value


def test_env_is_added_to_the_current_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BS_KEEP", "kept")
    result = run(python("import os; print(os.environ['BS_KEEP'])", env={"BS_NEW": "1"}))
    assert result.stdout.strip() == "kept"


@pytest.mark.parametrize("name", ["", "1a", "a-b", "a b", "a=b"])
def test_invalid_env_name_is_a_value_error(name: str) -> None:
    with pytest.raises(ValueError):
        run(HostCommand("true", env={name: "x"}))


def test_env_value_with_nul_is_a_value_error() -> None:
    with pytest.raises(ValueError):
        run(HostCommand("true", env={"A": "x\0y"}))


def test_stdin_text_is_written_and_none_is_empty() -> None:
    code = "import sys; print(sys.stdin.read().upper(), end='')"
    assert run(python(code, stdin="hello\nworld")).stdout == "HELLO\nWORLD"
    assert run(python(code)).stdout == ""


def test_large_stdin_does_not_block() -> None:
    text = "x" * 1_000_000
    result = run(python("import sys; print(len(sys.stdin.read()))", stdin=text))
    assert result.stdout.strip() == "1000000"


def test_cwd(tmp_path: Path) -> None:
    result = run(python("import os; print(os.getcwd())", cwd=tmp_path))
    assert Path(result.stdout.strip()).resolve() == tmp_path.resolve()


def test_stderr_and_exit_status_are_returned() -> None:
    result = run(python("import sys; sys.stderr.write('bad'); sys.exit(3)"))
    assert (result.exit_status, result.stdout, result.stderr) == (3, "", "bad")


def test_signal_ended_program_gives_128_plus_signal() -> None:
    result = run(python("import os, signal; os.kill(os.getpid(), signal.SIGKILL)"))
    assert result.exit_status == 128 + signal.SIGKILL


def test_output_is_decoded_with_replacement() -> None:
    result = run(python("import sys; sys.stdout.buffer.write(b'a\\xffb')"))
    assert result.stdout == "a�b"


@pytest.mark.parametrize("name", ["no-such-program-xyz", "/no/such/path"])
def test_missing_program(name: str) -> None:
    with pytest.raises(ProgramNotFound, match="was not found on the host system"):
        run(HostCommand(name))


def test_non_executable_program(tmp_path: Path) -> None:
    file = tmp_path / "plain"
    file.write_text("x")
    with pytest.raises(ProgramNotFound):
        run(HostCommand(str(file)))


def test_output_over_16_mib_ends_the_program() -> None:
    code = "import sys, time\nsys.stdout.write('x' * 20_000_000); sys.stdout.flush(); time.sleep(60)"
    started = time.monotonic()
    with pytest.raises(OutputTooLarge, match="more than 16 MiB"):
        run(python(code))
    assert time.monotonic() - started < 10


def test_stderr_over_16_mib_also_counts() -> None:
    code = "import sys, time\nsys.stderr.write('x' * 20_000_000); sys.stderr.flush(); time.sleep(60)"
    with pytest.raises(OutputTooLarge):
        run(python(code))


def test_timeout() -> None:
    started = time.monotonic()
    with pytest.raises(HostTimeout, match="longer than 1 seconds") as caught:
        run(python("import time; time.sleep(60)", timeout=1))
    assert time.monotonic() - started < 7
    assert not caught.value.by_deadline


def test_deadline_is_marked_as_the_runs() -> None:
    with pytest.raises(HostTimeout) as caught:
        run(python("import time; time.sleep(60)"), deadline=time.monotonic() + 0.5)
    assert caught.value.by_deadline


def test_stop_ends_the_whole_process_group(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"
    code = (
        "import subprocess, sys, time\n"
        "c = subprocess.Popen(['sleep', '600'])\n"
        f"open({str(pidfile)!r}, 'w').write(str(c.pid))\n"
        "time.sleep(600)"
    )
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    started = time.monotonic()
    with pytest.raises(HostStopped, match="was stopped"):
        run(python(code), stop=stop)
    assert time.monotonic() - started < 6
    time.sleep(0.2)
    assert is_gone(int(pidfile.read_text()))


def test_term_ignoring_program_is_killed_after_five_seconds() -> None:
    code = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(600)"
    started = time.monotonic()
    with pytest.raises(HostTimeout):
        run(python(code, timeout=0.5))
    assert 5 <= time.monotonic() - started < 7


def test_background_child_holding_the_pipes_is_waited_for_one_second_at_most() -> None:
    code = "import subprocess; subprocess.Popen(['sleep', '5']); print('done')"
    started = time.monotonic()
    result = run(python(code))
    assert result.stdout.strip() == "done"
    assert time.monotonic() - started < 3


def test_stop_set_before_the_call() -> None:
    stop = threading.Event()
    stop.set()
    with pytest.raises(HostStopped):
        run(python("import time; time.sleep(60)"), stop=stop)


def test_in_app_takes_the_direct_path_inside_flatpak(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    info = tmp_path / ".flatpak-info"
    info.write_text("[Application]\nname=x\n")
    monkeypatch.setattr(bridge, "FLATPAK_INFO", info)
    assert bridge.in_flatpak()
    result = run(python("print('local')", in_app=True))
    assert result.stdout.strip() == "local"


def test_outside_flatpak_can_reach_host() -> None:
    assert not bridge.in_flatpak()
    assert bridge.can_reach_host()


@pytest.mark.parametrize(
    "fields",
    [
        {"program": "pri\0ntf"},
        {"program": "printf", "args": ("a\0b",)},
        {"program": "printf", "cwd": Path("/tmp/a\0b")},
    ],
)
def test_a_nul_byte_in_the_request_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="NUL"):
        HostCommand(**fields)
