# Tasks: Workflow Editor

**Input**: Design documents from `specs/003-workflow-editor/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ui-map.md, quickstart.md; 001 and 002 are implemented first; research R19 to R26 of `specs/001-workflow-core/research.md` override anything older in this plan.

**Tests**: Required. View-model unit tests (`tests/unit/ui_model/`) are written before the code they cover and run on macOS. Widget tests and screenshots are tagged `[Bazzite]` and run headless with `gtk4-broadwayd` inside `org.gnome.Platform//51` (quickstart B). Manual accessibility and look checks are tagged `[Bazzite][manual]`. KDE Plasma checks are tagged `[KDE]`.

**Organization**: Tasks are grouped by user story so each can be implemented and tested on its own.

## Format: `- [ ] T### [P?] [Story?] [Tags?] Description with file path`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task).
- **[US#]**: the user story of `specs/003-workflow-editor/spec.md`. Setup, Foundational, Convert To, and Polish tasks have no story label.
- **[Bazzite]**: needs the Bazzite test machine (`ssh dodolab@dodolab`); widget tests run inside the GNOME 51 runtime with broadway.
- **[manual]**: a person does it (Orca, real drag, look and feel); it is never automated.
- **[KDE]**: needs a Bazzite KDE image or VM, which the test machine does not have (plan Risks).
- A task that edits a file already edited by an earlier task has no `[P]` and follows it in ID order.

## Conventions

- Paths are from the repository root; `src/bazzite_scheduler/ui/model/` imports no `gi` (constitution, Testable Without a Desktop).
- A task that names `specs/003-workflow-editor/data-model.md` with `Entity.field` implements that field exactly as defined there; a task that names `specs/001-workflow-core/data-model.md` does the same for 001 fields, and states any narrowing explicitly.
- Every widget task uses the widget names and accessible names of `specs/003-workflow-editor/contracts/ui-map.md`.
- A deliberate shortcut carries a `ponytail:` comment naming its limit and upgrade path.
- Report the highest level reached (builds, tested, run, released) per the constitution; widget tasks reach "run" only on Bazzite.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Package skeleton, tooling, import-rule tests, and fixture workflows for the editor.

- [x] T001 Update `pyproject.toml`: add `ui/style.css` as package data, `pygobject-stubs` as a dev dependency, and the `ui` pytest marker (widget tests are skipped when `gi` with Adw 1 is missing). (Done except `pygobject-stubs`: it does not build under uv because its sdist needs the custom option `--config=Gtk4,Gdk4`; the `gi` mypy override stays, with a `ponytail:` note in `pyproject.toml`.)
- [x] T002 Refresh `uv.lock` with `uv lock` so it matches T001.
- [x] T003 [P] Create `src/bazzite_scheduler/ui/__init__.py` (empty, no `gi` import). (Already exists, owned by 001.)
- [x] T004 [P] Create `src/bazzite_scheduler/ui/model/__init__.py` (empty, no `gi` import).
- [x] T005 [P] Extend `tests/unit/test_architecture.py` with the 001 research R23 rules for 003: no module under `src/bazzite_scheduler/ui/model` imports `gi`, no module outside `src/bazzite_scheduler/ui` imports `gi`, `Gtk` or `Adw`, and `src/bazzite_scheduler/__main__.py` imports `ui` only inside a function. (Already enforced by the existing R23 tests in `tests/unit/test_architecture.py`: `gi` only under `ui` and never under `ui/model`, `ui` imported only lazily by entry points; nothing was missing.)
- [x] T006 [P] Write `tests/unit/test_main_dispatch.py`: no command calls `ui.app.main()` (monkeypatched, imported lazily), any command calls `cli.main.main(argv)`, and importing `bazzite_scheduler.__main__` does not import `gi`.
- [x] T007 Make `src/bazzite_scheduler/__main__.py` pass T006: no command runs a lazy `ui.app.main()`, otherwise `cli.main.main(argv)` (001 change 1 is applied in 001, so only finish what is missing). (`__main__` imports `ui.app` lazily through `importlib`, falls back to the CLI usage when `gi` or the UI is missing, and sends `--gapplication-*` arguments to the UI.)
- [x] T008 [P] Add fixture `tests/fixtures/workflows/ui/two-card.json`: valid Manual workflow "Two Cards" with Emit Text then Run Test Command (hidden test actions, `echo`).
- [x] T009 [P] Add fixture `tests/fixtures/workflows/ui/notches.json`: Manual workflow with a text provider feeding a file-accepting 002 action (Text to Files), a card with Ignore input on, and a disabled card in the middle of a matching pair.
- [x] T010 [P] Add fixture `tests/fixtures/workflows/ui/mismatch.json`: Open URL above Copy Files (url gives file mismatch) and Move to Trash above Copy Files (expects files, gets nothing).
- [x] T011 [P] Add fixture `tests/fixtures/workflows/ui/untrusted.json`: `trust` untrusted, with Get Specified Files, Run Shell Script (known script text) and Move to Trash with `permanently` true.
- [x] T012 [P] Add fixture `tests/fixtures/workflows/ui/unknown-action.json`: one card whose definition id is not in the registry, with stored settings.
- [x] T013 [P] Add fixture `tests/fixtures/workflows/ui/failing.json`: Emit Text, Run Test Command running `false`, Emit Text (third card must end skipped).
- [x] T014 [P] Add fixture `tests/fixtures/workflows/ui/three-step.json`: three Emit Text cards with distinct text (used for Step and Show when run).
- [x] T015 [P] Add fixture `tests/fixtures/workflows/ui/100-cards.json`: 100 Emit Text cards with unique action ids (SC-006).
- [x] T016 Write `tests/unit/test_ui_fixtures.py`: every file in `tests/fixtures/workflows/ui/` loads through `WorkflowStore.import_bytes` into a temporary store, and the untrusted, unknown-action, and mismatch fixtures produce the expected `check()` issues.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Editor preferences, the document with undo and its core edits, the start list model, the window shell, autosave, trigger sync at start, and the Flatpak window permissions.

**CRITICAL**: No user story work can begin until this phase is complete.

### Preferences

- [x] T017 [P] Write `tests/unit/test_preferences.py`: defaults, unknown keys ignored, bad values fall back to defaults, broken file replaced on the next write, file mode 0600, atomic write (specs/003-workflow-editor/data-model.md `EditorPreferences.version`, `EditorPreferences.window_width`, `EditorPreferences.window_height`, `EditorPreferences.window_maximized`, `EditorPreferences.library_shown`, `EditorPreferences.library_width`, `EditorPreferences.library_category`, `EditorPreferences.description_expanded`, `EditorPreferences.bottom_pane_shown`, `EditorPreferences.bottom_pane_height`).
- [x] T018 Implement `src/bazzite_scheduler/storage/preferences.py` (`EditorPreferences` read and write at `$XDG_CONFIG_HOME/bazzite-scheduler/editor.json` through `write_atomic`) to pass T017, with every field and default as in specs/003-workflow-editor/data-model.md `EditorPreferences.version`, `EditorPreferences.window_width`, `EditorPreferences.window_height`, `EditorPreferences.window_maximized`, `EditorPreferences.library_shown`, `EditorPreferences.library_width`, `EditorPreferences.library_category`, `EditorPreferences.description_expanded`, `EditorPreferences.bottom_pane_shown`, `EditorPreferences.bottom_pane_height` entries.

### Document, edits, undo

- [x] T019 [P] Write `tests/unit/ui_model/test_document.py`: `apply` pushes to past and clears future, `undo` and `redo` swap snapshots, equal merge keys merge into one step, `end_merge` splits steps, `dirty` and `mark_saved` and `mark_save_failed`, `apply` refused while `read_only`, `reload` clears both stacks (specs/003-workflow-editor/data-model.md `WorkflowDocument.workflow`, `WorkflowDocument.past`, `WorkflowDocument.future`, `WorkflowDocument.merge_key`, `WorkflowDocument.dirty`, `WorkflowDocument.saved_modified`, `WorkflowDocument.saved`, `WorkflowDocument.save_error`, `WorkflowDocument.read_only`).
- [x] T020 [P] Write `tests/unit/ui_model/test_document_edits_core.py`: `AddAction` fills defaults and registry auto settings and sets `definition_version`, `SetSetting` merge key only for text-like fields, `RenameWorkflow` merge key `("name",)`, a blank name is stored as "Untitled Workflow" and a name is trimmed to 1 to 100 characters (specs/001-workflow-core/data-model.md `Workflow.name`, `Action.definition_version`, `Action.settings`).
- [x] T021 Implement `WorkflowDocument` and the `Edit` protocol in `src/bazzite_scheduler/ui/model/document.py` (snapshots of the immutable 001 `Workflow`, merge keys, `subscribe(callback)`) to pass T019, using the fields of specs/003-workflow-editor/data-model.md `WorkflowDocument.workflow`, `WorkflowDocument.past`, `WorkflowDocument.future`, `WorkflowDocument.merge_key`, `WorkflowDocument.dirty`, `WorkflowDocument.saved_modified`, `WorkflowDocument.saved`, `WorkflowDocument.save_error`, `WorkflowDocument.read_only`.
- [x] T022 Add the `AddAction` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-023, default settings from the definition, no merge key), setting `definition_version` as in specs/001-workflow-core/data-model.md `Action.definition_version`.
- [x] T023 Add the `SetSetting` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-031, merge key `("setting", action_id, key)` for text-like fields).
- [x] T024 Add the `RenameWorkflow` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-015, merge key `("name",)`), following specs/001-workflow-core/data-model.md `Workflow.name` (1 to 100 characters after trimming) and narrowing it: a blank name is stored as "Untitled Workflow" (spec edge case), completing T020.
- [x] T025 [P] Write `tests/unit/ui_model/test_document_merge.py` for 001 research R21: after an outside write, `trust` and `trigger.enabled` are taken from disk when the document value still equals `saved`, the user's value wins when it changed, and the merged values count as saved (specs/003-workflow-editor/data-model.md `WorkflowDocument.saved`, `WorkflowDocument.saved_modified`).
- [x] T026 Add `WorkflowDocument.merge_external(on_disk)` to `src/bazzite_scheduler/ui/model/document.py` (pure, field rule of R21) to pass T025.

