# Implementation Plan: Scheduled Workflows

**Branch**: `004-scheduled-workflows` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-scheduled-workflows/spec.md`

## Summary

Add the "Scheduled" workflow type: schedule settings in the workflow file (part of 001's schema version 1), one systemd user timer and service per Scheduled workflow generated from that file, a runner-side check for missed, overlapping, battery, and once-per-boot starts, the schedule header in the editor, next run and last result in the workflow list, run history, failure notifications, and Repair and Remove all.

The approach follows 001's architecture unchanged: the workflow file is the source of truth; the units are derived text written by the app through `--filesystem=xdg-config/systemd/user:create`; every `systemctl --user` and `systemd-analyze` call goes through 001's host bridge; timers start the headless runner with `run <id> --trigger Schedule`; all trigger logic is in the GTK-free `triggers` package that 001 creates with its plug-in points (001 research R20). systemd does the timing, missed-run tracking, random delay, and time zones. Decisions and probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (001 R1).

**Primary Dependencies**: standard library only for `triggers` (001 R3); `zoneinfo` for the daylight-saving note. No `gi` in this feature's engine code: failure notifications go through 001's one notification path, the hidden `bazzite-scheduler notify` command run in the app (001 research R22); `gi` only in 003's `ui`. Host tools: `systemctl` and `systemd-analyze` of systemd 262, `/usr/bin/flatpak` 1.18.4 **[probed]**.

**Storage**: schedule settings in the workflow file (`trigger`, 001 schema version 1, [data-model.md](data-model.md)); unit files in `~/.config/systemd/user/` ([contracts/units.md](contracts/units.md)); runner bookkeeping in `$XDG_STATE_HOME/bazzite-scheduler/schedules/<id>.json`; run records as in 001 (version 1 already has `on_battery`).

**Testing**: pytest unit tests for mapping, rendering, parsing, checks, hooks, battery, sync with fakes; probed systemd output saved as fixtures; Bazzite checks in [quickstart.md](quickstart.md) part B.

**Target Platform**: Bazzite desktop mode, KDE and GNOME images, x86_64, Flatpak on `org.gnome.Platform//51`; scheduled runs also in Gaming Mode.

**Project Type**: desktop app; this feature adds engine logic, CLI subcommands, and UI parts in 003's window.

**Performance Goals**: header preview within 0.5 s of the last keystroke (300 ms debounce plus one `systemd-analyze` call); Schedule start check adds at most one host call (about 0.1 s) before the run; app-start status check under 1 s for 50 workflows (three host calls in total).

**Constraints**: no new Flatpak permission (FR-047); only `host/bridge.py` starts processes; unit files contain no user text except a sanitized description; nothing in `triggers` imports `gi`; the app touches only owned units (research S1).

