# Implementation Plan: Event Triggers and Run Conditions

**Branch**: `007-event-triggers` | **Date**: 2026-12-05 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-event-triggers/spec.md`

## Summary

Add the "Event" workflow type (20 event kinds: power, idle, sleep, sessions, apps and games, network, drives, Bluetooth) and Conditions plus the automatic-run options (Ask before running, Notify when run, Cooldown) for Scheduled, Event, and Folder Action workflows.

The approach follows 001's architecture unchanged: the workflow file is the source of truth; all logic is in the GTK-free `triggers` package; every host call goes through 001's host bridge; runner behavior plugs into 001's one `TriggerHooks` contract. One background process, the event watcher (`bazzite-scheduler watch-events`, a systemd user service started with the graphical session), reads machine state with the standard library from files the sandbox already sees and, only for watched kinds, with short host commands (`gdbus`, `nmcli`, `systemctl`, `busctl`, `lsblk`). It turns state changes into events, matches them against trusted, enabled Event workflows, and starts each run in its own transient systemd unit. Conditions, Ask, and Notify are one shared check that the Schedule, Folder change, and Event hooks all call before the run. No new Flatpak permission. Decisions: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (001 R1).

**Primary Dependencies**: standard library only in `triggers` (001 R3): `time.clock_gettime(CLOCK_BOOTTIME)`, `json`, `secrets`, `os`, `pathlib`. No D-Bus client and no `gi` outside `ui` (research E1). Host tools reached through the bridge: `systemctl`, `systemd-run`, `busctl` (systemd 262 **[probed]**), `gdbus` **[probed]** in 002, `nmcli`, `lsblk` **[verify]**. `gi` only in 003's `ui` for the headers and the new `app.answer-run` action.

**Storage**: events, conditions, and options in the workflow file (`trigger`, 001 schema version 1, [data-model.md](data-model.md)); watcher and runner bookkeeping in `$XDG_STATE_HOME/bazzite-scheduler/events/` and `asks/`; the watcher unit in 004's unit folder ([contracts/units.md](contracts/units.md)); run records as in 001 with the additions in the data model.

**Testing**: pytest unit tests with fake sysfs and proc trees, saved host outputs, fake clocks, and fake launchers; Bazzite checks in [quickstart.md](quickstart.md) part B.

**Target Platform**: Bazzite desktop mode, KDE and GNOME images, x86_64, Flatpak on `org.gnome.Platform//51`; events and conditions also in Gaming Mode (idle excepted, research E4).

**Project Type**: desktop app; this feature adds engine logic, a hidden CLI command, CLI options, a systemd unit, and UI parts in 003's window.

**Performance Goals**: a run starts within 5 s of an event (FR-011; Idle at the end of its time, Wake after at most 10 s); the watcher reacts to workflow changes within 5 s (FR-012); conditions add at most one host call per needed fact to a run start.

**Constraints**: watcher under 1% average CPU and 50 MB memory with 10 Event workflows (FR-013, SC-005); no polling more often than every 5 s; no new Flatpak permission (FR-031); only `host/bridge.py` starts processes; nothing in `triggers` imports `gi`; user text never reaches a command line or unit file.

**Scale/Scope**: up to tens of Event workflows per user, at most 10 events and 10 conditions each.

