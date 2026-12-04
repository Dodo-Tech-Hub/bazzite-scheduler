# Implementation Plan: Workflow Core

**Branch**: `001-workflow-core` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-workflow-core/spec.md`

## Summary

Build the GUI-free engine of Bazzite Scheduler: the workflow model and its versioned JSON file format, the action contract and registry, typed item passing with converters, variables, a supervised sequential runner with stop, timeout, pause, step, and events, run records with retention and crash recovery, the headless `bazzite-scheduler` command (`run`, `stop`, `list`), untrusted-workflow review, and the single host bridge that runs host commands through `flatpak-spawn --host`.

The engine is plain Python 3.14 with the standard library only, so it is tested on macOS and in the Bazzite distrobox without a display. It ships in a Flatpak on the GNOME 51 runtime. This plan also fixes the package layout, tooling, and packaging that 002 to 006 extend. Decisions and probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (the version in `org.gnome.Platform//51`, R1).

**Primary Dependencies**: Python standard library only for the engine. PyGObject, GTK 4.24, and libadwaita 1.10 from the GNOME 51 runtime, used by 003's `ui` package only. No third-party runtime package (R3).

**Storage**: JSON files in XDG folders: workflows in `$XDG_DATA_HOME/bazzite-scheduler/workflows/`, run records in `$XDG_STATE_HOME/bazzite-scheduler/runs/<workflow-id>/`, active-run locks in the app's runtime folder (R10). Files 0600, folders 0700, atomic replace (R9).

**Testing**: pytest (unit and integration), Ruff (lint and format), mypy `--strict` (R4, R5). Real host processes are used in integration tests outside Flatpak; the sandbox path is checked on Bazzite (quickstart).

**Target Platform**: Bazzite desktop mode (KDE Plasma and GNOME images), x86_64, as a Flatpak (`io.github.Dodo_Tech_Hub.BazziteScheduler`) on `org.gnome.Platform//51`. Development and engine tests also run on macOS.

**Project Type**: desktop app; this feature is its library plus command-line part.

**Performance Goals**: a workflow of 20 trivial actions finishes within 2 s of starting the command on Bazzite (SC-008); stop and timeout reach their final result within 10 s (SC-002).

**Constraints**: engine never imports GTK or `gi` (constitution, Testable Without a Desktop); import rules of research R23 (one list for all features); only `host/bridge.py` starts processes; no shell string is ever built from user values; host output capped at 16 MiB per stream; no network use.

