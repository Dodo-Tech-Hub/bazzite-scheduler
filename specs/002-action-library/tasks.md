---

description: "Task list for the Action Library feature"
---

# Tasks: Action Library

**Input**: Design documents from `specs/002-action-library/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/actions.md, quickstart.md, and the finished 001 workflow-core tasks (skeleton, engine, registry, runner with `RepeatRun`, `StopRun`, `ctx.run_workflow`, host bridge with `in_app`).

**Tests**: Required by the constitution (Relevant Tests) and spec SC-004, so every action has tests written first that fail before the implementation.

**Organization**: Tasks are grouped by user story; the spec has 5 stories for 23 actions, so actions without a story of their own are placed with the story that shares their code.

## Format: `[ID] [P?] [Story] [Where] Description`

- **[P]**: Can run in parallel (different files, no dependencies).
- **[Story]**: User story the task belongs to (US1 to US5).
- **[Bazzite]**: Must run on the Bazzite test machine with `ssh dodolab@dodolab` (use `distrobox-host-exec` for `flatpak` and `systemctl --user` inside the distrobox).
- **[KDE]**: Needs a Bazzite KDE image machine; the test machine runs the GNOME image.
- A citation such as `data-model.md` `files.copy.if_exists` means `specs/002-action-library/data-model.md` and that action id and setting key; constraints are not repeated in the task.
- A contracts/actions.md row number means the row of that table in `specs/002-action-library/contracts/actions.md`.
- Tests for each action are one file per action (for example `test_files_copy.py`) so test tasks can run in parallel; implementation tasks in the same module are sequential.

## Path Conventions

- Source: `src/bazzite_scheduler/` (`actions/`, `engine/`, `ui/`, `cli/`), tests: `tests/unit/`, `tests/integration/`, `tests/fixtures/workflows/002/`.
- Only `ui/ask.py` and `ui/notifications.py` import `gi`; only `host/bridge.py` starts processes.

## Phase 1: Foundation (002-specific, blocks every story)

**Purpose**: Shared test helpers and the two shared file rules that more than one action uses.

There is no Setup phase: 001 owns the skeleton, tooling, engine, registry, runner, and host bridge, and this list assumes 001 tasks are done.

**CRITICAL**: no user story can start before this phase is done.

- [x] T001 Create `FakeRunContext` (stop flag, recorded logs, recorded `run_host` calls with `in_app`, in-memory variables, `mark_secret`, scripted `ask`, `workflow_name`, `desktop_available`, `pass_number`, `run_input`) and a `HOSTILE_VALUES` list (`;`, `$( )`, backticks, quotes, line breaks, leading dash, spaces) in `tests/unit/actions/conftest.py`
- [x] T002 [P] Write failing tests for the freedesktop trash rules (home trash from `storage.paths.host_data_home()`, same-device choice, `.Trash/$uid` sticky versus `.Trash-$uid` 0700, `O_EXCL` info reservation with `.2` suffixes, percent-encoded `Path=` absolute in home trash and relative in a top-folder trash, `DeletionDate=` format, rename failure removes the info file and raises, never falls back to deletion per FR-010) in `tests/unit/actions/test_trash.py`
- [x] T003 [P] Write failing tests for the "If the name exists" rule and the new-name rule (`keep_both` numbering `stem (2).ext` and folder `name (2)`, `replace` trashes first and fails when the trash is unusable, `skip`, `fail` naming the path, `append`, hidden `.<name>.bs-part-<8 hex>` partial output renamed on success and removed on failure or stop, name not empty, no `/`, no NUL, at most 255 UTF-8 bytes per data-model.md `files.rename` new-name rule, 1 MiB chunk stop check) in `tests/unit/actions/test_clash.py`
- [x] T004 Implement the freedesktop trash spec with the standard library in `src/bazzite_scheduler/actions/trash.py` (A2 in research.md, data-model.md Trash entry, with the `ponytail:` comment for the unwritten `directorysizes` cache)
- [x] T005 Implement the name clash rule, the new-name validator, and chunked partial-output writes in `src/bazzite_scheduler/actions/clash.py` (A3 in research.md, data-model.md Name clash rule and Partial output, with the `ponytail:` comments for the Keep both race and missing reflinks; the validator is placed here because the plan names no other home and Rename, Archive, and New Text File all call it)

**Checkpoint**: Trash and clash rules pass their tests; the story phases can start.

---

## Phase 2: User Story 1 - Back up game saves on a schedule (Priority: P1) MVP

**Goal**: Get Specified Files, Copy Files, Move Files, Create Archive, New Text File, and Display Notification work, so the backup chain of the spec runs from the command line and headless.

Move Files and New Text File share the write machinery of Copy Files and Create Archive, so they are built here; the spec has no story of its own for them.

**Independent Test**: run `us1-backup.json` twice with `--no-interaction` and check one archive then a numbered second archive, 3 files inside, one log line per item, a warning (not a failure) for the notification, and a failed run naming the path when the save folder is gone.

### Tests for User Story 1 (write first, they must fail)

- [x] T006 [P] [US1] Write tests for Get Specified Files (order input then picked, duplicates removed, variables resolved, missing path fails naming it, empty input, touches path read) in `tests/unit/actions/test_files_get_specified.py`
- [x] T007 [P] [US1] Write tests for Copy Files (file and folder copy, modified dates kept, destination created, every `if_exists` choice, copy into itself fails before copying, missing source fails, full disk removes the partial copy, stop within 2 s leaves no `.bs-part-`, links copied as links, Replace leaves the old item restorable from the trash per SC-002) in `tests/unit/actions/test_files_copy.py`
- [x] T008 [P] [US1] Write tests for Move Files (same-device rename, cross-device copy then remove source, source stays on failure, same clash and into-itself cases as Copy Files, Replace restorable per SC-002) in `tests/unit/actions/test_files_move.py`
- [x] T009 [P] [US1] Write tests for Create Archive (`.zip` added once, case ignored, name rule, `first_item_folder` versus `folder`, files and folders with relative paths, duplicate arc names stored under parent folder then ` (2)`, empty input gives no archive plus a warning, missing item removes the partial archive, stop between files and every 1 MiB, every `if_exists` choice) in `tests/unit/actions/test_files_archive.py`
- [x] T010 [P] [US1] Write tests for New Text File (one line per item in UTF-8 with line break, `file` and `url` items as path or address, empty input gives an empty file, `/` in the name fails, `append`, every `if_exists` choice, default `${documents_folder}`) in `tests/unit/actions/test_text_new_file.py`
- [x] T011 [P] [US1] Write tests for Display Notification (stdin JSON with `id` `action-<run-id>-<index>`, `title`, `body`, command `[sys.executable, -m, bazzite_scheduler, notify]` with `in_app=True`, empty title becomes `ctx.workflow_name`, any failure or non-zero status logs a warning and passes input on per FR-015, hostile title and message values stay inside the JSON) in `tests/unit/actions/test_dialogs_notification.py`
- [x] T012 [P] [US1] Write tests for the `Notification` type and `command()` (JSON shape of `id`, `title`, `body`, optional `default_action` and `buttons` per 001 contracts/cli.md `notify`) in `tests/unit/engine/test_notifications.py`
- [x] T013 [P] [US1] Write tests for the hidden `notify` subcommand (exit 0 sent, 2 bad JSON, 3 not sent; absent from `--help`; `ui.notifications` replaced by a fake) in `tests/unit/cli/test_notify_command.py`

### Implementation for User Story 1

- [x] T014 [US1] Implement `Notification` and `command(notification) -> HostCommand` in `src/bazzite_scheduler/engine/notifications.py` unless a 001 task already created it (001 research R22; 002 plan.md does not list this file but 001 plan.md marks it as 002's)
- [x] T015 [US1] Implement the shared `Gio.Application.send_notification` sender (ids, `default_action`, buttons `app.show-run` and `app.stop-run`) in `src/bazzite_scheduler/ui/notifications.py` unless a 001 or 003 task already created it (001 research R22; the only `gi` import of this story)
- [x] T016 [US1] Add the hidden `notify` subcommand (reads one Notification JSON from stdin, lazy-imports `ui.notifications`, exit 0, 2, or 3, hidden from `--help`) in `src/bazzite_scheduler/cli/main.py` unless a 001 task already added it (001 contracts/cli.md Hidden commands says it is built with 002)
- [x] T017 [US1] Implement Get Specified Files (`files.get-specified`) in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 1 and data-model.md `files.get-specified.items`
- [x] T018 [US1] Implement Copy Files (`files.copy`) in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 4 and data-model.md `files.copy.destination`, `files.copy.if_exists`, using `clash.py`
- [x] T019 [US1] Implement Move Files (`files.move`) in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 5 and data-model.md `files.move.destination`, `files.move.if_exists`, using `clash.py`
- [x] T020 [US1] Implement Create Archive (`files.archive`) with `zipfile` in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 8 and data-model.md `files.archive.name`, `files.archive.save_in`, `files.archive.folder`, `files.archive.if_exists` (A4 in research.md)
- [x] T021 [US1] Implement New Text File (`text.new-file`) in `src/bazzite_scheduler/actions/text.py` per contracts/actions.md row 9 and data-model.md `text.new-file.file_name`, `text.new-file.save_in`, `text.new-file.if_exists`
- [x] T022 [US1] Implement Display Notification (`dialogs.notification`) in `src/bazzite_scheduler/actions/dialogs.py` per contracts/actions.md row 16 and data-model.md `dialogs.notification.title`, `dialogs.notification.message`, using `engine/notifications.py` and `ctx.run_host(..., in_app=True)`
- [x] T023 [US1] Insert definitions 1, 4, 5, 8, 9, and 16 at their contract positions in `DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`
- [x] T024 [US1] Add `--filesystem=home`, `--filesystem=/run/media`, and `--filesystem=/var/mnt` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml` (A15 in research.md)