**Unknowns**: none open. Host facts not yet probed are **[verify]** items with fallbacks (research), checked first in quickstart part B1. The cloud session that wrote this plan could not reach the test machine.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass. No deviation needs Complexity Tracking.

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Same gates as 001 (`pytest`, `ruff check`, `ruff format --check`, `mypy`). Host parts reach "run" only through quickstart part B. Battery, Bluetooth, and Wi-Fi need hardware the test machine may lack, KDE idle needs a KDE machine, Gaming Mode needs a deck image: the report lists them as "not run". |
| Keep It Simple | One watcher for all Event workflows; facts read from files where possible and from one-shot host commands otherwise; no D-Bus client, no streaming bridge, no unit per Event workflow (transient units with `--collect`). One `pre_run` for conditions, ask, and notify shared by three triggers. Ponytail comments: polling watcher with a D-Bus upgrade path (E1), stale ask notification (E16). |
| Clear Structure | Detection (`event_detect`), probes (`probes`, `steam`, `power`), conditions, the shared pre-run check, the watcher loop, and the runner hooks are separate files in `triggers`. Runner behavior is added through 001's hooks, not `if trigger == Event` branches; 004 and 005 call `pre_run` at one point each. The unit-to-app-ID mapping moves from 002's Quit Application into `triggers/probes.py` so both use one function. |
| Low-Effort UX | Everything is in the type header, expanding in place; no new window or dialog. 20 event kinds and 17 condition kinds are grouped menus; two-choice options are inline; cooldown (6 values) is a dropdown; pickers are popovers with search. The header reads as sentences (FR-026). |
| Readable Code | Edge rules, condition evaluators, labels, and summaries are lookup tables keyed by kind (research E10, E15). |
| Relevant Tests | Every rule in research has a unit test with fakes at the file, host-bridge, clock, and launcher boundaries; parsers are tested on saved outputs; no real host in unit tests. |
| Security Baseline | Event values (names, labels) are untrusted text and reach actions only as data (research E21). No new permission, network host, or dependency. Pending events travel in a 0600 file named by a random token, never on a command line; tokens and workflow IDs are pattern-checked before any host call; the answer action validates its target. Logs carry workflow IDs and event labels only. Stored network names and device addresses are the user's own settings, not secrets (research E18). |
| Immutable System and Flatpak | Units in the user's home; `ExecStart` uses `/usr/bin/flatpak`; no root, no layering; no new `finish-args` (FR-031): sysfs, `/proc/net`, the home folder (Steam files), and `/run/media` are already visible through 002's and 004's permissions, and host facts use 001's `org.freedesktop.Flatpak` talk name. |
| Runs When Closed | The watcher is a systemd user service started with the graphical session; runs start in their own transient units with the editor closed and after reboot (SC-002). Every run and skip writes a run record; only quiet ends and cooldown hits write none (FR-025). |
| Native and Familiar UI | libadwaita rows (`Adw.SwitchRow`, `Adw.ComboRow`), `Gtk.MenuButton` menus, popovers, toggle-button chips; inside 003's type header at 1280x800. Every new control has an accessible name and keyboard access (003 R13): event and condition rows read as their sentence ("Run when battery falls below 20%"), remove buttons are named "Remove <summary>", chips and pickers are keyboard reachable; notification buttons have text labels (Run, Skip, Stop). |
| Safe Automation | Imported workflows are never watched, asked, or run before review (FR-028, SC-006, research E20). Event runs have 001's timeout and stop. |
| Open Local Data | New fields are plain JSON in workflow schema version 1 (owner decision: nothing released); state files are optional bookkeeping. |
| Testable Without a Desktop | `triggers` imports no GTK and runs its tests on macOS; host behavior is checked on Bazzite. |
| Design Reference, Not Copy | iOS Shortcuts and macOS Automator are references only; names, labels, and text are our own. |

## Project Structure

### Documentation (this feature)

```text
specs/007-event-triggers/
├── plan.md               # this file
├── research.md           # E1–E20 decisions
├── data-model.md         # events, conditions, options, run-record additions, state files
├── quickstart.md         # part A engine tests, part B on Bazzite
├── contracts/
│   ├── trigger.schema.json   # pointer to 001's workflow schema
│   ├── event-api.md          # Python API for 003, the CLI, 004, and 005
│   ├── units.md              # watcher unit and event-run transient units
│   └── cli.md                # run --trigger Event, --check-conditions, watch-events, status additions
└── tasks.md              # made by speckit-tasks
```

### Source Code (repository root)