### Types and start list

- [x] T027 [P] [Bazzite] Write `tests/ui/test_types.py`: `TYPES` holds only `MANUAL`, Manual has the FR-012 tile summary, no header, and `row_status` returns None (specs/003-workflow-editor/data-model.md `TypeSupport.type`, `TypeSupport.title`, `TypeSupport.icon_name`, `TypeSupport.tile_summary`, `TypeSupport.tile_description`, `TypeSupport.header`, `TypeSupport.row_status`).
- [x] T028 Implement `TypeSupport`, `EditorContext` (open `WorkflowDocument`, registry, an `edit(Edit)` callable), `MANUAL`, and `TYPES = [MANUAL]` in `src/bazzite_scheduler/ui/types.py` to pass T027, with the fields of specs/003-workflow-editor/data-model.md `TypeSupport.type`, `TypeSupport.title`, `TypeSupport.icon_name`, `TypeSupport.tile_summary`, `TypeSupport.tile_description`, `TypeSupport.header`, `TypeSupport.row_status` (R12).
- [x] T029 [P] Write `tests/unit/ui_model/test_start_list.py`: sort by `modified` newest first, name filter ignoring case, `last_result` order (running, newest record, never run), `needs_review` for untrusted, error rows ("Cannot open" with reason, "Made by a newer version of Bazzite Scheduler" for a newer schema), type title and status injected as callables so `ui.model` never imports `ui.types` (specs/003-workflow-editor/data-model.md `StartRow.workflow_id`, `StartRow.name`, `StartRow.type_title`, `StartRow.modified`, `StartRow.last_result`, `StartRow.type_status`, `StartRow.needs_review`, `StartRow.error`).
- [x] T030 Implement `StartListModel` and `StartRow` in `src/bazzite_scheduler/ui/model/start_list.py` to pass T029, using `StartRowResult` and the fields of specs/003-workflow-editor/data-model.md `StartRow.workflow_id`, `StartRow.name`, `StartRow.type_title`, `StartRow.modified`, `StartRow.last_result`, `StartRow.type_status`, `StartRow.needs_review`, `StartRow.error`.

### Window shell

- [x] T031 [P] Create `src/bazzite_scheduler/ui/style.css` with only libadwaita named colors: card frame, selected highlight, notch pill states (normal, converted, warning), `drop-before` and `drop-after` markers, dimmed disabled card (contracts/ui-map.md CSS).
- [x] T032 Create `src/bazzite_scheduler/ui/app.py`: `Adw.Application` with id `io.github.dodotechhub.bazzitescheduler` (single instance, R16), loads the 002 registry, `WorkflowStore`, `RunRecordStore`, `EditorPreferences`, and `main()` that runs the application.
- [x] T033 Create `src/bazzite_scheduler/ui/window.py`: `Adw.ApplicationWindow` `main-window` (minimum 600x480, size and maximized state from preferences and saved on close), `Adw.ToastOverlay` `toasts`, `Adw.NavigationView` `navigation`, CSS provider for T031, and `announce(text)` using `Gtk.Accessible.announce` (FR-068).
- [x] T034 Create `src/bazzite_scheduler/ui/start_page.py`: `workflows` navigation page with header bar ([New] [Import] and main menu), a `workflow-list` boxed list built from T030, and row activation that asks the window to open the workflow (FR-001, FR-003, FR-005).
- [x] T035 [Bazzite] Create `tests/ui/conftest.py`: skip without `gi` and Adw 1, temporary `XDG_*` folders, `BAZZITE_SCHEDULER_TEST_ACTIONS=1` set before the registry loads, fixtures that copy files from `tests/fixtures/workflows/ui/` (and `tests/fixtures/workflows/invalid/`) into the store, an app and window fixture, `wait_idle()`, and `find_widget(name)` by `set_name` per contracts/ui-map.md.
- [x] T036 Create `src/bazzite_scheduler/ui/run_bridge.py` with one serialized background worker, `sync_triggers(only)`, that calls `triggers.sync_all(all stored workflows, only=id)` off the main thread and returns `SyncProblem` entries to a callback (R12, 001 research R20).
- [x] T037 [P] [Bazzite] Write `tests/ui/test_startup_sync.py`: starting the app calls `triggers.sync_all` once with every stored workflow and `only=None`, silently (001 research R26, `triggers.sync_all` monkeypatched).
- [x] T038 Make `src/bazzite_scheduler/ui/app.py` call T036 for all workflows at startup to pass T037.

### Autosave

- [x] T039 [P] [Bazzite] Write `tests/ui/test_autosave.py`: the file changes within 1.5 s of an edit and the timer is not restarted by later edits (SC-005, FR-061), pending changes flush before Run, Step, Export, Back, window close, and quit (FR-062), `sync_all` runs after each save, and a pending autosave keeps a loop-guard `trigger.enabled=false` written by `update_fields` (R21).
- [x] T040 Implement `src/bazzite_scheduler/ui/autosave.py`: 1 s save timer started by the first unsaved edit, `flush()` for the FR-062 points, `WorkflowStore.save` on the main thread, `merge_external` before each write when the file `modified` differs from `saved_modified`, and T036 after each save, to pass T039.

### Packaging permissions

- [x] T041 Add `--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, and `--device=dri` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml` (FR-073, specs/README.md Permissions), with no other permission. Already in the manifest from 002 (question dialog); no change needed.

**Checkpoint**: Foundation ready. `uv run pytest` passes on macOS, and `T035` runs on Bazzite.

---

## Phase 3: User Story 1 - Build and run a manual workflow (Priority: P1) MVP

**Goal**: Create a Manual workflow, add actions, fill their settings, press Run, and see card feedback, the log, and the status line.

**Independent Test**: With the start view, type picker (Manual), library, canvas, card settings, Run, card feedback, log, and status line, build "Get Specified Files, then Copy Files" and see the files copied and the run logged (spec US1).

### Tests for User Story 1 (write first, they must fail before implementation)

- [x] T042 [P] [US1] Write `tests/unit/ui_model/test_settings_form.py`: `control_for` for every `FieldType` (CHOICE with 2 to 5 options is `toggle_group`, 6 or more `combo`, secret TEXT is `password_entry`, `file_rules` falls back to `text_list`), `visible_fields` hides `if_nobody_can_answer` unless the action needs a person or Show when run is on and honors `shown_when`, `has_insert_variable` is true for TEXT, MULTILINE_TEXT, TEXT_LIST, COMMAND, FILE, FOLDER, PATH_LIST and never for SCRIPT (`ControlKind`).
- [x] T043 [P] [US1] Write `tests/unit/ui_model/test_library.py` for Actions mode: "All Actions" first then the 002 categories, items sorted by name, case-insensitive search over name, keywords, and description, search switches to All Actions and clearing restores the category, `empty_text` for no results, description sections with no text are left out (specs/003-workflow-editor/data-model.md `LibraryModel.mode`, `LibraryModel.category`, `LibraryModel.category_before_search`, `LibraryModel.query`, `LibraryModel.items`, `LibraryModel.selected`, `LibraryModel.description`, `LibraryModel.empty_text`).
- [x] T044 [P] [US1] Write `tests/unit/ui_model/test_run_session.py`: feed 001 event sequences and check `RunSession` states (`idle`, `starting`, `running`, `stopping`, finished), a refused start returns to `idle`, `per_action` outcomes, `log` rows with `depth` and `log_text()` indentation, redacted output kept as `ResultsView` (first 200 values and `more`), status line texts and time format ("0.4 s", "12 s", "3 min 5 s"), failed, timed out, stopped and already running texts, and button states for those states (specs/003-workflow-editor/data-model.md `RunSession.run_id`, `RunSession.origin`, `RunSession.trigger`, `RunSession.state`, `RunSession.total`, `RunSession.current`, `RunSession.per_action`, `RunSession.log`, `RunSession.result`, `RunSession.reason`, `RunSession.elapsed_ms`).
- [x] T045 [P] [US1] Write `tests/unit/ui_model/test_canvas_cards.py`: `CardView` title (custom, definition name, "Unknown action: <id>"), subtitle, icon, `unknown`, switches, `can_show_when_run`, `accepts_input`, `provides_items`, `setting_problems` and `warnings` from `check()` issues, `error`, `duration_ms`, `collapsed`, and the status decision table in order (specs/003-workflow-editor/data-model.md `CardView.action_id`, `CardView.position`, `CardView.total`, `CardView.title`, `CardView.subtitle`, `CardView.icon_name`, `CardView.unknown`, `CardView.disabled`, `CardView.ignore_input`, `CardView.show_when_run`, `CardView.can_show_when_run`, `CardView.accepts_input`, `CardView.provides_items`, `CardView.warnings`, `CardView.setting_problems`, `CardView.status`, `CardView.duration_ms`, `CardView.error`, `CardView.results`, `CardView.collapsed`), and an edit clears the last run's card states (FR-055).
- [x] T046 [P] [US1] Write `tests/unit/ui_model/test_canvas_drop.py`: `insert_index(pointer_y, row_bounds)` for top, between, bottom, and empty canvas, the index after the selected card or at the end when none is selected (FR-023), and `first_problem_index` (FR-048, FR-050).
- [x] T047 [P] [US1] [Bazzite] Write `tests/ui/test_new_workflow.py` for US1.1: New, Manual tile, Create opens an empty editor with the canvas hint and the name field focused; Cancel creates nothing; Enter or double-click on a tile creates at once; the new workflow is saved as "Untitled Workflow", Manual, trusted.
- [x] T048 [P] [US1] [Bazzite] Write `tests/ui/test_add_actions.py` for US1.2 and US1.3: double-click and Enter in the library add after the selected card or at the end and select the new card, the canvas drop handler shows `drop-before` or `drop-after` and inserts at the marker, the library toggle hides and shows and its width and state persist (FR-024).
- [x] T049 [P] [US1] [Bazzite] Write `tests/ui/test_setting_rows_basic.py`: rows for TEXT, secret TEXT, MULTILINE_TEXT, SCRIPT, COMMAND, NUMBER, SWITCH, CHOICE (inline and dropdown) edit the document, show `help`, mark a problem with the `error` class plus text (FR-033), and are insensitive while the canvas is read-only.
- [x] T050 [P] [US1] [Bazzite] Write `tests/ui/test_setting_rows_lists.py`: rows for FILE, FOLDER, PATH_LIST, TEXT_LIST, `file_rules` (as text list), VARIABLE, WORKFLOW (excludes this workflow), and APP (list from the 002 host app lookup, monkeypatched). Done with the `file_rules` rule list control (A8), not a text list.
- [x] T051 [P] [US1] [Bazzite] Write `tests/ui/test_run_feedback.py` for US1.4 to US1.6: Run with Emit Text and Run Test Command marks cards done with durations and the status line reads "Workflow completed in …", the log lists every action, the failing fixture marks the card failed with the message, scrolls to it, status "Workflow failed: <action>", later cards skipped, a timed-out run shows "Timed out", Results lists kind and count, the canvas is read-only during a run, card states appear within 0.5 s (SC-007), Run is blocked with the first problem card shown when a required setting is empty (FR-050), and a run-end notification is sent only when the window is not focused (FR-054).

