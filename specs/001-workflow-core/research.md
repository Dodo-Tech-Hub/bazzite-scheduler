# Research: Workflow Core (001)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. Facts marked **[probed]** were checked on 2026-12-04 on the Bazzite test machine (`ssh dodolab@dodolab`, Bazzite on Fedora 45, systemd 262, Flatpak 1.18.4) or on Flathub; facts marked **[verify]** must be checked during implementation.

This plan also fixes the architecture, layout, and tooling that 002 to 006 build on.

## R1. Flatpak runtime and Python version

- **Decision**: `org.gnome.Platform` and `org.gnome.Sdk` version **51**, which ships **Python 3.14** (3.14.10 at the time of the probe), GTK 4.24, libadwaita 1.10, PyGObject 3.58, and setuptools 83. The project targets Python 3.14 only (`requires-python = ">=3.14"`).
- **Rationale**: GNOME 51 is the newest stable runtime on Flathub (`org.gnome.Platform/x86_64/51`, not end of life) **[probed]**. It is already installed on the Bazzite machine **[probed]**. GNOME 49 and 50 ship Python 3.13 **[probed]**; starting on 51 gives the longest support window before the next runtime move. One Python version on every machine means the type checker and tests check what ships.
- **Alternatives considered**: GNOME 50 (Python 3.13): older, ends support sooner, no gain. Freedesktop runtime plus own GTK build: much larger manifest, against "Native and Familiar UI". Supporting several Python versions: no user benefit, since the app always runs inside the runtime.
- **Follow-up**: moving to GNOME 52 (about March 2027) is a one-line manifest change plus a test run; Python may change then.

## R2. Build and packaging system

- **Decision**: plain `pyproject.toml` with the **setuptools** build backend (present in the GNOME 51 runtime, **[probed]** in the Platform; **[verify]** `pip` in the Sdk). The Flatpak manifest `io.github.dodotechhub.bazzitescheduler.yml` at the repository root uses one module with `buildsystem: simple` and the build command `pip3 install --no-deps --no-build-isolation --prefix=/app .`. Later features add their desktop file, metainfo, and icons with `install -Dm644` lines in the same module. Builds use the Flathub app `org.flatpak.Builder`, because Bazzite has no host `flatpak-builder` **[probed]**.
- **Rationale**: one file (`pyproject.toml`) declares the package, the `bazzite-scheduler` entry point, and the configuration of pytest, Ruff, and mypy. The same file drives `uv` on macOS and in the Bazzite distrobox, so there is one way to install the package everywhere. The app has no compiled code, no GSettings schema, and no GResource, so nothing needs meson.
- **Alternatives considered**: meson (the GNOME app template): adds a second build description, a launcher script template, and a meson install on the Mac for development; its gains (GResource, gettext, Blueprint compilation) are not needed by any spec so far. If 003 decides to use Blueprint or GResource, or a feature adds translations, switching to meson is a planned restructure. `flatpak-pip-generator` modules: only needed for third-party runtime packages, and there are none. Host `flatpak-builder`: not installed on Bazzite and cannot be layered (immutable system).
- **Manifest outline** (implementation writes the file):

```yaml
id: io.github.dodotechhub.bazzitescheduler
runtime: org.gnome.Platform
runtime-version: '51'
sdk: org.gnome.Sdk
command: bazzite-scheduler
finish-args:
  - --talk-name=org.freedesktop.Flatpak   # 001 host bridge; later features append theirs
modules:
  - name: bazzite-scheduler
    buildsystem: simple
    build-commands:
      - pip3 install --no-deps --no-build-isolation --prefix=/app .
    sources:
      - type: dir
        path: .
        skip: [.venv, .uv-cache, .tools, .git, build-dir, .flatpak-builder]
```

- **Fallback**: if the Sdk has no `pip`, the build command becomes a copy of `src/bazzite_scheduler` into `/app/lib/python3.14/site-packages` plus a two-line launcher in `/app/bin`; nothing else changes.

## R3. Dependencies

- **Decision**: **no third-party runtime dependency.** The engine (`engine`, `actions`, `host`, `storage`, `cli`, `triggers`) uses only the Python standard library. PyGObject (GTK, libadwaita, Gio) comes from the runtime and is imported only by `ui` (outside `ui/model`); no action imports it, because portal and dialog work runs as an in-app program through the bridge (R19, 002 research A1). Development dependencies, locked in `uv.lock`: `pytest`, `ruff`, `mypy`. 003 adds `pygobject-stubs` as a development dependency.
- **Rationale**: Security Baseline (fewer packages to audit), KISS ladder step 3 (standard library first), and the engine stays testable on macOS without GTK. Nothing has to be bundled into the Flatpak.
- **Alternatives considered**: `jsonschema` at run time (pulls `referencing` and the compiled `rpds-py`; would need bundling); `pydantic` (compiled core, heavy for this size); `attrs` (dataclasses are enough).

