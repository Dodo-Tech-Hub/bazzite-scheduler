# Implementation Plan: Folder Actions

**Branch**: `005-folder-actions` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-folder-actions/spec.md`

## Summary

Add the "Folder Action" workflow type: folder settings in the workflow file (part of 001's schema version 1), one systemd user path unit (`PathChanged=`) and one service per enabled Folder Action, a remembered list of seen names per workflow, and a folder trigger hook in the runner that waits for new items to settle, batches them into one run, remembers inputs and outputs, runs follow-up rounds, guards against loops, and treats missing folders and unmounted drives as "not available".

The approach reuses 004 and 001 unchanged where it fits: unit naming, 001's shared owned-file marker, atomic writes, 004's one `unit_sync.sync` function (reached through 001's `triggers.sync_all`), 001's one trigger-hook contract in `start_run`, Repair, run history, and failure notifications. The service is also wanted by `default.target`, so every login runs one check that catches items added while the machine was off. All new logic is in 004's GTK-free `triggers` package. Decisions and probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (001 R1).

**Primary Dependencies**: standard library only (`os.scandir`, `os.lstat`, `os.path.ismount`, `os.path.realpath`, `json`, `time`). Host tools: `systemctl` of systemd 262 **[probed]**, `/usr/bin/flatpak` (004 S3). No new dependency.

**Storage**: folder settings in the workflow file (`trigger.folder`, 001 schema version 1, [data-model.md](data-model.md)); unit files in `~/.config/systemd/user/` ([contracts/units.md](contracts/units.md)); remembered list in `$XDG_STATE_HOME/bazzite-scheduler/folders/<id>.json` ([contracts/folder-state.schema.json](contracts/folder-state.schema.json)); run records as in 001 (version 1 already has `loop_guard`).

**Testing**: pytest unit tests with a temporary folder tree and a fake clock for the diff, ignore rule, readiness loop, batching, give-up, loop guard, availability (fake `ismount`), reset rules, rendering, and sync with 004's fakes; Bazzite checks in [quickstart.md](quickstart.md) part B.

**Target Platform**: Bazzite desktop mode, KDE and GNOME images, x86_64, Flatpak on `org.gnome.Platform//51`; triggered runs also in Gaming Mode.

**Project Type**: desktop app; this feature adds engine logic and a header in 003's window.

**Performance Goals**: run starts within 15 s after a file finishes arriving (SC-002; design gives about 7 s with the default settle time, research F4); check of a 50,000-item folder under 5 s on the Steam Deck (SC-006); a 200-file copy in at most 3 runs (SC-004).

**Constraints**: no new Flatpak permission (FR-028, FR-029); only `host/bridge.py` starts processes; nothing in `triggers` imports `gi`; the folder path is the only user text in a unit besides 004's sanitized description, and it is validated and `%`-escaped (research F11); the app touches only owned units (004 S1).