### Implementation: view-models (no gi)

- [x] T052 [P] [US1] Implement `src/bazzite_scheduler/ui/model/settings_form.py` (`control_for`, `visible_fields`, `has_insert_variable`) to pass T042.
- [x] T053 [P] [US1] Implement `LibraryModel` Actions mode in `src/bazzite_scheduler/ui/model/library.py` to pass T043, with the fields of specs/003-workflow-editor/data-model.md `LibraryModel.mode`, `LibraryModel.category`, `LibraryModel.category_before_search`, `LibraryModel.query`, `LibraryModel.items`, `LibraryModel.selected`, `LibraryModel.description`, `LibraryModel.empty_text`.
- [x] T054 [P] [US1] Implement `RunSession` (without pause and question handling), `StatusLine`, `LogRow`, and the button-state table in `src/bazzite_scheduler/ui/model/run_session.py` to pass T044, using specs/003-workflow-editor/data-model.md `RunSession.run_id`, `RunSession.origin`, `RunSession.trigger`, `RunSession.state`, `RunSession.total`, `RunSession.current`, `RunSession.next_index`, `RunSession.per_action`, `RunSession.log`, `RunSession.pending_question`, `RunSession.result`, `RunSession.reason`, `RunSession.elapsed_ms` and the `LogRow` fields (`time`, `depth`, `level`, `icon_name`, `message`, `duration_ms`).
- [x] T055 [US1] Implement `CardView`, `CanvasModel`, `ResultsView`, the card status decision table, `insert_index`, `first_problem_index`, and the insertion index after the selected card in `src/bazzite_scheduler/ui/model/canvas.py` to pass T045 and T046, with notch fixed to `none` until T107, using the fields of specs/003-workflow-editor/data-model.md `CardView.action_id`, `CardView.position`, `CardView.total`, `CardView.title`, `CardView.subtitle`, `CardView.icon_name`, `CardView.unknown`, `CardView.disabled`, `CardView.ignore_input`, `CardView.show_when_run`, `CardView.can_show_when_run`, `CardView.accepts_input`, `CardView.provides_items`, `CardView.warnings`, `CardView.setting_problems`, `CardView.status`, `CardView.duration_ms`, `CardView.error`, `CardView.results`, `CardView.collapsed`.
- [x] T056 [US1] Make `WorkflowDocument` notify `RunSession` so any applied edit clears the last editor run's card states (FR-055) in `src/bazzite_scheduler/ui/model/document.py` and `src/bazzite_scheduler/ui/model/run_session.py`.

### Implementation: widgets

- [x] T057 [P] [US1] Create `src/bazzite_scheduler/ui/type_picker.py`: `Adw.Dialog` `type-picker` with one tile per entry of `TYPES` (icon, name, one sentence, accessible name "<type>: <tile summary>"), longer description of the selected tile, Create and Cancel, double-click or Enter creates, Escape cancels (FR-011 to FR-013).
- [x] T058 [US1] Add to `src/bazzite_scheduler/ui/window.py`: `open_workflow(id)` that builds the `editor` navigation page with its `WorkflowDocument`, keeps one editor session per workflow id (selected card, collapsed cards, `RunSession`), and `win.back` (Alt+Left) that flushes autosave and pops to the start view (FR-005).
- [x] T059 [US1] Add `app.new` (Ctrl+N) to `src/bazzite_scheduler/ui/app.py`: open T057, on Create save a new trusted workflow named "Untitled Workflow" with `WorkflowStore.save`, open it with the name field focused, and wire the header New button and the empty-state New button to it (FR-013).
- [x] T060 [US1] Create `src/bazzite_scheduler/ui/setting_rows.py` with the text-like rows from contracts/ui-map.md Setting controls (TEXT, secret TEXT, MULTILINE_TEXT, SCRIPT, COMMAND) built from callbacks (current value, set value, field) so the Show when run dialog can reuse them, with `enable-undo` off on every `Gtk.Text` and `Gtk.TextView` (R9), `help` as subtitle, and the problem style (FR-031, FR-033).
- [x] T061 [US1] Add NUMBER (`Adw.SpinRow`), SWITCH, and CHOICE (`Adw.ToggleGroup` for 2 to 5 options, `Adw.ComboRow` for more) rows to `src/bazzite_scheduler/ui/setting_rows.py`.
- [x] T062 [US1] Add FILE and FOLDER rows (`Adw.EntryRow` plus "Choose…" with `Gtk.FileDialog`) to `src/bazzite_scheduler/ui/setting_rows.py`.
- [x] T063 [US1] Add PATH_LIST and TEXT_LIST rows (`Adw.ExpanderRow` with per-entry remove buttons and add rows) to `src/bazzite_scheduler/ui/setting_rows.py`, and use the TEXT_LIST row for `file_rules` values with a `ponytail:` comment (raw rule strings, upgrade to a rule editor if users need one). Done: `file_rules` uses its own rule list row (A8), not the text list fallback.
- [x] T064 [US1] Add VARIABLE (`Adw.ComboRow` of workflow variables with a "No variables yet" state) and WORKFLOW (`Adw.ComboRow` of other saved workflows by name) rows to `src/bazzite_scheduler/ui/setting_rows.py`.
- [x] T065 [US1] Add the APP row (name and icon, "Choose…" popover with search) to `src/bazzite_scheduler/ui/setting_rows.py`, loading the app list from the 002 host lookup in a worker thread when the popover opens (R5). Done with `installed_apps()` in `actions/apps.py` (002 file, added for this task).
- [x] T066 [US1] Create `src/bazzite_scheduler/ui/card.py` `CardRow`: header (action icon, title, accessible names from contracts/ui-map.md), body `Gtk.Revealer` with the card error label and an `Adw.PreferencesGroup` of rows from T060 to T065 using `visible_fields`, selection highlight via T031 (FR-029, FR-031, FR-040). Done; the body is a plain box of per-setting boxed lists, not an `Adw.PreferencesGroup`, so help and problem text can sit below each row.
- [x] T067 [US1] Add the status area to `src/bazzite_scheduler/ui/card.py`: icon or `Adw.Spinner` plus text label per `CardStatus` and the duration, with the accessible label from `CardView` (FR-030).
- [x] T068 [US1] Add the footer to `src/bazzite_scheduler/ui/card.py`: `Adw.InlineViewSwitcher` (Results, Options) with Results showing kind, count, first 200 values, "and <n> more", or "No results yet" (FR-034).
- [x] T069 [US1] Create `src/bazzite_scheduler/ui/canvas.py`: `CardItem` (`GObject`), `Gio.ListStore` bound to `Gtk.ListBox` `cards` with `splice` only at changed `action_id` positions, single selection, the empty hint from FR-025, and the type header slot above the cards that calls `TypeSupport.header(EditorContext)` (FR-041, R4). Done; the drop target sits on the content box so the empty hint accepts drops too.
- [x] T070 [US1] Add the `LibraryActionDrag` and `CardDrag` GObject types to `src/bazzite_scheduler/ui/canvas.py` (R6). Done; `CardDrag` is defined and accepted, moving cards by drag arrives with the card editing batch.
- [x] T071 [US1] Add the canvas `Gtk.DropTarget` for `LibraryActionDrag` to `src/bazzite_scheduler/ui/canvas.py`: `drop-before` or `drop-after` marker from `insert_index` and an `AddAction` edit at the marker (US1.3).
- [x] T072 [US1] Add edge scrolling to `src/bazzite_scheduler/ui/canvas.py`: a 30 ms timer scrolls while the pointer is within 48 px of the top or bottom and stops on leave or drop (FR-037).
- [x] T073 [US1] Add to `src/bazzite_scheduler/ui/canvas.py` scrolling to the running card unless the user scrolled away, and scrolling to the failed card (FR-051).
- [x] T074 [US1] Bind `WorkflowDocument.read_only` in `src/bazzite_scheduler/ui/canvas.py` and `src/bazzite_scheduler/ui/card.py` so settings rows, add, drop, and card commands are disabled during an editor run (FR-051).
- [x] T075 [US1] Create `src/bazzite_scheduler/ui/library_pane.py` Actions mode: `Adw.InlineViewSwitcher` over `library-stack` (Actions page only for now), `library-search`, `library-categories` and `library-items` lists with icons, no-results `Adw.StatusPage`, description `Gtk.Expander` bound to `description_expanded`, double-click or Enter adds the action as an `AddAction` edit (FR-018 to FR-023). Done; the library pane is a `Gtk.Box` around an `Adw.ToolbarView` (the toolbar view cannot be subclassed).
- [x] T076 [US1] Add a `Gtk.DragSource` offering `LibraryActionDrag` to library action rows in `src/bazzite_scheduler/ui/library_pane.py`.
- [x] T077 [US1] Create `src/bazzite_scheduler/ui/editor_page.py`: `Adw.ToolbarView` with the header bar (Back and Library toggle with accessible names, `workflow-name` `Gtk.EditableLabel` with the type as subtitle, main menu, Stop, Step, and Run with `Adw.ButtonContent`, Run suggested) per contracts/ui-map.md (FR-015).
- [x] T078 [US1] Add the wide layout to `src/bazzite_scheduler/ui/editor_page.py`: `Adw.MultiLayoutView` `multi-layout` with a `Gtk.Paned` (library, content), the library toggle on F9 (`win.toggle-library`), and library width and shown state read and saved through preferences (FR-024). The narrow layout (Adw.OverlaySplitView) is left to the layout tasks; only the "wide" layout exists.
- [x] T079 [US1] Wire the workflow name field in `src/bazzite_scheduler/ui/editor_page.py` to `RenameWorkflow` (in-place edit, focus on a new workflow, blank becomes "Untitled Workflow"). Done in Batch 4 with the editor page; the rename edit is applied when the label stops editing.
- [x] T080 [US1] Add the bottom pane to `src/bazzite_scheduler/ui/editor_page.py`: vertical `Gtk.Paned` `canvas-paned`, `Adw.InlineViewSwitcher` over `bottom-stack` (Log page only for now), resizable and collapsible, height and shown state through preferences, Ctrl+J `win.toggle-bottom-pane` (FR-043).
- [x] T081 [P] [US1] Create `src/bazzite_scheduler/ui/log_pane.py`: `Gtk.ListView` `log` over `Gtk.TreeListModel` with `Gtk.TreeExpander`, parent rows by `depth`, errors and warnings with icon and text, action rows with duration (FR-044). Action rows (title, duration) are built by `RunSession` and `rows_from_record`, because 001 logs only what an action writes.
- [x] T082 [US1] Add the `run-selector` `Gtk.DropDown` to `src/bazzite_scheduler/ui/log_pane.py`: stored run records newest first by start time, trigger, and result, defaulting to the current or latest run (FR-045).
- [x] T083 [US1] Add `win.copy-log` (Copy Log) to `src/bazzite_scheduler/ui/log_pane.py`, copying `log_text()` of the shown run to the clipboard (FR-046).
- [x] T084 [P] [US1] Create `src/bazzite_scheduler/ui/status_line.py`: `status-line` with role STATUS, bottom pane toggle, `Adw.Spinner` while running, status text, `Gtk.LevelBar` progress, and the warning count button (FR-048, contracts/ui-map.md).
- [x] T085 [US1] Implement editor runs in `src/bazzite_scheduler/ui/run_bridge.py`: flush autosave, `check()` and block on issues by scrolling to the first problem card and announcing it (FR-050), then `start_run(trigger=Trigger.EDITOR, ...)` in a daemon thread with 002's `DialogAnswerer`, forwarding each event with `GLib.idle_add` to the `RunSession`, and posting the `RunOutcome` (R7, FR-049). Questions go through 002's `DialogAnswerer`. `RunBridge` is in `run_bridge.py`; Step from idle starts paused with one step granted, so the first action runs and the run pauses before the second. The Review dialog for untrusted workflows (T123 and later) is not built yet: such a run is refused by `start_run` and the status line shows the message.
- [x] T086 [US1] Keep one `RunSession` per workflow id in `src/bazzite_scheduler/ui/run_bridge.py` so going back and reopening shows the same run, and a refused start (skipped "Already running") shows the status line text "This workflow is already running".
- [x] T087 [US1] Add Stop to `src/bazzite_scheduler/ui/run_bridge.py` through `RunControl.stop()` with the `stopping` state (FR-016).
- [x] T088 [US1] Add `win.run` (Ctrl+R) and `win.stop` (Ctrl+Period) to `src/bazzite_scheduler/ui/window.py`, enabled by the button-state table and bound to the header buttons (FR-016).
- [x] T089 [US1] Bind `RunSession` and `CanvasModel` to cards, the status line, and the log in `src/bazzite_scheduler/ui/editor_page.py` so card states update as events arrive and stay until the next edit or run (FR-051, FR-055).
- [x] T090 [US1] Create or complete `src/bazzite_scheduler/ui/notifications.py` (001 research R22): `send(app, notification)` with `Gio.Application.send_notification`, notification ids `failed-<workflow-id>`, `running-<workflow-id>`, `skipped-<workflow-id>`, and optional buttons for `app.show-run` and `app.stop-run`. Success and stopped results use the id `finished-<workflow-id>` (the research names only failed, running, skipped). `app.stop-run` and the running notification come with the notification action tasks.
- [x] T091 [US1] Send a run-result notification from `src/bazzite_scheduler/ui/run_bridge.py` through T090 when the window is not focused, and announce the result with `announce` (FR-054). Sent by `Application._run_finished` through `ui/notifications.run_ended`; the window announces the result.

