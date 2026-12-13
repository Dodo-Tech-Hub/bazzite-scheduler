# Tasks: Desktop Integration (Quick Action and Application workflow types)

**Input**: Design documents from `/specs/006-desktop-integration/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, and quickstart.md are present.
Features 001 to 003 are done first: 001's trigger plug-ins (`TriggerHooks`, `TYPE_RULES`, `sync_all`), `storage.owned_files`, `write_atomic(mode=)`, `host_data_home()`, and the `cli.main` hand-off for desktop triggers, and 003's editor, `TypeSupport`, autosave calls to `sync_all`, and the `app.stop-run` and `app.show-run` actions.

**Tests**: Required.
Unit tests come before implementation in every phase and MUST fail first.
Rendering of every template, `Exec` quoting, hostile file names, sync against temporary folders, and `check_input` are unit tests that run on macOS.
`[Bazzite]` tasks run on the GNOME test machine (`ssh dodolab@dodolab`, `AGENTS.md`).
`[KDE]` tasks need a KDE image of Bazzite (plan, Risks).

**Organization**: Tasks are grouped by user story.
Research R19 to R26 of 001 override older text in 006's plan.
The marker is the shared owned-file line of R24, not an `X-Bazzite` key, notifications go through `ui/notifications.py` (R22), the input check is a `Fail` decision in `before_start` (R20), and the app syncs at start (R26).

## Format: `[ID] [P?] [Story] [Platform] Description`

- **[P]**: Can run in parallel (different files, no dependencies).
- **[US#]**: The user story of spec.md the task belongs to. The Setup, Foundational, and Polish phases have none.
- **[Bazzite]**: Checked on the Bazzite test machine (GNOME image).
- **[KDE]**: Checked on a KDE image only.
- Constrained fields are cited as `data-model.md` `Entity.field`, and the stored shape is `$defs/desktop` of `specs/001-workflow-core/contracts/workflow.schema.json`.

## Path Conventions

- Source: `src/bazzite_scheduler/triggers/` (no `gi`), `src/bazzite_scheduler/ui/` (`gi`), and pure view-models in `src/bazzite_scheduler/ui/model/` (no `gi`).
- Tests: `tests/unit/triggers/`, `tests/unit/ui_model/`, `tests/integration/`, `tests/ui/` (Bazzite only), and fixtures in `tests/fixtures/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Permissions, fixtures, test helpers, and the one Bazzite check that gates every template.