**Scale/Scope**: a few Folder Actions per user; folders up to at least 50,000 top-level items; two unit files each.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass. No deviation needs Complexity Tracking.

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Same gates as 001 and 004. Host parts reach "run" only through quickstart part B on Bazzite; removable-drive and Gaming Mode rows need hardware and the report must say if they were not checked. |
| Keep It Simple | One `PathChanged=` unit and one service; systemd's "at most one active service" gives "no overlap" for free; settle, readiness, batching, and give-up are one poll loop in the already-running runner (no re-check timer, no inotify code); rename detection is the plain name diff; folder availability is a mount-point compare. Ponytail comments: folder tree walked every tick (F4), re-arm gap after the last check (F6), loop guard per minute only (F8). |
| Clear Structure | Folder rules in `triggers/folder.py`, the runner hook in `triggers/folder_run.py`, the state file in `storage/folder_state.py`, units in 004's `triggers/units.py`, header in `ui/folder_header.py`. Runner behavior plugs into 001's hook point; no `if trigger == Folder change` branch in `engine`. |
| Low-Effort UX | The folder choice is a button inside the header sentence (FR-002), using the file chooser portal; settle time and the hidden-files option sit in 004's "More options" expander in the same header; no new window or dialog. States use plain words ("Folder not available", "Paused: it kept triggering itself"). |
| Readable Code | Ignore rule is a tuple constant; state transitions are a table (data-model); the poll loop uses guard clauses. |
| Relevant Tests | Every rule of research F3 to F9 has a unit test; unit rendering has golden files; no real systemd or real drives in unit tests. |
| Security Baseline | No new permission, host, or dependency. The folder path in the unit is validated against a strict pattern and allowed roots and `%`-escaped (F11); `ExecStart` has no user data. Workflow outputs and file names are never put into a shell. |
| Immutable System and Flatpak | Units in the user's home; static permissions `--filesystem=home`, `/run/media`, `/var/mnt` (002, README) and 004's unit folder permission; no root. |
| Runs When Closed | The path unit and the login check run the headless runner with the window closed and after reboot (FR-018, FR-019). Every run and every refusal writes a run record; quiet ends (nothing new, folder not available) write one line to the system log. |
| Native and Familiar UI | libadwaita rows inside 003's type header (`Adw.ActionRow` with a folder button, `Adw.SpinRow`, `Adw.SwitchRow`); works at 1280x800. |
| Safe Automation | Imported Folder Actions stay off and untrusted and get no units (FR-026, 004); the review shows "Runs when files are added to <path>"; the loop guard stops self-triggering workflows (FR-016); failed runs are not retried (FR-014). |
| Open Local Data | Folder settings are plain JSON in the workflow file, part of 001's schema version 1 (owner decision: nothing released, so no migration); the state file is documented bookkeeping with its own schema version. |
| Testable Without a Desktop | `triggers` and `storage` parts import no GTK and run on macOS; host behavior is checked on Bazzite. |
| Design Reference, Not Copy | Own words and behavior; the header sentence is our own text. |

## Project Structure

### Documentation (this feature)

```text
specs/005-folder-actions/
├── plan.md                 # this file
├── research.md             # F1–F14 decisions and Bazzite probes
├── data-model.md           # trigger.folder, run-record reason loop_guard, units, folder state, user-visible states
├── quickstart.md           # part A engine tests, part B on Bazzite
├── contracts/
│   ├── trigger.schema.json       # pointer to 001's workflow schema (single source of truth)
│   ├── folder-state.schema.json  # remembered list file
│   ├── units.md                  # path unit and service templates, host commands, sync additions
│   └── folder-api.md             # Python API: folder rules, state store, runner hooks
└── tasks.md                # made by speckit-tasks
```

### Source Code (repository root)

```text
src/bazzite_scheduler/
├── triggers/
│   ├── __init__.py              # 001's plug-in points: + TRIGGER_HOOKS[Trigger.FOLDER_CHANGE] = FolderRunHooks, TYPE_RULES[folder_action]
│   ├── folder.py                # new: path rules, ignore rule, diff, signature, availability
│   ├── folder_run.py            # new: before_start / on_event / after_run (research F4, F6, F8)
│   ├── units.py                 # + render the path unit and Folder Action service
│   └── unit_sync.py             # (004) + folder desired set, reset and delete of folder state, path status codes
├── storage/
│   ├── folder_state.py          # new: folders/<id>.json load, save, reset, delete
│   ├── unit_files.py            # (004) + .path suffix and paths.target.wants/ in ownership
│   └── schemas/folder-state-v1.schema.json
└── ui/
    └── folder_header.py         # type header for Folder Action: sentence with folder button, switch, more options, state line

tests/
├── unit/triggers/               # folder rules, folder_run loop with fake clock, units golden files, sync
├── unit/storage/                # folder_state
└── fixtures/
    ├── units/                   # golden .path and Folder Action .service
    └── workflows/v1/            # Folder Action workflow fixtures
```

**Structure Decision**: same single package and dependency direction as 001 and 004. No new top-level package. `folder.py` and `folder_run.py` sit next to 004's `schedule.py` and `schedule_run.py`, one file per job.

### Folder change to run

