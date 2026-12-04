# Implementation Plan: Desktop Integration (Quick Action and Application workflow types)

**Branch**: `006-desktop-integration` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-desktop-integration/spec.md`

## Summary

Add the Quick Action and Application workflow types. A trusted, saved Quick Action becomes a Dolphin service menu file and a GNOME Files script; a trusted, saved Application becomes a launcher entry. Every entry starts the 001 runner with `flatpak run --command=bazzite-scheduler <app-id> run --trigger <name> <workflow-id> -- <paths>`, so file names reach the run as separate arguments and never as text. One reconcile function keeps the three entry folders equal to the stored workflows after every save, delete, type change, review, and app start. A run started from an entry shows a "running" notification with Stop after 3 s, a failure notification with Show Details, and an optional progress window; a Quick Action run first checks that every item is a local file of the right kind.

Architecture, layout, tooling, and packaging come from 001 ([plan](../001-workflow-core/plan.md), [research](../001-workflow-core/research.md)) and are not changed. Decisions and Bazzite probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 in `org.gnome.Platform//51` (001 R1).

**Primary Dependencies**: standard library for entry rendering, sync, and the input check; PyGObject with Gio, GTK 4.24, and libadwaita 1.10 from the runtime for notifications, content types, and the progress window (only in `ui`). No new dependency.