- [x] T001 Add `--filesystem=xdg-data/kio/servicemenus:create`, `--filesystem=xdg-data/nautilus/scripts:create`, and `--filesystem=xdg-data/applications:create` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml`, and no other filesystem permission (FR-010 to FR-012, spec table "Flatpak permissions").
- [x] T002 [P] Add a trusted Quick Action fixture (kind `images`, `dolphin_and_files`, name `Resize Photos`, one `test.emit-text` action) in `tests/fixtures/workflows/v1/quick-action-images.json`, valid against `$defs/desktop` of 001's workflow schema.
- [x] T003 [P] Add an untrusted Quick Action fixture (kind `files_and_folders`, `trust` untrusted, `trigger.enabled` false) in `tests/fixtures/workflows/v1/quick-action-untrusted.json`.
- [x] T004 [P] Add a Quick Action fixture with kind `nothing` (the hand-edited or imported case that must give a sync problem) in `tests/fixtures/workflows/v1/quick-action-nothing-kind.json`.
- [x] T005 [P] Add a trusted Application fixture (kind `pdf`, icon `document-save`, `show_progress_window` true) in `tests/fixtures/workflows/v1/application-pdf.json`.
- [x] T006 [P] Add a trusted Application fixture (kind `nothing`, icon empty) in `tests/fixtures/workflows/v1/application-nothing.json`.
- [x] T007 [P] Add the hostile file name list of SC-003 (at least 20 names: spaces, quotes, newline, `$( )`, backticks, `;`, `%`, `\`, leading `-` and `--`, non-Latin text, emoji) in `tests/unit/triggers/test_desktop_arguments.py`.
- [x] T008 [P] Add a fake `flatpak` shell script that appends its arguments NUL-separated, and its stdin, to the file named by `FAKE_FLATPAK_LOG` in `tests/fixtures/fake_flatpak/flatpak`.
- [x] T009 [P] Add a test helper that parses an `Exec` value by the Desktop Entry Specification (quoting, `\\` unescape, `%F` expands to one argument per file, `%%`) in `tests/unit/triggers/test_desktop_arguments.py`.
- [x] T010 [Bazzite] Verify on the Bazzite test machine (`ssh dodolab@dodolab`) that `desktop-file-validate` accepts the shared marker comment line before `[Desktop Entry]`, using temporary copies of the launcher and Dolphin templates from `specs/006-desktop-integration/contracts/` with a made-up workflow id, and record the result in `specs/006-desktop-integration/research.md` (D12 probe log); if it rejects the line, stop and ask the owner before any template task, because the fallback (marker after the group header) changes 001's `src/bazzite_scheduler/storage/owned_files.py` and every template (001 research R24).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The shared, `gi`-free core every story uses: kind table, escaping, desired-entry selection with the trust gate, and the safe reconcile of the three entry folders.

**CRITICAL**: No user story work can begin until this phase is complete.

### Tests (write first, they MUST fail before implementation)

- [x] T011 [P] Unit test the kind table in `tests/unit/triggers/test_desktop_settings.py`: the 9 kinds of FR-004 with label, Dolphin `MimeType`, launcher `MimeType`, and match rule exactly as research D5, `nothing` refused for Dolphin and for Quick Actions (cite `data-model.md` `Desktop settings.kind`).
- [x] T012 [P] Unit test `desktop_string`, the icon value, and the workflow id check in `tests/unit/triggers/test_desktop_settings.py`: control characters (C0, C1, DEL) removed, `\` becomes `\\`, a leading space becomes `\s`, no newline survives, `Desktop settings.icon` values map to app icon, themed name, or absolute custom path (`data-model.md` `Desktop settings.icon`), and a non-UUID id is refused (FR-051, FR-052).
- [x] T013 [P] Unit test the `trigger.desktop` defaults in `tests/unit/triggers/test_desktop_settings.py`: a missing object gives `files_and_folders` for Quick Action and `nothing` for Application, `dolphin_and_files`, empty icon, progress window off, and the object is ignored for other types (`data-model.md` `Desktop settings.kind`, `Desktop settings.file_managers`, `Desktop settings.icon`, `Desktop settings.show_progress_window`).
- [x] T014 [P] Unit test `desired_entries` selection in `tests/unit/triggers/test_desktop_desired.py`: the table "Desired entries per workflow" (untrusted gives none, trusted Quick Action gives Dolphin and Files or one of them, trusted Application gives launcher, other types give none), a Quick Action with kind `nothing` gives no entry and a problem "Choose what the Quick Action receives.", and stable order (`data-model.md` `Desktop entry.place`, `Sync problem.message`).
- [x] T015 [P] Unit test the write path of `sync` against temporary folders with hand-made `Entry` objects in `tests/unit/triggers/test_desktop_sync.py`: missing folder is created, new file has the entry's mode (0o700 or 0o600), an unchanged file is not rewritten, a changed content or only a changed mode is rewritten (`data-model.md` `Desktop entry.mode`, `Desktop entry.path`, `Desktop entry.content`).
- [x] T016 [P] Unit test the removal path of `sync` in `tests/unit/triggers/test_desktop_sync.py`: a marked file that is not desired is removed, a marked file of a workflow no longer in the list is removed, `sync([])` removes every marked file and leaves every other file byte-identical (SC-009, FR-026).
- [x] T017 [P] Unit test the guards of `sync` in `tests/unit/triggers/test_desktop_sync.py`: a foreign file at an entry path is never overwritten or removed, a symbolic link at an entry path is never written through or removed, a link to a marked file is not followed, an entry whose path is outside the three folders is refused, a hand-edited marked file is rewritten (FR-017, FR-055).
- [x] T018 [P] Unit test the problems of `sync` in `tests/unit/triggers/test_desktop_sync.py`: a read-only folder, a full disk (`OSError`), a link, and a foreign file each return a `SyncProblem` with the workflow id, the place as `target`, and one plain sentence, and `sync` never raises (`data-model.md` `Sync problem.workflow_id`, `Sync problem.place`, `Sync problem.message`; 001 R20 names the field `target`).
- [x] T019 [P] Unit test in `tests/unit/triggers/test_desktop_sync.py` that `triggers.sync_all` calls `desktop_sync.sync` once with the full workflow list and joins its problems with those of other families (001 research R20).

### Implementation

- [x] T020 Add `Place`, `Entry`, `EntryFolders` (three folders from `storage.paths.host_data_home()`), and the app id constant to `src/bazzite_scheduler/triggers/desktop_entries.py`, with no I/O (`data-model.md` `Desktop entry.place`, `Desktop entry.workflow_id`, `Desktop entry.path`, `Desktop entry.mode`).
- [x] T021 Add the kind table (label, Dolphin and launcher MIME lists, match rule) and `kind_label` to `src/bazzite_scheduler/triggers/desktop_entries.py` as one constant, with no free text ever reaching an entry (FR-004, FR-054, research D5; `data-model.md` `Desktop settings.kind`).
- [x] T022 Add `desktop_string`, the icon value function, and the UUID v4 check using 001's pattern to `src/bazzite_scheduler/triggers/desktop_entries.py` (FR-051, FR-052, research D4; `data-model.md` `Desktop settings.icon`, `Desktop entry.workflow_id`).
- [x] T023 Add `desktop_settings(workflow)` returning the stored `trigger.desktop` values or the defaults to `src/bazzite_scheduler/triggers/desktop_entries.py` (`data-model.md` `Desktop settings.kind`, `Desktop settings.file_managers`, `Desktop settings.icon`, `Desktop settings.show_progress_window`).
- [x] T024 Add `desired_entries(workflows, folders, icons_dir)` to `src/bazzite_scheduler/triggers/desktop_entries.py`: trust gate first (FR-024), then type and `file_managers` selection, a place-to-renderer registry that the stories fill, and the `nothing` problem for Quick Actions (`data-model.md` `Desktop entry.place`, `Sync problem.message`).
- [x] T025 Add the scan of the three folders with `storage.owned_files.owner_of`, regular files only and the scripts folder top level only, to `src/bazzite_scheduler/triggers/desktop_sync.py`.
- [x] T026 Add removal of owned files that are not desired to `sync` in `src/bazzite_scheduler/triggers/desktop_sync.py`, so that `sync([])` is "Remove all desktop entries" (FR-021, FR-023, FR-025, FR-026).
- [x] T027 Add creation of missing folders with `make_dir` and `write_atomic(..., mode=entry.mode)` for new, changed, or wrong-mode entries to `sync` in `src/bazzite_scheduler/triggers/desktop_sync.py` (FR-014, FR-021; `data-model.md` `Desktop entry.mode`).
- [x] T028 Add the guards to `sync` in `src/bazzite_scheduler/triggers/desktop_sync.py`: never write or remove through a link or an unowned file, refuse paths outside the three folders, turn every `OSError` into a `SyncProblem` and never raise (FR-027, FR-055; `data-model.md` `Sync problem.message`).
- [x] T029 Register `desktop_sync.sync` in `sync_all` in `src/bazzite_scheduler/triggers/__init__.py` (001 research R20, R26).

**Checkpoint**: Foundation ready, user stories can begin.

---

## Phase 3: User Story 1 - Run a workflow on selected files from the file manager (Priority: P1) MVP

**Goal**: A trusted, saved Quick Action appears in Dolphin and Files and runs on exactly the selected files.

**Independent Test**: Create a Quick Action that receives "files and folders" with one action that logs its input, save it, select two files in Dolphin and in Files, run the entry, and check the run record holds exactly those two paths.

### Tests (write first, they MUST fail before implementation)

- [x] T030 [P] [US1] Unit test the Dolphin template in `tests/unit/triggers/test_desktop_render.py`: output equals `contracts/dolphin-service-menu.md` for every kind except `nothing`, marker on line 1, mode 0o700, path `bazzite-scheduler-<id>.desktop`, `Name` and `Icon` escaped (`data-model.md` `Desktop entry.content`, `Desktop entry.menu_name`).
- [x] T031 [P] [US1] Unit test the Files script template in `tests/unit/triggers/test_desktop_render.py`: output equals `contracts/files-script.md` with the marker on line 2, mode 0o700, the menu name only in the file name and never in the content (`data-model.md` `Desktop entry.content`, `Desktop entry.path`).
- [x] T032 [P] [US1] Unit test `clean_script_name` and duplicate numbering in `tests/unit/triggers/test_desktop_render.py`: control characters removed, `/` replaced, leading `.` and trailing `~` removed, cut to 100 characters and 200 bytes, empty becomes `Workflow`, right-to-left text and emoji kept, ` (2)` suffix in creation order then id and stable across calls (`data-model.md` `Desktop entry.menu_name`).
- [x] T033 [P] [US1] Unit test in `tests/unit/triggers/test_desktop_arguments.py` that the Dolphin `Exec` parsed with `desktop_exec_parser.py` and `%F` expanded over every name of `hostile_names.py` gives the exact argument list of the contract, one argument per name after `--`, and that a workflow id that is not a UUID is refused (FR-050, FR-051, SC-003).
- [x] T034 [P] [US1] Unit test in `tests/unit/triggers/test_desktop_arguments.py` that the rendered Files script run with `sh`, the fake `flatpak` first in `PATH`, a working folder with a hostile name, every name of `hostile_names.py` and a 1,000-name selection gives every name once, unchanged, absolute, in order, after `--` (FR-050, SC-003, SC-007).
- [x] T035 [P] [US1] Unit test in `tests/unit/triggers/test_desktop_arguments.py` that the script with no arguments and `NAUTILUS_SCRIPT_SELECTED_URIS=sftp://h/x` starts no run and calls the fake `flatpak` with `notify` and the constant JSON on stdin, and that no arguments and no URIs start a run with no items (FR-033).
- [x] T036 [P] [US1] Unit test `check_input` in `tests/unit/triggers/test_desktop_input.py`: no items gives `nothing_selected`, a relative path, a missing path, a PDF for `images`, and a folder for `files` give `input_not_accepted` with the messages of the data model, a valid selection and 1,000 items give `None`, content types come from an injected dictionary (`data-model.md` `Input refusal.Reason`; FR-032).
- [x] T037 [P] [US1] Unit test `DesktopInputHooks` in `tests/unit/triggers/test_desktop_input.py`: `before_start` returns `Fail(reason, message)` or `RUN`, `on_event` does nothing, `after_run` returns False, and `QUICK_ACTION_TRIGGERS` excludes `Application` (001 research R20).
- [x] T038 [P] [US1] Unit test the Quick Action header model in `tests/unit/ui_model/test_desktop_header.py`: the one-sentence text "Workflow receives [kind] in [Dolphin and Files | Dolphin | Files]", kind options without `nothing`, the menu name including a duplicate suffix, and a blank name message (`data-model.md` `Desktop settings.kind`, `Desktop settings.file_managers`, `Desktop entry.menu_name`; FR-002, FR-004, FR-053).
- [x] T039 [P] [US1] Unit test the header notes in `tests/unit/ui_model/test_desktop_header.py`: the Files note when Files is selected and the kind is not `files_and_folders`, the help text that Linux has no menu for selected text, and the note that Files shows no icons for scripts (FR-006, FR-007, FR-008).
- [x] T040 [P] [US1] Unit test `install_custom_icon` in `tests/unit/triggers/test_desktop_icon_install.py`: PNG and SVG bytes up to 1 MiB are copied to `icons/<workflow-id>.png|.svg` with mode 0600, a larger or other-format file is refused, a new pick replaces the old file including one with the other extension (`data-model.md` `Custom icon.Path`, `Custom icon.Source`; FR-007).
- [x] T041 [P] [US1] Integration test in `tests/integration/test_cli_hidden.py` that `run --trigger "Quick Action (Files)"`, `"Quick Action (Dolphin)"`, and `Application` call `ui.desktop_run.run_from_desktop` with the paths after `--` unchanged, and any other trigger does not (001 cli.md run rules).