**Checkpoint**: User Story 1 works on its own on Bazzite (`T047`, `T048`, `T051` pass).

---

## Phase 4: User Story 2 - Find and manage workflows (Priority: P1)

**Goal**: One list of all workflows with open, search, rename, export, import, and delete.

**Independent Test**: With workflow files in the data folder, find one by search, open it, go back, export it, import the exported file, and delete the copy (spec US2).

### Tests for User Story 2

- [x] T092 [P] [US2] [Bazzite] Write `tests/ui/test_start_view.py`: rows newest first, search filters ignoring case, empty state with New Workflow and Import, row text for type, last result, "Needs review", and "Cannot open: <reason>" for the invalid and newer-version fixtures, "Cannot open" rows offer only Export and Delete, a row shows Running when `active_run` is set, rename in place (US2.1 to US2.3).
- [x] T093 [P] [US2] [Bazzite] Write `tests/ui/test_import_export_delete.py`: Export writes a `.json` file without run records, Import of a valid file adds a "Needs review" workflow and opens it with no run and no trigger, an invalid file shows the toast "The file is not a valid workflow", Delete asks naming the workflow and removes the file, run records, and triggers (`sync_all` called) (US2.4 to US2.6, FR-007 to FR-009).
- [x] T094 [P] [US2] [Bazzite] Write `tests/ui/test_single_instance.py`: a second `activate` presents the existing window and creates no second one (FR-010). Note: the remote-instance check skips without a session bus name.

### Implementation for User Story 2

- [x] T095 [US2] Add the search bar to `src/bazzite_scheduler/ui/start_page.py`: `Gtk.SearchBar` with `workflow-search`, the "Search Workflows" toggle, and Ctrl+F focusing it on the start view (FR-003). Note: the Ctrl+F action `win.search-library` focuses it on the start view.
- [x] T096 [US2] Add the `workflows-empty` `Adw.StatusPage` to `src/bazzite_scheduler/ui/start_page.py` with a one-sentence explanation, New Workflow, and Import (FR-004).
- [x] T097 [US2] Complete the rows in `src/bazzite_scheduler/ui/start_page.py`: name, type, type status, last result, "Needs review" or "Cannot open: <reason>", accessible name per contracts/ui-map.md, and list refresh when the page is shown (FR-002).
- [x] T098 [US2] Add the row menu to `src/bazzite_scheduler/ui/start_page.py` with `row.open`, `row.rename`, `row.export`, `row.delete` (Open and Rename off for "Cannot open"), Enter opens, and rename in place saves through `WorkflowStore` and calls `sync_triggers` (FR-006).
- [x] T099 [US2] Implement export in `src/bazzite_scheduler/ui/window.py`: `win.export` and `row.export` flush autosave, ask for a name with `Gtk.FileDialog.save` (suggested `<workflow name>.json`), and write `export_bytes` (or `raw_bytes` for a "Cannot open" row) with `Gio.File.replace_contents_async` (FR-008, R17).
- [x] T100 [US2] Implement `app.import` (Ctrl+O) in `src/bazzite_scheduler/ui/app.py`: `Gtk.FileDialog.open` with a `*.json` filter, `load_contents_async`, `WorkflowStore.import_bytes`, an error toast on failure, and open the new workflow, never running it (FR-009).
- [x] T101 [US2] Implement delete in `src/bazzite_scheduler/ui/start_page.py`: `Adw.AlertDialog` naming the workflow and saying its schedule and run history are removed too, then `WorkflowStore.delete` and `sync_triggers` (FR-007).
- [x] T102 [US2] Add to `src/bazzite_scheduler/ui/run_bridge.py` a 2 s `GLib.timeout_add_seconds` poller of `active_run` and the newest run record for visible rows and the open workflow, stopped while the window is hidden, feeding Running and last result into `StartListModel` (R8). Note: refreshes the start view; the open workflow's external runs come with T191.
- [x] T103 [US2] Make `do_activate` in `src/bazzite_scheduler/ui/app.py` present the existing window instead of creating another (FR-010). Note: `do_activate` already presented the existing window; covered by the test.

**Checkpoint**: User Stories 1 and 2 work independently.

---

## Phase 5: User Story 3 - Check data flow before running (Priority: P1)

**Goal**: Connection notches and card warnings show kind matches, conversions, mismatches, ignored input, and disabled cards before a run.

