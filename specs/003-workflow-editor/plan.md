# Implementation Plan: Workflow Editor

**Branch**: `003-workflow-editor` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-workflow-editor/spec.md`

## Summary

Build the GTK 4 and libadwaita window of Bazzite Scheduler in the new `ui` package: a Workflows start view and an editor view in one window (`Adw.NavigationView`), an action library sidebar that overlays the canvas on narrow windows, a canvas of stacked action cards whose settings are generated from 001's settings schema, connection notches that show 001's kind matching, a bottom Log and Variables pane, a status line, autosave, undo and redo, the untrusted-workflow review, Show when run, and keyboard and screen reader support.

The editor runs workflows with 001's `start_run` in a worker thread and forwards runner events to the main loop with `GLib.idle_add`. All logic that does not need a widget (edits, undo, notch and card states, run state, status texts, accessible texts, library search) lives in `ui/model/`, which imports no `gi` and is unit tested on macOS. Widgets are built in Python code. Widget tests run headless on Bazzite inside the GNOME 51 runtime with the broadway backend. Decisions and probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 (001 R1).

**Primary Dependencies**: PyGObject 3.58, GTK 4.24, libadwaita 1.10 from `org.gnome.Platform//51` (001 R1, R3); the 001 engine and storage; 002 action definitions. No new runtime package. Development: `pygobject-stubs` for mypy (001 R3).

**Storage**: workflows and run records through 001's stores; editor preferences in `$XDG_CONFIG_HOME/bazzite-scheduler/editor.json` (research R11). Nothing editor-specific in workflow files (FR-064).

**Testing**: pytest for view-models (no display, every merge); widget tests with real GTK under `GDK_BACKEND=broadway` inside `org.gnome.Platform//51` on Bazzite; screenshots rendered to PNG; manual Orca, style, and size checks on the Bazzite GNOME session (research R14, R15).

**Target Platform**: Bazzite desktop mode, KDE Plasma and GNOME images, Wayland, x86_64, as the Flatpak `io.github.Dodo_Tech_Hub.BazziteScheduler`. The test machine runs the GNOME image only **[probed]**.

**Project Type**: desktop app; this feature is its window.

**Performance Goals**: 100-card workflow opens in under 2 s, add, move, remove show in under 200 ms (SC-006); card state changes within 0.5 s of the event (SC-007); a kill 3 s after an edit loses nothing (SC-005, autosave at most about 1 s after an edit).

