---

description: "Task list for Folder Actions (005)"
---

# Tasks: Folder Actions

**Input**: Design documents from `/specs/005-folder-actions/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md; features 001 to 004 are assumed done first.

**Tests**: Required. Unit tests are written before the code they test (seen-list diff, settle and batch loop with a fake clock, ignore patterns, loop guard, mount checks). Bazzite integration tests are tagged `[Bazzite]` and removable media tests `[RemovableDrive]`.

**Organization**: Tasks are grouped by user story. Phase 1 starts with the spike of the quickstart B1 risks, the first Bazzite task.

## Format: `[ID] [P?] [Story?] [Tag?] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task).
- **[US1] to [US7]**: The user story of `spec.md` the task belongs to (not used in Setup, Foundational, and Polish).
- **[Bazzite]**: Runs on the Bazzite test machine (`ssh dodolab@dodolab`) with the built Flatpak (`AGENTS.md`); a pytest test under `tests/bazzite/` marked `bazzite`, or a hand check.
- **[RemovableDrive]**: Needs a USB stick, SD card, or fixed disk (`BS_USB_FOLDER`); always also `[Bazzite]`.
- Constrained fields cite `data-model.md` with the exact `Entity.field`; the rules are not repeated here.

## Path Conventions

- Source: `src/bazzite_scheduler/` with `triggers/`, `storage/`, `ui/`, `cli/` as in `plan.md`; nothing in `triggers/` or `storage/` imports `gi`.
- Tests: `tests/unit/triggers/`, `tests/unit/storage/`, `tests/unit/ui_model/`, `tests/ui/` (marker `ui`), `tests/bazzite/` (markers `bazzite`, `removable_drive`), fixtures in `tests/fixtures/`.
- Cross-feature decisions that override older text: 001 research R19 to R26 (one hook contract, `update_fields` for `trigger.enabled`, one notification path, owned-file marker, and R26: the app runs `sync_all` at start, so no per-type repair banner is built here).

## Phase 1: Setup

**Purpose**: Start the feature and prove the risky systemd and drive facts on the Bazzite test machine before any design depends on them.