### Validation for User Story 1

- [x] T025 [US1] Create `us1-backup.json` (Get Specified Files, Create Archive named `saves`, Copy Files to `~/Backup`, Display Notification) and `us1-missing.json` in `tests/fixtures/workflows/002/`
- [x] T026 [US1] Write the integration test for quickstart A2 (first run `saves.zip`, second run `saves (2).zip`, first unchanged, 3 files inside, notification warning without failure, missing save folder exits 1 naming the path) in `tests/integration/test_us1_backup.py`
- [x] T027 [P] [US1] Create `stop-copy.json` (2 GB sparse file) and `stop-archive.json` in `tests/fixtures/workflows/002/`
- [x] T028 [US1] Write the integration test for SC-007 (stop after 1 s, exit 4 within 2 s, no `.bs-part-` item left) in `tests/integration/test_stop_long_actions.py`
- [x] T029 [US1] [Bazzite] Build and install the Flatpak and check `flatpak info --show-permissions` lists `home`, `/run/media`, `/var/mnt` and nothing broader (quickstart part B intro)
- [x] T030 [US1] [Bazzite] Run `us1-backup` through `systemd-run --user --wait --collect` with `--trigger Schedule`, confirm no window or prompt, and confirm the notification appears on the desktop, recording whether the app's desktop file was installed (quickstart B1, research A10 verify)
- [x] T031 [US1] [Bazzite] Run the hidden `notify` command inside the Flatpak with a JSON body on stdin and confirm exit 0 and a portal notification (research R22 and A10)