**Independent Test**: Put a card that provides nothing above a card that needs files, see the warning on the notch and card, insert a provider, and see it clear (spec US3).

- [x] T104 [P] [US3] Write `tests/unit/ui_model/test_canvas_notches.py`: notch state and text per FR-027 (match "Files", "Text", "URLs", "Items"; converted "Text to Files" and "Text to URLs"; mismatch "Expects <kind>, gets <kind>"; ignored; no input "Expects <kind>, gets nothing"), no top notch for an action that accepts no input, disabled cards skipped as in FR-028, mismatch and no input added to `warnings`, the notch text part of `accessible_description`, and every `junctions()` mismatch has a `kind_mismatch` issue and the reverse (SC-003) (specs/003-workflow-editor/data-model.md `CardView.notch`, `CardView.warnings`).
- [x] T105 [P] [US3] Write `tests/unit/ui_model/test_document_switches.py`: the `SetSwitch` edit for `disabled`, `ignore_input`, and `show_when_run` (no merge key) (specs/003-workflow-editor/data-model.md `CardView.disabled`, `CardView.ignore_input`, `CardView.show_when_run`).
- [x] T106 [P] [US3] [Bazzite] Write `tests/ui/test_notches.py` with the notches and mismatch fixtures: notch texts and warning icons, disabled card dimmed with "Disabled" and the notch below comparing across it, Ignore input toggled in Options changes the notch, the status line shows the warning count and activating it scrolls to the first warning card, Run blocked on a mismatch (US3.1 to US3.5).
- [x] T107 [US3] Add notch computation from `engine.checks.junctions` and the FR-027 texts to `src/bazzite_scheduler/ui/model/canvas.py` to pass T104, using specs/003-workflow-editor/data-model.md `CardView.notch` and `CardView.warnings`.
- [x] T108 [US3] Add the `SetSwitch` edit to `src/bazzite_scheduler/ui/model/document.py` to pass T105, using specs/003-workflow-editor/data-model.md `CardView.disabled`, `CardView.ignore_input`, and `CardView.show_when_run`.
- [x] T109 [US3] Add the notch to `src/bazzite_scheduler/ui/card.py`: icon plus text, absent for state `none`, normal, neutral, and warning styles from T031, never color alone (FR-026, FR-027, FR-069). Note: built in Batch 4; this batch added the neutral style for ignored input and the widget test.
- [x] T110 [US3] Show disabled cards in `src/bazzite_scheduler/ui/card.py` dimmed with a "Disabled" label and the skipped status text. Note: built in Batch 4; tested here.
- [x] T111 [US3] Add the Options tab to the footer in `src/bazzite_scheduler/ui/card.py` with the "Ignore this action's input" `Adw.SwitchRow` (only when the card accepts input) using T108 (FR-034). Note: built in Batch 4; tested here.
- [x] T112 [US3] Wire the warning count and its activation in `src/bazzite_scheduler/ui/status_line.py` to `first_problem_index` and scrolling in `src/bazzite_scheduler/ui/canvas.py` (FR-048). Note: built in Batch 5; tested here.

**Checkpoint**: User Stories 1 to 3 work independently.

---

## Phase 6: User Story 4 - Edit cards quickly (Priority: P2)

**Goal**: Reorder, rename, duplicate, disable, collapse, remove, and undo.

**Independent Test**: Build a 4-card workflow, reorder by drag and by Move Up and Move Down, rename and duplicate a card, disable one, remove one, and undo each step back to the start (spec US4).

- [x] T113 [P] [US4] Write `tests/unit/ui_model/test_document_edits_cards.py`: `RemoveAction`, `MoveAction` (to index, no move past the ends), `DuplicateAction` (new UUID, same settings and switches, inserted below), `RenameAction` (merge key `("title", action_id)`, empty clears the title, 1 to 100 characters), and a full undo then redo through every edit type (FR-063) (specs/001-workflow-core/data-model.md `Action.title`, `Action.id`).
- [x] T114 [US4] Add the `RemoveAction` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-039).
- [x] T115 [US4] Add the `MoveAction` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-035, FR-037).
- [x] T116 [US4] Add the `DuplicateAction` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-036).
- [x] T117 [US4] Add the `RenameAction` edit to `src/bazzite_scheduler/ui/model/document.py` (US4.3) following specs/001-workflow-core/data-model.md `Action.title` (1 to 100 characters) and narrowing it: an empty title clears the custom title.
- [x] T118 [P] [US4] [Bazzite] Write `tests/ui/test_card_editing.py`: Move Up and Move Down (unavailable at the ends), Duplicate, Disable and Enable, Rename in place with the action name as subtitle, Remove shows "Removed <title>" with Undo, collapse hides body and footer and is remembered for the session, `win.undo` and `win.redo` restore every step, typing a word is one undo step, and Ctrl+Z reaches the app while a text field has focus (R9 verify). Typing a word is one undo step is tested through the text view buffer; Ctrl+Z reaching the app is checked as the `win.undo` accelerator plus `enable-undo` off on the text buffers (a synthetic key press is not sent under Broadway).
- [x] T119 [US4] Add the card menu to `src/bazzite_scheduler/ui/card.py` with the `card` action group: Rename, Duplicate, Disable or Enable, Ignore Input, Move Up, Move Down, Show in Library, Remove, with the enablement rules of contracts/ui-map.md (FR-035). `card.toggle-ignore-input` is a stateful action (a check mark); the Disable or Enable label follows the card.
- [x] T120 [US4] Add in-place rename with `Gtk.EditableLabel` and the action-name subtitle to `src/bazzite_scheduler/ui/card.py` (US4.3, FR-029).
- [x] T121 [US4] Add the collapse toggle to `src/bazzite_scheduler/ui/card.py`, hiding body and footer and keeping the header and status, with session-only state in the editor session (FR-038).
- [x] T122 [US4] Add the remove button to `src/bazzite_scheduler/ui/card.py` and a toast "Removed <title>" with an Undo button in `src/bazzite_scheduler/ui/window.py` (FR-039).
- [x] T123 [US4] Add a `Gtk.DragSource` on card headers offering `CardDrag` and handle `CardDrag` in the canvas drop target as a `MoveAction` in `src/bazzite_scheduler/ui/canvas.py` (FR-037). The drag source sits on the card header; dropping a `CardDrag` becomes a `MoveAction` through `move_index`.
- [x] T124 [US4] Add the bubble-phase `Gtk.ShortcutController` to `src/bazzite_scheduler/ui/canvas.py` for Delete, F2, Ctrl+D, Alt+Up, and Alt+Down acting on the selected card (R13).
- [x] T125 [US4] Implement `card.show-in-library` in `src/bazzite_scheduler/ui/library_pane.py`: select the card's action and show its description (FR-040).
- [x] T126 [US4] Add `win.undo` (Ctrl+Z) and `win.redo` (Ctrl+Shift+Z) to `src/bazzite_scheduler/ui/window.py`, enabled by `can_undo`, `can_redo`, and an editable canvas, and end a merge on focus change or after 1 s without typing (FR-063). Undo and Redo also end a merge when the focus moves or after 1 s without an edit.
- [ ] T127 [US4] [Bazzite][manual] Do a real mouse drag in the Bazzite GNOME session: reorder cards by header with edge scrolling on `100-cards.json` and drag an action from the library to a drop marker (quickstart C step 2).

**Checkpoint**: User Stories 1 to 4 work independently.

---

## Phase 7: User Story 5 - Review an imported workflow before it runs (Priority: P2)

**Goal**: An untrusted workflow shows a banner, and Run opens a review of everything it touches before it can run.

**Independent Test**: Import a file with a Run Shell Script and a Move to Trash action, press Run, see the script text and paths in the review, trust it, and the run starts (spec US5).

- [x] T128 [P] [US5] Write `tests/unit/ui_model/test_review.py`: `ReviewView` groups per action in run order with title, "Runs on the host", "Asks a person", touch lines (label, value, operation), a callout flag on `delete_permanently` and host commands, script and command text in full, `[hidden]` for secrets, and the trigger line; and that no applied edit changes `trust` (FR-060) (specs/003-workflow-editor/data-model.md `ReviewView`).
- [x] T129 [P] [US5] Implement `ReviewView` in `src/bazzite_scheduler/ui/model/review.py` from 001 `review_summary()` to pass T128.
- [x] T130 [P] [US5] [Bazzite] Write `tests/ui/test_review_flow.py` with the untrusted fixture: opening shows the `untrusted-banner` with Review, Run and Step open the review dialog instead of running, the dialog lists script text and paths with "Deletes permanently" and "Runs on the host" called out, Cancel leaves it untrusted and runs nothing, Trust and Run sets trust and starts the run and calls `sync_all`, the banner button offers only Trust, editing keeps it untrusted, and import creates no trigger (US5.1 to US5.4, SC-008).
- [x] T131 [P] [US5] Create `src/bazzite_scheduler/ui/review_dialog.py`: `Adw.Dialog` `review` with one group per card (accessible name "Step <n>: <title>"), monospace blocks for script and command text, callouts with icon and text, and buttons "Trust and Run" and "Cancel" (or "Trust" from the banner) (FR-058, FR-059).
- [x] T132 [US5] Add the `untrusted-banner` `Adw.Banner` with Review to `src/bazzite_scheduler/ui/editor_page.py` and the `win.review` action in `src/bazzite_scheduler/ui/window.py`, enabled when the workflow is untrusted (FR-056).
- [x] T133 [US5] Make Run and Step in `src/bazzite_scheduler/ui/run_bridge.py` open T131 for an untrusted workflow, and on Trust call `WorkflowStore.set_trust`, then `sync_triggers` and the run (FR-057, FR-059). `RunBridge.needs_review` and `RunBridge.trust` do the work; trust is refused when the file changed since the review, and the editor merges the new trust into the document and its undo history.

**Checkpoint**: User Stories 1 to 5 work independently.

---