### Implementation

- [x] T042 Add `clean_script_name` and unique menu names with the ` (n)` suffix to `src/bazzite_scheduler/triggers/desktop_entries.py` (FR-053, edge cases; `data-model.md` `Desktop entry.menu_name`).
- [x] T043 Add the Dolphin renderer (template, mode 0o700, ID-based path, `Name` and `Icon` escaping) and register it for `Place.DOLPHIN` in `src/bazzite_scheduler/triggers/desktop_entries.py` (FR-010, FR-015, FR-016; `data-model.md` `Desktop entry.content`).
- [x] T044 Add the Files script renderer (constant template with marker on line 2, mode 0o700, cleaned menu name as file name) and register it for `Place.FILES` in `src/bazzite_scheduler/triggers/desktop_entries.py` (FR-011, FR-050; `data-model.md` `Desktop entry.path`).
- [x] T045 Add `install_custom_icon(workflow_id, data, suffix)` with the 1 MiB and PNG or SVG rule to `src/bazzite_scheduler/triggers/desktop_sync.py` (`data-model.md` `Custom icon.Path`, `Custom icon.Source`).
- [x] T046 Add `DESKTOP_TRIGGERS`, `QUICK_ACTION_TRIGGERS`, `InputRefusal`, and `check_input(workflow, items, content_type)` to `src/bazzite_scheduler/triggers/desktop_input.py` (FR-032, FR-033; `data-model.md` `Input refusal.Reason`).
- [x] T047 Add `DesktopInputHooks` implementing 001's `TriggerHooks` (`before_start` returns `Fail`, `on_event` no-op, `after_run` False) to `src/bazzite_scheduler/triggers/desktop_input.py`.
- [x] T048 Add `run_from_desktop(args)` to `src/bazzite_scheduler/ui/desktop_run.py`: a `Gio.Application` with the app id and `NON_UNIQUE`, `engine.launch.start_run` in a worker thread with `DesktopInputHooks` for Quick Action triggers only, a `Gio.File.query_info` content-type function, and the 001 exit code, taking the `RunArgs` that `cli.main` passes, which no 001 contract defines (FR-034, FR-039; research D8; see Notes).
- [x] T049 Add the header view-model (sentence, kind and file manager options, menu name from `desired_entries`, notes, blank-name message) to `src/bazzite_scheduler/ui/model/desktop_header.py` (FR-002, FR-006, FR-007, FR-008).
- [x] T050 Add the shared header controls (kind dropdown, file manager chips, Show progress window switch) that write `trigger.desktop` through 003's document edits to `src/bazzite_scheduler/ui/desktop_header_parts.py` (`data-model.md` `Desktop settings.kind`, `Desktop settings.file_managers`, `Desktop settings.show_progress_window`; FR-038).
- [x] T051 Add the icon chooser (app default, the themed list of `data-model.md` `Desktop settings.icon`, and an image picked with the file chooser portal whose bytes go to `install_custom_icon`) to `src/bazzite_scheduler/ui/desktop_icon_chooser.py` (FR-007).
- [x] T052 Add the `QUICK_ACTION` `TypeSupport` (tile text, header factory using the header controls and icon chooser) to `src/bazzite_scheduler/ui/types.py` (FR-001, FR-002; 003 research R12).
- [x] T053 Append `QUICK_ACTION` to `TYPES` in `src/bazzite_scheduler/ui/types.py`.

