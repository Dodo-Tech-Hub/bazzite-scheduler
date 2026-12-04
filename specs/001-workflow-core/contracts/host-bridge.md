# Contract: host bridge

`bazzite_scheduler.host.bridge` is the only code in the app that starts processes (FR-060, constitution Immutable System and Flatpak). An architecture test fails if any other module imports `subprocess` or calls `os.system`, `os.exec*`, `os.spawn*`, or `os.posix_spawn`. Covers FR-061 to FR-067. Design and Bazzite probes: research R13.

Actions call it through `ctx.run_host(...)` (which adds the run's stop event, the remaining run time, and redacted logging). Engine code outside actions, such as 004's `systemctl --user` calls, calls `bridge.run(...)` directly.

## API

```python
@dataclass(frozen=True)
class HostCommand:
    program: str                       # name looked up in the host PATH, or an absolute host path
    args: Sequence[str] = ()           # each reaches the program as exactly one argument
    env: Mapping[str, str] = {}        # added to the host session environment
    cwd: Path | None = None            # default: home
    stdin: str | None = None           # None = stdin is /dev/null
    timeout: float | None = None       # seconds; None = no own limit (the run's deadline still applies)
    in_app: bool = False               # 002: run inside the app sandbox (the "Outside Flatpak" path below), research R19

@dataclass(frozen=True)
class HostResult:
    exit_status: int                   # 0..255; a signal-ended program gives 128 + signal
    stdout: str                        # decoded UTF-8 with errors="replace"
    stderr: str

def run(command: HostCommand, *, stop: threading.Event | None = None,
        deadline: float | None = None) -> HostResult: ...   # deadline: time.monotonic() value

def in_flatpak() -> bool               # /.flatpak-info exists
def can_reach_host() -> bool           # outside Flatpak: True; inside: talk permission present
```

`run` returns for any exit status; deciding that a non-zero status is a failure is the caller's job (Run Test Command fails on non-zero, FR test action table).

## Errors (all subclasses of `HostError`, each with a plain-language `str()`)

| Exception | When | Message |
|-----------|------|---------|
| `HostUnreachable` | Inside Flatpak without the `org.freedesktop.Flatpak` talk permission, or `flatpak-spawn` could not start the command for a reason other than a missing program | "Bazzite Scheduler cannot reach the host system." |
| `ProgramNotFound` | Program not on the host PATH or not executable | "The program "<program>" was not found on the host system." |
| `OutputTooLarge` | stdout or stderr passed 16 MiB; the program is ended | "The program wrote more than 16 MiB of output." |
| `HostTimeout` | `command.timeout` or `deadline` passed; the program is ended | "The program took longer than <n> seconds." |
| `HostStopped` | `stop` was set; the program is ended | "The program was stopped." |

The runner maps `HostTimeout` caused by the run's deadline to the run reason `timed_out`, and `HostStopped` to `stopped`. There is never a fallback to running inside the sandbox (FR-065).

## Guarantees

1. **No shell joining.** `program`, every `args` value, and every `env` value reach the host program byte for byte, including spaces, quotes, `;`, `$(...)`, backticks, globs, newlines, and leading dashes (SC-004). Inside Flatpak the only shell text is the constant prologue of research R13; user values are positional parameters after it and `--env=` arguments of `flatpak-spawn`, which passes them over D-Bus as an environment map. Environment names must match `^[A-Za-z_][A-Za-z0-9_]*$` and values must not contain NUL, else `ValueError` (a programming error).
2. **Host environment.** Inside Flatpak the program gets the host session environment plus `env`, not the sandbox environment (`FLATPAK_ID` is not set; probed). Outside Flatpak it gets the current process environment plus `env`.
3. **Ending processes.** On stop, timeout, or too much output, the program's whole process group gets `SIGTERM`, then `SIGKILL` 5 s later if anything is left (FR-063). Inside Flatpak this is done with `flatpak-spawn --host kill -<SIG> -- -<host pid>`, because signals to the local `flatpak-spawn` do not reach the host processes (probed). `run` returns or raises within 6 s of the trigger.
4. **Output limits.** 16 MiB per stream (FR-062). After the program exits, pipes are drained for at most 1 s (a background child may keep them open).
5. **Working folder.** `cwd` must exist on the host; inside Flatpak it is passed with `--directory=`.
6. **Logging.** The bridge itself logs nothing. `ctx.run_host` logs one entry before the call, `Running on host: <program> <args>` (display-quoted with `shlex.join`, display only, secrets as `[hidden]`), and one after, `Finished with status <n> in <ms> ms` (FR-067).

## In the app (`in_app=True`, from 002)

The bridge always takes the "Outside Flatpak" path below, also inside Flatpak, so the program runs in the app's own sandbox with the runtime's tools (`gio`, `sh`, `bash`, `python3`). Guarantees 1 to 6 and the errors are the same. `ctx.run_host(..., in_app=True)` logs `Running in app: <program> <args>`. Users: 002's Run Shell Script "Inside the app", Open URL (`gio open`), and the hidden commands `bazzite-scheduler ask` and `bazzite-scheduler notify` (research R19, R22). This is still the only module that starts processes.

## Command shapes

Inside Flatpak (`in_flatpak()`):

```text
flatpak-spawn --host --watch-bus --forward-fd=<N> --directory=<cwd> [--env=<K>=<V>]... \
  sh -c 'command -v -- "$1" >/dev/null 2>&1 || exit 127; echo "$$" >&<N>; exec <N>>&-; exec "$@"' \
  bazzite-scheduler-host <program> <args>...
```

`<N>` is the file descriptor number of the pipe the bridge reads the host PID from (an integer the bridge chooses, never user data).

| Seen by the bridge | Meaning |
|--------------------|---------|
| PID line on fd `<N>` | The program started; its exit status is the result. |
| No PID line, exit 127 | `ProgramNotFound` |
| No PID line, other exit | `HostUnreachable` (last stderr line logged as a warning) |

Outside Flatpak:

```text
Popen([<program>, <args>...], env=os.environ | env, cwd=cwd, start_new_session=True, stdin=..., stdout=PIPE, stderr=PIPE)
```

`FileNotFoundError` or `PermissionError` on start → `ProgramNotFound`. Stop uses `os.killpg`.

## Flatpak permission

`--talk-name=org.freedesktop.Flatpak` (spec, Flatpak Permissions). Nothing else is needed by the bridge.