**Constraints**: `ui/model` imports no `gi`; only `ui` imports Gtk and Adw; no subprocess from the UI (host access only through 001's bridge or 002/004 functions that use it); no per-action UI code; usable at 600 px wide and at 1280x800; every state shown by icon and text.

**Scale/Scope**: tens of workflows, up to a few hundred cards per workflow, up to 100 run records per workflow, about 25 actions in the library.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass. Result after design: pass, with the deviations in Complexity Tracking.

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Merge gate stays `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`. Widget tests and screenshots reach "run" only on Bazzite (quickstart B); reports state the level reached. |
| Keep It Simple | Python-built widgets, no `.ui` or Blueprint (R1); undo as snapshots of immutable workflows, no command classes (R9); preferences as a JSON file, not GSettings (R11); run polling instead of watchers (R8); one plug-in list for workflow types (R12). Shortcuts carry `ponytail:` comments (R4, R7, R8, R9, R10). |
| Clear Structure | New top-level sub-package `ui` (planned by 001 R6). `ui/model` holds view-models (pure), `ui/*.py` holds one widget or dialog per file. Engine logic the editor needs (junctions, store API, log depth) is asked from 001 instead of copied (Changes needed in 001). `storage/preferences.py` joins `storage`, which owns files. Type-specific UI plugs in through `ui/types.py`, not branches. |
| Low-Effort UX | One window; start view and editor swap in place. Each dialog is justified in the spec's dialog table; the only one added by the plan is Save failed, shown only when leaving with unsaved changes that cannot be written (FR-062). Two-option switches are inline (`Adw.InlineViewSwitcher`, `Adw.ToggleGroup`), longer lists are dropdowns. Run, Step, Stop, Library show icon and label. Confirmations only for delete, stop-and-close, and save failure. |
| Readable Code | Ruff and mypy strict as in 001; lookup tables for notch texts, control choice, card status, button states (data-model). |
| Relevant Tests | View-model unit tests cover every rule in data-model.md; widget tests cover each user story's acceptance scenarios that need widgets; manual checks only for screen reader, real drag, and look. No external services. |
| Security Baseline | No new dependency, no network host, no secrets in the repo. Secret variables masked everywhere (values from 001 are already redacted in events and records); Copy Log uses redacted text. Imported files validated by the store before use. Permissions: only the four window permissions listed for 003 (FR-073). |
| Immutable System and Flatpak | Adds `--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, `--device=dri` (listed in `specs/README.md` and FR-073). File access through the file chooser portal. No host process started by `ui`. |
| Runs When Closed | The editor holds no timers for workflows; after each save, delete, type change, and review it calls `triggers.sync_all` (001 research R20), which writes 004's units and 006's entries. Every editor run goes through `start_run` and writes a run record (FR-049). |
| Native and Familiar UI | libadwaita widgets per region (R2), Automator layout with the differences listed in the spec, light and dark through `Adw.StyleManager`, breakpoints in `sp` for text scale (R3), WCAG checks (R13). KDE is supported by the same widgets but cannot be checked on the test machine (Risks). |
| Safe Automation | Import never runs and never creates triggers for an untrusted workflow (`sync_all` renders nothing for it); Run and Step on an untrusted workflow open the review first (FR-057); editing does not change trust (FR-060); Stop always available during a run; timeout from 001. |
| Open Local Data | Workflow files untouched in format by 003 except the optional action `title`, which 001 holds in schema version 1 (owner decision). Preferences file is plain JSON. No telemetry. |
| Testable Without a Desktop | `ui/model` has no `gi` import; architecture test extended. Widget tests run headless (broadway). The window is "run" only after quickstart B and C on Bazzite. |
| Design Reference, Not Copy | Own icons and texts; no Apple names, artwork, or text. |

## Project Structure

### Documentation (this feature)

```text
specs/003-workflow-editor/
├── plan.md              # this file
├── research.md          # decisions, probes, rejected alternatives
├── data-model.md        # view-models, edits, UI state, preferences
├── quickstart.md        # validation on macOS and Bazzite
├── contracts/
│   └── ui-map.md        # windows, widget tree, commands and shortcuts, accessible names, setting controls
└── tasks.md             # made by speckit-tasks
```

### Source Code (repository root)

Only new or changed paths; everything else is as in 001's plan.

```text
src/bazzite_scheduler/
├── __main__.py                 # changed (001 change 1): no command -> ui.app.main(), else cli.main.main()
├── storage/
│   └── preferences.py          # EditorPreferences: read, write (R11)
└── ui/
    ├── __init__.py
    ├── app.py                  # Adw.Application: single instance, actions, accelerators, quit flow
    ├── window.py               # main window, breakpoints, navigation, toasts, announcements
    ├── start_page.py           # Workflows start view, rows, search, empty state, import, export, delete
    ├── editor_page.py          # editor frame: header bar, multi-layout, banners, paned canvas and bottom pane, status line
    ├── library_pane.py         # library sidebar, drag sources
    ├── canvas.py               # cards list, CardItem, drop target, edge scroll, card shortcuts
    ├── card.py                 # one card row: notch, header, body, footer, menu
    ├── setting_rows.py         # FieldType -> Adw row, Insert Variable popover
    ├── log_pane.py             # run selector, log tree, Copy Log
    ├── variables_pane.py       # bottom-pane Variables tab
    ├── status_line.py          # status line
    ├── type_picker.py          # type picker dialog (new and change type)
    ├── review_dialog.py        # review imported workflow
    ├── run_dialogs.py          # Show when run dialog and GtkAnswerer (002 questions)
    ├── run_bridge.py           # worker threads, idle_add forwarding, external-run polling, stop
    ├── autosave.py             # save timer, flush points, file monitor, external-field merge (001 R21), save error flow
    ├── notifications.py        # (built with 002) every notification of the app, 001 research R22
    ├── types.py                # TypeSupport, TYPES = [MANUAL]
    ├── style.css               # card, notch, drop marker styles (package data)
    └── model/                  # pure Python, no gi
        ├── document.py         # WorkflowDocument, edits, undo and redo
        ├── canvas.py           # CardView, notch texts, card status, insert_index
        ├── run_session.py      # RunSession, StatusLine, LogRow
        ├── library.py          # LibraryModel
        ├── variables.py        # VariablesModel
        ├── start_list.py       # StartListModel, StartRow
        ├── review.py           # ReviewView
        └── settings_form.py    # control choice, visible fields, Insert Variable rule

data/
├── io.github.Dodo_Tech_Hub.BazziteScheduler.desktop
├── io.github.Dodo_Tech_Hub.BazziteScheduler.metainfo.xml
└── icons/                      # scalable and symbolic app icon (own artwork)

tests/
├── unit/ui_model/              # view-model tests (no display)
├── unit/test_preferences.py
├── ui/                         # widget tests, @pytest.mark.ui, skipped without gi + Adw 1
│   ├── conftest.py             # app fixture, temp XDG folders, fixture workflows, test actions on
│   └── screenshots.py          # script: PNGs at 1280x800 and 600x700, light and dark (R15)
└── fixtures/workflows/ui/      # 2-card, mismatch, untrusted, unknown action, 100-card workflows
```

Manifest changes (same module, 001 R2): `install -Dm644` lines for the desktop file, metainfo, and icons; `finish-args` adds the four window permissions. `pyproject.toml` adds `ui/style.css` as package data, `pygobject-stubs` as a dev dependency, and the `ui` pytest marker.

**Structure Decision**: `ui` is the new sub-package that 001 R6 reserved. Within it, `ui/model` is the business logic of the editor and depends only on `engine` and `storage`; widget modules depend on `ui/model`. The architecture test follows the one list in 001 research R23: no module under `ui/model` imports `gi`, no module outside `ui` imports `gi`, and `__main__` imports `ui` only lazily.

```mermaid
flowchart LR
    main[__main__] --> cli
    main --> app[ui.app]
    app --> widgets["ui widgets"]
    widgets --> model["ui.model (no gi)"]
    widgets --> bridge[ui.run_bridge]
    bridge --> launch[engine.launch]
    model --> engine["engine: model, checks, kinds, events, review"]
    model --> storage
    widgets --> types[ui.types]
    types -.004 appends.-> triggers["triggers (004)"]
```

### Run flow (editor)

```mermaid
sequenceDiagram
    participant U as User
    participant W as Widgets (main thread)
    participant M as ui.model
    participant B as run_bridge
    participant T as Worker thread
    participant E as engine.launch
    U->>W: Run (Ctrl+R)
    W->>W: flush autosave
    alt untrusted
        W->>U: Review dialog
        U->>W: Trust and Run
        W->>W: store.set_trust, triggers.sync_all (worker)
    end
    W->>M: check issues
    alt issues
        W->>U: scroll to first problem card, announce reason
    else
        W->>B: start(workflow_id, step)
        B->>T: start_run(..., observers=[forward], control, answerer)
        T->>E: run
        E-->>T: events (runner thread)
        T-->>W: GLib.idle_add(session.apply, event)
        W->>M: RunSession.apply
        M-->>W: card states, status line, log
        E-->>T: RunOutcome
        T-->>W: GLib.idle_add(finish)
        W->>U: announce result, notification if unfocused
    end
```

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** are checked by quickstart B and C on Bazzite: pytest from the venv inside the runtime, broadway plus cairo screenshots, text drops into `Adw.EntryRow`, Ctrl+Z reaching the app while a text field has focus, toast announcements with Orca, and SC-006 with 100 cards.

## Phase 1: Design

- [data-model.md](data-model.md): view-models, edits, run session, button states, preferences.
- [contracts/ui-map.md](contracts/ui-map.md): windows, widget tree, commands and shortcuts, accessible names, setting controls.
- [quickstart.md](quickstart.md): validation on macOS (view-models) and Bazzite (widgets, screenshots, manual).

### Decisions that 004 to 006 inherit

- Add a workflow type: append a `TypeSupport` to `ui/types.TYPES` with tile texts, header factory, and row status (R12); add the engine side to `triggers` (`TYPE_RULES` with the review line and checks, `TRIGGER_HOOKS`, a family `sync` called by `sync_all`; 001 research R20). No editor code changes.
- Show type-specific history or settings: build them inside the type header widget; the Log pane already lists every run record of the workflow (FR-045).
- Stop a run in another process from the UI: `run_bridge.stop_elsewhere(workflow_id)` (wraps 001 `stop_run` in a worker thread).
- Notification buttons: the app actions `app.show-run(s)` (target `<workflow-id>/<run-id>`, opens the workflow on that run's log) and `app.stop-run(s)` (target `<workflow-id>`, calls 001 `stop_run`); the app is D-Bus activatable (`DBusActivatable=true` in the desktop file and the exported D-Bus service file), and when started only for an action it opens no window and quits after it (001 research R22; needed by 004 S15, 005 F13, 006 D8).
- Bottom pane tabs: 004 adds History next to Log and Variables.

## Changes needed in 001

003 does not edit 001 files. These changes are needed in 001's spec, plan, or contracts before the matching 003 tasks; each names the 003 need. Status after reconciliation (2026-12-04): all applied in 001 (research R25).

1. **Entry point dispatch**: `bazzite-scheduler` with no command must open the window, but `cli` must not import `gi`. Point the console script at `bazzite_scheduler.__main__:main`, which calls `ui.app.main()` with no arguments and `cli.main.main(argv)` otherwise; update cli.md ("With no command … exits 2") and let the architecture test allow `__main__` to import `ui` lazily (R16). **Applied in 001** (see contracts/cli.md intro, research R23).
2. **Store API contract**: document `storage.workflows.WorkflowStore` and `storage.runs.RunRecordStore` as a contract: `list()` returning each file with its workflow or load error and `modified`; `load`, `save` (returns the saved `modified`), `delete` (file and run records), `set_trust`, `path(id)`; `import_bytes(data) -> Workflow` (validate, new id, untrusted, saved), `export_bytes(id) -> bytes` (secrets blanked), `raw_bytes(id)` (rescue export of a file that cannot be loaded); run records `list(workflow_id)` newest first and `latest(workflow_id)`. Bytes, because the file chooser portal may grant only the chosen file, so the UI writes it with Gio (R17). **Applied in 001** (see contracts/storage.md, which also adds `update_fields`, research R21).
3. **Junctions for notches**: add `engine.checks.junctions(workflow, registry) -> list[Junction]` (per action: provider index or none, state `match`, `converted`, `mismatch`, `ignored`, `no_input`, `none`, and the kinds), and have `check()` derive `kind_mismatch` from it, so notches and run-blocking issues cannot disagree (FR-027, FR-028, FR-050). **Applied in 001** (see contracts/runner-events.md Check API, data-model Issue).
4. **Custom card title**: add an optional `title` string (1 to 100 characters) to the action object in the workflow schema, as schema version 2 with an identity migration and fixture (001 R8). Needed by US4.3, FR-029, FR-063. Since 001 is not released yet, folding it into version 1 is the simpler option if the owner prefers. **Applied in 001** in schema version 1 (owner decision; see contracts/workflow.schema.json, research R8).
5. **Log nesting**: add `depth` (integer, default 0) to the run-record `log` entry and to the `LogEntry` event, and a `RunContext.log_group(title)` context manager that 002's Loop and Run Workflow use, so the Log can nest iterations and sub-runs (FR-044, 002 Run Workflow "nested under this action"). **Applied in 001** (see run-record.schema.json `depth`, contracts/action-definition.md `log_group`).
6. **Immutable model**: state in the data model that `Workflow.actions` and `Workflow.variables` are tuples and `Action.settings` is never mutated (a new mapping per change), so undo snapshots are safe (R9). **Applied in 001** (see data-model Workflow).
7. **Variables API**: export `NAME_PATTERN` and `BUILTINS` as name to one-line description (library Variables mode, FR-022), and add `variable: str | None` to `Issue` so the Variables tab marks the right row (FR-047). **Applied in 001** (see data-model Variable and Issue).
8. **No false "Already running"**: `active_run()` is polled by the editor every 2 s (R8). If it tests the lock by taking it, a run starting at that moment would be refused. Either `active_run` must not take the lock (read the lock file and test it with a shared, non-conflicting method), or `start_run` retries the lock for 0.5 s before recording "Already running". **Applied in 001**: `active_run` takes a short shared lock and `start_run` retries for 0.5 s (see research R10).

## Needs from other features

- **002**: `CATEGORIES` with display names and symbolic icon names (library and card icons; actions use their category icon); the `Question` and `Answer` types the `GtkAnswerer` renders; a function that lists the host's installed apps (id, name, icon) through the host bridge for the App setting control (R5).
- **004**: the `SCHEDULED` `TypeSupport` (tile, header with Edit Schedule, row status, "Repair Schedules" menu item). 004 FR-014 is reconciled with autosave by a spec amendment: an invalid schedule is not saved, the rest of the workflow still autosaves, and the header shows the error until it is fixed (004 research S17).

## Spec notes

- Newer schema version: shown as "Cannot open" instead of read-only, because 001 refuses to load it (R18).
- Type change: implemented as FR-014 says; the Assumptions line that defers it is outdated (R18).
- Scheduled tile: ships with 004, which appends its `TypeSupport` (R12).

## Risks

- KDE Plasma image is not on the test machine: GTK on KDE (portal settings for dark style and text scale, file chooser, notifications) is unverified until a KDE machine or VM is available.
- 1280x800 is tight: two typical cards plus type header plus bottom pane must fit (SC-004); a tall 004 header may push cards below the fold.
- 100-card performance with real widgets per card (R4) is unproven until measured on Bazzite.
- Broadway rendering of screenshots and pytest from the venv inside the runtime are unverified (R14, R15).
- Ctrl+Z and Delete conflicts with text fields depend on GTK shortcut phases (R9, R13).

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| `Adw.MultiLayoutView` with two layouts for the library (Paned and OverlaySplitView). Pending owner approval. | FR-024 needs a drag-resizable library and FR-071 an overlay on narrow windows. | `Adw.OverlaySplitView` alone has no resize handle (a custom handle is more code and needs its own keyboard support); `Gtk.Paned` alone has no overlay mode. |
| Save failed dialog, not listed in the spec's dialog table. Pending owner approval. | FR-062 asks for an error with Try Again and Export when leaving fails to save; leaving would otherwise lose changes. | A toast disappears and cannot block leaving; the banner alone cannot stop the window from closing. |
| Widget tests run only on Bazzite, not on every merge on macOS. Pending owner approval. | GTK on macOS uses another backend and Homebrew's Python, so a macOS widget run proves little. | Running widget tests on macOS would need a second Python setup and would still miss Wayland behavior. |