**Scale/Scope**: tens of workflows per user, up to 100 run records per workflow, workflows of up to a few hundred actions.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass, with one recorded deviation (Complexity Tracking).

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Merge gate: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` all clean. Reports state the level reached; host parts reach "run" only on Bazzite (quickstart part B). |
| Keep It Simple | Standard library only; no plugin system (a list of definitions builds a dict); no ORM, no async framework, no D-Bus client. Shortcuts carry `ponytail:` comments (R9, R10, R12, R13). |
| Clear Structure | Six sub-packages, one responsibility each (R6); `triggers` holds only the plug-in points 004 to 006 fill (R20). Action contract in `engine`, definitions in `actions`, processes only in `host`, files only in `storage`, argument parsing only in `cli`. New actions are new definitions added to one list (FR-020); the runner gets no per-action branches. An architecture test enforces the import rules. |
| Low-Effort UX | No UI in this feature. CLI follows clig.dev: one-line errors, prompt only on a terminal, `--json` for scripts ([contracts/cli.md](contracts/cli.md)). |
| Readable Code | Ruff format and lint (PEP 8). Guard clauses and lookup tables (kind matching is a table, exit codes a dict). |
| Relevant Tests | Unit tests for every engine rule (kinds, variables, checks, migration, redaction, runner states); integration tests for the CLI and host bridge with real processes; no external services. One fixture per schema version. |
| Security Baseline | No secrets in the repo; secrets in workflow files only, 0600, masked in logs, records, events, verbose and JSON output, blanked on export (FR-032, FR-058, FR-068); all workflow files validated against a strict schema (unknown fields refused); no network host added; no new dependency; `uv.lock` committed. |
| Immutable System and Flatpak | Flatpak only, no root. This feature adds exactly one permission, `--talk-name=org.freedesktop.Flatpak`, listed in the spec. Only `host/bridge.py` calls `flatpak-spawn --host`. |
| Runs When Closed | The headless runner and `stop` are the entry points 004 to 006 call from systemd units and desktop entries. Every run, including skipped, refused, and unloadable ones, writes a run record. |
| Native and Familiar UI | Not affected (no UI). The events and control API are shaped for 003's Automator-style log and step controls. |
| Safe Automation | Import never runs or creates triggers; untrusted workflows need a confirmed review; host commands get argument arrays and `--env` values, and the only shell text is a constant prologue with no user data (R13); every run has a timeout and can be stopped across processes; secrets never logged. |
| Open Local Data | XDG locations, JSON with `schema_version`, schemas shipped and documented, migration steps with fixtures, backups before the first migrated save. No telemetry. |
| Testable Without a Desktop | Engine imports no GTK; whole engine suite runs headless on macOS and Linux (SC-007). Host behavior inside the sandbox checked on Bazzite. |
| Design Reference, Not Copy | No Apple names, code, or text; own vocabulary from `specs/README.md`. |

## Project Structure

### Documentation (this feature)

```text
specs/001-workflow-core/
├── plan.md              # this file
├── research.md          # decisions, probes, rejected alternatives
├── data-model.md        # entities, fields, rules, states
├── quickstart.md        # end-to-end validation on macOS and Bazzite
├── contracts/
│   ├── workflow.schema.json      # workflow file, schema_version 1
│   ├── run-record.schema.json    # run record file, schema_version 1
│   ├── cli.md                    # bazzite-scheduler commands, flags, exit codes, output
│   ├── action-definition.md      # contract for action authors (002)
│   ├── runner-events.md          # run API, control, events (003), trigger hooks (004 to 006)
│   ├── host-bridge.md            # host command API (002, 004, 005, 006)
│   └── storage.md                # store, paths, atomic writes, owned files (003 to 006)
└── tasks.md             # made by speckit-tasks
```

### Source Code (repository root)

```text
pyproject.toml                       # package, entry point, pytest/ruff/mypy config
uv.lock                              # locked dev dependencies (committed)
.python-version                      # 3.14
io.github.Dodo_Tech_Hub.BazziteScheduler.yml   # Flatpak manifest (GNOME 51)
src/bazzite_scheduler/
├── __init__.py                      # __version__
├── __main__.py                      # python -m bazzite_scheduler
├── engine/
│   ├── model.py                     # Workflow, Action, Variable, ItemList, Kind, enums
│   ├── contract.py                  # ActionDefinition, SettingField, FieldType, Touch, RunContext, ActionError
│   ├── registry.py                  # Registry: build, validate, lookup, auto settings, settings upgrades
│   ├── kinds.py                     # kind matching table and converters
│   ├── variables.py                 # ${name} substitution, built-ins, BS_VAR_ environment
│   ├── checks.py                    # validation issues (FR-009)
│   ├── review.py                    # review summary (FR-055)
│   ├── redact.py                    # secret masking
│   ├── events.py                    # event dataclasses (FR-040)
│   ├── questions.py                 # (002) Question, Answer, DialogAnswerer
│   ├── notifications.py             # (002) Notification type, command() for the hidden notify command (R22)
│   ├── runner.py                    # Runner, RunControl, supervision, timeout, pause, step, RepeatRun, nested runs
│   ├── hooks.py                     # TriggerHooks, StartDecision, TypeRules (R20)
│   └── launch.py                    # start_run, stop_run: load, check, trust, hooks, lock, record, run
├── actions/
│   ├── __init__.py                  # DEFINITIONS list -> load_registry()
│   └── testing.py                   # Emit Text, Run Test Command (hidden unless BAZZITE_SCHEDULER_TEST_ACTIONS=1)
├── host/
│   └── bridge.py                    # the only module that starts processes
├── storage/
│   ├── paths.py                     # XDG data, state, runtime folders
│   ├── atomic.py                    # atomic 0600 writes, 0700 folders
│   ├── schema.py                    # JSON Schema subset validator
│   ├── schemas/                     # workflow-v1.schema.json, run-record-v1.schema.json (canonical copies of contracts/)
│   ├── migrations.py                # CURRENT_VERSION, STEPS
│   ├── workflows.py                 # WorkflowStore: load, save, update_fields, list, delete, import, export, trust
│   ├── runs.py                      # RunRecordStore: create, finish, list, retention, interrupted
│   ├── owned_files.py               # marker and ownership rule for files outside the app's data (R24)
│   └── active.py                    # active-run locks and stop requests
├── triggers/
│   └── __init__.py                  # TRIGGER_HOOKS, TYPE_RULES, sync_all, SyncReport, SyncProblem: empty plug-in points (R20)
└── cli/
    ├── main.py                      # argparse, subcommands (run, stop, list; hidden ask, notify), hook lookup, exit codes
    └── output.py                    # plain, verbose, and JSON printers (an event observer)