## R4. Type checker

- **Decision**: **mypy** in `--strict` mode over `src/` and `tests/`.
- **Rationale**: pure Python wheel installed by `uv` like the other tools, with no Node.js runtime to download (the `pyright` wheel fetches Node at first run, which is extra network and moving parts in the distrobox). It reads its configuration from `pyproject.toml` and works with `pygobject-stubs` for 003. Strict mode gives the same safety that matters here (no implicit `Any`, checked optionals).
- **Alternatives considered**: pyright (faster and better inference, but needs Node; a vendored Node exists in `.tools/` on the Mac only, not on Bazzite); basedpyright (same engine, smaller community); ty (Astral): too new to be the gate.

## R5. Lint and format

- **Decision**: Ruff for lint and format, default line length (88), `target-version = "py314"`, rule sets `E F W I N UP B SIM S RUF`. Tests may use `assert` (`S101` ignored under `tests/`). `ruff format` is the only formatter.
- **Rationale**: constitution Readable Code names Ruff and PEP 8. The `S` (bandit) rules flag `shell=True`, `os.system`, and similar calls, which backs Safe Automation with a tool.

## R6. Repository layout and module boundaries

- **Decision**: one Python package `bazzite_scheduler` under `src/` with six sub-packages for 001 (`triggers` holds only empty plug-in points in 001, R20) and one (`ui`) added by 002 and 003. See the tree and dependency diagram in `plan.md`.
  - `engine`: model, kinds and converters, variables, checks, review summary, redaction, runner, events, action contract and registry, run launch. No GTK, no file system layout knowledge beyond what `storage` exposes.
  - `actions`: action definitions only (two test actions in 001, the catalog in 002) and the list that builds the registry.
  - `host`: the host bridge, the only code that starts processes (constitution, Immutable System and Flatpak).
  - `storage`: XDG paths, atomic writes, JSON Schema validation, workflow store, migrations, run records, the active-run registry.
  - `cli`: argument parsing and output for `bazzite-scheduler`.
  - `triggers`: trigger generation and trigger-time rules of 004 to 006 (systemd units, desktop entries, start hooks). 001 creates it with the plug-in points only (R20).
- **Rationale**: one home per responsibility (Clear Structure). The action contract lives in `engine` because the runner depends on it and actions depend on the runner's context, so putting the contract next to the definitions would create an import cycle. A test in `tests/unit/test_architecture.py` enforces the import rules of R23 (one list for every feature): `gi` only in `ui` outside `ui/model`, `ui` imported only lazily from the named entry points, and nothing outside `host` starts processes.
- **Alternatives considered**: a flat package (mixes UI and engine); a separate `bazzite_scheduler_engine` distribution (two packages to version for one app); a `plugins/` system with entry points (the constitution and spec 002 rule out third-party action plug-ins; a registry dict is enough).

## R7. Workflow file validation without heavy dependencies

- **Decision**: the file formats are written as **JSON Schema (draft 2020-12) files that ship inside the package** (`storage/schemas/workflow-v<N>.schema.json`, `run-record-v1.schema.json`). A small validator in `storage/schema.py` supports only the keywords those files use (`type`, `properties`, `required`, `additionalProperties` as `false` or a schema, `items`, `enum`, `const`, `pattern`, `minLength`, `maxLength`, `minimum`, `maximum`, `$ref` to local `$defs`, `oneOf`). It returns the first problem with a JSON path such as `actions[2].settings`. Annotation keywords (`$schema`, `$id`, `title`, `description`) are ignored. Python `bool` is not accepted where the schema says `number` or `integer`. A unit test fails if a schema file uses a keyword the validator does not support.
- **Rationale**: one source of truth: the schema file is both the documented format (FR-003, FR-042) and the validator input, so documentation and code cannot drift. About 100 lines of standard-library code replace a dependency tree. Old schema files stay in the package so a file is validated against the schema of its own version (FR-004).
- **Alternatives considered**: `jsonschema` (R3); hand-written field-by-field parsing plus a separate schema document (two sources of truth); `fastjsonschema` (generates code at run time, one more dependency for little gain).
- **Note**: setting values are validated against the action definition's settings schema by the engine check (FR-009), not by the file schema, because an unknown action must still load.

## R8. Migration framework

