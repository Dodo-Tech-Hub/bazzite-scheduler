# Quickstart: validate Workflow Core end to end

Two parts. Part A proves the engine on the macOS development machine (or any Linux shell): this reaches the "tested" level. Part B proves the sandbox and host behavior on the Bazzite test machine: this is the only way to reach the "run" level for the host bridge, `stop` across processes, and the Flatpak build (constitution, Testable Without a Desktop). Commands come from [research.md](research.md) R18; expected outputs from [contracts/cli.md](contracts/cli.md).

## Part A: macOS (engine, no display)

### Setup

```bash
cd /path/to/dodotechhub-bazzite-scheduler
uv python install 3.14              # once
export XDG_DATA_HOME=$(mktemp -d) XDG_STATE_HOME=$(mktemp -d) BAZZITE_SCHEDULER_TEST_ACTIONS=1
```

`uv run` creates or updates `.venv` from `uv.lock` without removing Spec Kit.

### A1. Gates

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Expected: no lint, format, or type errors; all tests pass with no display (SC-007). The suite includes one fixture per schema version (SC-003), at least 20 hostile argument values (SC-004), secret-leak checks over records, events, `-v`, and `--json` (SC-005), and the architecture import test (no `gi` in the engine, no `subprocess` outside `host`).

### A2. Run a stored workflow (US1)

Copy the fixture `tests/fixtures/workflows/v1/emit-a-b.json` (Emit Text with `a` and `b`) into `$XDG_DATA_HOME/bazzite-scheduler/workflows/<id>.json`, then:

| Command | Expected |
|---------|----------|
| `uv run bazzite-scheduler run <id>` | stdout `a` and `b` on two lines, exit 0 |
| `uv run bazzite-scheduler run <id> -v` | same stdout; stderr shows start, finish with duration, and `Run succeeded` |
| `uv run bazzite-scheduler run <id> --json \| python3 -m json.tool` | one document with `run_id`, `workflow_id`, `result: "succeeded"`, `actions[0].duration_ms`, `output.values == ["a","b"]` |
| `ls $XDG_STATE_HOME/bazzite-scheduler/runs/<id>/` | one record per run so far, files mode `-rw-------` |
| `uv run bazzite-scheduler list` and `list --json` | one line per stored workflow, untrusted ones marked |
| `uv run bazzite-scheduler run 00000000-0000-4000-8000-000000000000` | stderr "No workflow or readable file…", exit 3 |

### A3. Items, variables, secrets (US2, US3)

| Fixture or command | Expected |
|--------------------|----------|
| `hello-variable.json` (`Hello ${name}`, `name=World`) | `Hello World`; with `-D name=Deck`: `Hello Deck`, file still holds `World` |
| `-D missing=1`, `-D home=/x` | exit 2, nothing runs, no new run record |
| `literal-dollar.json` (`$${name}`) | `${name}` |
| `secret-arg.json` (secret `token`, Run Test Command `true` with `${token}`) with `-v --json` | the secret value appears nowhere in stderr, stdout, or `runs/`; `[hidden]` instead: `grep -r s3cr3t $XDG_STATE_HOME` prints nothing |
| `hostile-arg.json` (`; rm -rf ~` passed to `printf '%s\n'`) | output is exactly that text, one line |
| `kind-mismatch.json` (url provider before a file-only action) | exit 3, record `failed` / `not_valid`, no action ran |

### A4. Stop, timeout, already running (US4, FR-069, FR-071)

```bash
uv run bazzite-scheduler run <sleep-600-id> & sleep 2
uv run bazzite-scheduler run <sleep-600-id>; echo "exit=$?"     # expect exit=7, record skipped / already_running
uv run bazzite-scheduler stop <sleep-600-id>; wait $!; echo "exit=$?"   # stop prints "Stopped…", run exits 4 within 10 s
pgrep -f "sleep 600" || echo "no leftover process"
uv run bazzite-scheduler run <timeout-2s-id>; echo "exit=$?"    # after about 2 s: exit=5, record failed / timed_out
```

Press Ctrl-C during a `sleep 600` run: exit 4, record `stopped`.

### A5. Files and migration safety (US6)

| Fixture | Expected |
|---------|----------|
| `invalid/unknown-field.json` run by path | exit 3, message names the field path; file unchanged (`shasum` before and after) |
| `invalid/newer-version.json` | exit 3, "made by a newer version"; file unchanged |
| `invalid/not-json.json` | exit 3, message with line and column |
| `unknown-action.json` stored | `list` shows it; `run` exits 3 with `unknown_action` |

### A6. Untrusted review (US7)