tests/
├── unit/                            # engine, storage, registry, redaction, architecture import rules
├── integration/                     # CLI end to end (subprocess), host bridge with real processes
└── fixtures/
    └── workflows/
        ├── v1/                      # valid files of every schema version (SC-003); v1 includes every trigger object
        └── invalid/                 # broken JSON, unknown field, newer version, bad id
```

Later features add, without moving anything: `ui/` (002's `ask.py`, 003's window, `notifications.py`, 006's `desktop_run.py`; the only package that imports `gi`), action modules in `actions/` such as `files.py` and `text.py` (002), and modules in `triggers/` for systemd timer and path units (004, 005) and desktop entries (006); trigger code is engine logic and must not import GTK. `__main__.py` dispatches no command to `ui.app.main()` (003).

**Structure Decision**: single Python package under `src/` (src layout, so tests import the installed package, not the working tree). Module dependencies point one way:

```mermaid
flowchart LR
    cli --> launch[engine.launch]
    cli -. "TRIGGER_HOOKS, TYPE_RULES" .-> triggers
    cli -. "lazy: ask, notify, desktop runs" .-> ui
    ui["ui (002, 003, 006)"] --> launch
    ui --> triggers
    triggers --> host
    triggers --> storage
    launch --> runner[engine.runner]
    launch --> storage
    launch --> actions
    actions --> contract[engine.contract]
    runner --> contract
    runner --> core["engine.model, kinds, variables, checks, redact, events"]
    runner --> host[host.bridge]
    storage --> core
```

### Run flow (command line)

```mermaid
sequenceDiagram
    participant U as User or systemd unit
    participant C as cli.main
    participant L as engine.launch
    participant S as storage
    participant R as engine.runner
    participant H as host.bridge
    U->>C: bazzite-scheduler run <id> -i ... -D ...
    C->>L: start_run(ref, options, observer, hooks, types)
    L->>S: load workflow (validate, migrate), check
    alt untrusted and not confirmed
        L->>S: record failed "needs review"
        L-->>C: exit 6
    else hooks.before_start is Quiet, Skip, or Fail
        L->>S: no record (Quiet), or record skipped or failed with the hook's reason
        L-->>C: exit 0, 7, or 1
    else
        L->>S: create run record (started)
        L->>S: take workflow lock (0.5 s retry, or wait for WAIT_AND_RUN)
        alt lock held by another run
            L->>S: finish record skipped "Already running"
            L-->>C: result skipped (exit 7)
        else
            L->>S: finalize interrupted records
            L->>R: run(workflow, items, variables, control)
            R->>H: host commands of actions
            R-->>C: events (printed with -v)
            R-->>L: run result
            L->>S: finish record, apply retention, release lock
            L-->>C: result, final items
        end
    end
    opt hooks
        L->>L: hooks.after_run(outcome) sets outcome.again (CLI repeats while true)
    end
    C-->>U: stdout items or JSON, exit code
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items still marked **[verify]** are checked by quickstart part B on Bazzite: `pip` in the GNOME 51 Sdk and sharing of `$XDG_RUNTIME_DIR/app/<app-id>` between instances. `WAYLAND_DISPLAY` in systemd-started runs is probed on the GNOME image; the KDE image needs a KDE machine (R14). Reconciliation of 002 to 006 with this plan: research R19 to R25.