- **Decision**: `storage/migrations.py` holds `CURRENT_VERSION` and a dict `STEPS: dict[int, Callable[[dict], dict]]` where `STEPS[n]` turns a version `n` document into version `n + 1`. Loading validates against the file's own version schema, applies the steps in order, then validates against the current schema. Each step ships with a fixture `tests/fixtures/workflows/v<n>/` (FR-005, SC-003). The store remembers the version a workflow was loaded from; the first save after a migration copies the old file to `<id>.json.v<n>.bak` (if not present) before replacing it (FR-006).
- **Schema version 1 holds every field planned so far** (owner decision, 2026-12-04: nothing is released, so no migration is needed yet). The additions proposed by 003 (action `title`), 004 (`trigger.enabled`, `trigger.notify_on_failure`, `trigger.schedule`), 005 (`trigger.folder`), and 006 (`trigger.desktop`) are in `workflow.schema.json` version 1, and the run-record reasons `on_battery`, `loop_guard`, `nothing_selected`, `input_not_accepted` and the log `depth` are in `run-record.schema.json` version 1. `CURRENT_VERSION = 1` and `STEPS = {}`. The mechanism ships anyway and is unit tested with a test-only step registered by the test (version 1 to a fake version 2 under a temporary schema folder), so the first real format change after release only adds a step, a schema file, and a fixture. Fixtures of every shipped version stay in `tests/fixtures/workflows/v<n>/` (SC-003).
- **Rule after the first release**: any change to the workflow or run-record format is a new `schema_version` with its schema file, migration step (often the identity), and fixture. This keeps FR-004 (unknown fields are refused) true for `trigger`.
- **Alternatives considered**: a migration library (none fits plain JSON files); open `trigger` objects validated only by each type (would let unknown fields through FR-004); schema versions 2 and 3 for 004 and 005 before any release (migrations for files nobody has).

## R9. Atomic writes and permissions

- **Decision**: `storage/atomic.py` writes a file by creating a temporary file in the same folder with `os.open(..., O_CREAT | O_EXCL | O_WRONLY, 0o600)`, writing, `fsync`, `os.replace` over the target, then `fsync` of the folder. Folders are created with mode `0o700`. Workflow files, backups, run records, and lock files all go through it (FR-008, FR-068).
- **Rationale**: `os.replace` is atomic on POSIX file systems, so a crash leaves the old or the new file (US6.6). Creating the file with mode 0600 avoids a window where it is readable by others.
- **Alternatives considered**: write in place (can leave partial files); `tempfile.NamedTemporaryFile(delete=False)` (also 0600, but the explicit `os.open` is clearer and needs no cleanup flag).
- **Mode**: `write_atomic(path, data, *, mode=0o600)`; 006 passes `0o700` for desktop entries that must be executable (Dolphin service menus, Files scripts).
- **Ponytail**: there is no lock around the workflow store; two writers both replace atomically and the last one wins. R21 limits which fields other writers change and how the editor merges them, so the remaining race is the few milliseconds between the editor's re-read and its write. Upgrade to a per-workflow `flock` if 003 reports lost edits.

## R10. One run per workflow, active-run registry, and cross-process stop

- **Decision**: the active-run registry lives in the app's **runtime folder**: `$XDG_RUNTIME_DIR/app/$FLATPAK_ID/` inside Flatpak (Flatpak shares this folder between all instances of the same app), `$XDG_RUNTIME_DIR/bazzite-scheduler/` outside Flatpak, and `<tempdir>/bazzite-scheduler-<uid>/` when `XDG_RUNTIME_DIR` is not set (macOS). It holds, per workflow:
  - `<workflow-id>.lock`: the runner opens it and takes `fcntl.flock(LOCK_EX | LOCK_NB)` for the whole run, then writes `{"run_id": ..., "started": ...}` into it. Failing to take the lock means "Already running" (FR-069). The kernel releases the lock when the process dies, so a crash never leaves a stale "running" state.
  - `<workflow-id>.stop`: `bazzite-scheduler stop` (and the engine function `stop_run`) reads the run id from the lock file and writes it into this file. The runner polls for the file every 250 ms and honors it only when the run id matches, so a late stop cannot hit a newer run. The stopper then waits for the run to end by taking the lock with a blocking `flock` (up to 15 s).
- **Lock retry** (from 003): `active_run(workflow_id)` tests the lock by taking `LOCK_SH | LOCK_NB` and releasing it at once, because the editor polls it every 2 s. So that this short test never makes a real start fail, `start_run` retries `LOCK_EX | LOCK_NB` every 50 ms for up to 0.5 s before it records "Already running". 004's "Run after the current one" uses the blocking wait instead (R20).
- **Rationale**: each `flatpak run` has its own PID namespace, so process IDs and signals cannot cross instances; files in the shared runtime folder can **[verify]** that `$XDG_RUNTIME_DIR/app/<app-id>` is shared between a systemd-started instance and the editor instance. `flock` is atomic, crash-safe, and standard library. Polling every 250 ms is far inside the 10 s stop limit (FR-036).
- **Alternatives considered**: PID files and signals (PID namespaces break them); a Unix socket server in each runner (needs a listener thread and a protocol for the same result); D-Bus with a well-known name per run (needs GLib in the engine and a bus policy).
- **Ponytail**: the stop request is polled every 250 ms; switch to an inotify or socket wake-up only if stop latency matters.