## Phase 8: User Story 6 - Use variables (Priority: P2)

**Goal**: Define variables, insert `${name}` into text settings, and see values in the bottom pane.

**Independent Test**: Add variable "dest", insert `${dest}` into a text setting with Insert Variable, run, and see the value used (spec US6).

- [x] T134 [P] [US6] Write `tests/unit/ui_model/test_document_variables.py`: `AddVariable`, `RenameVariable` (merge key `("var-name", old)`), `SetVariableValue` (merge key `("var-value", name)`), `SetVariableSecret`, `RemoveVariable`, names checked against `NAME_PATTERN`, unique and not a built-in (specs/001-workflow-core/data-model.md `Variable.name`, `Variable.value`, `Variable.secret`).
- [x] T135 [P] [US6] Write `tests/unit/ui_model/test_variables_model.py`: rows with `name`, `value` masked unless `revealed`, `secret`, session-only reveal, `problem` from `check()` variable issues, and removing a used variable leaves the cards with `unknown_variable` warnings (specs/003-workflow-editor/data-model.md `VariablesModel.name`, `VariablesModel.value`, `VariablesModel.secret`, `VariablesModel.revealed`, `VariablesModel.problem`).
- [x] T136 [P] [US6] Write `tests/unit/ui_model/test_library_variables.py`: Variables mode lists "Workflow" and "Built-in" groups, the description shows the `${name}` form and the 001 `BUILTINS` text, and secret values are masked (FR-022).
- [x] T137 [P] [US6] [Bazzite] Write `tests/ui/test_variables.py`: add a variable in the bottom pane, Insert Variable puts `${name}` at the cursor, library double-click inserts into the last focused text setting, an unknown `${name}` warns on the card, a secret value is masked and revealed only on purpose, and a run uses the value (US6.1 to US6.5).
- [x] T138 [US6] Add `AddVariable` and `RemoveVariable` edits to `src/bazzite_scheduler/ui/model/document.py` (FR-047), validating specs/001-workflow-core/data-model.md `Variable.name` (pattern, unique, not a built-in).
- [x] T139 [US6] Add the `RenameVariable` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-047), validating specs/001-workflow-core/data-model.md `Variable.name`.
- [x] T140 [US6] Add `SetVariableValue` and `SetVariableSecret` edits to `src/bazzite_scheduler/ui/model/document.py` (FR-047, specs/001-workflow-core/data-model.md `Variable.value` and `Variable.secret`).
- [x] T141 [P] [US6] Implement `VariablesModel` in `src/bazzite_scheduler/ui/model/variables.py` to pass T135, using specs/003-workflow-editor/data-model.md `VariablesModel.name`, `VariablesModel.value`, `VariablesModel.secret`, `VariablesModel.revealed`, `VariablesModel.problem`.
- [x] T142 [US6] Add Variables mode to `src/bazzite_scheduler/ui/model/library.py` to pass T136.
- [x] T143 [US6] Add the Variables page to `library-stack` in `src/bazzite_scheduler/ui/library_pane.py` with the search entry name "Search Variables".
- [x] T144 [P] [US6] Create `src/bazzite_scheduler/ui/variables_pane.py`: `variables` boxed list (name, value, Secret switch, reveal toggle, remove button) and "Add Variable", added as the Variables page of `bottom-stack` in `src/bazzite_scheduler/ui/editor_page.py` (FR-047).
- [x] T145 [US6] Add the Insert Variable popover (search entry and variable list, `${name}` at the cursor) to the rows allowed by `has_insert_variable` in `src/bazzite_scheduler/ui/setting_rows.py` (FR-032).
- [x] T146 [US6] Make double-click or Enter on a library variable insert `${name}` into the last focused text setting, and offer `${name}` as a text drag from variable rows, in `src/bazzite_scheduler/ui/library_pane.py` (US6.3).
- [x] T147 [US6] Mask secret variable values in `src/bazzite_scheduler/ui/variables_pane.py` and `src/bazzite_scheduler/ui/library_pane.py`, showing them only through the reveal toggle (US6.4).

**Checkpoint**: User Stories 1 to 6 work independently.

---

## Phase 9: User Story 7 - Step through a run and answer Show when run (Priority: P3)

**Goal**: Run one action at a time and edit settings of an action during a run.

**Independent Test**: Press Step three times on a 3-card workflow and see one card run per press, then turn on Show when run on a card and see its settings dialog during the run (spec US7).

- [x] T148 [P] [US7] Write `tests/unit/ui_model/test_run_session_step.py`: `Paused` and `Resumed` give `paused` and `next_index`, "Workflow paused", the next card is `next`, button states for `paused` and `waiting_for_answer` (Run resumes, Step runs one, Stop on), `ShowWhenRun` sets `pending_question` and `waiting_for_answer` and an answer returns to `running`, `RunFinished` clears `pending_question` (specs/003-workflow-editor/data-model.md `RunSession.next_index`, `RunSession.pending_question`).
- [x] T149 [US7] Extend `RunSession` and the button-state table in `src/bazzite_scheduler/ui/model/run_session.py` with `paused`, `waiting_for_answer`, and pending Show when run to pass T148, using specs/003-workflow-editor/data-model.md `RunSession.next_index` and `RunSession.pending_question`. Already built in Batch 2 (`paused`, `waiting_for_answer`, `next_index`, `pending_question`, button table); added only the rule that a stopping run takes no new question.
- [x] T150 [P] [US7] [Bazzite] Write `tests/ui/test_step_show_when_run.py` with the three-step fixture: Step runs one action per press with "Workflow paused" and the next card marked, Run resumes, Stop ends the run as stopped, the Show when run dialog shows the card's settings, Continue uses the edited value for this run only, Cancel ends the run as stopped, the switch is hidden for actions that do not allow it, and `RunFinished` closes an open dialog (US7.1 to US7.4). Run with `DISPLAY` set (the runner shows the question only where a window can open; the test sets it).
- [x] T151 [US7] Add Step to `src/bazzite_scheduler/ui/run_bridge.py`: `start_paused=True` from idle, `control.step()` while paused or running, and Run while paused calls `control.resume()` (FR-052). Already built in Batch 5 (`RunBridge.step`, `resume`, `start(step=True)`); covered by the new test.
- [x] T152 [US7] Add `win.step` (Ctrl+Shift+R) to `src/bazzite_scheduler/ui/window.py`, enabled by the button-state table and bound to the Step button (FR-016). Already built in Batch 5 (`win.step`, Ctrl+Shift+R); covered by the new test.
- [x] T153 [P] [US7] Create `src/bazzite_scheduler/ui/run_dialogs.py`: modal `Adw.Dialog` `show-when-run` with the card title and the event's settings rendered by the T060 to T065 rows, Continue returning `ShowAnswer.continue_with(values)`, Cancel and Escape returning `ShowAnswer.cancel()`, closed on `RunFinished` (FR-053). Rows are the T060 to T065 rows. Secrets arrive as `[hidden]` and show as empty rows; only typed values are sent.
- [x] T154 [US7] Open T153 from `ShowWhenRun` events in `src/bazzite_scheduler/ui/run_bridge.py` and send the answer through `control.answer_show_when_run`. `RunBridge.answer_show_when_run` also drops any value equal to `[hidden]`.
- [x] T155 [US7] Show the `next` status in `src/bazzite_scheduler/ui/card.py` for the card the paused run will run next (FR-030, FR-052). Already built in Batch 4 and 5 (`CardStatus.NEXT`, "Next" label); covered by the new test.
- [x] T156 [US7] Add the "Show this action when the workflow runs" `Adw.SwitchRow` to the Options tab in `src/bazzite_scheduler/ui/card.py`, only when `can_show_when_run` is true. Already built in Batch 4 (Options tab switch, hidden when `can_show_when_run` is false); covered by the new test.

**Checkpoint**: All user stories work independently.

---

## Phase 10: User Story 8 - Keyboard, screen reader, and small screens (Priority: P2)

**Goal**: Every task in stories 1 to 7 works with keyboard only, a screen reader, a narrow window, and both styles.

**Independent Test**: Repeat stories 1 to 4 with keyboard only and Orca on, at 1280x800 and at a narrow window, in light and dark style (spec US8).

