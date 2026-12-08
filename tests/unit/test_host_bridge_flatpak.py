"""The Flatpak path of the host bridge, with a fake `flatpak-spawn` (research R13; FR-064, FR-065)."""

import json
import os
import stat
import sys
import threading
import time
from pathlib import Path

import pytest

from bazzite_scheduler.host import bridge
from bazzite_scheduler.host.bridge import (
    HostCommand,
    HostStopped,
    HostUnreachable,
    ProgramNotFound,
    run,
)

FAKE = '''#!{python}
"""Stands in for flatpak-spawn: runs the command locally, like the portal would."""
import os, subprocess, sys

args = sys.argv[1:]
log = os.environ.get("FAKE_SPAWN_LOG")
if log:
    with open(log, "a") as handle:
        handle.write(repr(args) + "\\n")
mode = os.environ.get("FAKE_SPAWN_MODE", "")
if mode == "unreachable":
    sys.stderr.write("Portal call failed: no permission\\n")
    sys.exit(1)
assert args[0] == "--host"
args = args[1:]
env = dict(os.environ)
fds = []
cwd = None
while args and args[0].startswith("--"):
    flag = args.pop(0)
    if flag.startswith("--forward-fd="):
        fds.append(int(flag.split("=", 1)[1]))
    elif flag.startswith("--directory="):
        cwd = flag.split("=", 1)[1]
    elif flag.startswith("--env="):
        key, value = flag[6:].split("=", 1)
        env[key] = value
    else:
        assert flag == "--watch-bus", flag
if args[0] == "kill":
    sys.exit(subprocess.run(args, check=False).returncode)
env.pop("FLATPAK_ID", None)
child = subprocess.Popen(args, env=env, cwd=cwd, pass_fds=fds, start_new_session=True)
for fd in fds:
    os.close(fd)
sys.exit(child.wait())
'''


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Pretend to be inside Flatpak with the talk permission; returns the call log."""
    info = tmp_path / "flatpak-info"
    info.write_text(
        "[Application]\nname=io.github.Dodo_Tech_Hub.BazziteScheduler\n\n"
        "[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n"
    )
    monkeypatch.setattr(bridge, "FLATPAK_INFO", info)
    tools = tmp_path / "bin"
    tools.mkdir()
    script = tools / "flatpak-spawn"
    script.write_text(FAKE.format(python=sys.executable))
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    (tools / "sh").symlink_to("/usr/bin/bash")  # the host shell is bash, not dash
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "spawn.log"
    monkeypatch.setenv("FAKE_SPAWN_LOG", str(log))
    monkeypatch.setenv("FLATPAK_ID", "sandbox-only")
    return log


def is_gone(pid: int) -> bool:
    """True when the process is gone or only a zombie nobody reaped yet."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except FileNotFoundError, ProcessLookupError:
        return True


def calls(log: Path) -> list[list[str]]:
    return [eval(line) for line in log.read_text().splitlines()]  # noqa: S307