### Checks on the Bazzite test machine and on KDE

- [x] T054 [US1] [Bazzite] Build and install the Flatpak on the test machine and check that `flatpak info --show-permissions io.github.dodotechhub.bazzitescheduler` lists the three `xdg-data/...:create` entries (quickstart part B).
- [x] T055 [US1] [Bazzite] Make the Quick Action "List Input" (files and folders, Dolphin and Files) in the app, save, and check `ls -l ~/.local/share/nautilus/scripts` and `~/.local/share/kio/servicemenus` show `-rwx------` entries, within 5 seconds and without restarting Files (FR-013, FR-014, SC-001).
- [x] T056 [US1] [Bazzite] In Files select every file of the `~/bs-test` hostile-name folder, run Scripts, List Input, and check one run record with trigger `Quick Action (Files)` and every path unchanged and in order (US1.2, US1.6, SC-003).
- [x] T057 [US1] [Bazzite] In Files select all 1,000 files of `~/bs-test/many` and check one run with 1,000 items (SC-007).
- [x] T058 [US1] [Bazzite] Run the script on a file of a network share opened in Files and check the local-files-only notification and that no run record is written (edge case "Remote and virtual locations").
- [x] T059 [US1] [Bazzite] Run `desktop-file-validate` on the generated Dolphin entry on the test machine and check it reports no error other than KDE-specific keys (contract dolphin-service-menu.md).
- [x] T060 [US1] [KDE] On a KDE image, check the entry shows in Dolphin for a matching selection within 5 seconds, runs with trigger `Quick Action (Dolphin)`, and delivers the hostile names unchanged (US1.1, SC-001, SC-003).
- [x] T061 [US1] [KDE] On a KDE image with kind image files, right-click a PDF and a mixed image and PDF selection and check the entry is hidden in both (US1.3, research D1 verify).
- [x] T062 [US1] [KDE] On a KDE image, open a network location in Dolphin and check the entry is hidden for non-local items (`X-KDE-Protocols=file`).
- [x] T063 [US1] [KDE] On a KDE image, check that KIO accepts the marker comment line before `[Desktop Entry]` and still lists the entry (001 research R24 verify); if not, stop and ask the owner.
- [x] T064 [US1] [KDE] On a KDE image, save a Quick Action named `Save & Run` and check the Dolphin menu shows it as typed; if `&` is taken as an accelerator, double it in the Dolphin `Name` in `src/bazzite_scheduler/triggers/desktop_entries.py` (research D4 verify).

**Checkpoint**: User Story 1 works and is testable on its own (MVP).

---

## Phase 4: User Story 2 - Know what a menu-started run is doing, stop it, and see why it failed (Priority: P1)

**Goal**: A run without an editor window shows a Stop notification after 3 seconds, a failure notification with Show Details, an optional progress window, and a run record with trigger and items.

**Independent Test**: Start a Quick Action with a 30 second Pause and one that fails from the command line with `--trigger`, and check the running notification, Stop, the failure notification, and the run records.

### Tests (write first, they MUST fail before implementation)

- [x] T065 [P] [US2] Unit test the notification builders in `tests/unit/ui_model/test_desktop_run_feedback.py`: `running-<id>` with Stop (`app.stop-run`, target id), `failed-<id>` with action name and reason or refusal message and Show Details (`app.show-run`, target `<id>/<run-id>`, also default action), `skipped-<id>` "<name> is already running." with no button, and none for success (`data-model.md` `Notifications of a desktop-started run`; FR-035 to FR-037).
- [x] T066 [P] [US2] Unit test the progress counter in `tests/unit/ui_model/test_desktop_run_feedback.py`: from event sequences it gives current action name, finished and total counts, closes on success, keeps the error on failure (FR-038).
- [x] T067 [P] [US2] Integration test in `tests/integration/test_desktop_run_record.py` that `engine.launch.start_run` with `DesktopInputHooks` and each desktop trigger writes the trigger name and input items to the run record, writes `failed` with `nothing_selected` or `input_not_accepted` for a refused Quick Action input, writes `skipped` with `already_running` for a second start, and runs the saved file version (FR-030, FR-031, FR-033, FR-040).

### Implementation