- [x] T157 [P] [US8] Write `tests/unit/ui_model/test_canvas_accessible.py`: `accessible_label` "Step <position> of <total>: <title>" and `accessible_description` with action name, status text (disabled, failed, done), input kind, notch text, and warnings joined (FR-067) (specs/003-workflow-editor/data-model.md `CardView.accessible_label`, `CardView.accessible_description`).
- [x] T158 [US8] Add `accessible_label` and `accessible_description` to `CardView` in `src/bazzite_scheduler/ui/model/canvas.py` to pass T157, using specs/003-workflow-editor/data-model.md `CardView.accessible_label` and `CardView.accessible_description`.
- [x] T159 [P] [US8] [Bazzite] Write `tests/ui/test_accessible_names.py`: every control named in contracts/ui-map.md Accessible names has a non-empty accessible name, card rows set label and description from `CardView`, and every `CardStatus` shows an icon and a text label (FR-067, FR-069). Note: GTK_A11Y=none hides accessible state, so `tests/ui/conftest.py` records every `update_property` call and the `accessible` fixture returns it; a card with no state to show (Ready) shows no icon and no text by design.
- [x] T160 [P] [US8] [Bazzite] Write `tests/ui/test_layout_sizes.py`: at 600 px wide the library is an overlay hidden by default and closes after an action is added, at max-height 560sp the bottom pane collapses to the status line, F9, Ctrl+J, and Ctrl+F toggle and focus the right regions, and every shortcut of FR-066 triggers its action (US8.1, US8.3, FR-071, FR-072). Note: Broadway offers at most 1024x768, so the tests use 1000x700 as the wide size and 600x700 and 1000x540 for narrow and short.
- [x] T161 [US8] Set the card row accessible label and description from `CardView` in `src/bazzite_scheduler/ui/card.py` and `src/bazzite_scheduler/ui/canvas.py` (FR-067). Note: already done by Batch 4 in `card.py`; covered by T159.
- [x] T162 [US8] Add the narrow layout (`Adw.OverlaySplitView` with the library slot) to `multi-layout` in `src/bazzite_scheduler/ui/editor_page.py`, with the library closing after an action is added and Ctrl+F opening and focusing the library search (FR-071). Note: `Adw.OverlaySplitView` is the second layout of `multi-layout`, and Ctrl+F is bound to `win.search-library` (it was not bound before).
- [x] T163 [US8] Add the two `Adw.Breakpoint`s to `src/bazzite_scheduler/ui/window.py` (`max-width: 860sp` selects the narrow layout, `max-height: 560sp` hides the bottom pane) and keep the 600x480 minimum (FR-072, R3). Note: the breakpoints tell the open editor through their `apply` and `unapply` signals (the editor page does not exist when the window is built), instead of setters on `multi-layout`.
- [x] T164 [US8] Announce run started, paused, finished with result, card failed with its error, and a blocked run with the first problem, through `announce` in `src/bazzite_scheduler/ui/run_bridge.py` (FR-068). Note: the announcements live where the state is known: `editor_page.py` (started, paused, failed card), `app.py` (finished with result), and the blocked run goes through the toast, which announces; nothing was needed in `run_bridge.py`.
- [x] T165 [US8] Announce every toast and the validation message of the field that lost focus through `announce` in `src/bazzite_scheduler/ui/window.py` and `src/bazzite_scheduler/ui/setting_rows.py` (FR-068). Note: toasts announce in `window.py` since Batch 3; the field message is announced by `SettingRow` when the focus leaves the row, never for secret fields.
- [x] T166 [US8] Create the `Adw.ShortcutsDialog` in `src/bazzite_scheduler/ui/window.py` listing every shortcut of FR-066, and add `app.shortcuts` (Ctrl+?) to `src/bazzite_scheduler/ui/app.py`.
- [x] T167 [US8] [Bazzite] Create `tests/ui/screenshots.py` (a script, not a test): render PNGs under broadway with `Gtk.WidgetPaintable` and `Gsk.CairoRenderer` at 1280x800 and 600x700 in light and dark for the start view, empty editor, two-card editor with the bottom pane, mismatch, failed run, review dialog, Show when run dialog, and the narrow layout with the library open (R15). Note: each picture is drawn by its own process (Broadway aborts the whole process on some render nodes), the 1280x800 pictures come out 1024x768 because Broadway offers at most that, and `window.get_content()` is drawn because the toplevel gives an empty paintable. Run it with the command of `scratchpad/wt.sh` with `python3 tests/ui/screenshots.py`; output is under `build/` (gitignored).
- [x] T168 [US8] [Bazzite] Run `tests/ui/screenshots.py` under broadway inside `org.gnome.Platform//51` (quickstart B3), copy the PNGs to the Mac with `scp`, and check SC-004 (library, type header, two cards, bottom pane, and status line visible, no horizontal scroll) and states shown by icon and text. (done 2026-12-09 on the Bazzite machine itself (no scp needed). Broadway caps at 1024x768, so the 1280x800 pictures were rendered on a headless `mutter --headless --virtual-monitor 1280x800`; SC-004 passed in light and dark after the compact-card fix, states show icon and text)
- [ ] T169 [US8] [Bazzite][manual] Repeat stories 1 to 4 with keyboard only, then with Orca on: every control is announced by name, cards announce position, title, state, input kind, and warnings, and results and toasts are announced once (SC-002, FR-067, FR-068, R13 verify).
- [ ] T170 [US8] [Bazzite][manual] Switch light and dark while the editor is open and turn on Large Text: all regions follow and the layout goes narrow earlier instead of clipping (FR-069, quickstart C step 4).
- [ ] T171 [US8] [Bazzite][manual] Resize to about 1280x800 and to 600 px wide, check FR-070 to FR-072, and take Print Screen shots for the record (quickstart C step 5).

**Checkpoint**: All eight user stories work independently.

---

## Phase 11: Convert To (FR-014, no separate user story)

**Goal**: Change the type of an existing workflow, keeping actions and variables.

**Independent Test**: With a test-only second `TypeSupport` appended to `TYPES`, Change Type switches the type, keeps cards, and calls `sync_all` (the Scheduled tile ships with 004).

- [x] T172 [P] Write `tests/unit/ui_model/test_document_change_type.py`: `ChangeType` replaces only `type` and keeps actions and variables (no merge key).
- [x] T173 Add the `ChangeType` edit to `src/bazzite_scheduler/ui/model/document.py` (FR-014) to pass T172.
- [x] T174 [P] [Bazzite] Write `tests/ui/test_change_type.py`: `win.change-type` is enabled only when idle with more than one entry in `TYPES` (a test `TypeSupport` is appended), the picker opens preselected, Change keeps cards and variables, flushes autosave, and calls `sync_triggers`, and an untrusted workflow stays untrusted.
- [x] T175 Implement `win.change-type` in `src/bazzite_scheduler/ui/window.py`: reuse T057 with a "Change" button, apply `ChangeType`, flush autosave, then `sync_triggers`; add it to the editor main menu in `src/bazzite_scheduler/ui/editor_page.py` (FR-014). Note: the picker is reused with a `current` argument; the save of `Autosave.flush` is followed by the trigger sync, so no second sync call is made.

---

## Phase 12: Polish & Cross-Cutting Concerns

**Purpose**: Notification actions, packaging, spec edge cases, quality gates, and manual checks.

### Notification actions and packaging

- [x] T176 [P] [Bazzite] Write `tests/ui/test_notification_actions.py`: `app.show-run` with target `<workflow-id>/<run-id>` opens the workflow on that run's log, `app.stop-run` with target `<workflow-id>` calls `engine.launch.stop_run`, and when the app is started only for an action it opens no window for `stop-run` and quits afterward (001 research R22).
- [x] T177 Implement `app.show-run` and `app.stop-run` (string targets, run in a worker for stop) in `src/bazzite_scheduler/ui/app.py` to pass T176. Note: `stop-run` runs in a worker through `RunBridge.stop_elsewhere` and holds the app meanwhile, so an app started by D-Bus only for the action opens no window and quits after the hold ends; the `running-<id>` notification (Stop, Show Run) shows while the window has no focus during an editor run.
- [x] T178 [P] Create `data/io.github.dodotechhub.bazzitescheduler.desktop` with `DBusActivatable=true`, the app name, icon, and categories.
- [x] T179 [P] Create `data/io.github.dodotechhub.bazzitescheduler.service` (D-Bus activation file for the app id) so notification buttons work with the window closed.
- [x] T180 [P] Create `data/io.github.dodotechhub.bazzitescheduler.metainfo.xml` (AppStream: name, summary, description, license, content rating, release entry, no real personal data).
- [x] T181 [P] Create the own-artwork scalable icon `data/icons/hicolor/scalable/apps/io.github.dodotechhub.bazzitescheduler.svg` and the symbolic icon `data/icons/hicolor/symbolic/apps/io.github.dodotechhub.bazzitescheduler-symbolic.svg` (no Apple artwork).
- [x] T182 Add `install -Dm644` lines for T178, T179, T180, and T181 to the module in `io.github.dodotechhub.bazzitescheduler.yml`.
- [ ] T183 [Bazzite][manual] Run `desktop-file-validate` and `appstreamcli validate` on the installed files and check that the app icon and name appear in the app grid and in a notification. (validators passed 2026-12-09: `desktop-file-validate` clean, `appstreamcli validate --no-net` only the intended `releases-info-missing` hint; the app grid and notification look stay for the owner, see manual-checks.md)

### Spec edge cases