```mermaid
sequenceDiagram
    participant S as systemd --user (host)
    participant C as cli (run --trigger "Folder change")
    participant H as FolderRunHooks
    participant L as engine.launch.start_run
    participant F as storage.folder_state
    S->>C: path unit fires (or login starts the service)
    loop rounds until a quiet end
        C->>L: start_run(id, hooks=H)
        L->>H: before_start(workflow)
        H->>F: load state (reset quietly if missing or stale)
        H->>H: poll every 1 s: available? new names? signatures settled?
        alt nothing new, not available, or workflow changed
            H-->>L: Quiet
            L-->>C: exit 0, end of loop
        else loop guard
            H->>H: store.update_fields(enabled=false), sync_all(only=id)
            H-->>L: Skip("loop_guard")
        else batch ready
            H->>F: append run time
            H-->>L: RunWith(items)
            L->>L: 001 lock, run, record (events -> H.on_event)
        end
        L->>H: after_run(outcome)
        H->>F: remember inputs and in-folder outputs
        H-->>C: another round? (false after any skip)
    end
    C-->>S: exit code of the last round
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** are checked first in quickstart part B1, because they need real units or drives: no replay of changes made while the service ran (F1, F6), the re-arm gap (F6), mount behavior inside the Flatpak and the implicit mount dependency of path units (F7), a fixed `/var/mnt` remount (F7), a folder path with spaces and `%` (F11), non-UTF-8 names (F3), and `/run/media/<user>` access (F12).

## Phase 1: Design

- [data-model.md](data-model.md): `trigger.folder` (001 schema version 1), run-record reason `loop_guard`, units, folder state, user-visible states.
- [contracts/](contracts/): trigger schema pointer, state file schema, unit templates and host commands, Python API.
- [quickstart.md](quickstart.md): part A engine tests, part B Bazzite checks.

### UI parts (inside 003's window, no new window)

- **Folder header** (FR-002, FR-003, in 003's type header slot): the sentence "Folder Action receives files and folders added to [folder]" where [folder] is a button with the folder name (full path in tooltip and accessible name) that opens the file chooser portal in folder mode; 004's switch row "Watch this folder"; a state line (data-model states); 004's "More options" expander with "Wait until files stop changing" (`Adw.SpinRow`, 1 to 300 seconds), "Include hidden and temporary files" (`Adw.SwitchRow`), and 004's notify switch. The switch is insensitive with the reason in place while there is no valid, available folder (FR-003, US7.3).
- **Workflow list, History, Repair**: 004's parts, with the folder states and the `path_*` problem codes.
- **Review** (FR-026): the trigger line "Runs when files are added to <path>" from `review_line`.

### Changes needed in 001

Status after reconciliation (2026-12-04): all applied in 001, merged into one trigger-hook contract with 004's and 006's proposals (001 research R20). These add to 004's proposed 001 changes (trigger-hook point, CLI hook lookup, schema v2, run-record v2, import resets `enabled`, per-type checkers, `systemd_user_unit_dir`, architecture test) and assume they are applied. They must be applied to 001's documents and code before or with 005's tasks.

1. **Hooks may supply the run's input items**: `start_run` accepts a `RunWith(items)` decision from `before_start` and uses those items instead of the caller's `items` (research F4). Update `contracts/runner-events.md` and the run-flow diagram. **Applied in 001** (see contracts/runner-events.md "Trigger hooks", `RunWith`).
2. **Hooks see runner events**: `start_run` calls `hooks.on_event(event)` like an observer, after the caller's observers (research F6, FR-015). Default no-op. **Applied in 001** (see contracts/runner-events.md "Trigger hooks", `on_event`).
3. **`after_run` always runs and can ask for another round**: `after_run` is called for every outcome produced after `before_start` (including `Skip`), and returns `bool`; `RunOutcome` gets `again: bool` from it. The CLI repeats `start_run` with the same hooks object while `again` is true and exits with the last round's code (research F6). Document in `contracts/cli.md`. **Applied in 001** (see contracts/runner-events.md `RunOutcome.again`, contracts/cli.md run rules); not called for `Quiet`.
4. **CLI hook lookup by factory**: `run --trigger <name>` calls `TRIGGER_HOOKS[trigger]()` to get a fresh hooks object per process (the folder hooks keep the batch in memory). **Applied in 001** (see contracts/cli.md run rules, research R20).
5. **Workflow schema v3** with `trigger.folder` ([contracts/trigger.schema.json](contracts/trigger.schema.json)), `workflow-v3.schema.json`, `migrations.STEPS[2]`, fixtures (data-model). 001's `data-model.md` `trigger` row should point to 004 and 005. **Applied in 001** in schema version 1 instead (owner decision; see 001 contracts/workflow.schema.json `$defs/folder`).
6. **Run-record schema v3**: reason enum adds `loop_guard` (result `skipped`); readers accept v1 to v3. 001's `data-model.md` Reason row should name it. **Applied in 001** in run-record schema version 1 (see 001 contracts/run-record.schema.json).
7. **Engine check issues** `missing_folder` and `bad_folder`, through 004's per-type checker dict. **Applied in 001** as `TYPE_RULES[folder_action].check` (see data-model Issue, research R20).
8. **Review summary trigger line** for `folder_action` comes from `triggers.folder.review_line` (passed in like the checkers). **Applied in 001** as `TYPE_RULES[folder_action].review_line` (see contracts/runner-events.md, research R20).

### Changes needed in 004

Status after reconciliation (2026-12-04): all applied in 004's plan and contracts (items 1 to 3 through 001's one `TriggerHooks` contract).

1. **`StartDecision.RunWith(items: ItemList)`** in [schedules-api.md](../004-scheduled-workflows/contracts/schedules-api.md); the Schedule hooks keep using `RUN` and `WAIT_AND_RUN`. **Applied** (004 contracts/schedules-api.md: `StartDecision` is 001's, which has `RunWith`).
2. **`TriggerHooks` protocol**: add `on_event(event) -> None` (Schedule: no-op) and change `after_run(...) -> None` to `-> bool` (Schedule: always `False`); state that `after_run` is called for Skip outcomes too. **Applied** (004 contracts/schedules-api.md `ScheduleRunHooks`; 001 runner-events.md).
3. **`TRIGGER_HOOKS` values are factories** (`Trigger.SCHEDULE: ScheduleRunHooks`), and the table in `triggers/__init__.py` gains `Trigger.FOLDER_CHANGE`. **Applied** (004 contracts/schedules-api.md, plan structure `triggers/__init__.py`).
4. **Units and ownership** ([units.md](../004-scheduled-workflows/contracts/units.md)): suffix pattern `(service|timer|path)`, owned symlinks also in `paths.target.wants/`, manual-removal globs include `*.path` ([contracts/units.md](contracts/units.md)). **Applied** (004 contracts/units.md names, ownership, manual removal).
5. **`sync` and `status`**: desired set includes Folder Action units; calls `folder_state.reset` and deletes `folders/<id>.json` as in [contracts/units.md](contracts/units.md); problem codes `path_missing`, `path_not_active`; Repair does `reset-failed` before re-enabling a failed path unit; an unavailable folder is not a problem. `schedules status|sync|remove-all` cover Folder Actions too (names stay; help text says "schedules and folder watches"). **Applied** (004 contracts/schedules-api.md "Units and sync", contracts/cli.md problem codes and help text).
6. **Remove all** also turns off every Folder Action's switch. **Applied** (004 contracts/cli.md `remove-all`, research S12; through `update_fields`).
7. **Notifications** (`send_run_failed`, research S15): a skipped record with reason `loop_guard` is notified, body "Paused: it kept triggering itself."; other skipped records still send nothing. **Applied** (004 contracts/schedules-api.md "Failure notifications").
8. **Delete flow** in "Who calls what": the folder state file is removed by `sync(only=id)`; no extra call. **Applied** (004 contracts/schedules-api.md "Who calls what").

### Needs from 003 (not 001 or 004)

- The type header slot hosts `ui/folder_header.py` for Folder Action; the new-workflow picker shows Folder Action in milestone 2 builds (FR-001).
- The editor reloads a workflow whose file changed on disk while open, so a loop-guard pause by the runner is not undone by autosave (risk in research F8; 001 R9 has last-writer-wins). **Applied**: the loop guard writes with `WorkflowStore.update_fields`, and the editor merges `trigger.enabled` and `trust` written elsewhere before each autosave (001 research R21, 003 research R10).

### Spec notes for the owner

- **FR-016 wording**: "triggered" is implemented as "a run with new items started by the folder trigger"; starts that find nothing new do not count (research F8). **Applied** in spec FR-016 and Clarifications (owner decision, 2026-12-04).
- **Hidden items** added alone do not start a check (systemd ignores dot files); with "Include hidden and temporary files" on they are processed at the next other change or login (research F1).
- **Fixed mount points** (fstab under `/var/mnt`) remounted during a session are picked up at the next login (research F7).

## Complexity Tracking

No constitution deviation.