- [x] T068 Add the notification builders (ids, titles, bodies, buttons) to `src/bazzite_scheduler/ui/model/desktop_notifications.py` using 001's `engine.notifications.Notification` type (`data-model.md` `Notifications of a desktop-started run`).
- [x] T069 Add the progress counter fed by run events to `src/bazzite_scheduler/ui/model/desktop_progress.py` (FR-038).
- [x] T070 Send the `running-<workflow-id>` notification through `ui/notifications.py` after 3 seconds if the run is still active, and withdraw it when the run ends, in `src/bazzite_scheduler/ui/desktop_run.py` (FR-035).
- [x] T071 Send the `failed-<workflow-id>` and `skipped-<workflow-id>` notifications and stay silent on success in `src/bazzite_scheduler/ui/desktop_run.py` (FR-036, FR-037).
- [x] T072 Add the `stop-run(s)` action to the `Gio.Application` of `src/bazzite_scheduler/ui/desktop_run.py` so Stop calls `control.stop()` when the target is this run's workflow (research D8).
- [x] T073 Add the small `Adw.Window` (name, current action, finished of total, progress bar, Stop, closes on success, error and Show Details on failure) to `src/bazzite_scheduler/ui/progress_window.py` (FR-038, research D9).
- [x] T074 Use `Adw.Application` and show `ProgressWindow` only when `show_progress_window` is on, and exit when the run and the window have ended, in `src/bazzite_scheduler/ui/desktop_run.py` (FR-038).

### Checks on the Bazzite test machine and on KDE

- [x] T075 [US2] [Bazzite] Start a Quick Action with `sleep 30` from Files with the editor closed and check "... is running" with Stop after 3 seconds, Stop ends it, the record says `stopped`, and the notification is gone (US2.1, US2.2).
- [x] T076 [US2] [Bazzite] Start a Quick Action whose script fails and check the failure notification within 2 seconds, and that Show Details opens the run record with the editor closed (US2.3, SC-006).
- [x] T077 [US2] [Bazzite] Start the 30 second workflow twice and check the second start gives a `skipped` / `already_running` record and the already-running notification (edge case "Workflow started twice").
- [x] T078 [US2] [Bazzite] Switch Show progress window on and check the window shows name, current action, counts, and Stop, and closes itself on success (US2.5).
- [x] T079 [US2] [Bazzite] Run the Quick Action with nothing selected (GNOME Files 51 offers no Scripts menu on the folder background, so run the generated script without arguments) and with a text file on an image-only Quick Action, and check the "Nothing was selected" and "works only on image files" notifications and `failed` records (US1.4, FR-032, FR-033).
- [x] T080 [US2] [Bazzite] Check a successful desktop-started run shows no notification of its own and the record lists the trigger and items (US2.4, US2.6).
- [x] T081 [US2] [KDE] On a KDE image check Stop works while the run process lives and Show Details works after it has exited (research D8 verify).
- [x] T082 [US2] [KDE] Only if Show Details fails on KDE, keep the desktop-run process alive for 60 seconds after a failure so it handles the button, in `src/bazzite_scheduler/ui/desktop_run.py`, with a `ponytail:` comment (research D8 fallback). Not needed: Show Details works on Plasma after the run process has exited.

---

## Phase 5: User Story 3 - Save a workflow as an application in the launcher (Priority: P2)

**Goal**: A trusted, saved Application is a launcher entry that runs the workflow and is listed in "Open With" for its kind.

**Independent Test**: Create an Application that receives "nothing" with a Display Notification action, find it in the app grid or start menu, launch it, then create one for PDF files and use "Open With" on a PDF.

**Depends on**: the shared core (Phase 2) and `run_from_desktop` from US1 (T048).

### Tests (write first, they MUST fail before implementation)

- [x] T083 [P] [US3] Unit test both launcher templates in `tests/unit/triggers/test_desktop_render.py`: output equals `contracts/launcher-entry.md` for all 9 kinds, kind `nothing` has no `MimeType`, no `--`, and no `%F`, mode 0o600, marker on line 1, and `desktop-file-validate` passes when the tool is present (`data-model.md` `Desktop entry.content`, `Desktop entry.mode`).
- [x] T084 [P] [US3] Unit test in `tests/unit/triggers/test_desktop_render.py` that the launcher file name and `Exec` stay identical after a rename and contain no workflow name (FR-016, US3.5; `data-model.md` `Desktop entry.path`).
- [x] T085 [P] [US3] Unit test in `tests/unit/triggers/test_desktop_arguments.py` that the launcher `Exec` parsed with `desktop_exec_parser.py` and `%F` expanded over `hostile_names.py` gives the exact argument list with `Application` as trigger (FR-050, SC-003).
- [x] T086 [P] [US3] Unit test in `tests/unit/triggers/test_desktop_sync.py`, with a fake host bridge, that `sync` runs `update-desktop-database -q <applications folder>` only when that folder changed, ignores a failure with a logged warning, and starts nothing for service menu and script changes (FR-018, research D6).
- [x] T087 [P] [US3] Unit test the Application header model in `tests/unit/ui_model/test_desktop_header.py`: the sentence "Application receives [kind] opened with it or dropped on it", all 9 kind options including `nothing`, and the launcher name (`data-model.md` `Desktop settings.kind`; FR-003, FR-004).

### Implementation

- [x] T088 Add the launcher renderer (both templates, mode 0o600, ID-based path) and register it for `Place.LAUNCHER` in `src/bazzite_scheduler/triggers/desktop_entries.py` (FR-012, FR-015, FR-016; `data-model.md` `Desktop entry.content`, `Desktop entry.path`).
- [x] T089 Run `update-desktop-database -q` on the applications folder through `host.bridge` after a change there, best effort, in `src/bazzite_scheduler/triggers/desktop_sync.py` (FR-018, research D6).
- [x] T090 Extend the header view-model with the Application sentence and options in `src/bazzite_scheduler/ui/model/desktop_header.py` (FR-003, FR-004).
- [x] T091 Add the `APPLICATION` `TypeSupport` (tile text, header factory with kind dropdown including `nothing`, icon chooser, progress switch) to `src/bazzite_scheduler/ui/types.py` (FR-001, FR-003).
- [x] T092 Append `APPLICATION` to `TYPES` in `src/bazzite_scheduler/ui/types.py`.

### Checks on the Bazzite test machine and on KDE