## R11. Crash recovery of run records ("interrupted")

- **Decision**: a run record is written when the run starts with `ended: null` and `result: null`, and completed at the end (FR-043). After a run takes the workflow lock, it finalizes every unfinished record of that workflow as `failed` with reason `interrupted` (safe, because no other run can be active). Readers (`list_runs`) show an unfinished record as interrupted when its run id is not the one in the held lock.
- **Rationale**: the user sees the right result immediately, and the file is fixed by the next run without a background cleaner.

## R12. Runner threading, stop, timeout, pause

- **Decision**: the runner is synchronous and runs in the calling thread (the CLI main thread, or a worker thread that 003 starts). Each action runs in its own daemon thread; the runner thread supervises it and wakes every 100 ms to check the stop request, the stop file, and the deadline. On stop or timeout it sets the run's stop event (actions see `ctx.stop_requested`, the host bridge ends its processes) and waits up to 10 s for the action thread; if the action still has not returned, the run is recorded as stopped (or timed out) anyway (FR-036, last edge case). Pause, step, and Show when run take effect only between actions (FR-038). The deadline is a `time.monotonic()` value moved forward by every paused interval, including time spent waiting for a Show when run answer (FR-037).
- **Rationale**: a pure-Python action cannot be interrupted from outside, so a supervising thread is the only way to keep the 10 s promise. Running everything in the caller's thread keeps the CLI simple and lets the editor choose its own worker.
- **Alternatives considered**: `asyncio` (every action author would need async code; host processes need the same supervision anyway); one process per action (slow, and item passing becomes serialization).
- **Ponytail**: an abandoned action thread keeps running until the process exits. The CLI exits right after the run; in the editor process it lingers. Upgrade to running editor runs in a child process if 003 sees leaks.
- **Signals**: the CLI installs handlers for `SIGINT`, `SIGTERM`, and `SIGHUP` that call `control.stop()`, so Ctrl-C and `systemctl --user stop` end the run as "stopped" with exit code 4.

## R13. Host bridge inside Flatpak

Probes on Bazzite with `org.gnome.Platform//51` and `--talk-name=org.freedesktop.Flatpak` **[probed]**:

| Probe | Result |
|-------|--------|
| `flatpak-spawn --host nosuchprog` | exit 1, stderr `Portal call failed: Failed to start command: Failed to execute child process "nosuchprog" (No such file or directory)` |
| `flatpak-spawn --host sh -c "exit 7"` | exit 7 (exit status passes through) |
| `--env=BS_VAR_x='a b;$(id)'` then `printenv` | exact value, no shell evaluation |
| `printenv FLATPAK_ID` on host | not set: the host program gets the host session environment, not the sandbox one (FR-064 holds) |
| host process group | the host command is a session and group leader (PGID = SID = its PID) |
| `SIGTERM` to the local `flatpak-spawn` | `flatpak-spawn` exits 143, but **the host processes keep running** |
| `SIGKILL` to the local `flatpak-spawn` with `--watch-bus` | the host main process is killed, **its children keep running** |
| prologue that reports the host PID on a forwarded fd, then `flatpak-spawn --host kill -KILL -- -<pid>` | the whole host process group ends, nothing left |

- **Decision**: inside Flatpak (detected by `/.flatpak-info`), the bridge runs:
  `flatpak-spawn --host --watch-bus --forward-fd=<N> --directory=<cwd> --env=<K>=<V>... sh -c '<PROLOGUE>' bazzite-scheduler-host <program> <args>...`
  where `<PROLOGUE>` is the constant text `command -v -- "$1" >/dev/null 2>&1 || exit 127; echo "$$" >&<N>; exec <N>>&-; exec "$@"` and `<N>` is the number of the pipe the bridge created. User values appear only as separate `argv` entries after the script and as `--env` values, never inside the script text (constitution, Safe Automation). To stop, the bridge runs `flatpak-spawn --host kill -TERM -- -<pid>`, waits 5 s, then `flatpak-spawn --host kill -KILL -- -<pid>`, then ends the local `flatpak-spawn` (FR-063).