**Checkpoint**: User Story 1 works on its own from the command line and in a systemd-started run.

---

## Phase 3: User Story 2 - Clean up old downloads safely (Priority: P1)

**Goal**: Get Folder Contents, Filter Files, Rename Files, and Move to Trash work, with delete going to the trash by default and every removal restorable.

Rename Files has no story of its own in the spec and is built here with the other organizing actions.

**Independent Test**: run `us2-cleanup.json` on a folder with files 40 and 10 days old and check only the old ones are in the trash with matching `.trashinfo` files, then run again and see an empty list succeed.

### Tests for User Story 2 (write first, they must fail)

- [x] T032 [P] [US2] Write tests for the filter rule parser and matchers (grammar and value-is-rest-of-string, each property and test, `str.casefold`, kind lists and `mimetypes`, decimal KB MB GB, modified days against run start, unparsable rule raises naming the rule) in `tests/unit/actions/test_file_rules.py`
- [x] T033 [P] [US2] Write tests for Get Folder Contents (name order, hidden items, subfolders without following links per FR-012, hidden folders not entered, file input skipped with a warning, missing or unreadable folder fails, empty folder) in `tests/unit/actions/test_files_get_folder_contents.py`
- [x] T034 [P] [US2] Write tests for Filter Files (match all and any, input order kept, vanished item dropped with a warning, no match gives an empty list, definition check blocks an unparsable rule and a rules list shorter than one) in `tests/unit/actions/test_files_filter.py`
- [x] T035 [P] [US2] Write tests for Rename Files (all four modes, stem only and extension kept, Replace text across the extension, case choices, Number in order with start, digits, and position, new-name rule failure naming the item, same name is not a clash, `keep_both`, `skip`, `fail`, no `replace` choice offered) in `tests/unit/actions/test_files_rename.py`
- [x] T036 [P] [US2] Write tests for Move to Trash (default goes to the trash and is restorable per SC-002, already-gone item skipped with a warning, unusable trash fails and keeps the file per FR-010, empty list succeeds, `permanently` deletes and the definition check returns the non-blocking warning "Files will be deleted for good and cannot be restored.", touch changes to delete permanently when `permanently` is true) in `tests/unit/actions/test_files_trash.py`

### Implementation for User Story 2

- [x] T037 [US2] Implement filter rule parsing and matching as pure functions in `src/bazzite_scheduler/actions/file_rules.py` (A12 in research.md, data-model.md Filter rule)
- [x] T038 [US2] Implement Get Folder Contents (`files.get-folder-contents`) in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 2 and data-model.md `files.get-folder-contents.subfolders`, `files.get-folder-contents.hidden`
- [x] T039 [US2] Implement Filter Files (`files.filter`) with its definition `check` in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 3 and data-model.md `files.filter.match`, `files.filter.rules`
- [x] T040 [US2] Implement Rename Files (`files.rename`) with `shown_when` fields in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 6 and data-model.md `files.rename.mode`, `files.rename.text`, `files.rename.add_where`, `files.rename.find`, `files.rename.replace_with`, `files.rename.match_case`, `files.rename.case`, `files.rename.base_name`, `files.rename.start_at`, `files.rename.digits`, `files.rename.number_where`, `files.rename.if_exists`
- [x] T041 [US2] Implement Move to Trash (`files.trash`) with its definition `check` and conditional touch in `src/bazzite_scheduler/actions/files.py` per contracts/actions.md row 7 and data-model.md `files.trash.permanently`, using `trash.py`
- [x] T042 [US2] Insert definitions 2, 3, 6, and 7 at their contract positions in `DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`