## Phase 1: Design

- [data-model.md](data-model.md): entities, fields, validation, run states.
- [contracts/](contracts/): file schemas, command line, action contract, runner events and trigger hooks, host bridge, storage API.
- [quickstart.md](quickstart.md): validation on macOS (engine) and on Bazzite (sandbox and host).

### Decisions that 002 to 006 inherit

- Add an action: write one `ActionDefinition` in a module under `actions/` and add it to `actions.DEFINITIONS` ([contracts/action-definition.md](contracts/action-definition.md)).
- Run code on the host: `ctx.run_host(...)` from an action, or `host.bridge.run(...)` from non-action engine code such as 004's `systemctl --user` calls ([contracts/host-bridge.md](contracts/host-bridge.md)). Run a runtime program inside the app: the same calls with `in_app=True` (R19).
- Show a notification: `ui.notifications` from `ui` code; the hidden `bazzite-scheduler notify` command in the app from code without `gi` (R22). Buttons use `app.show-run` and `app.stop-run`.
- Add trigger behavior: a `TriggerHooks` factory in `triggers.TRIGGER_HOOKS`, a `TypeRules` entry in `triggers.TYPE_RULES`, and a family `sync` called from `triggers.sync_all` (R20). Files outside the app's data carry the marker of `storage/owned_files.py` (R24).
- Write `trust` or `trigger.enabled` from outside the editor: `WorkflowStore.update_fields` only (R21).
- Start or stop a run from the editor: `engine.launch.start_run` in a worker thread with an observer; `engine.launch.stop_run(workflow_id)` for runs in other processes ([contracts/runner-events.md](contracts/runner-events.md)).
- Start a run from a systemd unit or desktop entry: `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <id> --trigger "<name>" [-- <paths>]` ([contracts/cli.md](contracts/cli.md)).
- Workflow file format: schema version 1 already holds every trigger field of 004 to 006 and the action `title` (owner decision; R8). After the first release, a change is a new schema version, schema file, migration step, and fixture.
- Add Flatpak permissions: append to `finish-args` in the manifest and list them in the feature spec.

## Changes from 002 to 006 (applied)

Every "Changes needed in 001" item of 002 (C1 to C11), 003 (1 to 8), 004 (1 to 9), 005 (1 to 8), and 006 (1 to 7) is applied in this plan, [data-model.md](data-model.md), and the contracts; no item was rejected. Overlapping proposals were merged into one mechanism each (research R19 to R24): one trigger-hook protocol and plug-in points (R20), one rule for fields written outside the editor (R21), one notification path (R22), one list of import rules (R23), one owned-file marker (R24). All schema additions are in version 1 (R8).

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| The two test actions ship in the package (hidden behind `BAZZITE_SCHEDULER_TEST_ACTIONS=1`), while the spec says they are "not part of the shipped action library". Status: approved provisionally by the owner on 2026-12-04, pending owner approval. | The host bridge reaches the "run" level only inside the real Flatpak on Bazzite, and before 002 there is no other action that calls the host. They are never listed for users. | A test-only module under `tests/` cannot be reached from the Flatpak build; a second test manifest doubles the packaging to maintain. Remove the gate and the module once 002's Run Shell Script covers the same checks, if the owner prefers. |