- **Result rules**: no PID line and exit 127 means "program not found" (FR-062 message); no PID line and any other exit means "the host system cannot be reached" (FR-065), with the last stderr line in the log; a PID line means the program ran and its exit status is the result.
- **Before the call**: if `/.flatpak-info` has no `org.freedesktop.Flatpak=talk` under `[Session Bus Policy]`, the bridge fails with "cannot reach the host system" without starting anything (US5.4).
- **Outside Flatpak** (macOS, distrobox, tests): `subprocess.Popen(argv, start_new_session=True, env=os.environ | extra, cwd=...)`, stop with `os.killpg(SIGTERM)`, then `SIGKILL` after 5 s. `FileNotFoundError` means "program not found" (FR-066).
- **In the app** (from 002, R19): `HostCommand.in_app=True` always takes the "outside Flatpak" path, so inside Flatpak the program runs in the app's own sandbox with the runtime's tools, with the same guarantees, errors, and limits. `ctx.run_host` logs `Running in app:` instead of `Running on host:`.
- **Output**: both pipes are read with `selectors`; a stream that passes 16 MiB ends the program and fails the request (FR-062). Stdin text is written from a helper thread so a full pipe cannot block. After the main process exits, pipes are drained for at most 1 s, because a background child may keep them open.
- **Alternatives considered**: trusting `flatpak-spawn` signal forwarding (the probe shows it does not end the host processes); calling `org.freedesktop.Flatpak.Development.HostCommand` over D-Bus with Gio (returns the PID and has `HostCommandSignal` with process-group support, but needs a GLib main loop and fd lists in the engine, about three times the code); `systemd-run --user --scope` per command (heavy, needs unit names, slower).
- **Ponytail**: if the app itself is killed with SIGKILL, `--watch-bus` ends only the host main process, and its children survive. Accepted: a hard kill of the app is outside normal operation.

## R14. "Can a person answer?" (FR-039)

- **Decision**: `can_ask` is true only when all hold: the run was not started with `--no-interaction`; an answerer is installed; and a desktop session is reachable (`desktop_available`): `WAYLAND_DISPLAY` is set and the socket `$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY` exists, or `DISPLAY` is set. The 001 CLI installs no answerer; from 002 on, the CLI `run` command and the editor both pass 002's `DialogAnswerer`, which shows the question in a separate in-app process (`bazzite-scheduler ask`, 002 research A9), so headless runs with a desktop can ask. Show when run in a run without the editor keeps following "If nobody can answer" even when `can_ask` is true (003 FR-053). `RunContext.desktop_available` exposes the session check alone (002 Open URL).
- **Rationale**: the check needs no D-Bus call and works the same in the CLI and the editor.
- **Probed** (004): the GNOME image's user manager has `WAYLAND_DISPLAY=wayland-0` and `DISPLAY=:0`, so timer-started runs see a desktop session there; confirmed again 2026-12-08 by 001 T160 (image 45.20261205). **[verify]** the KDE image (needs a KDE machine) and Gaming Mode (gamescope sets `DISPLAY`; needs a deck image).

## R15. Built-in variables inside the sandbox

- **Decision**: `home` is `$HOME` (Flatpak keeps the real home path **[probed]**); `user` from `pwd.getpwuid(os.getuid())`; `host_name` from `socket.gethostname()` (matches the host **[probed]**). User folders are parsed from `<host config>/user-dirs.dirs`, where `storage.paths.host_config_home()` is `$HOST_XDG_CONFIG_HOME` when Flatpak sets it, else `~/.config` under the real home, never the sandbox `$XDG_CONFIG_HOME`, which points into `~/.var/app/<app-id>/config` inside Flatpak. The same rule gives `host_data_home()` (`$HOST_XDG_DATA_HOME`, else `~/.local/share`; 006 desktop entries) and `systemd_user_unit_dir()` (`host_config_home() / "systemd/user"`; 004 and 005 units); a missing entry falls back to `home`. GLib's `get_user_special_dir` is not used because it reads the sandbox config folder and would pull Gio into the engine. Date and time are read once at run start with `datetime.now().astimezone()`.

## R16. Item and time representation

- **Decision**: an item list is `{"kind": "text" | "file" | "url" | "any", "values": [<string>...]}`. File items are absolute paths; url items are absolute URLs with a scheme. Times in files are ISO 8601 local time with offset and milliseconds (`2026-12-04T10:00:00.000+01:00`); durations are integer milliseconds from `time.monotonic()`.
- **Rationale**: every kind is text-based, so a single string array is enough and readable in run records and `--json` output.

## R17. Test actions shipped but hidden