### Validation for User Story 2

- [x] T043 [US2] Create `us2-cleanup.json` (Get Specified Files, Get Folder Contents, Filter Files `modified more_than 30`, Move to Trash) in `tests/fixtures/workflows/002/`
- [x] T044 [US2] Write the integration test for quickstart A3 (two 40-day files in `Trash/files` with matching `.trashinfo`, the 10-day file untouched, second run succeeds with an empty list) in `tests/integration/test_us2_cleanup.py`
- [x] T045 [US2] [Bazzite] Run `us2-cleanup` through `systemd-run --user --wait --collect` with `--trigger Schedule` and confirm `gio trash --list` shows the old files with real paths and no window or prompt appeared (quickstart B1, SC-006)
- [ ] T046 [US2] [Bazzite] Check trash on a removable drive or `/var/mnt` disk when one is mounted (item in `<mount>/.Trash-1000/files`, a read-only mount fails and the file stays) and record it as skipped if no such disk exists (quickstart B2) (skipped 2026-12-08: no removable drive or /var/mnt disk)

**Checkpoint**: User Stories 1 and 2 work, and no removal path loses a file.

---

## Phase 4: User Story 3 - Get ready to play and launch a game (Priority: P2)

**Goal**: Ask for Confirmation, Ask for Text, Quit Application, Launch Application, and Open URL work, with the question dialog shown by the hidden `ask` command in editor and headless runs.

Ask for Text and Open URL have no story of their own in the spec and are built here with the dialog and app actions.

**Independent Test**: run the US3 workflow with a scripted answerer and fake bridge: Continue quits the test app and requests the Steam launch, Cancel ends `stopped` with nothing quit, and `--no-interaction` fails with `nobody_can_answer`.

### Tests for User Story 3 (write first, they must fail)

- [x] T047 [P] [US3] Write tests for `Question` and `Answer` JSON round trips and `DialogAnswerer` (argv `[sys.executable, -m, bazzite_scheduler, ask]`, `in_app=True`, Question on stdin, Answer parsed from stdout, `stop` and `deadline` forwarded, exit 3 raises `ActionError` "The question could not be shown on the desktop.") in `tests/unit/engine/test_questions.py`
- [x] T048 [P] [US3] Write tests for the hidden `ask` subcommand (exit 0 answered, 2 bad Question JSON, 3 no display; `ui.ask` replaced by a fake; absent from `--help`) and for `run` passing a `DialogAnswerer` to `start_run` in `tests/unit/cli/test_ask_command.py`
- [x] T049 [P] [US3] Write tests for Ask for Confirmation (Question fields, Continue passes input, Cancel or closed window raises `StopRun("<label> was chosen.")`, `can_ask` false with `use_default` and each `default_answer`, `default_answer` shown only when `if_nobody_can_answer` is `use_default`, opts out of Show when run) in `tests/unit/actions/test_dialogs_confirm.py`
- [x] T050 [P] [US3] Write tests for Ask for Text (default text, `require_answer`, Hide typing calls `ctx.mark_secret` before returning, one text item, input ignored, Cancel raises `StopRun`, definition check warns "Nobody can answer this question when the workflow runs on its own." for `use_default` with empty default and `require_answer` on) in `tests/unit/actions/test_dialogs_ask_text.py`
- [x] T051 [P] [US3] Write tests for Launch Application (exact argv `sh -c 'exec "$@" >/dev/null 2>&1' sh gtk-launch <id> [<path>...]`, Steam game via `gtk-launch steam steam://rungameid/<id>`, paths only when input kind is `file` and `open_files` is on, status 127 names `gtk-launch`, other status gives the app or Steam message, blocking check `^[0-9]{1,10}$` for `steam_app_id` without `${`, `shown_when` fields, hostile values stay single argv entries) in `tests/unit/actions/test_apps_launch.py`
- [x] T052 [P] [US3] Write tests for Quit Application (systemd unit name escaping `\x2d`, unit regex for `gnome`, `flatpak`, `glib`, `kde` prefixes and `@<random>.service`, no match succeeds with "was not running.", `ask` sends SIGTERM and `force` SIGKILL, `is-active` polling until `wait`, still active in `ask` mode fails "The app did not quit.", own app ID is a blocking check and refused at run time, hostile app ID regex-quoted) in `tests/unit/actions/test_apps_quit.py`
- [x] T053 [P] [US3] Write tests for Open URL (only `https`, `http`, `steam` per FR-022, `gio open <url>` with `in_app=True`, input addresses then setting addresses, empty does nothing, `desktop_available` false fails with "No desktop session is open, so the address cannot be opened.", passes input on, hostile URLs stay one argv entry) in `tests/unit/actions/test_internet_open_url.py`

### Implementation for User Story 3