- [x] T093 [US3] [Bazzite] Save the Application "Back Up Saves" (nothing, Display Notification) and check it is in the app grid within 10 seconds, launching it records trigger `Application` with no items, and `desktop-file-validate` passes (US3.1, SC-002).
- [x] T094 [US3] [Bazzite] Run `desktop-file-validate` on the launcher entry of every one of the 9 kinds on the test machine (contract launcher-entry.md).
- [x] T095 [US3] [Bazzite] Check an Application for PDF files is in "Open With" for a PDF and not for a PNG, runs on the PDF, and that an Application of kind `nothing` is in no "Open With" list (US3.2, US3.4).
- [x] T096 [US3] [Bazzite] Check an Application of kind image files is in GNOME "Open With" for a PNG, which verifies the media wildcard (research D5).
- [x] T097 [US3] Only if the wildcard check fails, replace the media wildcards in the launcher column of the kind table in `src/bazzite_scheduler/triggers/desktop_entries.py` with a fixed list of common types per kind, with a `ponytail:` comment (research D5 fallback).
- [x] T098 [US3] [Bazzite] Pin the Application to the dash, rename the workflow, save, and check the pin still launches and shows the new name (US3.5).
- [x] T099 [US3] [Bazzite] Check whether the GNOME dash accepts files dropped on the launcher and write the result in the Assumptions note of `specs/006-desktop-integration/research.md` (US3.3).
- [x] T100 [US3] [KDE] On a KDE image check the Application shows in the start menu within 10 seconds without a refresh command, and in Dolphin "Open With" for a PDF (SC-002, research D6 verify).
- [x] T101 [US3] [KDE] On a KDE image drop PDF files on a panel launcher of a PDF Application and check a run starts with those files (US3.3).

---

## Phase 6: User Story 4 - Entries follow the workflow: rename, change, delete (Priority: P2)

**Goal**: After every save, type change, and delete the entries match the saved workflow with no leftovers.

**Independent Test**: Save a Quick Action, rename it, change it to Application, then Manual, then delete it, and check the menus and launcher after each step.

### Tests (write first, they MUST fail before implementation)

- [x] T102 [P] [US4] Unit test in `tests/unit/triggers/test_desktop_sync.py` that after rename, kind change, and file manager change the folders equal the desired set and an entry of a switched-off file manager is removed (US4.1, US4.2, SC-004).
- [x] T103 [P] [US4] Unit test in `tests/unit/triggers/test_desktop_sync.py` that changing Quick Action to Application removes the menu entries and adds the launcher, and changing to Manual, Scheduled, or Folder Action removes all entries (FR-022, US4.3, US4.4).
- [x] T104 [P] [US4] Unit test in `tests/unit/triggers/test_desktop_icon_install.py` that deleting a workflow removes all its entries, and that a copied icon is removed only when its workflow no longer exists (FR-023, US4.5; `data-model.md` `Custom icon.Lifetime`).
- [x] T105 [P] [US4] Unit test the problem lines in `tests/unit/ui_model/test_desktop_header.py`: "Not added to <Dolphin / Files / the launcher>: <reason>" per `SyncProblem` and a Try Again flag (FR-027; `data-model.md` `Sync problem.message`).
- [x] T106 [P] [US4] [Bazzite] Widget test in `tests/ui/test_desktop_editor_sync.py` (marker `ui`) that a save, a type change, and a delete in the editor call `triggers.sync_all` with temporary entry folders (FR-020, FR-021).

### Implementation

- [x] T107 Delete copied icon files whose workflow no longer exists in `sync` in `src/bazzite_scheduler/triggers/desktop_sync.py`, and fall back to the app icon when an imported `custom.*` icon has no file (`data-model.md` `Custom icon.Lifetime`).
- [x] T108 Add the problem texts and Try Again flag to the header view-model in `src/bazzite_scheduler/ui/model/desktop_header.py` (FR-027).
- [x] T109 Add the problem banner with a "Try Again" button that runs `triggers.sync_all` in a worker thread to `src/bazzite_scheduler/ui/desktop_header_parts.py` (FR-027).

### Checks on the Bazzite test machine and on KDE

- [x] T110 [US4] [Bazzite] Rename, change kind, change file managers, change type to Application, to Manual, and delete, and check after each save that the folders match with no leftovers (US4.1 to US4.5, SC-004).
- [x] T111 [US4] [Bazzite] Start a Quick Action from Files while the editor holds an unsaved change and check the saved version runs and entries change only on save (US4.6, FR-040).
- [x] T112 [US4] [Bazzite] Save two Quick Actions with the same name and check Files shows "Resize Photos (2)" and the editor header shows that menu name (edge case "Same name for two workflows").
- [x] T113 [US4] [Bazzite] Put a foreign file, then a symbolic link, at an entry path and check the app leaves both untouched and the header shows the problem (edge cases; see Notes on the spec wording).
- [x] T114 [US4] [Bazzite] Make an entry folder read-only, save, and check the workflow is saved, the header shows "Not added to ..." with Try Again, and Try Again works after the folder is writable (FR-027).
- [x] T115 [US4] [KDE] On a KDE image check rename, kind change, type change, and delete update the Dolphin entry with no leftovers.

---

## Phase 7: User Story 5 - An imported workflow does not reach the desktop until reviewed (Priority: P2)

**Goal**: An untrusted Quick Action or Application has no entries until the review makes it trusted.

**Independent Test**: Import a Quick Action file, check no entry exists, complete the review, and check the entry exists.

### Tests (write first, they MUST fail before implementation)

- [x] T116 [P] [US5] Integration test in `tests/unit/triggers/test_desktop_review_line.py`: `import_bytes` then `sync_all` writes no entry (SC-005), `set_trust` then `sync_all` writes the entries, and a trusted workflow made untrusted loses its owned entries (FR-024, FR-025).
- [x] T117 [P] [US5] Unit test the review lines in `tests/unit/triggers/test_desktop_review_line.py`: for example "Adds “Resize Photos” to the Dolphin and Files menus for image files." for each file manager choice and kind, and an Application line (001 FR-055).
- [x] T118 [P] [US5] Unit test in `tests/unit/ui_model/test_desktop_header.py` that the header model says the entries will be created after the review for an untrusted workflow (US5.3).