**Storage**: workflow files of 001 with the `trigger.desktop` object (in 001's workflow schema version 1, owner decision); copied icons in `$XDG_DATA_HOME/bazzite-scheduler/icons/`; generated entries in the host's `~/.local/share/{kio/servicemenus,nautilus/scripts,applications}` (derived, never the source of truth).

**Testing**: pytest unit tests for rendering, escaping, `Exec` parsing, script behavior with hostile names (run with `sh` and a fake `flatpak`), reconcile against temporary folders (markers, links, foreign files, duplicates), and the input check; Ruff; mypy `--strict`. Desktop behavior is checked on Bazzite (quickstart part B).

**Target Platform**: Bazzite desktop mode, KDE Plasma 6 (Dolphin) and GNOME 51 (Files 51.1), as the 001 Flatpak.

**Project Type**: desktop app (adds `triggers` modules and two `ui` modules).

**Performance Goals**: entries visible within 5 s (menus, SC-001) and 10 s (launcher, SC-002) of a save; failure notification within 2 s of the failure (SC-006); 1,000 selected files in one run (SC-007).

**Constraints**: `triggers` never imports `gi`; only `host.bridge` starts processes (`update-desktop-database`); no shell string is built from user values; no write outside the three entry folders and the app's own data; never follow a symbolic link or touch an unmarked file in the entry folders.

**Scale/Scope**: tens of workflows, at most two entries each.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass, with the changes to 001 listed below (owner approval needed, Clear Structure "Restructure instead of forcing it" does not apply: the changes are small extension points, not new architecture).

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Same gates as 001. Desktop parts reach "run" only on Bazzite, on both images (SC-010); the test machine is the GNOME image, so KDE needs a KDE image (Risks). |
| Keep It Simple | One reconcile function for every lifecycle case (D10); entry templates are constant text with four placeholders; the kind table is one constant; the input check reuses Gio content types instead of a MIME parser (D7). Shortcuts carry `ponytail:` comments (D8 fallback, D5 text kind). |
| Clear Structure | Rendering (`triggers/desktop_entries.py`), file sync (`triggers/desktop_sync.py`), and the input check (`triggers/desktop_input.py`) are separate, `gi`-free, and unit tested; notifications go through 001's one path (`ui/notifications.py`, 001 research R22) and the progress window lives in `ui`. `triggers/` is the home 001 named for trigger generation. 001 gets extension points (a trigger-hook `Fail` decision, a `mode` parameter, a path function), not per-type branches. |
| Low-Effort UX | No new window except the opt-in progress window (FR-038). Headers are one sentence with inline choices (kind dropdown of 8 or 9 items, file managers as 3 chips). Success is silent. "Remove all desktop entries" is the only confirmation (destructive). |
| Readable Code | Ruff and mypy; lookup tables for kinds and places. |
| Relevant Tests | Hostile file names (SC-003) through the real script and `Exec` parsing; reconcile cases for SC-004, SC-005, SC-009; no real desktop in unit tests. |
| Security Baseline | Three narrow permissions (spec table); no network; entry text escaped; workflow ID validated; file names only after `--`; untrusted workflows get no entries; marker plus `lstat` keep the app away from other apps' files. |
| Immutable System and Flatpak | Per-user files in the home folder only; permissions `xdg-data/kio/servicemenus:create`, `xdg-data/nautilus/scripts:create`, `xdg-data/applications:create`; `update-desktop-database` through `host.bridge`. |
| Runs When Closed | Entries start the headless runner directly; the editor need not be open; every run writes a record with its trigger and items. |
| Native and Familiar UI | Quick Action and Application map to the Automator types (spec table); notifications through the portal; progress window in libadwaita. |
| Safe Automation | Import creates no entry (FR-024); file names never enter a command string; Stop and timeout come from 001. |
| Open Local Data | `trigger.desktop` is part of 001's schema version 1 (no migration, nothing released); entries are derived files. |
| Testable Without a Desktop | Everything except `ui.desktop_run` and `ui.progress_window` runs on macOS. |
| Design Reference, Not Copy | Own names and text. |

## Project Structure

### Documentation (this feature)

```text
specs/006-desktop-integration/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── dolphin-service-menu.md   # template of the Dolphin entry
│   ├── files-script.md           # template of the Files script
│   ├── launcher-entry.md         # template of the launcher entry
│   └── desktop-api.md            # Python API, and what 006 needs from 001 and 003
└── tasks.md                      # made by speckit-tasks
```

### Source Code (repository root)

```text
io.github.Dodo_Tech_Hub.BazziteScheduler.yml   # + 3 finish-args (spec table)
src/bazzite_scheduler/
├── triggers/
│   ├── __init__.py                  # 001's plug-in points: + desktop_sync.sync in sync_all, TYPE_RULES for quick_action and application
│   ├── desktop_entries.py           # render entries: kind table, escaping, names, templates
│   ├── desktop_sync.py              # reconcile the three folders, icons, update-desktop-database
│   └── desktop_input.py             # Quick Action input check (FR-032, FR-033) as DesktopInputHooks (001 TriggerHooks)
└── ui/
    ├── desktop_run.py               # desktop-started run: notifications (via ui/notifications.py), Stop, content types
    ├── progress_window.py           # FR-038
    └── (003 files)                  # + Quick Action and Application headers, Preferences row, app actions
tests/
├── unit/triggers/                   # test_desktop_entries.py, test_desktop_sync.py, test_desktop_input.py
└── fixtures/workflows/v1/          # quick-action and application fixtures
```

`trigger.desktop` is in 001's schema version 1 (owner decision); 006 adds no schema file and no migration step.

**Structure Decision**: follow 001's single package. Engine-side work goes in `triggers/` (no `gi`); anything that needs Gio or GTK goes in `ui/`. Dependencies:

```mermaid
flowchart LR
    entry[Desktop entry] -->|flatpak run ... run --trigger| cli[cli.main]
    cli -->|desktop trigger, lazy| drun[ui.desktop_run]
    drun --> launch[engine.launch.start_run]
    drun --> input[triggers.desktop_input]
    editor["ui editor (003)"] --> sync[triggers.desktop_sync]
    sync --> render[triggers.desktop_entries]
    sync --> storage[storage.atomic, storage.paths]
    sync --> host[host.bridge]
```

### Run started from an entry

```mermaid
sequenceDiagram
    participant FM as Dolphin, Files, or launcher
    participant C as cli.main
    participant D as ui.desktop_run
    participant L as engine.launch
    participant N as Notification portal
    participant E as Editor app (003)
    FM->>C: flatpak run ... run --trigger T <id> -- paths
    C->>D: run_from_desktop(args)
    D->>L: start_run(worker thread, hooks=DesktopInputHooks for Quick Actions)
    alt input refused
        L-->>D: failed (nothing_selected / input_not_accepted)
        D->>N: failed-<workflow-id> [Show Details]
    else runs
        opt still running after 3 s
            D->>N: running-<id> [Stop]
            N-->>E: Stop pressed: app.stop-run (D-Bus activation)
            E->>L: stop_run(id)
        end
        L-->>D: outcome
        D->>N: withdraw running-<id>
        opt failed
            D->>N: failed-<workflow-id> [Show Details]
        end
    end
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** are checked in quickstart part B: KIO executable rule and per-item MIME match on Plasma 6, `&` in Dolphin names, media wildcards in GNOME "Open With", launcher refresh without a command, KDE portal behavior for notification buttons.

## Phase 1: Design

- [data-model.md](data-model.md): desktop settings, entries, sync problems, refusal reasons, notifications.
- [contracts/](contracts/): the three file templates and the Python API.
- [quickstart.md](quickstart.md): macOS (rendering, script, sync) and Bazzite (both desktops).

## Changes needed in 001

These touch 001 files or contracts. 006 does not edit them; they must be made in 001 (or by the 006 implementation with owner approval). Status after reconciliation (2026-12-04): all applied in 001; item 3 merged into the one trigger-hook contract (001 research R20).

1. **Workflow schema**: add `trigger.desktop` (data-model fragment) in the next schema version, with an identity migration step and a fixture (001 R8 procedure). The 001 contract `workflow.schema.json` describes v1 only and stays as it is; the new schema file ships in `storage/schemas/`. **Applied in 001** in schema version 1 instead (owner decision; see 001 contracts/workflow.schema.json `$defs/desktop`).
2. **Failed reasons from trigger specs**: 001 FR-035, the data-model `Reason` enum, and `run-record.schema.json` allow extra codes from trigger specs only for `skipped`. Add `nothing_selected` and `input_not_accepted` as `failed` reasons (run record schema version bump or an enum extension, as 001 decides). **Applied in 001** in run-record schema version 1 (see 001 contracts/run-record.schema.json, data-model Reason, spec FR-035).
3. **`engine.launch.start_run`**: new optional parameter `input_check(workflow, items) -> InputRefusal | None`, called after the lock is taken and before `RunStarted`; a refusal finishes the record as `failed` with the refusal's reason and message, emits only `RunFinished`, and maps to exit code 1 ([contracts/desktop-api.md](contracts/desktop-api.md)). **Applied in 001, merged**: the check is a `TriggerHooks.before_start` returning `Fail(reason, message)`, which runs before the lock instead of after it, so there is one hook point (see 001 contracts/runner-events.md "Trigger hooks", research R20).
4. **`cli.main`**: when `--trigger` is `Quick Action (Dolphin)`, `Quick Action (Files)`, or `Application`, hand the run to `ui.desktop_run.run_from_desktop` (lazy import). The architecture test must allow this one lazy `ui` import from `cli.main`, like 003's "no command opens the editor". **Applied in 001** (see contracts/cli.md run rules, research R23).
5. **`storage.atomic`**: a `mode` parameter (default `0o600`), so entries that must be executable are written `0o700` atomically. **Applied in 001** (see contracts/storage.md, research R9).
6. **`storage.paths`**: `host_data_home()` (research D11); 004 needs the same idea for `xdg-config/systemd/user`. **Applied in 001** with `host_config_home()` and `systemd_user_unit_dir()` (see contracts/storage.md, research R15).
7. **`engine.review` trigger summary**: 001 FR-055 says the workflow type's spec supplies a trigger summary line, but `review_summary(workflow, registry)` has no way to receive it. Add a lookup from workflow type to a summary function that 004 to 006 fill; 006's line is, for example, "Adds “Resize Photos” to the Dolphin and Files menus for image files." **Applied in 001** as `TYPE_RULES[type].review_line` (see contracts/runner-events.md, research R20); 006 fills it for `quick_action` and `application`.

Not a change, a note: `run --trigger` with paths already exists (001 FR-047); entries always pass absolute paths.

## Needed from 003 (not yet planned)

App actions `app.stop-run` and `app.show-run`, `DBusActivatable=true` and the D-Bus service file (now in 003's plan, "Decisions that 004 to 006 inherit"), the type header slot, the Preferences row, and `triggers.sync_all` calls after save, delete, type change, review (001 research R20), plus one `desktop_sync.sync` at app start ([contracts/desktop-api.md](contracts/desktop-api.md)).

## Risks

- **No KDE test machine**: the test machine runs the GNOME image (probed). SC-010 needs a KDE run: rebase the test machine to a KDE image for a session, or use a second machine (owner decision).
- **KDE notification buttons**: if the KDE portal only sends `ActionInvoked` to the sending process, Show Details stops working once the run process has exited (research D8, fallback named there).
- **Wildcard MIME types in GNOME "Open With"** (research D5): fallback is a fixed list of types per kind.
- **Entries left after uninstall**: no Flatpak uninstall hook; "Remove all desktop entries" and the README cover it (spec edge case).
- **Trust confirmed in a terminal**: entries appear at the next app start or save, not at once (research D10).

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| `cli.main` lazily imports `ui.desktop_run` (gi) for desktop triggers. Listed in 001 research R23. Pending owner approval. | Notifications with buttons and the progress window need Gio and GTK; the run must stay the 001 `run` command (FR-039, spec clarification). | A `gi`-free D-Bus client does not exist in the standard library; host `notify-send` makes the notification belong to another program and its button works only while the process waits. |