- [x] T054 [US3] Implement `Question`, `Answer`, and `DialogAnswerer` in `src/bazzite_scheduler/engine/questions.py` per data-model.md Question and Answer (A9 in research.md, with `Question.kind`, `Question.require_answer`, `Question.hide_typing`, `Answer.proceed`, `Answer.text`)
- [x] T055 [US3] Implement the question dialog (`Gtk.Application` with `NON_UNIQUE`, one libadwaita window, entry for text with hidden characters and disabled OK while empty when required, Escape and close are Cancel, exit 3 without a display) in `src/bazzite_scheduler/ui/ask.py` (written; GTK is not in this container, so the dialog is checked in T068 to T071)
- [x] T056 [US3] Add the hidden `ask` subcommand (lazy import of `ui.ask`) and pass `DialogAnswerer()` to `start_run` in the `run` handler in `src/bazzite_scheduler/cli/main.py` (001 contracts/cli.md `run` Answers rule)
- [x] T057 [US3] Implement Ask for Confirmation (`dialogs.confirm`) in `src/bazzite_scheduler/actions/dialogs.py` per contracts/actions.md row 17 and data-model.md `dialogs.confirm.message`, `dialogs.confirm.continue_label`, `dialogs.confirm.stop_label`, `dialogs.confirm.default_answer`, with `can_show_when_run=False`
- [x] T058 [US3] Implement Ask for Text (`dialogs.ask-text`) with its definition `check` in `src/bazzite_scheduler/actions/dialogs.py` per contracts/actions.md row 18 and data-model.md `dialogs.ask-text.question`, `dialogs.ask-text.default_answer`, `dialogs.ask-text.require_answer`, `dialogs.ask-text.hide_typing`, with `can_show_when_run=False`
- [x] T059 [US3] Implement Launch Application (`apps.launch`) with its definition `check` in `src/bazzite_scheduler/actions/apps.py` per contracts/actions.md row 13 and data-model.md `apps.launch.launch`, `apps.launch.app`, `apps.launch.open_files`, `apps.launch.steam_app_id` (A7 in research.md)
- [x] T060 [US3] Implement Quit Application (`apps.quit`) with its definition `check` in `src/bazzite_scheduler/actions/apps.py` per contracts/actions.md row 14 and data-model.md `apps.quit.app`, `apps.quit.how`, `apps.quit.wait` (A8 in research.md)
- [x] T061 [US3] Implement Open URL (`internet.open-url`) in `src/bazzite_scheduler/actions/internet.py` per contracts/actions.md row 11 and data-model.md `internet.open-url.addresses` (A6 in research.md)
- [x] T062 [US3] Insert definitions 11, 13, 14, 17, and 18 at their contract positions in `DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`
- [x] T063 [US3] Add `--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, and `--device=dri` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml` unless 003 already added them (research A15)

### Validation for User Story 3