### Implementation

- [x] T119 Add the Quick Action and Application review line functions to `src/bazzite_scheduler/triggers/desktop_entries.py` (`data-model.md` `Desktop settings.kind`, `Desktop settings.file_managers`).
- [x] T120 Register `TypeRules(check, review_line)` for `quick_action` and `application` in `TYPE_RULES` in `src/bazzite_scheduler/triggers/__init__.py`, with a `check` that adds no issue because a Quick Action with kind `nothing` is a sync problem (001 research R20; `data-model.md` `Desktop settings.kind`).
- [x] T121 Add the untrusted note to the header view-model in `src/bazzite_scheduler/ui/model/desktop_header.py` and show it in `src/bazzite_scheduler/ui/desktop_header_parts.py` (US5.3).

### Checks on the Bazzite test machine and on KDE

- [x] T122 [US5] [Bazzite] Import a Quick Action file and check no entry exists in any folder, complete the review in the editor, and check the entries appear (US5.1, US5.2, SC-005).
- [x] T123 [US5] [Bazzite] Confirm the review of an imported Quick Action from a terminal with `bazzite-scheduler run` and check the entries appear at once (001 research R26).

---

## Phase 8: User Story 6 - The desktop stays in sync after outside changes (Priority: P3)

**Goal**: Entries are repaired at app start, and "Remove all desktop entries" removes only the app's own.

**Independent Test**: Delete an entry by hand, add a marked stray entry, start the app, then use "Remove all desktop entries" and check no entry of the app remains and no other entry changed.

### Tests (write first, they MUST fail before implementation)

- [x] T124 [P] [US6] Unit test in `tests/unit/triggers/test_desktop_sync.py` that `sync` over stored workflows recreates a hand-deleted entry, removes a marked stray entry of a missing workflow, restores a changed mode, and leaves foreign entries untouched (US6.1 to US6.3, FR-025).
- [x] T125 [P] [US6] [Bazzite] Widget test in `tests/ui/test_desktop_app_start_sync.py` (marker `ui`) that the app runs `triggers.sync_all` once at start (001 research R26).

### Implementation

- [x] T126 Add a Preferences dialog with the row "Remove all desktop entries", a destructive confirmation, a worker thread running `desktop_sync.sync([])`, and the message that entries return on the next save or app start unless the workflow type changes or the workflow is deleted, to `src/bazzite_scheduler/ui/desktop_preferences.py` (FR-026, US6.4).
- [x] T127 Add the `app.preferences` action to `src/bazzite_scheduler/ui/app.py`, because 003 plans no Preferences window (see Notes).
- [x] T128 Add a Preferences item to the main menu in `src/bazzite_scheduler/ui/start_page.py`.

### Checks on the Bazzite test machine and on KDE

- [x] T129 [US6] [Bazzite] Delete an entry by hand, add a marked stray entry, restart the app, and check the entry is back and the stray is removed (US6.1, US6.2).
- [x] T130 [US6] [Bazzite] Use Preferences, "Remove all desktop entries", and check no marked file is left and the other app's entries in the same folders are unchanged (US6.4, SC-009).
- [x] T131 [US6] [KDE] On a KDE image remove the executable bit of the service menu file, check Dolphin refuses to run the entry, restart the app, and check the bit is restored (research D1 verify).
- [x] T132 [US6] [KDE] Save on a GNOME image, rebase to a KDE image, and check the Quick Action works in Dolphin without saving again (FR-013).

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Gates, documentation, security review, and the reported level.