```text
src/bazzite_scheduler/
├── triggers/                       # 001's package; no gi
│   ├── __init__.py                 # + TRIGGER_HOOKS[EVENT], TYPE_RULES[event]
│   ├── event_model.py              # EventSpec, ConditionSpec, options, check, labels, summaries
│   ├── event_detect.py             # Readings, step(): edge and re-arm rules (pure)
│   ├── event_watch.py              # watcher loop, cooldown, launch_run
│   ├── event_run.py                # EventRunHooks, ConditionCheckHooks
│   ├── automatic.py                # pre_run: conditions, ask, notify (shared by 004, 005, 007)
│   ├── conditions.py               # Probe, evaluate
│   ├── probes.py                   # capabilities and one function per fact (sysfs, proc, host calls)
│   ├── steam.py                    # VDF parser, running game, installed games
│   ├── power.py                    # 004's file, built here (analysis A16): PowerState
│   └── unit_sync.py                # 004's module: + watcher unit
├── storage/
│   └── event_state.py              # events/<id>.json, events/watcher.json, events/pending/, asks/
├── cli/main.py                     # + --trigger Event --event, --check-conditions, hidden watch-events
└── ui/                             # 003's package
    ├── event_header.py             # Event type header (events, conditions, options)
    ├── conditions_section.py       # shared by schedule, folder, and event headers
    ├── event_pickers.py            # popovers: apps, games, Wi-Fi, drives, Bluetooth
    └── model/
        ├── event_form.py           # pure view-model of the event list and options
        └── conditions_form.py      # pure view-model of the conditions list

tests/
├── unit/triggers/                  # event_model, event_detect, event_watch, event_run, automatic, conditions, probes, steam, power, unit_sync
├── unit/storage/                   # event_state
├── unit/ui_model/                  # event_form, conditions_form
├── integration/                    # cli run --trigger Event, --check-conditions
├── bazzite/                        # quickstart part B checks (analysis A12 markers)
└── fixtures/
    ├── sysfs/                      # power_supply (004) + capacity, net, bluetooth
    ├── proc_net/                   # route files
    ├── host_output/                # nmcli, gdbus, systemctl, busctl, lsblk samples
    ├── steam/                      # registry.vdf, libraryfolders.vdf, appmanifest_*.acf
    └── workflows/v1/               # Event, Scheduled with conditions, Folder Action with conditions
```

**Structure Decision**: same single package and dependency direction as 001 and 004. `triggers` depends on `engine`, `storage`, and `host`; `cli` and `ui` depend on `triggers`; `engine` imports nothing from `triggers` (hooks are passed in). No new top-level package.

```mermaid
flowchart LR
    subgraph watcher["bazzite-scheduler-events.service"]
        W[event_watch] --> D[event_detect]
        W --> P[probes / steam / power]
    end
    P -->|files| SB[(sysfs, /proc/net, ~/.steam, /run/media)]
    P -->|host.bridge| HC[gdbus, nmcli, systemctl, busctl, lsblk]
    W -->|pending file + systemd-run| R[runner: run --trigger Event]
    T[timer 004] --> RS[runner: --trigger Schedule]
    F[path unit 005] --> RF[runner: --trigger Folder change]
    R --> PR[automatic.pre_run]
    RS --> PR
    RF --> PR
    PR --> C[conditions] --> P
    PR -->|ask, running| N[notify command 001 R22]
```

### Event to run