def test_detection(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(bridge, "FLATPAK_INFO", tmp_path / "missing")
    assert not bridge.in_flatpak() and bridge.can_reach_host()
    info = tmp_path / "info"
    info.write_text("[Application]\nname=x\n")
    monkeypatch.setattr(bridge, "FLATPAK_INFO", info)
    assert bridge.in_flatpak() and not bridge.can_reach_host()
    info.write_text("[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n")
    assert bridge.can_reach_host()
    info.write_text("[Session Bus Policy]\norg.freedesktop.Flatpak=none\n")
    assert not bridge.can_reach_host()
    info.write_text("[Context]\norg.freedesktop.Flatpak=talk\n")
    assert not bridge.can_reach_host()


def test_no_permission_means_unreachable_and_nothing_runs(
    fake: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    info = tmp_path / "flatpak-info"
    info.write_text("[Application]\nname=x\n")
    marker = tmp_path / "ran"
    with pytest.raises(HostUnreachable, match="cannot reach the host system"):
        run(HostCommand("touch", (str(marker),)))
    assert not marker.exists()
    assert not fake.exists()  # flatpak-spawn was not even started


def test_command_line_shape(fake: Path, tmp_path: Path) -> None:
    run(
        HostCommand(
            "printf",
            ("%s\n", "a b", "$(id)", "x'y"),
            env={"BS_VAR_dest": "d e;f", "ZZ": "1"},
            cwd=tmp_path,
        )
    )
    (argv,) = calls(fake)
    fd = int(next(a for a in argv if a.startswith("--forward-fd=")).split("=")[1])
    assert argv[:3] == ["--host", "--watch-bus", f"--forward-fd={fd}"]
    assert f"--directory={tmp_path}" in argv
    assert "--env=BS_VAR_dest=d e;f" in argv and "--env=ZZ=1" in argv
    at = argv.index("sh")
    assert argv[at + 1] == "-c"
    assert argv[at + 2] == bridge.prologue(fd)
    assert argv[at + 3 :] == [
        "bazzite-scheduler-host",
        "printf",
        "%s\n",
        "a b",
        "$(id)",
        "x'y",
    ]
    # user values never appear in the script text
    for secret in ("d e;f", "a b", "$(id)", "x'y", str(tmp_path)):
        assert secret not in argv[at + 2]


def test_prologue_is_constant_text_apart_from_the_descriptor() -> None:
    assert bridge.prologue(7) == (
        'command -v -- "$1" >/dev/null 2>&1 || exit 127; echo "$$" >&7; exec 7>&-; exec "$@"'
    )


def test_values_arrive_exactly_through_the_fake_portal(fake: Path) -> None:
    values = ["a b", '"q"', "$(id)", "line1\nline2", "-n", "*", "; rm -rf ~"]
    code = "import sys, json; print(json.dumps(sys.argv[1:]))"
    result = run(HostCommand(sys.executable, ("-c", code, *values)))
    assert json.loads(result.stdout) == values


def test_host_environment_not_sandbox_environment(fake: Path) -> None:
    result = run(HostCommand("printenv", ("FLATPAK_ID",)))
    assert result.exit_status == 1
    result = run(HostCommand("printenv", ("BS_VAR_x",), env={"BS_VAR_x": "a b;$(id)"}))
    assert result.stdout == "a b;$(id)\n"


def test_exit_status_passes_through(fake: Path) -> None:
    assert run(HostCommand("sh", ("-c", "exit 7"))).exit_status == 7


def test_pid_line_means_the_program_ran_even_with_exit_127(fake: Path) -> None:
    assert run(HostCommand("sh", ("-c", "exit 127"))).exit_status == 127


def test_missing_program_is_exit_127_without_pid_line(fake: Path) -> None:
    with pytest.raises(ProgramNotFound, match='"nosuchprog" was not found'):
        run(HostCommand("nosuchprog"))


def test_other_failure_without_pid_line_is_unreachable(
    fake: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_SPAWN_MODE", "unreachable")
    with pytest.raises(HostUnreachable):
        run(HostCommand("true"))


def test_stop_uses_flatpak_spawn_kill_on_the_host_group(
    fake: Path, tmp_path: Path
) -> None:
    pidfile = tmp_path / "child.pid"
    code = (
        "import subprocess, time\n"
        "c = subprocess.Popen(['sleep', '600'])\n"
        f"open({str(pidfile)!r}, 'w').write(str(c.pid))\n"
        "time.sleep(600)"
    )
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    started = time.monotonic()
    with pytest.raises(HostStopped):
        run(HostCommand(sys.executable, ("-c", code)), stop=stop)
    assert time.monotonic() - started < 6
    kills = [c for c in calls(fake) if "kill" in c]
    assert kills
    assert kills[0][:1] == ["--host"] and kills[0][1:3] == ["kill", "-TERM"]
    assert kills[0][3] == "--" and kills[0][4].startswith("-")
    time.sleep(0.2)
    assert is_gone(int(pidfile.read_text()))


def test_kill_command_shape() -> None:
    assert bridge.kill_command(4242, "TERM") == [
        "flatpak-spawn",
        "--host",
        "kill",
        "-TERM",
        "--",
        "-4242",
    ]