- [x] T133 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` and fix every report.
- [x] T134 Run `tests/unit/test_architecture.py` and confirm no `gi` import in `triggers/` or `ui/model/`, and that only `host/bridge.py` starts `update-desktop-database` (001 research R23).
- [x] T135 Review `src/bazzite_scheduler/triggers/desktop_entries.py`, `src/bazzite_scheduler/triggers/desktop_sync.py`, `src/bazzite_scheduler/triggers/desktop_input.py`, and `src/bazzite_scheduler/ui/desktop_run.py` with the vendored security audit skill in guidance mode (`AGENTS.md`), focused on injection through names and links, and summarize confirmed findings in the PR.
- [x] T136 Add a section to `README.md` telling people to use "Remove all desktop entries" before uninstalling, because Flatpak has no uninstall hook (spec edge case).
- [x] T137 Record every **[verify]** result of research D1, D4, D5, D6, D8, R24 in `specs/006-desktop-integration/research.md`.
- [ ] T138 Run quickstart part A on macOS and report the level "tested".
  Quickstart Part A passed in Cloud with 549 trigger tests. The full Cloud suite passed with 1,945 tests and 53 skips. The same commands passed on the Bazzite host on 2026-12-13 with 574 trigger tests. The macOS run remains open.
- [x] T139 [Bazzite] Time a person who knows the editor turning an existing workflow into a Quick Action and running it from Files, and check it is under 1 minute (SC-008). Scripted on GNOME: 9 steps in 28 seconds with about 3 seconds per step. No person was timed.
- [x] T140 [Bazzite] Run all of quickstart part B on the GNOME image and, with the KDE rows, on a KDE image, and report "run" only if both pass (SC-010, constitution quality gates).
- [ ] T141 Set the `**Status**:` line of `specs/006-desktop-integration/spec.md` to `Implemented` when the work is merged (`AGENTS.md`).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies. T010 gates every template task: if it fails, stop and ask the owner.
- **Foundational (Phase 2)**: Depends on Setup, blocks all user stories.
- **User Stories (Phase 3 to 8)**: Depend on Foundational.
- **Polish (Phase 9)**: Depends on the stories wanted for the release.

### User Story Dependencies

- **US1 (P1)**: After Foundational. Owns `run_from_desktop` (T048) and the Quick Action renderers.
- **US2 (P1)**: After T048. Adds notifications and the progress window to the same `run_from_desktop`, and is testable from the command line without any entry.
- **US3 (P2)**: After Foundational, and after T048 for the run itself. Adds the launcher renderer and the refresh call.
- **US4 (P2)**: After US1 and US3 (needs both renderers to test type changes between them).
- **US5 (P2)**: After Foundational; its end-to-end test (T116) needs the renderers of US1 and US3.
- **US6 (P3)**: After US1 and US3; the Preferences dialog needs 003's main menu.

### Within Each Story

- Tests first and failing, then pure code (`triggers/`, `ui/model/`), then `ui/` widgets, then `[Bazzite]` and `[KDE]` checks.
- Several tasks edit one file in turn (`desktop_entries.py`, `desktop_sync.py`, `desktop_run.py`, `desktop_header.py`, `types.py`, `triggers/__init__.py`), so they are not marked [P] and run in listed order.

### Parallel Opportunities

- Every task marked [P] writes its own file and can run in parallel with the other [P] tasks of its phase.
- All unit-test files of a phase can be written together.
- After Phase 2, US1 and US3 renderers (T043, T044, T088) touch one file and run in turn, but their tests and the UI work (T052, T091) run in parallel.

## Parallel Example: Phase 2 tests

```bash
# Launch together, each in its own file:
Task: T011
Task: T012
Task: T013
Task: T014
Task: T015
Task: T016
Task: T017
Task: T018
```

## Implementation Strategy

### MVP First

1. Complete Phase 1 (including the Bazzite marker check T010) and Phase 2.
2. Complete Phase 3 (US1), then Phase 4 (US2), because a menu-started run without feedback is not usable: US1 alone is the technical MVP, US1 plus US2 is the useful one.
3. Stop and validate on the GNOME test machine (T055 to T080).

### Incremental Delivery

1. Add US3 (launcher), then US4 (lifecycle), US5 (trust), US6 (repair and remove all), each tested alone.
2. Run the `[KDE]` checks when a KDE image is available; until then report "run" for GNOME only.
3. Report "tested" after the unit tests, and "run" only after Bazzite checks on both images (constitution, quality gates).

## Notes

- [P] tasks touch different files.
- Verify tests fail before implementing.
- Stop at any checkpoint to validate a story on its own.
- Gap: 003's plan has no Preferences window, so US6 adds one (T126, T127, T128); drop them if 003 adds a Preferences window first.
- Gap: `run_from_desktop(args: RunArgs)` names a `RunArgs` type that no 001 contract defines (T048).
- Conflict: the spec edge case "A non-app file already uses the entry's name" says the app picks another name, while research D10, the contracts, and quickstart part A say the file is left alone and reported; tasks T017 and T028 follow the report rule, and an ID-named entry cannot pick another name.
- Conflict: 006 research D7 and plan item 3 run the input check after the lock, while 001 research R20 runs it in `before_start` before the lock, so a refused Quick Action started during another run records `failed`, not `skipped` (tasks follow R20).
- Conflict: 006's data model names the `SyncProblem` field `place`, and 001 research R20 names it `target` (tasks T018 and T028 use `target` holding the place).
- Deviation: the plan lists three `desktop_*` test files and no view-model modules, while these tasks split the tests by behavior and add `ui/model/desktop_header.py`, `desktop_notifications.py`, and `desktop_progress.py` (the pure part of the UI, so it runs on macOS) plus `install_custom_icon` in `desktop_sync.py`, which the plan did not place.
- Commit after each task or logical group, following `AGENTS.md`.

Bazzite verification on 2026-12-13 used GNOME 51 Broadway and temporary entry folders for the editor checks. See research D12 for the Nautilus menu checks and the installed Flatpak notification and launcher results.

## Phase 10: Convergence

- [x] T142 Reject symlinked entry directories and their file-manager parent directories during desktop reconciliation. Add a regression test that confirms sync leaves the linked destination untouched (FR-055, partial).
- [x] T143 Reject linked custom icon folders and linked app data folders during icon installation, lookup, and cleanup (FR-055).
- [x] T144 Use the same file kind labels for the picker, header, review, and selection errors. Fail the run before any action if the Quick Action input check raises (FR-004, FR-032).
- [x] T145 Recover percent signs from encoded local Nautilus URIs, reject ambiguous input, and check that the Files menu preserves all 22 selected paths in one run (FR-050, SC-003).
- [x] T146 Reject non-local Files selections even when GVFS supplies a path. Verify remote and mixed selections with regression tests and a WebDAV share (T058).
- [x] T147 Keep the type picker inside a short window, so Cancel and Create stay reachable at 1280×800 with six types (003 FR-013).
- [x] T148 Create a workflow on a real double-click on a type tile. The button claimed the second press, so the click gesture never saw it (003 FR-013).
- [x] T149 Withdraw the run's notification when Show Details opens its record, because Plasma keeps it on screen over the log (FR-036).
- [x] T150 Do not call GTK's announce without an accessibility bus. GTK's fallback context has no such function, so every toast crashed the app (003 FR-068).
- [x] T151 Notify when a desktop run raises before it has a record, record Files selections that cannot be decoded, and name unreachable files in the refusal (FR-032, FR-036).
- [x] T152 Refuse SVG icons with an unsupported encoding, and keep the other icon type so undo can return to it. Undo between two images of the same type still shows the newer one (FR-007).
- [x] T153 Read the stored workflows once per desktop header instead of on every edit, and remove the focusable wrapper around each type tile.
- [ ] T154 Keep a saved Application from becoming the default opener. GIO prefers launchers in the person's own folder for every type without an explicit default, so on Bazzite GNOME 51 a "files" Application took over CSV, Markdown, XML, CSS, common audio types, and unknown files, and a double-click would run the workflow. Pinning the previous default with `xdg-mime` writes `~/.config/mimeapps.list`, which FR-055 does not allow, so the project owner decides first (FR-012, FR-055).

The `[KDE]` tasks marked done on 2026-12-13 first ran in a Fedora 45 container with Plasma 6.8.4. T132 and the KDE half of T140 then ran in a container of the published Bazzite KDE image, not on a machine booted into it. See research D12.