```mermaid
sequenceDiagram
    participant W as Watcher (watch-events)
    participant H as host.bridge
    participant S as systemd --user
    participant R as Runner (run --trigger Event --event T)
    participant U as User
    W->>W: tick: read probes, step() → occurrence for workflow X
    W->>W: cooldown over? (events/X.json last_start)
    W->>W: write events/pending/T.json (0600)
    W->>H: systemd-run --user --collect --unit=bazzite-scheduler-run-T -- flatpak run … run X --trigger Event --event T
    H->>S: start transient unit
    S->>R: start
    R->>R: 001 load, check, trust
    R->>R: EventRunHooks.before_start: read + delete pending file
    R->>R: pre_run: conditions (probes)
    opt Ask before running
        R->>U: notification "X: run now?" [Run] [Skip]
        U-->>R: app.answer-run → asks/T (or 2 minutes pass)
    end
    R->>R: write last_start, RunWith(items, event variables)
    R->>R: 001 lock, run, record (trigger Event, event label)
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** are checked first in quickstart part B1, each with a fallback: idle and inhibitor calls on GNOME and KDE (E4), `nmcli` formats (E6), Steam's `RunningAppID` timing (E8), `graphical-session.target` and `XDG_CURRENT_DESKTOP` in Gaming Mode (E8), `busctl --json` with BlueZ and Bluetooth sysfs in the sandbox (E9), `lsblk -J` and hot-plug mount visibility in the sandbox (E9), `systemd-run` start time (E11), and the resource budget (E13).

## Phase 1: Design

- [data-model.md](data-model.md): workflow type `event`; trigger fields `conditions`, `ask_before_running`, `notify_when_run`, `event`; Event and Condition kinds with fields, labels, items, and variables; run-record additions; state files; user-visible states.
- [contracts/](contracts/): schema pointer, Python API, watcher unit and event-run units, CLI additions.
- [quickstart.md](quickstart.md): part A engine tests, part B Bazzite checks.

### UI parts (inside 003's window, no new window)

- **Event header** (FR-026, research E19): "Run when" with event rows joined by "or", grouped "Add event" menu, inline option controls per row, capability and "Not found" notes, remove buttons; then the Conditions section; then options (Ask before running, Notify when run, If still running, Cooldown); 004's switch row "Run on events" at the top and 004's notify-on-failure switch in More options.
- **Conditions section** (FR-016, FR-017): "Only if all of these are true", condition rows joined by "and", grouped "Add condition" menu, weekday chips, time entries, remove buttons, capability warnings (FR-022). Included in 004's schedule header and 005's folder header together with the Ask and Notify switches (FR-023), replacing 004's "Only run when plugged in" switch (FR-021).
- **Pickers** (FR-026): popovers with a search entry listing installed apps (002), installed Steam games, known Wi-Fi networks, drives, and paired Bluetooth devices, each with "Any" where the data model allows it; lists load in a worker thread.
- **Workflow list** (FR-027): Event rows show the summary and the last run result; state words from the data model.
- **Notifications**: ask (Run, Skip) and running (Stop) through 001's one notification path.

### Changes needed in 001

All additive except the removal of 004's plugged-in field; apply them to 001's documents before 001 is implemented (001 is first in the order of `specs/analysis.md`).

1. **Workflow schema v1** (`contracts/workflow.schema.json`): `type` enum gains `event`; `$defs/trigger` gains `conditions`, `ask_before_running`, `notify_when_run`, `event`; new `$defs/event_settings`, `$defs/event`, `$defs/condition` as in [data-model.md](data-model.md); `$defs/schedule` drops `only_on_ac_power` (FR-021). `data-model.md` Issue codes gain `missing_event`, `bad_event`, `bad_conditions`, `no_working_event`.
2. **Run-record schema v1** (`contracts/run-record.schema.json`): `trigger` enum gains `Event`; new nullable field `event` (the label); reason enum gains `conditions_not_met`, `skipped_by_you`, `no_answer` and drops `on_battery`.
3. **Built-in variables** (FR-030 of 001, `data-model.md`, research R15): `BUILTINS` gains the eight `event_*` names of FR-005; their value is empty unless the run's hooks supply it.
4. **`RunWith`** (`contracts/runner-events.md`, research R20): `RunWith(items, variables: Mapping[str, str] = {}, wait: bool = False)`; `variables` may set only `event_*` built-ins (else a run-level error); `wait=True` takes the lock like `WAIT_AND_RUN`.
5. **CLI** (`contracts/cli.md`): `--trigger` accepts `Event`; new options `--event TOKEN` and `--check-conditions`; hidden command `watch-events`; the trigger-to-hooks rule passes the token to the Event factory. Exit codes unchanged ([contracts/cli.md](contracts/cli.md)).
6. **Owned files** (research R24, `storage/owned_files.py`): an app-level marker `# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file.`, valid only for the file name `bazzite-scheduler-events.service`; owned symlink folder `graphical-session.target.wants/`.
7. **Notifications** (research R22): notification ids gain `ask-<workflow-id>`; buttons may use the new action `app.answer-run` (see 003).
8. **Import rules** (research R23): `cli.main` handler of `watch-events` imports nothing from `ui` (the watcher is stdlib), so R23 needs no change.