Store `untrusted-host.json` (trust `untrusted`, one Run Test Command):

| Command | Expected |
|---------|----------|
| `uv run bazzite-scheduler run <id> --no-interaction` | exit 6, nothing ran, record `failed` / `needs_review` |
| `echo \| uv run bazzite-scheduler run <id>` (no terminal on stdin) | exit 6 |
| `uv run bazzite-scheduler run <id>` in a terminal, answer `n` | summary lists the host action and its program and arguments; exit 6 |
| same, answer `y` | runs; the stored file now has `"trust": "trusted"` |

## Part B: Bazzite (sandbox and host)

Run from the Mac with `ssh dodolab@dodolab`. Repository checkout path on Bazzite: wherever the owner clones it (below `~/src/dodotechhub-bazzite-scheduler`). Inside the distrobox, prefix host commands (`flatpak`, `systemctl --user`) with `distrobox-host-exec`.

### B0. One-time setup (downloads; the owner runs or approves)

```bash
flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51
```

GNOME Platform 51 is already installed (probed 2026-12-04).

### B1. Engine tests on Linux (inside the distrobox)

```bash
cd ~/src/dodotechhub-bazzite-scheduler && uv run pytest
```

Expected: all pass. Host bridge tests run the direct (non-Flatpak) path with real processes.

### B2. Build and install the Flatpak

```bash
flatpak run org.flatpak.Builder --user --install --force-clean --install-deps-from=flathub build-dir io.github.Dodo_Tech_Hub.BazziteScheduler.yml
flatpak info --show-permissions io.github.Dodo_Tech_Hub.BazziteScheduler
```

Expected: build succeeds (confirms `pip` in the Sdk, research R2); permissions show only `org.freedesktop.Flatpak=talk` under session bus policy for this feature.

Define once, for the commands below:

```bash
BS="flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler"
STORE=~/.var/app/io.github.Dodo_Tech_Hub.BazziteScheduler/data/bazzite-scheduler/workflows
```

Copy the fixtures used below into `$STORE` (create it with `mkdir -p`).

### B3. Host bridge inside the sandbox (US5)

| Check | Expected |
|-------|----------|
| `$BS run <hostile-args-id> --json` (Run Test Command `printf '%s\n'` with `a b`, `"quoted"`, `$(id)`, a newline value, and the SC-004 set) | each value printed exactly, no command ran |
| `$BS run <env-id>` (program `printenv BS_VAR_dest`) | the exact value |
| `$BS run <printenv-flatpak-id-id>` (program `printenv` with arg `FLATPAK_ID`) | run fails with status 1: host environment, not sandbox (FR-064) |
| `$BS run <missing-program-id>` | exit 1, "…was not found on the host system." |
| `flatpak run --no-talk-name=org.freedesktop.Flatpak --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <env-id>` | exit 1, "cannot reach the host system"; nothing ran in the sandbox |
| `$BS run <big-output-id>` (program `head -c 20000000 /dev/zero`) | exit 1, "more than 16 MiB" |

### B4. Stop and timeout across sandbox instances (US4, FR-069, FR-071, SC-002)

```bash
$BS run <sleep-tree-id> & sleep 3       # program: sh -c 'trap "" TERM; sleep 600 & sleep 600'
$BS run <sleep-tree-id>; echo "exit=$?"         # exit=7 from a second sandbox instance (shared runtime folder, research R10)
$BS stop <sleep-tree-id>; wait $!; echo "exit=$?"   # stop exits 0; the run exits 4 within 10 s
pgrep -af "sleep 600" || echo "no leftover process"
$BS run <timeout-2s-id>; echo "exit=$?"          # exit=5 within about 7 s; no leftover sleep
```

### B5. Started by systemd (Runs When Closed groundwork, R14)

```bash
systemd-run --user --wait --collect \
  flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <emit-id> --trigger Schedule
ls ~/.var/app/io.github.Dodo_Tech_Hub.BazziteScheduler/.local/state/bazzite-scheduler/runs/<emit-id>/
systemctl --user show-environment | grep -E "WAYLAND_DISPLAY|DISPLAY"
```

Expected: the run succeeds with trigger `Schedule` in its record. Note whether `WAYLAND_DISPLAY` is present in the user manager environment on this image; record the result in research R14 for 004.

### B6. Speed (SC-008)

```bash
time $BS run <twenty-emit-id> >/dev/null
```

Expected: under 2 s wall time.

## Reporting

State the level reached: "tested" after part A; "run" for the host bridge, stop, and packaging only after part B passes. List any **[verify]** item from research that failed.