- **Decision**: Emit Text (`test.emit-text`) and Run Test Command (`test.run-command`) live in `src/bazzite_scheduler/actions/testing.py` and are added to the registry only when the environment variable `BAZZITE_SCHEDULER_TEST_ACTIONS=1` is set. Pytest sets it; on Bazzite it is passed with `flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1`.
- **Rationale**: before 002 exists, the only way to prove the host bridge inside the real sandbox (the "run" level, constitution Testable Without a Desktop) is to run a workflow in the built Flatpak. Without the variable, a workflow that uses them reports an unknown action, so users never see them.
- **Alternatives considered**: test-only module under `tests/` (cannot reach the Flatpak build); a separate test Flatpak (a second manifest to maintain).
- **Status**: approved provisionally by the owner on 2026-12-04; listed in plan.md Complexity Tracking as pending owner approval until confirmed.

## R18. Development commands

- **Decision**: `uv` manages the virtual environment (`.venv/`, already used for Spec Kit) and the lockfile. Use `uv run <tool>`, which syncs inexactly and so keeps Spec Kit installed in the same `.venv`; do not run plain `uv sync` (exact by default, it would remove Spec Kit) unless with `--inexact`. On Bazzite, the same commands run inside the distrobox; Flatpak commands go through `distrobox-host-exec`.

| Purpose | Command |
|---------|---------|
| Test | `uv run pytest` |
| Lint, format check, types | `uv run ruff check . && uv run ruff format --check . && uv run mypy` |
| Run from source | `uv run bazzite-scheduler list` |
| Build and install Flatpak (Bazzite) | `flatpak run org.flatpak.Builder --user --install --force-clean --install-deps-from=flathub build-dir io.github.dodotechhub.bazzitescheduler.yml` |
| Run installed app | `flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler list` |

- **[verify]** one-time setup on Bazzite needs `flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51` (downloads; the owner runs or approves it).

## Reconciliation of 002 to 006 (2026-12-04)

The six plans were written in parallel. Each later plan listed "Changes needed in 001". All additive items are applied in this feature's plan, data model, and contracts. Where two features proposed overlapping mechanisms, one was chosen; R19 to R25 record those decisions. The owner delegated the choices; KISS decided each one.

## R19. In-app programs through the bridge (002 C1, C10)