- [x] T184 [P] [Bazzite] Write `tests/ui/test_unknown_action.py` with the unknown-action fixture: the card shows "Unknown action: <id>" with its settings as read-only rows, shows an error, and Run is blocked. Note: the unknown-action card existed; it now also shows an error line.
- [x] T185 Implement the unknown-action card in `src/bazzite_scheduler/ui/card.py` and `src/bazzite_scheduler/ui/setting_rows.py`: read-only `Adw.ActionRow`s of key and value and an error mark (spec edge case).
- [x] T186 [P] [Bazzite] Write `tests/ui/test_save_failure.py`: a failing save keeps the changes, shows `save-error-banner` with Try Again, and leaving or closing shows "Save failed" with Try Again, Export, and Cancel (FR-062).
- [x] T187 Implement the `save-error-banner` in `src/bazzite_scheduler/ui/editor_page.py` and the "Save failed" `Adw.AlertDialog` in `src/bazzite_scheduler/ui/window.py`, using `mark_save_failed` and `flush()` (FR-062). Note: Export writes the editor's unsaved copy through `WorkflowStore.export_workflow` (new static helper beside `export_bytes`).
- [x] T188 [P] [Bazzite] Write `tests/ui/test_external_change.py`: a changed file reloads with the toast "Workflow changed on disk and was reloaded" and empty undo when there are no unsaved edits, and with unsaved edits only `trust` and `trigger.enabled` are taken from disk (R10, R21).
- [x] T189 Add the `Gio.FileMonitor` reload to `src/bazzite_scheduler/ui/autosave.py` for an open workflow whose `modified` differs from `saved_modified`, with the toast in `src/bazzite_scheduler/ui/window.py` (spec edge case).
- [x] T190 [P] [Bazzite] Write `tests/ui/test_external_run.py`: a run started by another process adds an entry to the run selector and shows the toast "A run started from <trigger>", the status line reads "Running from <trigger>", and Stop calls `stop_run` (R8).
- [x] T191 Show external runs in the editor: use T102 in `src/bazzite_scheduler/ui/run_bridge.py` for the open workflow, add `stop_elsewhere(workflow_id)` (wraps `stop_run` in a worker), the run selector entry and toast in `src/bazzite_scheduler/ui/log_pane.py`, and the status text "Running from <trigger>" in `src/bazzite_scheduler/ui/status_line.py`. Note: the open workflow's lock is polled in `MainWindow._poll` (every 2 s, plus once when the editor opens); the toast and status text come from there and `RunSession.set_elsewhere`.
- [x] T192 Add the toast "This workflow is already running" with a Stop button for a refused start in `src/bazzite_scheduler/ui/run_bridge.py`, using `stop_elsewhere` (004 FR-019). Note: `RunBridge` calls a `refused` callback; the window shows the toast with an `app.stop-run` button.
- [x] T193 [P] [Bazzite] Write `tests/ui/test_close_during_run.py`: closing or quitting during an editor run asks "Stop the run and close?", Cancel keeps the run, Stop and Close stops it, hides the window, holds the app until the run thread ends, and leaves a run record with result stopped (R7).
- [x] T194 Implement the stop-and-close `Adw.AlertDialog`, `Gio.Application.hold`, and `app.quit` (Ctrl+Q) in `src/bazzite_scheduler/ui/app.py` and `src/bazzite_scheduler/ui/window.py` (FR-062, R7). Note: `app.quit` (Ctrl+Q) closes the window, so it asks the same way; `app.window` is None once the window is destroyed.
- [x] T195 Add the `Adw.AboutDialog` and `app.about` to `src/bazzite_scheduler/ui/app.py` and the main menus (FR-017).
- [x] T196 [Bazzite] Write `tests/ui/test_perf_100_cards.py`: `100-cards.json` opens in under 2 s and add, move, and remove each finish in under 200 ms, measured until the main loop is idle (SC-006); if it fails, build collapsed card bodies lazily on expand in `src/bazzite_scheduler/ui/card.py` before considering `Gtk.ListView` (R4 ponytail). Note: measured under Broadway, open about 1 to 1.3 s, add, move one step, and remove under 100 ms; no lazy card bodies needed.

### Quality gates and manual checks

- [x] T197 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` on macOS and fix findings (level reached: builds and tested for view-models; widget tests report skipped). Note: run on the Bazzite worktree, widget tests included (190 passed, 1 skipped under Broadway).
- [x] T198 [Bazzite] Run the same four commands in the Bazzite distrobox, then the widget tests inside `org.gnome.Platform//51` with broadway (quickstart B2) and check that pytest from the venv runs in the runtime (R14 verify). (run on the Bazzite host (not a distrobox) with uv Python 3.14; the widget suite runs inside org.gnome.Platform//51 under broadway with the venv on PYTHONPATH (R14 verified): 201 passed, 1 skipped)
- [x] T199 Review `src/bazzite_scheduler/ui/` with the vendored `security-audit` skill in guidance mode: import and export bytes handling, no secret in Copy Log, toasts, or announcements, no subprocess in `ui`, and only the four window permissions. (done 2026-12-09 in guidance mode: no high or medium findings; the two low findings (Pango markup in untrusted names, hidden bidi characters in the review) and the D-Bus id hardening were fixed with tests)
- [ ] T200 [Bazzite][manual] Check the second launch raises the same window and walk the Independent Test of every user story with the mouse, including real library drags and dropping a variable into a text setting (quickstart C steps 1 and 2, R6 verify).
- [ ] T201 [Bazzite][manual] Run a workflow and switch to another app before it ends: a desktop notification shows the result (quickstart C step 6, FR-054).
- [ ] T202 [Bazzite][manual] Start a run from a terminal with `flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <id>`: the editor shows "Running from Command line", the run selector lists it, and Stop ends it as stopped (quickstart C step 7).
- [ ] T203 [Bazzite][manual] Close the window during an editor run: "Stop the run and close?" appears and Stop and Close leaves a run record with result stopped (quickstart C step 8).
- [ ] T204 [Bazzite][manual] Run the usability test of SC-001 with five first-time users who know their desktop but not Automator: at least four build and run the 3-action workflow (choose files, copy them to a folder, show a notification) in under 5 minutes without help.
- [ ] T205 [KDE] Repeat the Independent Test of stories 1 to 4 on a Bazzite KDE image (file chooser, notifications, dark style, text scale) when a KDE machine or VM is available (plan Risks).
- [ ] T206 [KDE] Repeat the Orca, light and dark, 1280x800, and 600 px checks on KDE Plasma (quickstart KDE note, FR-069, FR-070, FR-071).
- [ ] T207 [KDE] Check the desktop file, icon, and notification buttons on KDE Plasma with the window closed (D-Bus activation).


---

## Dependencies & Execution Order

### Phase dependencies

- **Setup** has no dependency and starts at once.
- **Foundational** depends on Setup and blocks every user story.
- **User Story 1** and **User Story 2** depend only on Foundational and can run in parallel; Story 2 needs only the start list model and start page.
- **User Stories 3, 4, 5, 6, 7** extend the canvas, cards, and run bridge of Story 1, so they start after Story 1; after that they are independent of each other.
- **User Story 8** starts after Stories 1 to 4, because it covers the card menu, shortcuts, and layout they add.
- **Convert To** starts after Story 1 (it reuses T057).
- **Polish** starts after the stories it touches; T191 needs T102, and the quality gates T197 and T198 run last.

### Cross-task dependencies

- T055 reads notch data that T107 supplies later; until then the notch is `none`.
- T059 needs T057 and T058; T100 and T099 need T058.
- T066 needs the rows of T060 to T065; T153 reuses the same rows.
- T133 extends T085; T151 and T154 extend it too.
- T038 and T040 need T036.
- `src/bazzite_scheduler/ui/model/document.py` is edited by T021, T022, T023, T024, T026, T056, T108, T114, T115, T116, T117, T138, T139, T140, and T173, in ID order.
- `src/bazzite_scheduler/ui/run_bridge.py` is edited in ID order by T036, T085, T086, T087, T091, T102, T133, T151, T154, T164, T191, and T192.

### Within each story

- Tests first, and confirm they fail.
- View-models (`ui/model`, no `gi`) before widgets.
- Widgets before the integration tasks that bind them.
- A story is done when its Independent Test passes; widget tests count only when run on Bazzite.

---

## Parallel Opportunities

- Setup: T003, T004, T005, T006, and all fixture tasks T008 to T015 touch different files.
- Foundational: T017, T019, T020, T025, T027, T029, T031, T037, and T039 are separate files.
- Phase 2 and 3 tests are all separate files and can be written together.

### Example: User Story 1

```text
# Tests together (different files):
T: T042 T043 T044 T045 T046 T047 T048 T049 T050 T051
# View-models together once their tests exist:
T: T052 T053 T054   (then T055)
# Widget files together once the view-models exist:
T: T057 T081 T084
```

### Example: after User Story 1

```text
T: T104 T113 T128 T134 T148   (Stories 3 to 7 tests, different files)
```

---

## Implementation Strategy

### MVP first

1. Setup, then Foundational.
2. User Story 1, then stop and validate with T047, T048, and T051 on Bazzite.
3. Add User Story 2 so workflows can be found again, then User Story 3 (all three are P1).
4. If Import ships before User Story 5, imported workflows still cannot run (001 refuses untrusted runs without a confirmed review), but the banner and review dialog are missing; do Story 5 straight after Story 2 in that case.

### Incremental delivery

1. P1 stories: 1, 2, 3.
2. P2 stories: 4, 5, 6, 8.
3. P3 story: 7.
4. Convert To, then Polish and the quality gates.
5. KDE tasks wait for a KDE machine or VM and do not block the Bazzite GNOME release.

---

## Notes and open points found while writing these tasks

- Conflict: `plan.md` and `contracts/ui-map.md` describe a `GtkAnswerer` and a Question `Adw.AlertDialog`, but 001 research R19 and R25 and `specs/README.md` say the editor passes 002's `DialogAnswerer` and questions are shown by the hidden `ask` command. No task builds a `GtkAnswerer`; T085 passes `DialogAnswerer`, and `run_dialogs.py` holds only the Show when run dialog.
- Gap: `EditorContext` is named in `data-model.md` (`TypeSupport.header`) but never defined; T028 defines a minimal one (document, registry, `edit` callable).
- Gap: FieldType `file_rules` (002 Filter Files) has no `ControlKind` or control in `data-model.md` or `ui-map.md`; T063 falls back to the text list control, and a rule editor needs an owner decision.
- Gap: `StartListModel` needs type titles and row status from `ui.types`, but `ui.model` may not import `ui`; T030 takes them as injected callables.
- Gap: the plan lists no file for the trigger sync worker; it lives in `run_bridge.py` (T036).
- Gap: sync at app start (001 research R26) is not in the 003 plan; T038 adds it.
- Ownership: the plan says `ui/notifications.py` is built with 002 and the request says 003 owns it; T090 creates it or completes it, and the hidden `notify` command handler is assumed to be 002's.
- Outdated in `spec.md`: Assumptions defer changing the type (FR-014 makes it MVP), FR-011 lists the Scheduled tile (ships with 004), and the newer-schema edge case says read-only (plan R18: "Cannot open"); tasks follow the plan.
- Owned by 004, not here: the Scheduled `TypeSupport`, Edit Schedule, "Off until reviewed" header (US5.5), and the Repair Schedules menu item; Change Type is tested with a test-only second type.
- Plan Complexity Tracking items still pending owner approval: `Adw.MultiLayoutView`, the Save failed dialog, and widget tests only on Bazzite.
- `[verify]` items are covered by T118 (Ctrl+Z with a focused text field), T127 and T200 (text drop into `Adw.EntryRow`), T168 (broadway screenshots), T169 (toasts read once), T196 (100 cards), and T198 (pytest inside the runtime).