**Scale/Scope**: tens of Scheduled workflows per user; two unit files each.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass. No deviation needs Complexity Tracking.

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Same gates as 001 (`pytest`, `ruff check`, `ruff format --check`, `mypy`). Host parts reach "run" only through quickstart part B on Bazzite; Gaming Mode cannot be checked on the current test machine and the report must say so. |
| Keep It Simple | systemd does timing, catch-up, random delay, time zones, and the "Run after the current one" queue natively (research S10). No extra units, no transient units, no hash files, no D-Bus client. One `sync` function serves save, Repair, delete, type change, and Remove all (S12), reached through 001's `triggers.sync_all`. Ponytail comments: S16 (two clock-format sources), one skipped record per overlapped run (S10). |
| Clear Structure | New `triggers` package (reserved by 001's plan) for trigger logic; files only in `storage`; processes only in `host`; notifications through 001's one path (`ui/notifications.py` via the hidden `notify` command); UI in 003's `ui`. Runner behavior is added through 001's one trigger-hook contract (001 research R20), not through `if trigger == Schedule` branches. 005 plugs its own hooks and units into the same points. |
| Low-Effort UX | The schedule editor is the type header expanding in place, no new window (FR-012). Kinds (9) in a dropdown; If still running (2) inline; random delay (6) dropdown; history is a tab in 003's bottom pane; Repair is one banner button; the only new dialog is the destructive "Remove all schedules" confirmation. Plain words; systemd terms only in the "Managed by systemd" section. |
| Readable Code | Kind mapping and the start decision are lookup tables and guard clauses (research S2, S10). |
| Relevant Tests | Every rule in research has a unit test with fakes at the host-bridge and file boundaries; parsers are tested against real probed output; no real systemd in unit tests. |
| Security Baseline | No new permission, network host, or dependency. Unit content is built only from validated IDs, numbers, a pattern-checked expression, and a sanitized name; no shell anywhere in a unit (S3). Notifications carry no run text (FR-029). |
| Immutable System and Flatpak | Units live in the user's home; `ExecStart` uses `/usr/bin/flatpak` from the image; no root, no layering; permissions used are the README's `xdg-config/systemd/user:create` and 001's `org.freedesktop.Flatpak` talk name. |
| Runs When Closed | Timers and the At login service run the headless runner with the window closed, after reboot, and in any session of the user (FR-042). Every run, skip, and refusal writes a run record; only "nothing scheduled" quiet ends (paused, already ran this boot, missed with catch-up off) write none, and they log one line to the system log. |
| Native and Familiar UI | libadwaita rows in the header (`Adw.SwitchRow`, `Adw.ComboRow`, `Adw.ExpanderRow`), `Adw.Banner` for Repair; works at 1280x800 inside 003's type header. |
| Safe Automation | Import forces the switch off and creates no unit (FR-036); untrusted workflows never get units, and the runner refuses them (FR-037, 001). Stops use 001's `stop` (FR-048). |
| Open Local Data | Schedule settings are plain JSON in the workflow file, part of 001's schema version 1 (owner decision: nothing released, so no migration); the state file is optional bookkeeping. |
| Testable Without a Desktop | `triggers` imports no GTK and runs its tests on macOS; host behavior is checked on Bazzite. |
| Design Reference, Not Copy | No Apple names or text; schedule kinds and words are our own. |

## Project Structure

### Documentation (this feature)

```text
specs/004-scheduled-workflows/
├── plan.md               # this file
├── research.md           # S1–S17 decisions and Bazzite probes
├── data-model.md         # trigger settings, run-record reasons, units, state file
├── quickstart.md         # part A engine tests, part B on Bazzite
├── contracts/
│   ├── trigger.schema.json   # pointer to 001's workflow schema (single source of truth)
│   ├── units.md              # unit templates, ownership, host commands, sync order
│   ├── cli.md                # run --trigger Schedule behavior, schedules status|sync|remove-all
│   └── schedules-api.md      # Python API for 003, the CLI, and 005
└── tasks.md              # made by speckit-tasks
```

### Source Code (repository root)

```text
src/bazzite_scheduler/
├── triggers/                       # new (reserved by 001 plan); no gi
│   ├── __init__.py                 # 001's plug-in points: + TRIGGER_HOOKS[SCHEDULE], TYPE_RULES[scheduled], unit_sync.sync in sync_all
│   ├── schedule.py                 # Schedule model, check, calendar mapping, summary, DST note
│   ├── systemd.py                  # systemctl / systemd-analyze calls via host.bridge + parsers
│   ├── units.py                    # names, render (005 adds path units here); marker from 001 storage/owned_files.py
│   ├── unit_sync.py                # status, sync, remove_all (timers and 005's path units)
│   ├── schedule_run.py             # ScheduleRunHooks: before_start / on_event / after_run (research S10)
│   ├── failure_notice.py           # send_run_failed: builds the notification, runs `bazzite-scheduler notify` in the app (shared with 005)
│   └── power.py                    # on_battery() from /sys/class/power_supply
├── storage/
│   ├── unit_files.py               # list, read, write, delete owned unit files and symlinks (001 owned_files rule)
│   └── schedule_state.py           # schedules/<id>.json
├── cli/main.py                     # + `schedules` subcommands; trigger -> hooks lookup
└── ui/                             # 003's package
    ├── schedule_header.py          # type header content for Scheduled (switch, kind, fields, summary, next runs, more options, diagnostics)
    ├── run_history.py              # History tab in the bottom pane
    └── schedule_repair.py          # banner and app-menu actions (Repair, Remove all)

tests/
├── unit/triggers/                  # schedule, units, systemd parsers, sync, hooks, power
├── unit/storage/                   # unit_files, schedule_state
└── fixtures/
    ├── systemd/                    # probed systemd-analyze and list-timers outputs
    ├── units/                      # golden unit files per kind
    ├── power_supply/               # fake sysfs trees
    └── workflows/v1/               # Scheduled workflow fixtures
```

**Structure Decision**: same single package and dependency direction as 001. `triggers` depends on `engine`, `storage`, and `host`; `cli` and `ui` depend on `triggers`; nothing in `engine` depends on `triggers` (the hooks are passed in). There is no `portal` package (dropped at reconciliation, 001 research R22): failure notifications run 001's hidden `notify` command in the app.

```mermaid
flowchart LR
    cli --> triggers
    ui["ui (003)"] --> triggers
    cli --> launch[engine.launch]
    ui --> launch
    triggers --> host[host.bridge]
    triggers --> storage
    triggers --> model[engine.model]
    launch -. "hooks passed in" .-> triggers
```

### Save to timer to run

```mermaid
sequenceDiagram
    actor U as User
    participant E as Editor header (003/004)
    participant T as triggers
    participant H as host.bridge
    participant S as systemd --user (host)
    participant R as runner (run --trigger Schedule)
    U->>E: pick "Every day at 08:00"
    E->>T: check + analyze_calendar (preview 3 times)
    T->>H: systemd-analyze calendar --iterations=3
    E->>E: autosave workflow file (003)
    E->>T: sync_all(all, only=id)
    T->>T: write .timer/.service (owned, 0600)
    T->>H: daemon-reload, enable --now timer
    T->>H: list-timers → "Next run: tomorrow at 08:00"
    S->>R: 08:00 start service (flatpak run … run <id> --trigger Schedule)
    R->>T: hooks.before_start (on time? overlap? battery? boot?)
    R->>R: 001 lock, run, record
    R->>T: hooks.after_run (state, failure notification via notify command)
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** are checked first in quickstart part B1, because they cannot be probed without creating units: systemd firing once after a long run (S10, the design depends on it), `clean --what=state` on timers (S8), service tracking and stop with Flatpak's scope (S3), the `next` value of an elapsed Once timer (S5), timer re-arm after a time zone change (S13), and Gaming Mode (S14, needs a deck image).

## Phase 1: Design

- [data-model.md](data-model.md): trigger settings and Schedule (in 001's workflow schema version 1), run-record reason `on_battery`, unit set, schedule state file, user-visible states, summaries.
- [contracts/](contracts/): trigger schema pointer, unit templates and host commands, CLI additions, Python API.
- [quickstart.md](quickstart.md): part A engine tests, part B Bazzite checks.

### UI parts (inside 003's window, no new window)

- **Schedule header** (FR-011 to FR-015, in 003's type header slot; 003's "Edit Schedule" button expands it in place): `Adw.SwitchRow` "Run on schedule"; `Adw.ComboRow` kind; the kind's fields (time entry, date picker in a popover, weekday toggle buttons, interval and day dropdowns, delay spin button, expression entry with validity line); summary line; next 3 runs (5 for Advanced); `Adw.ExpanderRow` "More options" with catch-up switch, random delay dropdown, If still running inline choice, plugged-in switch, notify switch, and "Managed by systemd" diagnostics with "Copy diagnostics". Autosave rules: research S17.
- **Workflow list** (FR-024): summary, next run or state word, last run time and result, from `sync.status` plus 001 run records. A switch in each Scheduled row's menu pauses or resumes (FR-022).
- **History** (FR-026, FR-027): a "History" tab next to 003's Log and Variables tabs; rows newest first with start time, trigger, duration, result; activating a row selects that run in the Log tab.
- **Repair** (FR-038 to FR-040): `Adw.Banner` "Some schedules need repair" with "Repair Schedules" in the start view; app menu items "Repair Schedules" and "Remove All Schedules" (confirmation dialog, destructive).
- **Already running** (FR-019): when 003's Run gets exit 7 or `active_run` is set, a toast "This workflow is already running" with a Stop button that calls 001 `stop_run`.

### Changes needed in 001

None of these redesign 001; they are the extension points 001's plan anticipated (R8, "Decisions that 002 to 006 inherit"). They must be applied to 001's documents and code before or with 004's tasks. Status after reconciliation (2026-12-04): all applied in 001, merged with 005's and 006's proposals where they overlapped (001 research R19 to R24).

1. **Trigger-hook extension point in `engine.launch.start_run`**: new keyword `hooks: TriggerHooks | None = None`, where `TriggerHooks` has `before_start(workflow, now) -> StartDecision` and `after_run(workflow, outcome) -> None` ([contracts/schedules-api.md](contracts/schedules-api.md)). Order: load and validate, trust check (001 as today), `before_start`, then the lock. `Skip(reason, message)` writes a skipped record with that reason; `Quiet(message)` writes no record and returns exit 0 with the message on stderr; `WAIT_AND_RUN` takes the workflow lock with a blocking `flock` bounded by the workflow timeout plus 15 s. Update `contracts/runner-events.md`, the run-flow diagram in `plan.md`, and `data-model.md` (Run state "Checking"). **Applied in 001, merged** with 005's `RunWith`, `on_event`, `after_run -> bool`, factories and 006's input check into one `TriggerHooks` protocol (see 001 contracts/runner-events.md "Trigger hooks", research R20).
2. **CLI**: `run --trigger <name>` passes `triggers.TRIGGER_HOOKS.get(trigger)` to `start_run`; add the `schedules` command group ([contracts/cli.md](contracts/cli.md)). Exit codes are unchanged; `cli.md` gets the rule that a quiet end and a trigger skip other than `already_running` exit 0. **Applied in 001** (see contracts/cli.md run rules and "Other command groups").
3. **Workflow schema v2**: `trigger` gets `enabled`, `notify_on_failure`, `schedule` (this feature's [contracts/trigger.schema.json](contracts/trigger.schema.json)); `storage/schemas/workflow-v2.schema.json`, `migrations.STEPS[1]`, fixtures (as 001 R8 prescribes). 001's `data-model.md` row for `trigger` should point to 004. **Applied in 001** in schema version 1 instead (owner decision; see 001 contracts/workflow.schema.json `$defs/trigger`, `$defs/schedule`, research R8).
4. **Run-record schema v2**: reason enum adds `on_battery`; readers accept v1 and v2; writer uses v2. 001's `data-model.md` Reason row already names it. **Applied in 001** in run-record schema version 1 (see 001 contracts/run-record.schema.json).
5. **Import resets `trigger.enabled` to `false`** in `WorkflowStore.import` (FR-036; 005 relies on it too). Add to 001 FR-054's behavior and tests. **Applied in 001** (see spec FR-054, contracts/storage.md `import_bytes`).
6. **Engine check issues**: add `missing_schedule` and `bad_schedule` to the Issue codes (the check calls `triggers.schedule.check`; to keep `engine` free of `triggers`, the check takes per-type trigger checkers from a dict passed in by the caller, the same way hooks are passed). **Applied in 001** as `triggers.TYPE_RULES` with `TypeRules(check, review_line)` (see contracts/runner-events.md, data-model Issue, research R20).
7. **`storage/paths.py`**: add `systemd_user_unit_dir()` returning the real `~/.config/systemd/user` (as R15 does for `user-dirs.dirs`). **Applied in 001** with `host_config_home()` (see contracts/storage.md, research R15).
8. **Architecture test** (`tests/unit/test_architecture.py`): allow `gi` imports only inside functions of `portal/` besides `ui/`; keep the rule that nothing outside `host` starts processes. **Rejected in part**: no `portal` package and no `gi` outside `ui`; notifications use the one path of 001 research R22. The process rule is kept (see 001 research R23).
9. **001 research R14 [verify]**: the GNOME image's user manager has `WAYLAND_DISPLAY=wayland-0` and `DISPLAY=:0` **[probed]**, so timer-started runs see a desktop session there; KDE and Gaming Mode remain to verify. **Applied in 001** (see research R14; KDE needs a KDE machine).

### Needs from 003 (not 001)

Status after reconciliation: the app actions, D-Bus activation, and the History tab are recorded in 003's plan ("Decisions that 004 to 006 inherit"); the editor calls `triggers.sync_all` instead of `triggers.sync` (001 research R20).


- The app is D-Bus activatable (`DBusActivatable=true` in the desktop file and the exported D-Bus service) and has the action `app.show-run(ss)` that opens a workflow on a run's log (research S15).
- The type header slot hosts `ui/schedule_header.py`; the "Edit Schedule" button expands it in place.
- A "History" tab in the bottom pane; delete, type change, and autosave call `triggers.sync_all` as in [contracts/schedules-api.md](contracts/schedules-api.md).

### Spec amendments for the owner

Applied in [spec.md](spec.md) on 2026-12-04 (owner decisions; Clarifications and FR-010, FR-014, FR-021, FR-046, US2, US6, US7).


- **FR-046, first half**: systemd skips a run whose local time does not exist on the day clocks go forward **[probed]**; the plan shows a note instead of moving the run (research S13).
- **FR-021 / US7.2**: several elapses during one long run give one skipped record, because systemd collapses them (research S10).
- **FR-014 / US2.2, US2.3, US6.2**: "saving is blocked" means the invalid schedule draft is not written by autosave (research S17).

## Complexity Tracking

No constitution deviation. The `portal` package first proposed here was dropped at reconciliation (001 research R22).