- **Decision**: `HostCommand.in_app` (R13) runs a program inside the app sandbox. Two hidden subcommands use it, both not listed in `--help`: `bazzite-scheduler ask` (002's question dialog, Question JSON on stdin, Answer JSON on stdout) and `bazzite-scheduler notify` (one notification, R22). Code that may not import `gi` (`engine`, `actions`, `triggers`) reaches GTK and Gio only this way: `[sys.executable, "-m", "bazzite_scheduler", "ask" | "notify"]` with `in_app=True`.
- **Rationale**: keeps `gi` in `ui` only (R23), reuses the bridge's stop, deadline, and output limits, and needs no D-Bus client in the engine.
- **Alternatives considered**: lazy `gi` imports inside `actions` or a `portal` package (004's proposal; a second place that imports `gi`, mocks of `gi` on macOS); host `notify-send` or `zenity` (on one image only, or the notification belongs to another program).

## R20. One trigger plug-in contract (004, 005, 006 merged)

- **Merged proposals**: 004's `TriggerHooks(before_start, after_run)` with `StartDecision`; 005's `RunWith`, `on_event`, `after_run -> bool`, and hook factories; 006's `input_check`; 004's per-type checker dict, 005 and 006's review trigger line; 003's `apply_triggers`/`remove_triggers`; 004's and 006's separate `sync()` functions.
- **Decision**: 001 creates the package `triggers` with three empty plug-in points in `triggers/__init__.py`, which later features fill:
  - `TRIGGER_HOOKS: dict[Trigger, Callable[[], TriggerHooks]]`: a factory per recorded trigger; each runner process gets a fresh hooks object. 004 adds `Schedule`, 005 adds `Folder change`. Desktop triggers are not in it: `ui.desktop_run` (006) builds its own hooks because its input check needs Gio content types.
  - `TYPE_RULES: dict[WorkflowType, TypeRules]` where `TypeRules(check, review_line)`: `check(workflow, now) -> list[Issue]` adds the type's issues (`missing_schedule`, `bad_schedule`, `missing_folder`, `bad_folder`) and `review_line(workflow) -> str` gives the trigger line of the review summary (FR-055). Manual's line is "Runs when you press Run or from the command line." and comes from 001.
  - `sync_all(workflows, only=None) -> list[SyncProblem]`: calls each trigger family's `sync(workflows, only)` in turn (004's `triggers.unit_sync.sync` for timers and path units, 006's `triggers.desktop_sync.sync` for entries) and joins their problems. 001 ships it calling nothing. Every caller (003 after save, delete, type change, and review; CLI `schedules sync`) uses this one function, so a type change from Scheduled to Quick Action removes the timer and adds the menus in one call.
- **TriggerHooks** (one protocol for all features): `before_start(workflow, items, now) -> StartDecision`, `on_event(event) -> None`, `after_run(workflow, outcome) -> bool`. `StartDecision` is one of `RUN`, `WAIT_AND_RUN` (blocking lock, bounded by the workflow timeout plus 15 s), `RunWith(items)` (the hook supplies the input items), `Skip(reason, message)` (skipped record; exit 7 for `already_running`, else 0), `Fail(reason, message)` (failed record, exit 1; 006's input check), or `Quiet(message)` (no record, message on stderr, exit 0). Order in `start_run`: load and validate, check (with `TYPE_RULES`), trust, `before_start`, lock, interrupted cleanup, run. `on_event` is called like an observer, after the caller's observers. `after_run` is called for every outcome after `before_start` except `Quiet`, including `Skip` and `Fail`; its result becomes `RunOutcome.again`, and the CLI repeats `start_run` with the same hooks object while it is true (005's follow-up rounds) and exits with the last round's code.
- **006 input check placement**: 006 asked for the check after the lock; it runs in `before_start` before the lock instead, so there is one hook point. The only difference is which record a Quick Action gets when its input is refused while another run is active (failed instead of skipped), which is harmless.
- **Rationale**: one protocol with defaults is smaller than three parameters (`hooks`, `input_check`, `checkers`) and one sync entry point is smaller than per-type apply and remove hooks. `engine` still imports nothing from `triggers`: callers pass `TRIGGER_HOOKS`, `TYPE_RULES` in.
- **Each sync** has the signature `sync(workflows: Sequence[Workflow], only: str | None = None) -> SyncReport` with `SyncReport(changes, problems)` and `SyncProblem(workflow_id: str | None, target: str, message: str)` (target is a unit name or an entry place), all defined in `triggers/__init__.py`. `only` limits host calls to one workflow in `unit_sync`; `desktop_sync` always reconciles the three folders because that costs milliseconds.

## R21. Fields written outside the editor (003 need, 005 loop guard)

- **Problem**: the runner (005 loop guard), the CLI (trust confirmation, 004 `schedules remove-all`), and the editor all write the same workflow file. A pending editor autosave could undo a loop-guard pause.
- **Decision**: only two fields are ever written outside the editor: `trust` and `trigger.enabled`. Such writers use `WorkflowStore.update_fields(id, *, trust=None, enabled=None)`, which re-reads the file just before writing, changes only those fields and `modified`, and writes atomically. The editor keeps the snapshot it last saved; before each autosave it reads the file's `modified`, and if that differs from its own last save, it takes the on-disk `trust` and `trigger.enabled` for every one of those two fields the user did not change since that save (document value equals last-saved value), keeps the user's value otherwise, then writes. With no pending edits the editor's file monitor reloads as before (003 R10).
- **Rationale**: the smallest rule that is correct for every known writer; no second state file, no field-level merge of whole workflows. A user's own switch change made after the external change wins, which matches what they see.
- **Alternatives considered**: `enabled` in a separate state file (a second source of truth for the switch, and export and import rules change); editor reload and replay of edits (undo stores snapshots, not edit commands); a per-workflow lock (R9 ponytail, kept as the upgrade path).

## R22. One notification path

- **Merged proposals**: 002's `notify-send` inside the app, 004's `portal/notifications.py` with a lazy Gio import, 006's `Gio.Application.send_notification` in `ui.desktop_run`, 003's run-end notification.
- **Decision**: every notification is sent by one module, `ui/notifications.py`, with `Gio.Application.send_notification` (the notification portal inside Flatpak). Code with a GLib main loop (003 editor, 006 `ui.desktop_run`) calls it directly. Code without `gi` (002's Display Notification, 004 and 005 failure notifications from `after_run`) runs the hidden `bazzite-scheduler notify` command in the app (R19) with one JSON object on stdin: `id`, `title`, `body`, optional `default_action` and `buttons` (each a label, an action name `app.show-run` or `app.stop-run`, and a string target). `engine/notifications.py` (no `gi`) holds the `Notification` type and `command(notification) -> HostCommand`.
- **Actions and ids**: `app.show-run(s)` with target `<workflow-id>/<run-id>` opens the workflow on that run's log; `app.stop-run(s)` with target `<workflow-id>` calls `engine.launch.stop_run`. 003's editor app implements both and is D-Bus activatable (`DBusActivatable=true`), so a button works when the window is closed. Notification ids: `failed-<workflow-id>` (a newer failure replaces the older one), `running-<workflow-id>`, `skipped-<workflow-id>`, `ask-<workflow-id>` (007). 007 adds `app.answer-run(s)` with target `<token>/run` or `<token>/skip` for Ask before running (007 research E16).
- **Rationale**: one way per job, `gi` only in `ui`, the notification belongs to the app (its name and icon), and buttons can open the run, which 004 FR-028 and 006 FR-036 need.
- **Alternatives considered**: 004's `portal` package (a second `gi` location); `notify-send` (cannot carry an action target that activates the app); raw D-Bus from the engine (no client in the standard library).

## R23. Import rules (one list, enforced by `tests/unit/test_architecture.py`)

| Rule | Allowed exceptions |
|------|--------------------|
| `gi` is imported only by modules under `ui/`, never under `ui/model/` | none |
| `ui` is imported only by `ui` itself and lazily (inside a function) by `__main__` (no command opens the editor, 003) and by `cli.main` in the handlers of `ask` (002), `notify` (R22), and runs with a desktop trigger (006) | none |
| Only `host/bridge.py` imports `subprocess` or calls `os.system`, `os.exec*`, `os.spawn*`, `os.posix_spawn` | none |
| `engine` imports nothing from `actions`, `storage`, `cli`, `triggers`, or `ui` except `engine.launch`, which may import `storage` and `actions` | none |

There is no `portal` package. 003's "except 002's portal actions" and 004's "`gi` inside functions of `portal/`" are withdrawn.

## R24. Owned files outside the app's data (004, 005, 006 merged)

- **Merged proposals**: 004's first-line marker `# Managed by Bazzite Scheduler. Do not edit: the app rewrites this file.` plus a name pattern, and 006's `X-Bazzite-Scheduler-Workflow=<id>` key (second line `# X-Bazzite-Scheduler-Workflow=<id>` in scripts).
- **Decision**: one rule in `storage/owned_files.py`, used by 004's unit files, 005's path units, and 006's entries. A file is owned when: it is a regular file (checked with `os.lstat`, never through a link); its first line, or its second line when the first starts with `#!`, is exactly `# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file.` with a UUID v4 `<id>`; and, when its name carries a workflow id (`bazzite-scheduler-<id>.service|timer|path|desktop`), that id equals the marker's. At most 64 KiB is read. The app never writes over or removes a symbolic link or a file that is not owned; it reports it instead. Owned symlinks are only those with an owned unit name in `timers.target.wants/`, `paths.target.wants/`, or `default.target.wants/`. App-level variant (007): the file `bazzite-scheduler-events.service` is owned when its first line is exactly `# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file.`; its enable symlink lives in `graphical-session.target.wants/`.
- **Rationale**: one marker text, one check, one test; `#` comments are valid in systemd units and desktop entries, so the same line works everywhere. **[verify]** in 006 quickstart part B: `desktop-file-validate` and Dolphin (KIO, needs a KDE machine) accept a comment line before `[Desktop Entry]`; fallback is to put the marker as the first line after the group header.

## R25. Contract additions accepted from 002 and 003

- **002**: `SettingField.shown_when`; field type `file_rules`; `ActionDefinition.check` with issue code `action_problem` (blocking or not); `needs_person_when`; `StopRun` and `RepeatRun`; `RunContext.pass_number`, `run_input`, `run_workflow`, `workflow_name`, `desktop_available`, `mark_secret`; `Answerer.ask(question, *, stop, deadline)` on the action's thread. All in [contracts/action-definition.md](contracts/action-definition.md) and [contracts/runner-events.md](contracts/runner-events.md).
- **003**: entry point `bazzite_scheduler.__main__:main`; store API ([contracts/storage.md](contracts/storage.md)); `engine.checks.junctions`; action `title`; log `depth` and `RunContext.log_group`; immutable model (tuples, settings never mutated); `NAME_PATTERN`, `BUILTINS`, `Issue.variable`; lock retry (R10).
- **Not applied**: none. Every proposed item was additive.

## R26. Trigger sync at app start and after review (owner decision, 2026-12-04)

- **Decision**: The app runs `sync_all` for every workflow type at start (units and desktop entries alike), silently fixing drift. The "Repair" action in 004 stays as a manual re-run of the same `sync_all` with a result summary. Confirming trust from the command line (`review`/trust confirmation) also calls `sync_all` for that workflow, so entries appear at once.
- **Rationale**: one policy for all trigger types is simpler than per-type banners; `sync_all` is idempotent and only touches owned files (R24).
- **Rejected**: 004's banner-only policy (two behaviors for the same job); waiting for next app start after a CLI review (surprising delay).
- **Note**: notification body texts stay as each spec defines them; only the sending path is shared (R22).