### Changes needed in 004

1. Remove the "Only run when plugged in" switch, `Schedule.only_on_ac_power`, the battery branch of the Schedule hook flowchart (S10), and the `on_battery` reason; the Schedule hook calls `triggers.automatic.pre_run` where the battery check was (after the quiet and overlap checks, before the lock). Analysis A16 already marks 004's plugged-in tasks (T140, T141 battery part, T142 battery part, T144 plugged-in part, T147 to T152 plugged-in parts) as skipped and done by 007; `power.py` is built by 007.
2. `unit_sync.sync`, `status`, and `remove_all` cover the watcher unit ([contracts/units.md](contracts/units.md), [contracts/event-api.md](contracts/event-api.md) "Sync"); 004's `schedules` CLI help text and status output add Event lines ([contracts/cli.md](contracts/cli.md)).
3. The schedule header includes 007's Conditions section and the Ask and Notify switches in "More options".
4. `review_line` appends the conditions line.

These are done by 007's tasks (004 is merged before 007 starts), as additions to 004's files.

### Changes needed in 005

1. `FolderRunHooks.before_start` calls `pre_run` after the batch is ready and before returning `RunWith`. A skip leaves the batch's names unremembered (005 `after_run` remembers only inputs of a run), so they are processed by the next round whose conditions are met (spec note below).
2. The folder header includes the Conditions section and the Ask and Notify switches; `review_line` appends the conditions line.

005 is implemented after 007 (analysis order), so 005's own tasks do this by reusing 007's pieces (analysis A16).

### Changes needed in 003

1. `TypeSupport` `EVENT` appended by 007 (003 R12): tile "Event: Run when something happens", header factory, row status. The type picker order is Manual, Scheduled, Event.
2. Convert To between Scheduled, Event, and Folder Action keeps `conditions`, `ask_before_running`, and `notify_when_run` and replaces only the type object (FR-029; 003's rule "replace `trigger` with the new type's default" gets this exception).
3. New app action `app.answer-run(s)` in the D-Bus-activatable editor app, which validates the target and writes the answer file (research E16).

### Changes needed in 002

1. Quit Application uses `triggers.probes.running_apps()` instead of its own unit-name mapping (research E7). If 002 is already merged, 007 moves the function and updates the action in one task.

### Spec notes for the owner

None of these changes what the user can do; they record limits found while planning. Owner review is welcome but not blocking.

- **Idle in Gaming Mode**: gamescope has no idle service the app can ask, so Idle and Back from idle events and the idle conditions do not work in Gaming Mode; the row says so (research E4). Known limit for the README.
- **Controller activity**: controller input is not read directly; a game or Steam that keeps the screen awake makes the computer count as active (research E4). This meets the edge case for games, not for a controller used on the desktop without a game.
- **Folder Action with unmet conditions**: the new files are not marked as handled; they are processed the next time the folder changes and the conditions are met (005 change 1).
- **Cooldown** counts from the last run that actually started, so a trigger skipped by conditions or Ask does not start a cooldown (research E12).

## Complexity Tracking

No constitution deviation.