- [x] T001 Change the `**Status**:` line of `specs/005-folder-actions/spec.md` from `Draft` to `In progress` (AGENTS.md, Spec status).
- [x] T002 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` at the repository root and confirm it is green, then confirm by search in `src/bazzite_scheduler/` that the pieces this feature plugs into exist (`RunWith`, `TriggerHooks.on_event`, `after_run -> bool`, `RunOutcome.again`, `TRIGGER_HOOKS` factories, `TYPE_RULES`, `sync_all`, `WorkflowStore.update_fields`, `triggers/failure_notice.py`, `ui/types.py` `TYPES`), and stop and report to the owner if any is missing.
- [ ] T003 [Bazzite] Spike the re-arm gap and the no-replay rule (quickstart B1 items 1 and 2, research F1 and F6) on `ssh dodolab@dodolab` with hand-written units `bs-spike-gap.path` (`PathChanged=` on `~/bs-spike/in`) and `bs-spike-gap.service` in `~/.config/systemd/user/` whose `ExecStart` is a throwaway `~/bs-spike/runner.sh` that sleeps 30 s on its first start, scans the folder once more, appends each new name with a batch number to `~/bs-spike/runs.log`, and exits, then add `a`, add `b` during the sleep, and run a loop that adds one file every 0.5 s for 60 s, and report which files are missing from or repeated in `runs.log`.
- [ ] T004 [Bazzite] [RemovableDrive] Spike a path unit under `/run/media/<user>/<label>` with the drive out (quickstart B1 item 3 systemd half, research F7 implicit mount dependency) with a hand-written `bs-spike-drive.path` and service on a USB stick folder, then unmount with `udisksctl unmount`, record whether the path unit stays active, fails, or stops, replug, and record whether the watch fires and follows the new mount.
- [ ] T005 [Bazzite] [RemovableDrive] Spike the sandbox view of mounts (research F7 and F12) by running `flatpak run --command=python3 io.github.dodotechhub.bazzitescheduler` to print `os.path.ismount` for every parent of the USB folder, whether `/run/media/<user>` is readable, and the nearest mount of an unmounted `/var/mnt/<dir>` (expected `/var/mnt`).
- [ ] T006 [Bazzite] [RemovableDrive] Spike the fixed-mount limit (quickstart B1 item 4, research F7 known limit) only when an fstab disk under `/var/mnt` exists, by unmounting and remounting it during a session and noting whether any check runs before the next login, and write "skipped: no fixed disk" when none exists.
- [ ] T007 [Bazzite] Record the spike outcomes in `specs/005-folder-actions/research.md` by replacing the matching **[verify]** marks in F1, F6, F7, and F12 with the result, remove the `bs-spike-*` units (`systemctl --user disable --now`, delete files, `daemon-reload`) and `~/bs-spike` from the test machine, and stop and report to the owner before Phase 2 if files were lost in the gap or the path unit failed with the drive out, because the F6 and F7 fallbacks change `specs/005-folder-actions/contracts/units.md` and the plan.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Pure rules, the remembered-list store, fixtures, the type rules, `.path` ownership, and the Bazzite test harness that every user story uses.

**CRITICAL**: No user story starts before this phase is complete.

### Tests first (write them, see them fail)

- [x] T008 [P] Write unit tests for the ignore patterns in `tests/unit/triggers/test_folder_ignore.py` covering each suffix of `IGNORED_SUFFIXES`, a leading dot, case-sensitive matching, a name that only contains a suffix in the middle, and `include_hidden=True` ignoring nothing (FR-010, research F5).
- [x] T009 [P] Write unit tests for the seen-list diff in `tests/unit/triggers/test_folder_diff.py` covering baseline `{a, b}` with folder `{b, c, c.part, .x, d~}` giving new `{c}` and remembered `{b}`, the same with include hidden on giving `{c, c.part, .x, d~}`, a rename `b` to `b2` giving `{b2}`, a deleted-then-re-added name counting as added, and a surrogate-escaped non-UTF-8 name round-tripping (FR-005, FR-007, research F3).
- [x] T010 [P] Write unit tests for the folder path rules in `tests/unit/triggers/test_folder_paths.py` refusing a relative path, `/etc`, the app's `~/.var/app/io.github.dodotechhub.bazzitescheduler` folders, `~/.config/systemd/user`, a name with `\`, a newline, or a trailing space, accepting `/var/home/<user>/Downloads`, `/run/media/<user>/SD card/DCIM`, and `/var/mnt/data/100%`, and storing `/mnt/x` as `/var/mnt/x` through `real_folder` (FR-004, research F11).
- [x] T011 [P] Write unit tests for the mount checks with a fake `ismount` in `tests/unit/triggers/test_folder_mounts.py` covering `/var/mnt/data` with its own mount as available, the same folder with nearest mount `/var/mnt` or `/var` as not available, `/run/media/<user>/<label>` with mount strictly below `/run/media` as available, an empty mount-point folder as not available, a missing folder as not available, and a re-inserted drive with a different device number but the same mount point as available (FR-022, research F7).
- [x] T012 [P] Write unit tests for `signature` in `tests/unit/triggers/test_folder_signature.py` covering a file `(size, mtime_ns)` from `lstat`, a symlink checked without following it, and a folder summed over a walk that does not follow links (research F4).
- [x] T013 [P] Write unit tests for the remembered-list store in `tests/unit/storage/test_folder_state.py` covering save and load round trip, file mode 0600, `None` for a missing or unreadable file, `delete`, `reset` listing the folder now, `reset` of an unavailable folder storing `names: null` and `mount_point: null`, and sorted unique names (data-model `FolderState.names`, `FolderState.mount_point`, `FolderState.recent_runs`).
- [x] T014 [P] Write unit tests for the fixtures in `tests/unit/triggers/test_folder_fixtures.py` checking that the Folder Action workflow fixtures validate against 001's workflow schema version 1 and load, that the `trigger: {}` one loads with issue `missing_folder`, that a run record with reason `loop_guard` validates, and that a state file validates against `storage/schemas/folder-state-v1.schema.json`.
- [x] T015 [P] Write unit tests for the type rules in `tests/unit/triggers/test_folder_type_rules.py` covering `missing_folder` when `folder`, `enabled`, or `notify_on_failure` is absent, `bad_folder` when `folder.path` breaks a rule, no issue when the folder does not exist on disk, and the `review_line` text "Runs when files are added to <path>" (data-model `Trigger settings.folder`, `Folder.path`).
- [x] T016 [P] Write unit tests for the user-visible state in `tests/unit/ui_model/test_folder_header.py` covering every row of the data-model state table in first-match order (Needs review, Needs folder, Folder not found, Needs repair, Running, Paused: it kept triggering itself, Paused, Folder not available, Watching) and its plain texts (FR-022, FR-027).
- [x] T017 [P] Write unit tests in `tests/unit/storage/test_unit_files_path.py` showing that `.path` files and symlinks in `paths.target.wants/` count as owned only with an owned name and the marker, and that a not-marked `bazzite-scheduler-<uuid>.path` is reported and never changed.

### Implementation

- [x] T018 [P] Add the fixture `tests/fixtures/workflows/v1/folder_action.json` with a valid Folder Action (data-model `Folder.path`, `Folder.settle_seconds`, `Folder.include_hidden`, `Trigger settings.enabled`).
- [x] T019 [P] Add the fixture `tests/fixtures/workflows/v1/folder_action_no_folder.json` with type `folder_action` and `trigger: {}`.
- [x] T020 [P] Add the fixture `tests/fixtures/workflows/v1/folder_action_bad_folder.json` whose `folder.path` breaks the path rules (data-model `Folder.path`).
- [x] T021 [P] Add a run-record fixture with reason `loop_guard` and result `skipped` in `tests/fixtures/run_records/v1/loop_guard.json`, next to 001's run-record fixtures (data-model run-record reasons, row `loop_guard`).
- [x] T022 [P] Add the canonical copy of `specs/005-folder-actions/contracts/folder-state.schema.json` as `src/bazzite_scheduler/storage/schemas/folder-state-v1.schema.json` (data-model `FolderState.schema_version`).
- [x] T023 Add `IGNORED_SUFFIXES`, `FolderSettings`, `is_ignored`, and `new_names` to `src/bazzite_scheduler/triggers/folder.py` (FR-005, FR-007, FR-010; `new_names` does not change the remembered set).
- [x] T024 Add `real_folder` and `check_folder` to `src/bazzite_scheduler/triggers/folder.py` returning plain messages for every rule of data-model `Folder.path`, and refusing the app's own data, state, and config folders and the systemd user unit folder from `storage/paths.py` (FR-004).
- [x] T025 Add `nearest_mount` and `is_available` to `src/bazzite_scheduler/triggers/folder.py` with an injectable `ismount` for tests (research F7).
- [x] T026 Add `signature` to `src/bazzite_scheduler/triggers/folder.py` using `os.lstat` and a link-free `os.scandir` walk (research F4).
- [x] T027 Add `review_line` and the adapter `folder_issues(workflow, now) -> list[Issue]` (codes `missing_folder`, `bad_folder`) to `src/bazzite_scheduler/triggers/folder.py` (data-model `Trigger settings.folder`, `Folder.path`).
- [x] T028 Add the `FolderState` dataclass, `load`, `save`, and `delete` to `src/bazzite_scheduler/storage/folder_state.py` writing `$XDG_STATE_HOME/bazzite-scheduler/folders/<workflow-id>.json` with 001's atomic write and validating against the schema (data-model `FolderState.folder`, `FolderState.include_hidden`, `FolderState.mount_point`, `FolderState.names`, `FolderState.recent_runs`).
- [x] T029 Add `reset(workflow)` to `src/bazzite_scheduler/storage/folder_state.py` that lists the folder now and clears `recent_runs`, or stores `names: null` and `mount_point: null` when the folder is not available (research F7, F9).
- [x] T030 Register `TYPE_RULES[WorkflowType.FOLDER_ACTION] = TypeRules(check=folder_issues, review_line=...)` in `src/bazzite_scheduler/triggers/__init__.py`.
- [x] T031 Add the pure state computation (first match wins, texts per FR-022 and FR-027) to `src/bazzite_scheduler/ui/model/folder_header.py` with no `gi` import.
- [x] T032 Extend `src/bazzite_scheduler/storage/unit_files.py` so the owned-name pattern accepts `.path` and owned symlinks are also found in `paths.target.wants/` (no change if 004 already did it, then the tests only confirm).
- [x] T033 [P] Register the pytest markers `bazzite` and `removable_drive` in `pyproject.toml` under `[tool.pytest.ini_options]`.
- [ ] T034 Add `tests/bazzite/conftest.py` that skips every `bazzite` test unless `BS_BAZZITE=1`, skips `removable_drive` tests unless `BS_USB_FOLDER` names a folder on a removable drive, and offers helpers for `BS` (`flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler`), a `~/bs-test` folder with cleanup (`BS schedules remove-all --yes`), a Folder Action workflow builder whose action appends its input paths to `~/bs-test/out.txt` (001 Run Test Command or 002 Run Shell Script), a `wait_for_runs(n)` poll over run records, and an interactive `pause("...")` prompt for physical steps.

**Checkpoint**: Pure rules, store, type rules, fixtures, and the harness exist; the foundational tests pass.

---

## Phase 3: User Story 1 - Process files added to a folder (Priority: P1) MVP

**Goal**: A Folder Action on a chosen folder runs once with the added items as input while the app is closed.

**Independent Test**: Quickstart B2 row US1: three files copied in give one run record with trigger "Folder change" and exactly those paths, `old.txt` is never processed, and modified or deleted files start nothing.

### Tests for User Story 1 (write first, see them fail)

- [x] T035 [P] [US1] Write unit tests for `FolderRunHooks.before_start` in `tests/unit/triggers/test_folder_run_before_start.py` covering the baseline taken without a run, nothing new giving `Quiet`, a new item giving `RunWith` with absolute paths sorted by name as one `file` list, and a workflow that is not a Folder Action, has its switch off, or was deleted giving `Quiet`, with the stderr messages of the contracts table (FR-005, FR-006, FR-011, FR-018).
- [x] T036 [P] [US1] Write unit tests for `FolderRunHooks.after_run` in `tests/unit/triggers/test_folder_run_after_run.py` covering inputs added to the remembered list for succeeded, failed, and stopped runs without retry, a skipped `already_running` outcome remembering nothing, one failure notification only for a failed run with `notify_on_failure` on, and a return value of `False` (FR-014, FR-021, spec Clarifications).
- [x] T037 [P] [US1] Write a unit test in `tests/unit/triggers/test_folder_run_manual.py` showing that a run without folder hooks (Editor or Command line trigger) neither reads nor changes the state file (FR-017).
- [x] T038 [P] [US1] Write a unit test in `tests/unit/triggers/test_folder_registry.py` showing that `TRIGGER_HOOKS[Trigger.FOLDER_CHANGE]()` returns a fresh object each call.
- [x] T039 [P] [US1] Write golden-file unit tests for the path unit and the Folder Action service (without `[Install]` yet) in `tests/unit/triggers/test_folder_units_render.py` with goldens `tests/fixtures/units/folder_action.path` and `tests/fixtures/units/folder_action.service`, plus `%` written as `%%`, a non-UUID id raising `ValueError`, and a refused path raising `ValueError` (contracts/units.md, research F10, F11).
- [x] T040 [P] [US1] Write unit tests for turning on a trusted Folder Action in `tests/unit/triggers/test_unit_sync_folder_enable.py` with a fake unit folder and a fake `systemd` module covering both files written 0600 with the marker, one `daemon-reload`, and `enable --now <path>` (contracts/units.md, sync order).
- [ ] T041 [P] [US1] Write widget tests (marker `ui`) in `tests/ui/test_folder_header.py` for the sentence "Folder Action receives files and folders added to [Choose folder]", the folder button's tooltip and accessible name holding the full path, keyboard reach, and the switch being insensitive with the reason in place until a valid folder is chosen (FR-002, FR-003, US1 scenario 1).
- [x] T042 [P] [US1] Write a widget test in `tests/ui/test_type_picker_folder_action.py` showing that the type picker lists the Folder Action tile with its summary in a milestone 2 build and that choosing it creates a workflow of type `folder_action` (FR-001).

### Implementation for User Story 1

- [x] T043 [US1] Add the Folder Action unit names (path unit and service) and `render_path_unit(workflow)` to `src/bazzite_scheduler/triggers/units.py` with marker line, `PathChanged=` and `%` escaped, using the path checks of `check_folder` (data-model `Folder.path`, contracts/units.md).
- [x] T044 [US1] Add `render_folder_service(workflow)` to `src/bazzite_scheduler/triggers/units.py` with `StartLimitIntervalSec=60`, `StartLimitBurst=30`, `Type=exec`, `ExecStart=... run <ID> --trigger "Folder change"`, and `TimeoutStopSec=30`, and no `[Install]` section yet (research F10).
- [x] T045 [US1] Make `render` in `src/bazzite_scheduler/triggers/units.py` choose the folder renderers for type `folder_action` through a lookup table, with no new `if` branch for Scheduled code.
- [x] T046 [US1] Add the Folder Action desired set (path unit and service for a valid `folder`, none otherwise) to `src/bazzite_scheduler/triggers/unit_sync.py` (data-model Folder units table).
- [x] T047 [US1] Add the turn-on step `enable --now <path>` with `daemon-reload` for Folder Actions to `src/bazzite_scheduler/triggers/unit_sync.py` through `host.bridge.run` (contracts/units.md host commands).
- [x] T048 [US1] Add `FolderRunHooks.before_start` to `src/bazzite_scheduler/triggers/folder_run.py` with injectable `clock`, `sleep`, and `ismount` keyword arguments (defaults real), loading the state, taking a quiet baseline when it is missing, waiting `settle_seconds` once, scanning, diffing with `new_names`, and returning `RunWith(sorted absolute paths)` or `Quiet` (research F3, F4 simplified; the poll loop replaces the fixed wait in US2).
- [x] T049 [US1] Add `FolderRunHooks.after_run` and a no-op `on_event` to `src/bazzite_scheduler/triggers/folder_run.py` that add the inputs to the remembered list for every outcome except skipped `already_running`, send the failure notification through `triggers.failure_notice.send_run_failed` for a failed run, and return `False` (FR-014, FR-021).
- [x] T050 [US1] Register `TRIGGER_HOOKS[Trigger.FOLDER_CHANGE] = FolderRunHooks` in `src/bazzite_scheduler/triggers/__init__.py`.
- [x] T051 [US1] Add the Folder Action header to `src/bazzite_scheduler/ui/folder_header.py` with the sentence and the folder button that opens `Gtk.FileDialog.select_folder`, applies `real_folder` and `check_folder`, shows refusals in place, and writes `trigger.folder` with its defaults through 003's document edit (data-model `Folder.path`, `Folder.settle_seconds`, `Folder.include_hidden`).
- [x] T052 [US1] Add the "Watch this folder" `Adw.SwitchRow` and the state line from `ui/model/folder_header.py` to `src/bazzite_scheduler/ui/folder_header.py`, insensitive with the reason in place until `folder` is valid and available (FR-003, data-model `Trigger settings.enabled`).
- [x] T053 [US1] Append the `FOLDER_ACTION` `TypeSupport` (tile summary, longer description, icon, header factory, `row_status`) to `TYPES` in `src/bazzite_scheduler/ui/types.py`, and supply the Folder Action default trigger `{"enabled": false, "notify_on_failure": true}` the same way 004 supplies Scheduled's (FR-001, data-model `Trigger settings.notify_on_failure`).

### Bazzite checks for User Story 1

- [ ] T054 [US1] [Bazzite] Run quickstart B1 item 5 with the real units: a folder named `a b%c`, check `systemctl --user cat bazzite-scheduler-<id>.path` shows `PathChanged=` with `%%`, and adding a file starts a run, and record the result in `specs/005-folder-actions/research.md` F11.
- [ ] T055 [US1] [Bazzite] Run quickstart B1 item 6: create a file named `$'\xff.txt'` in the watched folder, expect one run with that item and no crash, and record the result in `specs/005-folder-actions/research.md` F3.
- [ ] T056 [US1] [Bazzite] Write and run `tests/bazzite/test_folder_us1.py` for quickstart B2 row US1 (`old.txt` present before enabling, app closed, three files copied in, one moved in, one renamed inside, then a modify and a delete) expecting one run with the three files, each moved or renamed item processed once, `old.txt` never processed, and no run for modify or delete.

**Checkpoint**: User Story 1 works end to end on Bazzite for small, quick arrivals.

---

## Phase 4: User Story 2 - Large and slow arrivals as one batch, only when complete (Priority: P1)

**Goal**: Items are given to the workflow only after they stop changing, in one batch, with temporary names ignored and follow-up runs for late arrivals.

**Independent Test**: Quickstart B2 rows US2: a 1 GB file written at about 10 MB/s runs only after the write ends, a `.part` file never appears as input, and 200 files copied at once give at most 3 runs.

### Tests for User Story 2 (write first, see them fail)

- [x] T057 [P] [US2] Write unit tests with a fake clock in `tests/unit/triggers/test_folder_run_readiness.py` for a file whose size grows every second for 20 s being ready only 5 s after its last change, and an item still changing 10 minutes after first seen being given up, not remembered, not waited on again in the same process, and reported with "left out <n> items that kept changing for 10 minutes" (FR-008, FR-009).
- [x] T058 [P] [US2] Write unit tests in `tests/unit/triggers/test_folder_run_batch.py` showing 200 names appearing over 3 s give one `RunWith` of 200 sorted absolute paths, a 10 s pause in the middle gives two with no name twice, and an item added and removed before the settle time gives no run (FR-011, SC-004).
- [x] T059 [P] [US2] Write unit tests in `tests/unit/triggers/test_folder_run_before_start.py` showing a new subfolder is one item that is ready only after its inner file settles, changes inside existing subfolders are ignored, and a symlink is checked with its own `lstat` only (FR-013).
- [x] T060 [P] [US2] Write unit tests in `tests/unit/triggers/test_folder_run_before_start.py` through the hooks showing `.hidden`, `notes.txt~`, and `movie.mkv.part` are never given, the final name after the `.part` rename is given, and with `include_hidden` on they are given like any item (FR-010).
- [x] T061 [P] [US2] Write unit tests in `tests/unit/triggers/test_folder_run_followup.py` showing `after_run` returns `True` after a started run, items that arrived during the run are given in the next round, the next round with nothing new ends `Quiet`, and a skipped outcome returns `False` (FR-012, research F6).
- [ ] T062 [P] [US2] Write widget tests in `tests/ui/test_folder_header_options.py` for the "More options" expander with the "Wait until files stop changing" `Adw.SpinRow`, the "Include hidden and temporary files" `Adw.SwitchRow`, and the notify switch writing `trigger.folder` and `trigger.notify_on_failure` (data-model `Folder.settle_seconds`, `Folder.include_hidden`, `Trigger settings.notify_on_failure`).

### Implementation for User Story 2

- [x] T063 [US2] Replace the fixed wait in `FolderRunHooks.before_start` in `src/bazzite_scheduler/triggers/folder_run.py` with the 1 s poll loop of research F4 (signatures of new names only, ready after the settle time, batch closes when something is ready and no new name appeared for the settle time, names that disappear are dropped).
- [x] T064 [US2] Add the 10 minute give-up with in-memory given-up names and the "left out <n> items" quiet message to `src/bazzite_scheduler/triggers/folder_run.py` (FR-009).
- [x] T065 [US2] Make `FolderRunHooks.after_run` in `src/bazzite_scheduler/triggers/folder_run.py` return `True` after a started run and `False` after any skipped outcome (FR-012).
- [x] T066 [US2] Add the "More options" `Adw.ExpanderRow` with the settle `Adw.SpinRow`, the include-hidden `Adw.SwitchRow`, and the notify switch to `src/bazzite_scheduler/ui/folder_header.py` (data-model `Folder.settle_seconds`, `Folder.include_hidden`).

### Bazzite checks for User Story 2

- [ ] T067 [US2] [Bazzite] Write and run `tests/bazzite/test_folder_us2_followup.py` for quickstart B1 items 1 and 2 with the real app: an action that sleeps 30 s, `a` added, `b` added during the run, expecting two runs, then a 60 s loop adding one file every 0.5 s expecting every file in exactly one run record.
- [ ] T068 [US2] [Bazzite] Write and run `tests/bazzite/test_folder_us2_batch.py` for a file written at about 10 MB/s (`pv -L 10m`) running only after the write ends and within 15 s (SC-002), and 200 small files copied at once giving at most 3 runs (SC-004).
- [ ] T069 [US2] [Bazzite] Write and run `tests/bazzite/test_folder_us2_hidden.py` adding `.hidden` and `notes.txt~` (ignored), then turning on "Include hidden and temporary files" and adding `notes2.txt~` (processed, and nothing already there processed by the option change).
- [ ] T070 [US2] [Bazzite] Run the manual check of quickstart B2 row US2 with a large Firefox download into the watched folder, expecting the `.part` file never as input and the final name once, and record the result in the task notes of `specs/005-folder-actions/tasks.md`.

**Checkpoint**: User Stories 1 and 2 work; arrivals are batched and only complete items are processed.

---

## Phase 5: User Story 3 - Works when the app is closed, after reboot, and after the machine was off (Priority: P1)

**Goal**: Items added while the machine was off or the user was logged out are processed once at the next session start, and already processed items are never repeated.

**Independent Test**: Quickstart B2 row US3: enable, log out, add two files over SSH, log in without opening the app, expect exactly one run with exactly those two files.

### Tests for User Story 3 (write first, see them fail)

- [x] T071 [P] [US3] Write unit tests in `tests/unit/triggers/test_folder_run_followup.py` showing that state saved by one hooks object is used by a new hooks object (a new process), that items added while off give exactly one `RunWith` of those items, and that items processed earlier are not given again (US3 scenarios 2 and 3).
- [x] T072 [P] [US3] Update the golden `tests/fixtures/units/folder_action.service` and its assertions in `tests/unit/triggers/test_folder_units_render.py` to expect `[Install] WantedBy=default.target` (FR-019, research F2).
- [x] T073 [P] [US3] Add a case to `tests/unit/triggers/test_unit_sync_folder_enable.py` expecting `enable <service>` without `--now` after `enable --now <path>`, so turning on starts no check (research F2).

### Implementation for User Story 3

- [x] T074 [US3] Add `[Install] WantedBy=default.target` to `render_folder_service` in `src/bazzite_scheduler/triggers/units.py` and update the golden file (FR-019).
- [x] T075 [US3] Add `enable <service>` (no `--now`) after `enable --now <path>` in `src/bazzite_scheduler/triggers/unit_sync.py` (research F2).

### Bazzite checks for User Story 3

- [ ] T076 [US3] [Bazzite] Write and run `tests/bazzite/test_folder_us3_login.py` for enabling, ending the user session (with `pause` prompts for the logout and login), adding two files over SSH while logged out, and logging in without opening the app, expecting exactly one run with those two files.
- [ ] T077 [US3] [Bazzite] Write and run `tests/bazzite/test_folder_us3_reboot.py` for processing three files, rebooting the machine (with a `pause` prompt), and expecting no run for the already processed files and no loss of the remembered list.

**Checkpoint**: User Stories 1 to 3 work; the P1 scope is complete and independently testable.

---

## Phase 6: User Story 4 - Pause, resume, change folder, delete (Priority: P2)

**Goal**: Pause, resume, folder change, and delete have predictable effects on which items are processed, delete leaves nothing behind, and a stopped path unit can be repaired.

**Independent Test**: Quickstart B2 rows US4 and Repair: only the file added after resume is processed, the old folder is no longer watched, and after delete no `bazzite-scheduler-<id>.*` unit, symlink, or `folders/<id>.json` remains.

### Tests for User Story 4 (write first, see them fail)

- [x] T078 [P] [US4] Write unit tests in `tests/unit/triggers/test_unit_sync_folder_enable.py` showing pause disables the path unit and service and keeps the state, resume resets the remembered list to the current contents with no run, and a Repair that re-enables a path unit resets it too (FR-020, research F9).
- [x] T079 [P] [US4] Write unit tests in `tests/unit/triggers/test_unit_sync_folder_enable.py` showing a changed `folder.path` or `folder.include_hidden` resets the list and a changed `folder.settle_seconds` does not (FR-024, data-model `Folder.settle_seconds`).
- [x] T080 [P] [US4] Write unit tests in `tests/unit/triggers/test_unit_sync_folder_enable.py` showing delete and type change remove the units and symlinks and then `folders/<id>.json` through `sync(only=id)`, and `remove_all` sets every Folder Action's switch off through `update_fields` (FR-025, SC-007).
- [x] T081 [P] [US4] Write unit tests in `tests/unit/triggers/test_folder_run_before_start.py` showing the hooks end `Quiet` when the workflow is deleted, paused, changed type, or changed folder or option while waiting, and that a missing state file or a state with another folder or option takes a quiet baseline with no run (research F4 step 2, F9 safety net).
- [x] T082 [P] [US4] Write unit tests in `tests/unit/triggers/test_unit_status_folder.py` showing `status` reports `path_missing` and `path_not_active` for a switched-on Folder Action with an available folder, and that Repair runs `reset-failed` before `enable --now` for a failed path unit (FR-021, contracts/units.md status codes).
- [ ] T083 [P] [US4] Write widget tests in `tests/ui/test_folder_header_change.py` showing choosing another folder keeps `settle_seconds` and `include_hidden`, a refused app folder shows its message in place without changing the file, and changing type away from Folder Action shows no header (FR-004, data-model `Folder.path`).

### Implementation for User Story 4

- [x] T084 [US4] Add the pause step (`disable --now <path>` and `disable <service>`, state file kept) to `src/bazzite_scheduler/triggers/unit_sync.py` (contracts/units.md host commands).
- [x] T085 [US4] Make `sync` in `src/bazzite_scheduler/triggers/unit_sync.py` call `folder_state.reset(workflow)` before enabling a path unit that is not enabled yet, and whenever the state's `folder` or `include_hidden` differ from the workflow (FR-006, FR-020, FR-024, research F9).
- [x] T086 [US4] Make `sync(only=id)` in `src/bazzite_scheduler/triggers/unit_sync.py` delete `folders/<id>.json` after the units are removed when the workflow is gone or no longer a Folder Action (FR-025).
- [x] T087 [US4] Confirm or extend `remove_all` in `src/bazzite_scheduler/triggers/unit_sync.py` so every Folder Action's `trigger.enabled` is set false with `update_fields` (004 FR-040, research S12).
- [x] T088 [US4] Make the poll loop in `src/bazzite_scheduler/triggers/folder_run.py` re-read the workflow each tick and end `Quiet` when it is deleted, paused, changed type, or changed folder or option (research F4 step 2).
- [x] T089 [US4] Make `FolderRunHooks.before_start` in `src/bazzite_scheduler/triggers/folder_run.py` take a quiet baseline when the state is missing or belongs to another folder or option (research F9 safety net).
- [x] T090 [US4] Add the folder states (`watching`, `needs-folder`, `not-available`) and the problem codes `path_missing` and `path_not_active` to `status` in `src/bazzite_scheduler/triggers/unit_sync.py`, and print the folder state words in `src/bazzite_scheduler/cli/main.py` for `schedules status` plain and `--json` output (004 contracts/cli.md).
- [x] T091 [US4] Add `reset-failed <path> <service>` before `enable --now <path>` for a failed path unit in the Repair path of `src/bazzite_scheduler/triggers/unit_sync.py` (research F10).
- [x] T092 [US4] Make the folder button in `src/bazzite_scheduler/ui/folder_header.py` keep `settle_seconds` and `include_hidden` when the folder changes (data-model `Folder.settle_seconds`, `Folder.include_hidden`).

### Bazzite checks for User Story 4

- [ ] T093 [US4] [Bazzite] Write and run `tests/bazzite/test_folder_us4.py` for pausing, adding a file, resuming, adding another (only the second processed), changing the folder (old folder unwatched, items already in the new folder not processed), and deleting the workflow, then asserting no `bazzite-scheduler-<id>.*` file or symlink and no `folders/<id>.json` remain and a new file in the old folder starts nothing (SC-007).
- [ ] T094 [US4] [Bazzite] Write and run `tests/bazzite/test_folder_repair.py` stopping the path unit with `systemctl --user stop bazzite-scheduler-<id>.path`, checking `BS schedules status` reports `needs-repair: path_not_active`, running `BS schedules sync`, and expecting watching restored.

**Checkpoint**: User Stories 1 to 4 work; lifecycle and Repair are covered.

---

## Phase 7: User Story 5 - The workflow writes into its own folder without looping (Priority: P2)

**Goal**: Items the workflow outputs into its own folder start no new run, and an untracked self-trigger is paused by the loop guard with one notification.

**Independent Test**: Quickstart B2 row US5: an in-place rename action gives one run, and a script that creates a random file every run stops after at most 10 runs, shows "Paused: it kept triggering itself", and sends one notification.

### Tests for User Story 5 (write first, see them fail)

- [x] T095 [P] [US5] Write unit tests in `tests/unit/triggers/test_folder_run_outputs.py` showing `on_event` collects `ActionFinished.output` values of kind `file` located directly in the watched folder (not in a subfolder, not elsewhere, not `text`), `after_run` remembers them with the inputs, and items moved out of the folder start no new run (FR-015, US5 scenarios 1 and 3).
- [x] T096 [P] [US5] Write unit tests with a fake clock in `tests/unit/triggers/test_folder_run_loop_guard.py` showing 10 runs within 60 s then an 11th calls `update_fields(enabled=False)`, calls `sync(only=id)`, returns `Skip("loop_guard", ...)`, and sends one notification from `after_run` that returns `False`, runs 61 s apart never trip it, a check that finds nothing new does not count, and `recent_runs` keeps at most 10 times (FR-016, SC-005, data-model `FolderState.recent_runs`).
- [x] T097 [P] [US5] Write a unit test in `tests/unit/triggers/test_failure_notice_loop_guard.py` showing a skipped record with reason `loop_guard` sends a notification with the body "Paused: it kept triggering itself." and other skipped records send nothing (004 contracts/schedules-api.md).

### Implementation for User Story 5

- [x] T098 [US5] Fill `FolderRunHooks.on_event` in `src/bazzite_scheduler/triggers/folder_run.py` to collect in-folder `file` outputs of every `ActionFinished` (FR-015).
- [x] T099 [US5] Make `FolderRunHooks.after_run` in `src/bazzite_scheduler/triggers/folder_run.py` add the collected outputs to the remembered list with the inputs (FR-015).
- [x] T100 [US5] Add the loop guard to `FolderRunHooks.before_start` in `src/bazzite_scheduler/triggers/folder_run.py`: drop run times older than 60 s, and when 10 remain call `update_fields(enabled=False)`, `unit_sync.sync(all, only=id)`, and return `Skip("loop_guard", "Paused: it kept triggering itself.")`, otherwise append the start time to `recent_runs` (FR-016, data-model `FolderState.recent_runs`, run-record reason `loop_guard`).
  The runner appends the timestamp on RunStarted so an overlap refusal does not count.
- [x] T101 [US5] Make `FolderRunHooks.after_run` in `src/bazzite_scheduler/triggers/folder_run.py` send the failure notification for the skipped `loop_guard` record and return `False` (FR-016, research F13).
- [x] T102 [US5] Confirm or add the `loop_guard` body and the rule that other skipped records send nothing in `src/bazzite_scheduler/triggers/failure_notice.py`.

### Bazzite checks for User Story 5

- [ ] T103 [US5] [Bazzite] Write and run `tests/bazzite/test_folder_us5.py` with an action that renames each input in place (one run, renamed file not processed again) and with a script action that creates a new random file in the folder on every run (at most 10 runs, workflow switch off, "Paused: it kept triggering itself" in the run history, one failure notification checked by hand), covering SC-005.

**Checkpoint**: User Stories 1 to 5 work; self-triggering workflows are contained.

---

## Phase 8: User Story 6 - Removable drives and missing folders (Priority: P2)

**Goal**: A missing folder or an unmounted drive starts no run, forgets nothing, and resumes without user action when it comes back.

**Independent Test**: Quickstart B2 row US6: on a USB drive, process two files, unmount, add one file elsewhere, remount, and exactly the one new file is processed with nothing running while the drive was away.

### Tests for User Story 6 (write first, see them fail)

- [x] T104 [P] [US6] Write unit tests with a fake `ismount` and fake clock in `tests/unit/triggers/test_folder_run_unavailable.py` showing a missing folder or an empty mount-point folder ends `Quiet` with "cannot see its folder (<path>)" after polling for the settle time, the state is unchanged and no name is forgotten, a folder that becomes mounted during the wait is used, and an available folder after an absence processes names not in the list once (FR-007, FR-022, FR-023).
- [x] T105 [P] [US6] Write unit tests in `tests/unit/triggers/test_folder_run_unavailable.py` showing a state with `names: null` takes a baseline with no run on the first available check and stores the mount point, and that a drive re-inserted with another device number but the same mount point stays available (research F7, data-model `FolderState.names`, `FolderState.mount_point`).
- [x] T106 [P] [US6] Add a case to `tests/unit/triggers/test_unit_status_folder.py` showing an unavailable folder is never reported as a problem and shows the state `not-available` (research F7).
- [ ] T107 [P] [US6] Write widget tests in `tests/ui/test_folder_header_unavailable.py` showing the state line "Folder not available" with the path and no notification, and a `/run/user/<uid>/doc/` path refused with "Choose a folder in your home folder or on a drive." (FR-022, research F11).

### Implementation for User Story 6

- [x] T108 [US6] Add the availability check and the poll-until-settle behavior for a folder that exists but is not mounted yet to `FolderRunHooks.before_start` in `src/bazzite_scheduler/triggers/folder_run.py`, changing no state while the folder is not available (research F4 step 1, F7).
- [x] T109 [US6] Add the pending-baseline step (store `mount_point`, take current names, no run) to `FolderRunHooks.before_start` in `src/bazzite_scheduler/triggers/folder_run.py` (data-model `FolderState.names`, `FolderState.mount_point`).
- [x] T110 [US6] Make `status` in `src/bazzite_scheduler/triggers/unit_sync.py` skip path problems while the folder is not available (research F7).
- [x] T111 [US6] Show the "Folder not available" state line with the path in `src/bazzite_scheduler/ui/folder_header.py` and refuse a document-portal path with the plain message (FR-022, data-model `Folder.path`).

### Bazzite checks for User Story 6

- [ ] T112 [US6] [Bazzite] [RemovableDrive] Write and run `tests/bazzite/test_folder_us6_drive.py` with `BS_USB_FOLDER` for processing two files, `udisksctl unmount`, a `pause` prompt to add one file from another machine, remount, and expecting no run while out, "Folder not available" in the app, then exactly the new file processed, and `BS schedules sync` with the drive out leaving the path unit not failed (quickstart B1 item 3 and B2 row US6).
- [ ] T113 [US6] [Bazzite] Write and run `tests/bazzite/test_folder_us6_missing.py` deleting the watched folder, expecting "Folder not available", then recreating it with a file and expecting that file processed once.
- [ ] T114 [US6] [Bazzite] [RemovableDrive] Write and run `tests/bazzite/test_folder_us6_outside_home.py` choosing a folder on the removable drive and a folder under `/var/mnt`, and expecting an action that reads each item's content in a headless run to succeed using only the permissions of the spec (FR-029, US6 scenario 4).

**Checkpoint**: User Stories 1 to 6 work; drives and missing folders are covered.

---

## Phase 9: User Story 7 - Imported Folder Actions stay off until reviewed (Priority: P2)

**Goal**: An imported Folder Action creates no units and starts no run until the user reviews and enables it.

**Independent Test**: Quickstart B2 row US7: import a Folder Action file, add files to its folder, and no unit exists and no run starts until review and switch on.

### Tests for User Story 7 (write first, see them fail)

- [x] T115 [P] [US7] Write unit tests in `tests/unit/triggers/test_unit_sync_folder_untrusted.py` showing an untrusted Folder Action never gets units, Repair keeps it off, and a confirmed review leaves the switch off (state Paused) (FR-026).
- [x] T116 [P] [US7] Write a unit test in `tests/unit/triggers/test_unit_sync_folder_untrusted.py` showing `import_bytes` of the Folder Action fixture gives `trust` untrusted and `trigger.enabled` false and calls no `sync_all` (FR-026).
- [x] T117 [P] [US7] Write a unit test in `tests/unit/triggers/test_unit_sync_folder_untrusted.py` showing `review_summary` with `TYPE_RULES` contains the line "Runs when files are added to <path>" (FR-026).
- [ ] T118 [P] [US7] Write widget tests in `tests/ui/test_folder_header_import.py` showing an imported Folder Action whose folder is missing shows the path with "Folder not found", asks for a folder, and keeps the switch insensitive until one is chosen (US7 scenario 3, data-model `Folder.path`).

### Implementation for User Story 7

- [x] T119 [US7] Add the trusted-only condition to the Folder Action desired set in `src/bazzite_scheduler/triggers/unit_sync.py` (research S12, F14).
- [x] T120 [US7] Show "Folder not found" with the path and keep the switch blocked in `src/bazzite_scheduler/ui/folder_header.py` for a folder that does not exist while the switch is off (data-model Folder Action state, row "Needs folder").

### Bazzite checks for User Story 7

- [ ] T121 [US7] [Bazzite] Write and run `tests/bazzite/test_folder_us7.py` importing one Folder Action whose folder exists and one whose folder does not, expecting no `bazzite-scheduler-*` unit and no run until review and switch on, the review showing the folder path, and "Folder not found" blocking the switch for the second.

**Checkpoint**: All seven user stories work independently.

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: Scale, soak, hardware rows, architecture, permissions, security review, and the final report.

- [x] T122 [P] Write and run a unit test in `tests/unit/triggers/test_folder_scale.py` for 50,000 names covering load, scan, diff, and save under 1 s on the development machine (SC-006).
- [ ] T123 [Bazzite] Write and run `tests/bazzite/test_folder_scale.py` timing one check of a folder with 50,000 items on the test machine and recording the number, noting that the Steam Deck target of 5 s is not checked there (SC-006).
- [ ] T124 [Bazzite] [RemovableDrive] Write and run `tests/bazzite/test_folder_soak.py` adding 1,000 items in mixed ways (copy, move, rename, 200-file batches) across 3 reboots and 2 drive unmounts with `pause` prompts, and expecting every item processed exactly once and none while incomplete (SC-003).
- [ ] T125 [Bazzite] Run quickstart B2 row Gaming Mode on a Bazzite deck image (a file added gives a run with trigger "Folder change"), and write "not checked: no Gaming Mode session on dodolab" in the final report when no deck image is available.
- [x] T126 [P] Run `uv run pytest tests/unit/test_architecture.py` and confirm no new module imports `gi` outside `ui/` (and none under `ui/model/`) or starts a process outside `host/bridge.py`.
- [x] T127 [P] Confirm `io.github.dodotechhub.bazzitescheduler.yml` `finish-args` already holds `--filesystem=xdg-config/systemd/user:create`, `--filesystem=home`, `--filesystem=/run/media`, `--filesystem=/var/mnt`, and `--talk-name=org.freedesktop.Flatpak` and that this feature added none (FR-028, FR-029).
- [x] T128 [P] Add the three documented limits (a hidden item added alone starts no check, a fixed mount remounted in a session is seen at the next login, an item replaced by one of the same name is not detected) in plain words to the "Folder Actions" part of the user help in `README.md` (research F1, F7; edge cases of the spec).
- [x] T129 Review `src/bazzite_scheduler/triggers/folder.py`, `src/bazzite_scheduler/triggers/units.py`, and `src/bazzite_scheduler/triggers/folder_run.py` with the vendored security-audit skill in guidance mode, focusing on the folder path in unit files and the state file, and summarize confirmed findings in the pull request (AGENTS.md, Security review).
- [x] T130 Run quickstart part A (`uv run pytest tests/unit/triggers tests/unit/storage && uv run ruff check . && uv run ruff format --check . && uv run mypy`) plus `uv run pytest tests/unit/ui_model` and confirm every row of its table is covered by a passing test.
- [x] T131 Write the completion report stating the highest level reached (builds, tested, run, released) and every quickstart part B row that could not be checked (USB stick, fixed disk, Gaming Mode, Steam Deck timing) (constitution, Development Workflow & Quality Gates).
  Cloud level: tested. The full suite passed with 1,844 tests and 53 skips. Quickstart Part B and GTK widget checks remain open and are listed in [draft PR #22](https://github.com/Dodo-Tech-Hub/bazzite-scheduler/pull/22).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependency; the spike tasks need the Bazzite machine and a USB stick, and their outcome gates Phase 2.
- **Foundational (Phase 2)**: Depends on Setup; blocks every user story.
- **User Stories (Phase 3 to 9)**: All depend on Foundational.
- **Polish (Phase 10)**: Depends on the stories that are wanted.

### User Story Dependencies

- **US1 (P1)**: After Foundational; the MVP.
- **US2 (P1)**: After US1 (replaces US1's fixed wait in `before_start`).
- **US3 (P1)**: After US1 (adds `[Install]` to the service rendered in US1).
- **US4 (P2)**: After US1 (extends `sync` and the header).
- **US5 (P2)**: After US2 (the loop guard sits in the loop that US2 builds).
- **US6 (P2)**: After US2 (availability polling lives in that loop) and US4 (extends `status`).
- **US7 (P2)**: After US1.
- Stories are independent to test, but `folder_run.py`, `unit_sync.py`, and `folder_header.py` are edited by several stories, so build them in order US1 to US7 unless two people merge the same files carefully.

### Within Each User Story

- Tests are written first and must fail before the implementation tasks.
- Rules before hooks, hooks before units and sync, units before UI wiring, Bazzite checks last.

### Parallel Opportunities

- Every foundational test task and fixture task marked [P] can run together.
- All test tasks of one story marked [P] can run together because each is its own file.
- Implementation tasks in one file (`folder.py`, `folder_run.py`, `unit_sync.py`, `units.py`, `folder_header.py`) run one after another.
- Bazzite checks of different stories use different folders under `~/bs-test` but share one machine, so run them one at a time.

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Write unit tests for FolderRunHooks.before_start in tests/unit/triggers/test_folder_run_before_start.py"
Task: "Write unit tests for FolderRunHooks.after_run in tests/unit/triggers/test_folder_run_after_run.py"
Task: "Write golden-file unit tests in tests/unit/triggers/test_folder_units_render.py"
Task: "Write unit tests for turning on a Folder Action in tests/unit/triggers/test_unit_sync_folder_enable.py"
Task: "Write widget tests in tests/ui/test_folder_header.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (the spike decides whether the design holds).
2. Complete Phase 2 (pure rules, store, type rules, harness).
3. Complete Phase 3 (US1) and run quickstart B2 row US1 on Bazzite.
4. Stop and validate before US2; US1 alone can start a run on a half-written file, so US2 follows at once.

### Incremental Delivery

1. Setup and Foundational, then US1 to US3 (all P1) for a usable Folder Action.
2. Add US4 (lifecycle and Repair), US5 (loop guard), US6 (drives), US7 (import) one at a time.
3. Polish: scale, soak, architecture test, permission check, security review, report.

---

## Notes

- Tests must fail before the code exists; run `uv run pytest <file>` to see it.
- Spike units are named `bs-spike-*` so they are never mistaken for owned units, and are removed in the last Phase 1 task.
- `FolderRunHooks` takes optional `clock`, `sleep`, and `ismount` keyword arguments (real defaults) so the loop is tested with a fake clock; the CLI factory calls it with no arguments.
- Report the highest level reached (builds, tested, run, released) and every row that could not be checked.