- [x] T064 [US3] Create `us3-game.json` (Ask for Confirmation, Quit Application, Launch Application with a Steam App ID) in `tests/fixtures/workflows/002/`
- [x] T065 [US3] Write the integration test for US3 scenarios 1, 2, 3, and 4 with a scripted answerer and a fake bridge (Continue, Cancel exits 4 `stopped`, not running succeeds, `--no-interaction` exits 1 `nobody_can_answer` with nothing quit) in `tests/integration/test_us3_game.py`
- [x] T066 [US3] [Bazzite] Launch then Quit `org.gnome.Calculator` from a desktop terminal and confirm it opens, an `app-*Calculator*` unit exists, it closes within 10 s, and quitting a non-running app succeeds (quickstart B3, research A7 and A8)
- [ ] T067 [US3] [Bazzite] Check a Steam launch with a non-number App ID exits 3 `not_valid`, an installed game's App ID starts and returns at once, and Open URL opens `steam://` and `https://` while `file:///etc/passwd` fails (quickstart B3)
- [ ] T068 [US3] [Bazzite] Run the US3 workflow from a desktop terminal and check Continue quits the test app, Cancel or closing the window exits 4 `stopped`, and `--no-interaction` exits 1 `nobody_can_answer` (quickstart B4)
- [ ] T069 [US3] [Bazzite] Run Ask for Text with Hide typing, answer `s3cr3t`, and confirm `grep -r s3cr3t` over the app state folder prints nothing (quickstart B4, A14 in research.md)
- [x] T070 [US3] [Bazzite] Start Ask for Confirmation, run `stop <id>` from another terminal, and confirm the dialog closes and the run exits 4 within 10 s (quickstart B4) (passed after fix PR #15)
- [ ] T071 [US3] [Bazzite] Start Ask for Confirmation through `systemd-run --user`, press Continue, and record whether the dialog got focus on GNOME (quickstart B4, research A9 risk)
- [ ] T072 [US3] [KDE] On a Bazzite KDE machine record `command -v gtk-launch` on the host and the Plasma app unit names, and confirm Quit Application matches them (quickstart B5, research A7 and A8 verify)
- [ ] T073 [US3] [KDE] On a Bazzite KDE machine repeat the B3 and B4 checks and record dialog focus and the notification result (quickstart B5)

**Checkpoint**: The question dialog and app actions work in editor and headless runs.

---

## Phase 5: User Story 4 - Run my own script with my data (Priority: P2)

**Goal**: Run Shell Script passes items as stdin or separate arguments with variables only as `BS_VAR_<name>`, and Download URLs and Read Text File feed and consume script data.

Download URLs and Read Text File have no story of their own in the spec and are built here with the script and text pipeline.

**Independent Test**: run `us4-args.json` on `a b.txt` and `x;rm -rf ~.txt` and check the output is exactly the 2 paths and nothing else ran, and run `us4-exit3.json` and see exit 1 with status 3 and the last stderr lines logged.

### Tests for User Story 4 (write first, they must fail)

- [x] T074 [P] [US4] Write tests for Run Shell Script (argv per shell `bash`/`sh`/`zsh` with `$0`, `fish`, `python3`, stdin versus arguments, `BS_VAR_<name>` from `ctx.script_env()`, script text never substituted, `in_app` follows `run_on`, `runs_on_host` always true, stdout lines to items with empty lines dropped, non-zero status fails with the last 20 stderr lines logged, missing shell names itself via `ProgramNotFound`, blocking check above 100 000 bytes per data-model.md `utilities.shell-script.script`, `sample_script(shell, pass_input)`, `available_shells(in_app)` argv, hostile item values) in `tests/unit/actions/test_shell.py`
- [x] T075 [P] [US4] Write tests for Download URLs with `http.client` mocked (https only, redirect to non-https refused, at most 10 redirects, status other than 200 names address and status, name from Content-Disposition or last segment reduced to a base name with `download` fallback, `ssl.create_default_context()` used, stop closes the socket and removes the partial file, progress line every 10 MB, only the generic `User-Agent`, every `if_exists` choice) in `tests/unit/actions/test_internet_download.py`
- [x] T076 [P] [US4] Write tests for Read Text File (`lines` and `file` output, trailing break gives no empty item, not UTF-8 fails, over 10 000 000 bytes fails before reading, folder fails, messages per contracts/actions.md Errors) in `tests/unit/actions/test_text_read_file.py`

### Implementation for User Story 4

- [x] T077 [US4] Implement Run Shell Script (`utilities.shell-script`), `available_shells()`, and `sample_script()` with its definition `check` in `src/bazzite_scheduler/actions/shell.py` per contracts/actions.md row 15 and data-model.md `utilities.shell-script.shell`, `utilities.shell-script.pass_input`, `utilities.shell-script.run_on`, `utilities.shell-script.script` (A11 in research.md, with the `ponytail:` comment for the 100 000 byte limit)
- [x] T078 [US4] Implement Download URLs (`internet.download`) in `src/bazzite_scheduler/actions/internet.py` per contracts/actions.md row 12 and data-model.md `internet.download.save_in`, `internet.download.if_exists` (A5 in research.md, with the `ponytail:` comment for missing proxy support)
- [x] T079 [US4] Implement Read Text File (`text.read-file`) in `src/bazzite_scheduler/actions/text.py` per contracts/actions.md row 10 and data-model.md `text.read-file.output`
- [x] T080 [US4] Insert definitions 10, 12, and 15 at their contract positions in `DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`
- [x] T081 [US4] Add `--share=network` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml` (A15 in research.md)

### Validation for User Story 4

- [x] T082 [US4] Create `us4-args.json` and `us4-exit3.json` in `tests/fixtures/workflows/002/`
- [x] T083 [US4] Write the integration test for quickstart A4 (exact 2 paths on stdout, nothing else runs, exit 3 script exits 1 with status 3 and the stderr tail logged) in `tests/integration/test_us4_script.py`
- [x] T084 [US4] [Bazzite] Download `https://example.com/` into `~/bs-test/dl`, confirm `http://example.com/` fails with "Only https:// addresses can be downloaded", and check `ssl.get_default_verify_paths()` inside the Flatpak points to an existing CA path (quickstart B2, research A5 verify)
- [x] T085 [US4] [Bazzite] Run a `run_on` app script printing `$BASH_VERSION` and confirm the runtime's bash, and check `available_shells` gives `bash sh fish python3` on the host and `bash sh python3` in the app (quickstart B2)

**Checkpoint**: Scripts get values only as arguments, stdin, or `BS_VAR_` variables.

---

## Phase 6: User Story 5 - Repeat, reuse, and remember values (Priority: P3)

**Goal**: Pause, Loop, Run Workflow, Set Value of Variable, and Get Value of Variable work on 001's `RepeatRun`, `StopRun`, and `ctx.run_workflow`.

Loop in Ask mode needs the question dialog of User Story 3.

**Independent Test**: run `us5-variables.json` and check the output equals the original list with `[Rename child 1]` lines under action 3, `us5-loop3.json` shows `Pass 2` and `Pass 3`, self and cycle fixtures fail before any nested action, and a 10 minute Pause stops within 1 s.

### Tests for User Story 5 (write first, they must fail)

- [x] T086 [P] [US5] Write tests for Pause (unit conversion, 0 goes on at once, stop ends the wait within 1 s, passes input on, definition check warns "The run will time out before this pause ends." when longer than `workflow.timeout_seconds`, wait minimum per data-model.md `flow.pause.wait`) in `tests/unit/actions/test_flow_pause.py`
- [x] T087 [P] [US5] Write tests for Loop (`times` mode raises `RepeatRun` while `pass_number < times`, `results` versus `original` using `ctx.run_input`, times below 1 warns "Times is less than 1, so the actions run once." and runs once, second Loop is a blocking check, `ask` mode asks "Run the actions above again?", Stop answer passes input on instead of `StopRun`, `needs_person_when` set only for `ask`, `can_ask` false uses `default_answer`) in `tests/unit/actions/test_flow_loop.py`
- [x] T088 [P] [US5] Write tests for Run Workflow (calls `ctx.run_workflow`, `all` versus `each` joined in order, mixed kinds fail "The workflow gave different kinds of items.", `output` `results` versus `input`, own id is a blocking check, error messages for cycle, depth over 5, missing, and untrusted passed through from `ActionError`) in `tests/unit/actions/test_flow_run_workflow.py`
- [x] T089 [P] [US5] Write tests for Set Value of Variable (stores the whole `ItemList` with `ctx.set_variable`, empty input stores an empty value, passes input on) in `tests/unit/actions/test_variables_set.py`
- [x] T090 [P] [US5] Write tests for Get Value of Variable (stored items with kinds, empty variable fails naming it, `add_to_input` appends and applies the 001 kind rules, mixed kinds fail naming both) in `tests/unit/actions/test_variables_get.py`

### Implementation for User Story 5

- [x] T091 [US5] Implement Pause (`flow.pause`) with its definition `check` in `src/bazzite_scheduler/actions/flow.py` per contracts/actions.md row 19 and data-model.md `flow.pause.wait`, `flow.pause.unit`
- [x] T092 [US5] Implement Loop (`flow.loop`) with `needs_person_when`, `shown_when` fields, and its definition `check` in `src/bazzite_scheduler/actions/flow.py` per contracts/actions.md row 20 and data-model.md `flow.loop.repeat`, `flow.loop.times`, `flow.loop.next_input`, `flow.loop.default_answer` (A13 in research.md)
- [x] T093 [US5] Implement Run Workflow (`flow.run-workflow`) with its definition `check` in `src/bazzite_scheduler/actions/flow.py` per contracts/actions.md row 21 and data-model.md `flow.run-workflow.workflow`, `flow.run-workflow.give_items`, `flow.run-workflow.output` (A13 in research.md)
- [x] T094 [US5] Implement Set Value of Variable (`variables.set`) in `src/bazzite_scheduler/actions/variables.py` per contracts/actions.md row 22 and data-model.md `variables.set.variable`
- [x] T095 [US5] Implement Get Value of Variable (`variables.get`) in `src/bazzite_scheduler/actions/variables.py` per contracts/actions.md row 23 and data-model.md `variables.get.variable`, `variables.get.add_to_input`
- [x] T096 [US5] Insert definitions 19 to 23 at their contract positions in `DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`

### Validation for User Story 5

- [x] T097 [US5] Create `us5-variables.json`, `us5-child.json`, `us5-loop3.json`, `us5-self.json`, `us5-cycle-a.json`, `us5-cycle-b.json`, and `us5-pause.json` in `tests/fixtures/workflows/002/`
- [x] T098 [US5] Write the integration test for quickstart A5 (variables and nested log lines, `Pass 2` and `Pass 3`, self call exits 3 `not_valid`, cycle exits 1 "This workflow calls itself.", Pause 10 minutes stopped with `stop <id>` exits 4 within 1 s) in `tests/integration/test_us5_flow.py`
- [ ] T099 [US5] [Bazzite] Run a Loop in Ask mode from a desktop terminal on Bazzite and check Continue repeats, Stop passes the input on, and a child workflow with a dialog action asks through `ask` (spec 20 and 21, research A9 and A13)

**Checkpoint**: All 23 actions are registered and work.

---

## Phase 7: Polish and Cross-Cutting Concerns

**Purpose**: Whole-library checks and the final gates, run after every story phase.

- [x] T100 Write the library completeness test (exactly 23 definitions plus 001's hidden test actions, category strings and order, every description part present per SC-005, ids, kinds, flags, setting keys, types, defaults, `shown_when`, touches, and `input_touch` equal to the tables in contracts/actions.md, `can_show_when_run` false only for rows 17 and 18) in `tests/unit/actions/test_library.py`
- [x] T101 Write the hostile-value test (SC-003) that feeds `HOSTILE_VALUES` through every host and in-app command (Open URL, Launch, Quit, Run Shell Script, `available_shells`, Display Notification, `ask`) and asserts the exact `argv` entries in `tests/unit/actions/test_hostile_values.py`
- [x] T102 Write the restorable-removal test (SC-002) covering Move to Trash and every `replace` path of Copy, Move, Archive, New Text File, and Download in `tests/unit/actions/test_restorable_removal.py`
- [x] T103 Run the 001 architecture test and confirm no `gi` import outside `ui`, `ui` imported only lazily from `cli.main`, and no `subprocess` outside `host/bridge.py`, fixing any 002 import it reports, in `tests/unit/test_architecture.py`
- [x] T104 Search `src/bazzite_scheduler/` for `ponytail:` comments and confirm one exists for each shortcut named in research.md (A2, A3, A5, A11) and that none is missing a limit and upgrade path
- [x] T105 Review the download, shell script, trash, and hidden `ask` and `notify` code in guidance mode with `.claude/skills/security-audit/` and summarize confirmed findings for the PR (AGENTS.md Security review)
- [x] T106 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` and fix every report
- [ ] T107 Run quickstart part A (A1 to A6) in the Bazzite distrobox and record the level reached as tested
- [ ] T108 [Bazzite] Run quickstart part B (B1 to B4, plus B5 on a KDE machine) and report the level reached per section, every verify result, and the image used

**Checkpoint**: All gates pass and the levels reached are reported.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Foundation (Phase 1)**: No dependencies besides finished 001 tasks; blocks all stories.
- **User Story 1 (Phase 2)**: Needs Foundation; its implementation tasks in `files.py` are sequential (T017 to T020).
- **User Story 2 (Phase 3)**: Needs Foundation; its `files.py` tasks come after the User Story 1 `files.py` tasks, so run the two phases in order or one developer does both.
- **User Story 3 (Phase 4)**: Needs Foundation; independent of User Stories 1 and 2 except for `dialogs.py` (shared with T022) and `cli/main.py` (shared with T016).
- **User Story 4 (Phase 5)**: Needs Foundation; `internet.py` follows T061 and `text.py` follows T021.
- **User Story 5 (Phase 6)**: Needs Foundation; Loop Ask mode needs T054 and T056 from User Story 3.
- **Polish (Phase 7)**: Needs every story phase.

### Within Each Story

- Tests first and failing, then implementation, then registration, then fixtures and integration tests, then `[Bazzite]` and `[KDE]` checks.
- T005 needs T004; every writing action needs T005.
- Registration tasks (T023, T042, T062, T080, T096) edit the same file, so they are never parallel with each other.
- Manifest tasks (T024, T063, T081) edit the same file, so they are never parallel with each other.
- `[Bazzite]` tasks need the Flatpak built from the finished code of their story.

## Parallel Examples

```bash
# Foundation tests together:
Task: "T002 trash tests in tests/unit/actions/test_trash.py"
Task: "T003 clash tests in tests/unit/actions/test_clash.py"

# User Story 1 tests together:
Task: "T006 Get Specified Files tests in tests/unit/actions/test_files_get_specified.py"
Task: "T007 Copy Files tests in tests/unit/actions/test_files_copy.py"
Task: "T009 Create Archive tests in tests/unit/actions/test_files_archive.py"
Task: "T011 Display Notification tests in tests/unit/actions/test_dialogs_notification.py"

# User Story 3 tests together:
Task: "T047 Question and DialogAnswerer tests in tests/unit/engine/test_questions.py"
Task: "T051 Launch Application tests in tests/unit/actions/test_apps_launch.py"
Task: "T052 Quit Application tests in tests/unit/actions/test_apps_quit.py"
Task: "T053 Open URL tests in tests/unit/actions/test_internet_open_url.py"
```

After Foundation, one developer can take User Story 3 (new files `questions.py`, `ask.py`, `apps.py`) while another takes User Stories 1 and 2 (`files.py`, `text.py`, `trash.py` users).

## Implementation Strategy

### MVP First (User Stories 1 and 2)

1. Complete Phase 1 Foundation.
2. Complete Phase 2 (backup) and Phase 3 (cleanup), both P1 and both file-only.
3. Stop and validate with quickstart A2, A3, and B1, which proves headless runs, name clashes, and restorable trash.

### Incremental Delivery

1. Add User Story 3 (apps and dialogs), validate with quickstart B3 and B4.
2. Add User Story 4 (shell and download), validate with quickstart A4 and B2.
3. Add User Story 5 (flow and variables), validate with quickstart A5.
4. Finish with Phase 7 and report the level reached (builds, tested, run) as the constitution requires.

## Notes

- 001 tasks that may already cover T014, T015, and T016: check the 001 task list first and mark these done instead of duplicating them.
- Every deliberate shortcut carries a `ponytail:` comment naming its limit and upgrade path.
- Each KDE-only item (gtk-launch, Plasma unit names, dialog focus) needs a KDE machine; report it as not run when none is available.
