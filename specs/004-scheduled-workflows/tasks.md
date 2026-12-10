---

description: "Task list for feature 004-scheduled-workflows"
---

# Tasks: Scheduled Workflows

**Input**: Design documents from `/specs/004-scheduled-workflows/`

**Prerequisites**: plan.md, spec.md, research.md (S1 to S17), data-model.md, contracts/ (units.md, cli.md, schedules-api.md, trigger.schema.json), quickstart.md.
Foundation: `specs/001-workflow-core/` (plan, research R1 to R26, data-model, contracts).
R19 to R26 are final and override older text in 004's plan: one `TriggerHooks` protocol, one `triggers.sync_all`, owned-file marker (R24), one notification path (R22), sync at app start (R26).

**Assumption**: features 001, 002, and 003 are complete before the first task here.
The 001 package, the workflow store, the host bridge, the runner with `TriggerHooks`, the empty `triggers/__init__.py` plug-in points, the CLI, and 003's editor window with `ui/types.py` already exist and pass their own tests.

**Tests**: Required (constitution, Relevant Tests).
Unit tests come before the code they cover and MUST fail first.
Unit tests use fakes at the host-bridge and file boundaries and never call real systemd.
Integration tests that need the Bazzite test machine carry `[Bazzite]`.
Checks that need a Steam Gaming Mode session carry `[GamingMode]`.

**Organization**: Tasks are grouped by user story.
Each story phase is independently testable once Phase 2 is done.

## Format: `[ID] [P?] [Story?] [Tag?] Description with file path`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[US1] to [US7]**: the user story of `spec.md` (story phases only)
- **[Bazzite]**: needs the Bazzite test machine (`ssh dodolab@dodolab`, `AGENTS.md`), real systemd, or the built Flatpak
- **[GamingMode]**: needs a Bazzite image with a Gaming Mode session, which the current test machine does not have
- Citation names for `data-model.md`: `Schedule` is the entity "Schedule (`trigger.schedule`)", `TriggerSettings` is "Trigger settings (`trigger`)", `ScheduleState` is "Schedule state (runner bookkeeping)", `RunRecordReasons` is the table "Run record reasons".
  A citation like `Schedule.interval` means that definition is the canonical constraint and the task adds nothing to it.

## Path Conventions

Single project, src layout (001 plan).
Engine code in `src/bazzite_scheduler/triggers/` and `src/bazzite_scheduler/storage/` imports no `gi`.
UI code in `src/bazzite_scheduler/ui/` (the only package that imports `gi`), pure view-models in `src/bazzite_scheduler/ui/model/`.
Unit tests in `tests/unit/`, widget tests in `tests/ui/` (`@pytest.mark.ui`), Bazzite integration tests in `tests/bazzite/` (`@pytest.mark.bazzite`), other integration tests in `tests/integration/`, fixtures in `tests/fixtures/`.

<!--
  Task IDs below are numbered once, in execution order, after the list is final.
-->

## Phase 1: Setup and Spike (Shared Infrastructure)

**Purpose**: Prove the riskiest systemd assumption before building on it, capture real systemd output as fixtures, and prepare test scaffolding.

**Spike rule**: if the first spike task fails, STOP.
Research S10 (systemd fires one extra start right after a long run) is the base of "If still running", FR-018, and FR-021.
Revisit research S10, `contracts/schedules-api.md` hooks, and the spec with the owner before any later task.

- [x] T001 [Bazzite] Spike S10 (quickstart B1.1 and B1.2): on the test machine write throwaway units `bs-spike-s10.timer` (`OnCalendar=*-*-* *:*:00`, `AccuracySec=1s`) and `bs-spike-s10.service` (`Type=exec`, `ExecStart=/usr/bin/flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <spike-workflow-id> --trigger Schedule`) in `~/.config/systemd/user/`, with a trusted Manual workflow whose one Run Test Command action runs `sleep 150`, enable the timer, watch 8 minutes with `journalctl --user -u bs-spike-s10.service` and the run records, and record in the "Spike results" section of `specs/004-scheduled-workflows/tasks.md` whether exactly one extra start happens right after each run ends and none at the elapses during the run.
- [x] T002 [Bazzite] Spike S8 (quickstart B1.3): with the throwaway timer set to `Persistent=true`, run `systemctl --user disable --now bs-spike-s10.timer`, wait past two elapses, run `systemctl --user stop` then `systemctl --user clean --what=state bs-spike-s10.timer`, then `enable --now`, and record in "Spike results" whether a run starts at once (expected: no).
- [ ] T003 [Bazzite] Spike S3 (quickstart B1.4): during a throwaway run read `systemctl --user show bs-spike-s10.service -p ActiveState`, then run `systemctl --user stop bs-spike-s10.service`, and record in "Spike results" whether the state stays `active` for the whole run and whether the run record ends `stopped`.
- [x] T004 [Bazzite] Spike S5 (quickstart B1.5): add a second throwaway Once timer (`OnCalendar` two minutes ahead), and after it fires record in "Spike results" the `next` value from `systemctl --user list-timers --all --output=json` for the elapsed timer.
- [x] T005 [Bazzite] Spike S5 random delay: add `RandomizedDelaySec=2min` to a throwaway calendar timer and record in "Spike results" whether `next` in `list-timers --output=json` already includes the random offset.
- [x] T006 [Bazzite] Capture `list-timers --all --output=json` and `show --timestamp=unix -p Id,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,Result` output of the throwaway units into `tests/fixtures/systemd/list_timers.json` and `tests/fixtures/systemd/show_timer.txt`.
- [x] T007 [Bazzite] Remove every throwaway `bs-spike-*` unit and symlink from `~/.config/systemd/user/` on the test machine (`disable --now`, delete, `daemon-reload`) and confirm `ls ~/.config/systemd/user/` shows no `bs-spike-*` file.
- [x] T008 [P] [Bazzite] Capture read-only `LC_ALL=C systemd-analyze calendar` output (valid with `--iterations=3`, never-runs `*-02-30 08:00`, invalid with Hint line, host in UTC with `TZ=UTC`, and one with `--base-time=@<epoch>`) into `tests/fixtures/systemd/analyze_valid.txt`, `analyze_never.txt`, `analyze_invalid.txt`, `analyze_utc.txt`, and `analyze_base_time.txt`.
- [x] T009 [P] Add `--filesystem=xdg-config/systemd/user:create` to `finish-args` in `io.github.dodotechhub.bazzitescheduler.yml` (FR-047, no other permission).
- [x] T010 [P] Register the pytest markers `bazzite` and `gamingmode` in `pyproject.toml`, skipped unless `BAZZITE_TESTS=1` is set, so unit runs on macOS stay green.
- [x] T011 [P] Add the fake host bridge (scripted `HostResult` per argv, records every `HostCommand`) and a fake clock in `tests/unit/triggers/fakes.py`.
- [x] T012 [P] Add fixtures for a temp unit folder, a temp state folder, and a patched `systemd_user_unit_dir()` in `tests/unit/triggers/conftest.py`.
- [x] T013 [P] Add a valid Scheduled workflow fixture (daily 08:00, trusted) in `tests/fixtures/workflows/v1/scheduled_daily.json`.
- [x] T014 [P] Add a Scheduled workflow fixture with `trigger: {}` in `tests/fixtures/workflows/v1/scheduled_empty_trigger.json`.
- [x] T015 (superseded by 007 under A17; no 004 fixture) [P] Add a skipped run record fixture with reason `on_battery` in `tests/fixtures/runs/v1/skipped_on_battery.json`.
- [x] T016 (done by 007 under A17) [P] Add fake `/sys/class/power_supply` trees (desktop with none, laptop on AC, laptop discharging, handheld on battery with a gamepad battery of `scope=Device` charging) under `tests/fixtures/power_supply/`.

### Spike results

Fill in by the spike tasks above.
Do not start Phase 2 until the first entry says "S10 holds".

- S10 holds on Bazzite GNOME 45.20261205, systemd 262.2 (2026-12-09). During eight minutes the service started at 16:45:00.864, 16:47:31.367, 16:50:01.736, and 16:52:32.063 +07. The first three workflow records ended successfully at 16:47:31.296, 16:50:01.664, and 16:52:32.002. Each completion was followed by exactly one start within 61–72 ms. No minute tick started a second service during a run.
- Open design issue for T081 and T087 (FR-018, FR-021): a one-minute calendar always has a tick inside the two-minute grace window. If the 12:00 run ends at 12:02:30, the current S10 decision order labels an immediate restart on time before it checks overlap. T001 tests whether systemd restarts the service; it cannot prove the runner classifies that restart correctly.
- Acceptance for the overlap classifier: with the above timeline, Skip records one already_running result and Queue starts one follow-up run. After the pending occurrence is consumed, an ordinary later tick with no active run starts normally in either mode. Exercise both histories with a fake clock and verify the Skip case on the installed Flatpak.
- S8: The previous Bazzite session cleared persistent state and resumed the timer. The run count remained one after three seconds, and the next elapse was on the following cadence.
- S3: The previous probe confirmed `ActiveState=active`. Its stop probe left the record unfinished. T003 remains open.
- S5: The elapsed Once timer reported `next=null` and a recorded last trigger.
- S5: The randomized timer reported a next trigger at 17:00:09.949644 +07 for an hourly calendar with a two-minute random delay. The reported time included the offset. Both outputs are saved under `tests/fixtures/systemd/`, and a later filesystem check found no remaining `bs-spike-*` paths.

**Checkpoint**: S10 holds, fixtures captured, throwaway units removed, scaffolding in place.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Engine plumbing every story needs: the Schedule model, the kind to calendar mapping, owned unit files, systemd calls and parsers, unit rendering, run state storage, and `sync`.

**CRITICAL**: No user story work can begin until this phase is complete.

### Tests for Foundation (write first, they MUST fail)

- [x] T017 [P] Test `Schedule` parsing from a `trigger` dict, `default_schedule()` equal to the default of data-model.md, and round trip, with unused fields absent, in `tests/unit/triggers/test_schedule_model.py`.
- [x] T018 [P] Test `check()` messages for weekly with no day ("Pick at least one day."), Once in the past ("Pick a time in the future."), interval not allowed for the kind, delay outside 0 to 60, bad expression characters, and an unused field present, in `tests/unit/triggers/test_schedule_check.py`.
- [x] T019 [P] Test `calendar_expression()` for every kind of research S2 (once, every 15 minutes, every 6 hours, daily, weekly Mon and Fri, monthly day 31, monthly last day, advanced normalized form, after_boot and at_login give `None`) in `tests/unit/triggers/test_calendar_expression.py`.
- [x] T020 [P] Write golden unit files for every kind (service for all, timer for each calendar kind, `after_boot` timer, `at_login` service with `[Install]`, catch-up on and off, random delay set and none) in `tests/fixtures/units/`.
- [x] T021 [P] Test unit rendering against the golden files, and that a name with `%`, `\`, a newline, and quotes gives a safe `Description=`, a non-UUID id raises `ValueError`, and `delay_minutes` 0 renders `OnBootSec=1s`, in `tests/unit/triggers/test_units_render.py`.
- [x] T022 [P] Test `is_owned_name` and `unit_names` per kind in `tests/unit/triggers/test_unit_names.py`.
- [x] T023 [P] Test `storage/unit_files.py` never lists as owned: an owned name without marker, a marker whose id differs from the name, a symlink, and a user's `bazzite-scheduler-backup.service`, in `tests/unit/storage/test_unit_files.py`.
- [x] T024 [P] Test the `systemd-analyze calendar` parser on the captured fixtures (valid, never, invalid with Hint, UTC host, base-time) in `tests/unit/triggers/test_systemd_parsers_analyze.py`.
- [x] T025 [P] Test the `list-timers --output=json`, `show --timestamp=unix`, and `is-enabled` parsers on the captured fixtures in `tests/unit/triggers/test_systemd_parsers_state.py`.
- [x] T026 [P] Test every host command shape of `contracts/units.md` (separate argv entries, `LC_ALL=C` for analyze, 10 s timeout, `SystemdError` with the last stderr line on non-zero exit) with the fake bridge in `tests/unit/triggers/test_systemd_calls.py`.
- [x] T027 [P] Test `storage/schedule_state.py` read, write (mode 0600, atomic), missing file as empty, and delete in `tests/unit/storage/test_schedule_state.py`.
- [x] T028 [P] Test `sync` writes new units, enables the timer, reloads once, and is idempotent (a second `sync` on an unchanged temp folder makes zero writes and zero host calls other than the read-only ones) in `tests/unit/triggers/test_unit_sync_apply.py`.
- [x] T029 [P] Test `sync` for rename (description only changes, unit names stay), save with a changed time (rewrite and state reset), and Advanced (unit gets the normalized form from `analyze_calendar`) in `tests/unit/triggers/test_unit_sync_edit.py`.
- [x] T030 [P] Test `sync` for pause (disable, files kept), resume (`stop` then `clean --what=state` before `enable --now`), and `at_login` enable and disable without a timer, in `tests/unit/triggers/test_unit_sync_pause.py`.
- [x] T031 [P] Test `sync` removal cases: delete workflow, type changed away from Scheduled, untrusted workflow gets no units, orphan unit file, dangling owned symlink, and not-owned file left alone and reported, and that the schedule state file is deleted with the workflow, in `tests/unit/triggers/test_unit_sync_remove.py`.
- [x] T032 [P] Test `status` problem codes (`service_missing`, `timer_missing`, `unit_out_of_date`, `enabled_mismatch`, `timer_not_active`, `not_owned`), orphan listing, and at most 3 host calls for 50 workflows, in `tests/unit/triggers/test_unit_sync_status.py`.
- [x] T033 [P] Test `remove_all` removes every owned unit and symlink, sets `enabled` false only through `WorkflowStore.update_fields`, and keeps workflow files, in `tests/unit/triggers/test_unit_sync_remove_all.py`.
- [x] T034 (battery portion done by 007 under A17) [P] Test that the v1 Manual and Scheduled fixtures validate and load, that `scheduled_empty_trigger.json` loads with issue `missing_schedule`, and that the `on_battery` run record fixture validates, in `tests/unit/triggers/test_fixtures_v1.py`.

### Implementation for Foundation

- [x] T035 Implement `Schedule`, `ScheduleKind`, `Weekday`, `default_schedule()`, and parse and serialize helpers in `src/bazzite_scheduler/triggers/schedule.py`, citing data-model.md `Schedule.kind`, `Schedule.date`, `Schedule.time`, `Schedule.interval`, `Schedule.weekdays`, `Schedule.day_of_month`, `Schedule.delay_minutes`, `Schedule.expression`, `Schedule.catch_up`, `Schedule.random_delay_minutes`, `Schedule.if_running`, `Schedule.only_on_ac_power`, and `TriggerSettings.schedule`.
- [x] T036 Implement `check(schedule, now)` returning the plain messages of the spec in `src/bazzite_scheduler/triggers/schedule.py`, citing data-model.md `Schedule.interval`, `Schedule.weekdays`, `Schedule.date`, `Schedule.delay_minutes`, `Schedule.random_delay_minutes`, and `Schedule.expression` (character pattern only, no host call).
- [x] T037 Implement `calendar_expression(schedule)` as one lookup table per kind (research S2) in `src/bazzite_scheduler/triggers/schedule.py`.
- [x] T038 [P] Implement `storage/unit_files.py` (list, read, write atomic 0600, delete owned unit files and owned symlinks in `timers.target.wants/`, `paths.target.wants/`, `default.target.wants/`, using 001 `owned_files.owner_of` and `systemd_user_unit_dir()`, never following a link) in `src/bazzite_scheduler/storage/unit_files.py`.
- [x] T039 [P] Implement `storage/schedule_state.py` (`last_start`, `last_end`, `boot_id`, mode 0600, atomic write, delete) in `src/bazzite_scheduler/storage/schedule_state.py`, citing data-model.md `ScheduleState.last_start`, `ScheduleState.last_end`, and `ScheduleState.boot_id`.
- [x] T040 Implement `unit_names`, `is_owned_name`, and the pure `render(workflow, normalized_calendar)` (service, calendar timer, `after_boot` timer, `at_login` service, safe `Description=`, `Persistent=` from `catch_up`, `RandomizedDelaySec=` from `random_delay_minutes`, `OnBootSec=` from `delay_minutes`) in `src/bazzite_scheduler/triggers/units.py`, citing data-model.md `Schedule.catch_up`, `Schedule.random_delay_minutes`, and `Schedule.delay_minutes`.
- [x] T041 [P] Implement the pure parsers (`analyze_calendar` output, `list-timers` JSON, `show`, `is-enabled`) and `CalendarResult` and `TimerInfo` in `src/bazzite_scheduler/triggers/systemd.py`.
- [x] T042 Implement the host wrappers (`analyze_calendar`, `list_timers`, `show`, `is_enabled`, `daemon_reload`, `enable`, `disable`, `reset_timer_state`, `stop_service`) and `SystemdError` over `host.bridge.run` in `src/bazzite_scheduler/triggers/systemd.py`.
- [x] T043 Implement `sync(workflows, only)` (desired set from trusted valid Scheduled workflows, apply order of `contracts/units.md`, one `daemon-reload`, state reset on resume and on changed timer content, deletion of the schedule state file for gone workflows) in `src/bazzite_scheduler/triggers/unit_sync.py`, citing data-model.md `TriggerSettings.enabled`.
- [x] T044 Implement `status(workflows)` and `WorkflowStatus` (one `list-timers`, one `is-enabled`, one `show` call in total) in `src/bazzite_scheduler/triggers/unit_sync.py`.
- [x] T045 Implement `remove_all(store)` in `src/bazzite_scheduler/triggers/unit_sync.py`.
- [x] T046 Register `unit_sync.sync` in `triggers.sync_all` in `src/bazzite_scheduler/triggers/__init__.py`.

**Checkpoint**: `uv run pytest tests/unit/triggers tests/unit/storage` is green.
Foundation ready, user stories can begin.

---

## Phase 3: User Story 1 - Run a workflow every day at a set time, even with the app closed (Priority: P1) MVP

**Goal**: A daily schedule is saved from the editor, units appear on the host, the app can be closed, the timer starts the headless runner, and a run record with trigger "Schedule" is written; the list shows last result and next run.

**Independent Test**: Create a daily schedule two minutes ahead, close the app, wait, reopen: a new run record with trigger "Schedule" exists and the list shows the result and the next run tomorrow.

### Tests for User Story 1 (write first, they MUST fail)

- [x] T047 [P] [US1] Test base `before_start` decisions (not Scheduled or switch off gives `Quiet` with the cli.md message, active daily gives `RUN`, `last_start` written) and `after_run` (writes `last_end`, returns `False`) with fake clock and state in `tests/unit/triggers/test_schedule_run_base.py`.
- [x] T048 [P] [US1] Test that `run <id> --trigger Schedule` exits 0 with the quiet message for a paused schedule and writes a record with trigger `Schedule` for an active one, in `tests/integration/test_cli_schedule_run.py`.
- [x] T049 [P] [US1] Test the schedule form draft (default daily 08:00, set time, valid draft is returned for save, next-run line from a `TimerInfo`) in `tests/unit/ui_model/test_schedule_form_daily.py`.
- [x] T050 [P] [US1] Test the status text builder (Active shows "Next run: tomorrow at 08:00", last run time and result from the newest run record, one `status` call per refresh) in `tests/unit/ui_model/test_schedule_status.py`.
- [x] T051 [P] [US1] Test the `SCHEDULED` `TypeSupport` entry (tile texts, header factory present, `row_status` text) in `tests/unit/ui_model/test_scheduled_type_support.py`.
- [ ] T052 [P] [US1] [Bazzite] Test the schedule header widget for a daily schedule (switch, kind dropdown, time field, summary, next run label, accessible names) with broadway in `tests/ui/test_schedule_header.py`.
- [ ] T053 [P] [US1] [Bazzite] Test end to end that `sync_all` for a daily workflow creates owned units on the host, `list-timers` shows the timer, and a due run writes a record with trigger `Schedule` with the app closed, in `tests/bazzite/test_us1_daily.py`.

### Implementation for User Story 1

- [x] T054 [US1] Implement the base `ScheduleRunHooks` (`before_start` with the not-active `Quiet` rule, state writes, `on_event` no-op, `after_run` returning `False`) in `src/bazzite_scheduler/triggers/schedule_run.py`, citing data-model.md `TriggerSettings.enabled`, `ScheduleState.last_start`, and `ScheduleState.last_end`.
- [x] T055 [US1] Register `ScheduleRunHooks` as `TRIGGER_HOOKS[Trigger.SCHEDULE]` in `src/bazzite_scheduler/triggers/__init__.py`.
- [x] T056 [US1] Verify the CLI `run --trigger Schedule` passes the hooks factory and prints a `Quiet` message to stderr in `src/bazzite_scheduler/cli/main.py` (edit only if 001 left a gap).
- [x] T057 [P] [US1] Implement the schedule form draft view-model (kind, daily fields, valid draft, next-run line) in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T058 [P] [US1] Implement the list and header status text builder (Active state, last run, next run, one status refresh) in `src/bazzite_scheduler/ui/model/schedule_status.py`.
- [x] T059 [US1] Append the `SCHEDULED` `TypeSupport` (tile, icon, summary text, header factory, `row_status`) to `TYPES` in `src/bazzite_scheduler/ui/types.py`.
- [x] T060 [US1] Build the schedule header skeleton (type header slot, `Adw.SwitchRow` "Run on schedule", kind `Adw.ComboRow`, daily time field, summary line, next-run line, "Edit Schedule" expands it in place) in `src/bazzite_scheduler/ui/schedule_header.py`.
- [x] T061 [US1] Show the list row text (summary, next run, last result) for Scheduled workflows through `row_status` and refresh it after each `sync_all` in `src/bazzite_scheduler/ui/types.py`.
- [ ] T062 [US1] [Bazzite] Run quickstart B2 row US1 on the test machine (daily schedule two minutes ahead, close the app, wait, then reboot, log in, repeat) and record the result and next run times (SC-002, SC-003 within 1 minute) in a note at the end of this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Story 1 works alone.
This is the MVP.

---

## Phase 4: User Story 2 - Choose a schedule in plain words (Priority: P1)

**Goal**: Every plain kind (once, every N minutes or hours, daily, weekly, monthly, at login, after the computer starts) can be chosen with simple fields, shows a plain summary and the next 3 run times, and shows the spec messages for invalid choices.

**Independent Test**: For each kind, set it in the header and check the summary and the next 3 run times for a fixed test clock.

### Tests for User Story 2 (write first, they MUST fail)

- [x] T063 [P] [US2] Test `summary()` for every row of the data-model summary table (once, every minute and N minutes, every hour and N hours, daily, weekly list, all 7 days, Mon to Fri, monthly day and last day, at login, after_boot 0 and 5, advanced none) in 12 and 24 hour format in `tests/unit/triggers/test_schedule_summary.py`.
- [x] T064 [P] [US2] Test `dst_gap_note()` (`Europe/Berlin` daily 02:30 gives the note, 08:00 gives none, weekly and monthly in the gap, no note for interval kinds) in `tests/unit/triggers/test_schedule_dst_note.py`.
- [x] T065 [P] [US2] Test the after_boot once-per-boot rule (same boot id gives `Quiet` "already ran since the computer started", different boot id gives `RUN` and stores the id, at_login always `RUN`) in `tests/unit/triggers/test_schedule_run_boot.py`.
- [x] T066 [P] [US2] Test the form view-model per kind (fields shown, error lines "Pick at least one day." and "Pick a time in the future.", monthly day 29 to 31 note, after_boot summary "5 minutes after the computer starts", Once finished state, preview of 3 times, locale 12 hour fallback) in `tests/unit/ui_model/test_schedule_form_kinds.py`.
- [x] T067 [P] [US2] Test the autosave rule of research S17 (valid draft is written and `sync_all` runs, invalid draft is not written, the file keeps the last valid schedule, the rest of the workflow still autosaves, the error stays visible) in `tests/unit/ui_model/test_schedule_form_autosave.py`.
- [x] T068 [P] [US2] Add the Finished state (Once with no next elapse) to the status text tests in `tests/unit/ui_model/test_schedule_status.py`.
- [ ] T069 [P] [US2] [Bazzite] Test the header widget for each kind (fields appear, dropdown for 9 kinds, inline choices for sets of 2 to 5, weekday toggles, date popover) in `tests/ui/test_schedule_header_kinds.py`.
- [ ] T070 [P] [US2] [Bazzite] Test that the rendered unit of every kind passes `systemd-analyze --user verify` and that its `OnCalendar` value is accepted by `systemd-analyze calendar` with 3 next times, in `tests/bazzite/test_us2_kinds.py`.

### Implementation for User Story 2

- [x] T071 [US2] Implement `summary(schedule, clock_24h)` in `src/bazzite_scheduler/triggers/schedule.py`.
- [x] T072 [US2] Implement `dst_gap_note(schedule, zone, today)` with `zoneinfo` in `src/bazzite_scheduler/triggers/schedule.py`.
- [x] T073 [US2] Add the after_boot once-per-boot rule (boot id from `/proc/sys/kernel/random/boot_id` kept in the schedule state) and the at_login pass-through to `src/bazzite_scheduler/triggers/schedule_run.py`, citing data-model.md `ScheduleState.boot_id` and `Schedule.delay_minutes`.
- [x] T074 [US2] Extend the form view-model with per-kind fields, validation messages, the monthly skip note, the 12 or 24 hour locale fallback, the 3-time preview, and the autosave rule in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T075 [US2] Add the Finished state to `src/bazzite_scheduler/ui/model/schedule_status.py`.
- [x] T076 [US2] Build the kind fields (time entry, date popover, weekday toggle buttons, interval and day dropdowns, delay spin button), the 3-time preview with a 300 ms debounce, the notes, the daylight-saving note, and the help text in `src/bazzite_scheduler/ui/schedule_header.py`.
- [x] T077 [US2] Read the 12 or 24 hour setting from the Settings portal key `clock-format` and fall back to the locale, with a `ponytail:` comment naming the two sources (research S16), in `src/bazzite_scheduler/ui/schedule_header.py`.
- [ ] T078 [US2] [Bazzite] Run quickstart B2 row US2 (each kind in the header) and record summaries and next times against the data model in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T079 [US2] [Bazzite] Verify research S6 "At login" on the GNOME image (the run fires once per login, not on screen unlock, `WAYLAND_DISPLAY` is set in the manager at that moment) and record the result in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T080 [US2] [Bazzite] Verify research S6 "At login" on a KDE Plasma image (needs a KDE machine, mark blocked if none is available) and record `WAYLAND_DISPLAY` timing in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Stories 1 and 2 work independently.

---

## Phase 5: User Story 3 - Missed runs, pause, and random delay (Priority: P2)

**Goal**: A missed calendar run happens once at the next opportunity or is skipped, according to "Catch up missed runs"; the schedule can be paused and resumed without losing settings; random delay spreads starts.

**Independent Test**: With catch-up on, power off past the scheduled time and power on: exactly one run within 2 minutes.
With it off, no run until the next time.
Pause: no run, settings kept.

### Tests for User Story 3 (write first, they MUST fail)

- [x] T081 [P] [US3] Test the lateness rule (on time gives `RUN`, late with catch-up off gives `Quiet` "missed its time and Catch up missed runs is off", late with catch-up on gives `RUN`, grace is 2 minutes plus the random delay, `analyze_calendar` called with `--base-time`) using fake clock and fake `analyze_calendar` in `tests/unit/triggers/test_schedule_run_late.py`.
- [x] T082 [P] [US3] Test the options in the form view-model (catch-up default on, random delay choices None 1 5 15 30 60, text "Starts up to 15 minutes later than set.", ignored fields for at_login and after_boot) in `tests/unit/ui_model/test_schedule_form_options.py`.
- [x] T083 [P] [US3] Add the Paused state to the status text tests in `tests/unit/ui_model/test_schedule_status.py`.
- [ ] T084 [P] [US3] [Bazzite] Test the More options expander (catch-up switch, random delay dropdown, switch toggles Paused and Active) in `tests/ui/test_schedule_header_options.py`.
- [ ] T085 [P] [US3] [Bazzite] Test the start view row menu "Pause Schedule" and "Resume Schedule" for Scheduled rows in `tests/ui/test_start_page_schedule_menu.py`.
- [ ] T086 [P] [US3] [Bazzite] Test on the host that a paused 1-minute schedule makes no run past its time and that resuming starts no immediate run, in `tests/bazzite/test_us3_pause.py`.

### Implementation for User Story 3

- [x] T087 [US3] Add the lateness and catch-up rule (grace, `analyze_calendar` with base time, `Quiet` message) to `src/bazzite_scheduler/triggers/schedule_run.py`, citing data-model.md `Schedule.catch_up` and `Schedule.random_delay_minutes`.
- [x] T088 [US3] Add the options (catch-up, random delay choices, delay explanation text) to the form view-model in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T089 [US3] Add the Paused state to `src/bazzite_scheduler/ui/model/schedule_status.py`.
- [x] T090 [US3] Add the "More options" `Adw.ExpanderRow` with the catch-up switch and the random delay dropdown, and make the header switch pause and resume through autosave, in `src/bazzite_scheduler/ui/schedule_header.py`, citing data-model.md `TriggerSettings.enabled`.
- [x] T091 [US3] Add "Pause Schedule" and "Resume Schedule" to the row menu of Scheduled workflows, writing `enabled` with `WorkflowStore.update_fields` and then `sync_all(only=id)` (this edits 003's file, no new hook exists), in `src/bazzite_scheduler/ui/start_page.py`.
- [ ] T092 [US3] [Bazzite] Run quickstart B2 row US3 catch-up on, then off (suspend or power off through the time, then wake) and record the run count within 2 minutes (SC-004) and the system log line in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T093 [US3] [Bazzite] Run quickstart B2 row US3 random delay (5 minutes on every 15 minutes) and record the measured start offsets in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T094 [US3] [Bazzite] Verify research S13 [verify] (calendar timers re-arm after a time zone change without a reboot, using `timedatectl set-timezone` and restoring it) and record the result in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Stories 1 to 3 work independently.

---

## Phase 6: User Story 4 - See what ran while I was away (Priority: P2)

**Goal**: A History tab lists the workflow's runs newest first and opens a run's log; a failed scheduled run sends a desktop notification that opens that run, unless the user turned it off.

**Independent Test**: Run a failing scheduled workflow with the app closed: a notification appears, activating it opens the app on that run's log, and the history shows the run as failed.

### Tests for User Story 4 (write first, they MUST fail)

- [x] T095 [P] [US4] Test `send_run_failed` (notification id `failed-<workflow-id>`, title and body per research S15 for failed action, timed out, and needs review, default action `app.show-run` with target `<workflow-id>/<run-id>`, no run text or secret value in the body, `bazzite-scheduler notify` run with `in_app=True` and JSON on stdin, skipped records send nothing, `loop_guard` body "Paused: it kept triggering itself.", a send failure returns `False` with one stderr line) in `tests/unit/triggers/test_failure_notice.py`.
- [x] T096 [P] [US4] Test that `after_run` sends the notification only when the result is `failed`, `notify_on_failure` is on, and never for skipped or succeeded results, and never changes the outcome, in `tests/unit/triggers/test_schedule_run_notify.py`.
- [x] T097 [P] [US4] Test the history view-model (newest first, start time, trigger, duration, result, skipped reason shown, at most 100 rows, activating a row selects that run for the Log tab) in `tests/unit/ui_model/test_run_history.py`.
- [x] T098 [P] [US4] Test the notify switch in the form view-model (default on, off sends nothing, text) in `tests/unit/ui_model/test_schedule_form_notify.py`.
- [ ] T099 [P] [US4] [Bazzite] Test the History tab widget (tab next to Log and Variables, rows, activation selects the run in the Log tab, works for a Manual workflow too) in `tests/ui/test_run_history.py`.

### Implementation for User Story 4

- [x] T100 [P] [US4] Implement `send_run_failed` (builds the 001 `Notification`, runs `bazzite-scheduler notify` through `host.bridge.run` with `in_app=True`) in `src/bazzite_scheduler/triggers/failure_notice.py`.
- [x] T101 [US4] Call `send_run_failed` from `after_run` for failed results when `notify_on_failure` is on in `src/bazzite_scheduler/triggers/schedule_run.py`, citing data-model.md `TriggerSettings.notify_on_failure`.
- [x] T102 [P] [US4] Implement the history view-model in `src/bazzite_scheduler/ui/model/run_history.py`.
- [x] T103 [US4] Build the History tab content (rows newest first, activate selects the run in the Log tab) in `src/bazzite_scheduler/ui/run_history.py`.
- [x] T104 [US4] Register the History tab next to Log and Variables in the bottom pane (this edits 003's file) in `src/bazzite_scheduler/ui/editor_page.py`.
- [x] T105 [US4] Add the "Notify me when a run fails" switch to More options in `src/bazzite_scheduler/ui/schedule_header.py`.
- [ ] T106 [US4] [Bazzite] Run quickstart B2 row US4 (failing scheduled action with the app closed, click the notification, then switch notifications off) and record that the notification opens the run through `app.show-run` and D-Bus activation in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Stories 1 to 4 work independently.

---

## Phase 7: User Story 5 - Schedules stay correct through save, rename, delete, import, updates, and uninstall (Priority: P2)

**Goal**: Units follow every life-cycle event, imports create nothing until review, drift is fixed or reported, and Remove all schedules leaves nothing behind.

**Independent Test**: Import a Scheduled workflow: no unit exists until review and switch on.
Delete one: no unit of it remains.
Delete a unit by hand: the app reports it and Repair restores it.

### Tests for User Story 5 (write first, they MUST fail)

- [x] T107 [P] [US5] Test `TYPE_RULES` for Scheduled (`missing_schedule` for `trigger: {}`, `bad_schedule` for fields not used by the kind, review line text, valid schedule gives no issue) in `tests/unit/triggers/test_type_rules.py`.
- [x] T108 [P] [US5] Test that `run <id> --trigger Schedule` on an untrusted workflow exits 6 and writes a failed record with reason `needs_review`, and that a notification is requested, in `tests/integration/test_cli_schedule_untrusted.py`.
- [x] T109 [P] [US5] Test `schedules status` plain and `--json` output and exit codes 0, 1, and 3 in `tests/unit/cli/test_schedules_status.py`.
- [x] T110 [P] [US5] Test `schedules sync` change lines, `--json`, and exit codes 0 and 1 in `tests/unit/cli/test_schedules_sync.py`.
- [x] T111 [P] [US5] Test `schedules remove-all` prompt, `--yes`, exit 2 without a terminal and without `--yes`, and the output line in `tests/unit/cli/test_schedules_remove_all.py`.
- [x] T112 [P] [US5] Test the repair view-model (app start runs `sync_all` silently per 001 research R26, the banner shows only for problems or orphans that remain, Repair result summary lines, Remove all confirmation text) in `tests/unit/ui_model/test_schedule_repair.py`.
- [x] T113 [P] [US5] Test the diagnostics lines (unit names, timer active, last and next trigger, "not created by Bazzite Scheduler" note) and the Copy diagnostics text in `tests/unit/ui_model/test_schedule_diagnostics.py`.
- [x] T114 [P] [US5] Add the Needs review and Needs repair states to the status text tests in `tests/unit/ui_model/test_schedule_status.py`.
- [x] T115 [P] [US5] Test that confirming trust from the command line calls `sync_all(only=id)` (001 research R26) in `tests/integration/test_cli_trust_sync.py`.
- [ ] T116 [P] [US5] [Bazzite] Test the repair banner, the app menu items "Repair Schedules" and "Remove All Schedules", and the confirmation dialog in `tests/ui/test_schedule_repair.py`.
- [ ] T117 [P] [US5] [Bazzite] Test on the host: import adds no unit (SC-005), delete leaves no unit or symlink (SC-006), remove-all leaves none, and deleting a timer by hand gives `schedules status` exit 1 and `schedules sync` restores exit 0 (SC-007), in `tests/bazzite/test_us5_lifecycle.py`.

### Implementation for User Story 5

- [x] T118 [US5] Implement the type check (`missing_schedule`, `bad_schedule`) and the review line for Scheduled in `src/bazzite_scheduler/triggers/schedule.py`, citing data-model.md `TriggerSettings.schedule`, `TriggerSettings.enabled`, and `TriggerSettings.notify_on_failure`.
- [x] T119 [US5] Register `TYPE_RULES[WorkflowType.SCHEDULED]` in `src/bazzite_scheduler/triggers/__init__.py`.
- [x] T120 [US5] Add `schedules status` with plain and `--json` output and its exit codes in `src/bazzite_scheduler/cli/main.py`.
- [x] T121 [US5] Add `schedules sync` with change lines, `--json`, and exit codes in `src/bazzite_scheduler/cli/main.py`.
- [x] T122 [US5] Add `schedules remove-all` with prompt, `--yes`, and exit codes in `src/bazzite_scheduler/cli/main.py`.
- [x] T123 [US5] Call `sync_all(only=id)` after a confirmed trust in the CLI review flow in `src/bazzite_scheduler/cli/main.py` (edit only if 001 left a gap).
- [x] T124 [P] [US5] Implement the repair view-model and the diagnostics lines in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T125 [US5] Add the Needs review and Needs repair states to `src/bazzite_scheduler/ui/model/schedule_status.py`.
- [x] T126 [US5] Build the repair banner (`Adw.Banner` "Some schedules need repair", "Repair Schedules"), the app actions `app.repair-schedules` and `app.remove-all-schedules`, the destructive confirmation dialog, and the result toast in `src/bazzite_scheduler/ui/schedule_repair.py`.
- [x] T127 [US5] Run `triggers.sync_all` for all stored workflows in a worker thread at app start (001 research R26), feed unresolved problems to the banner, and add "Repair Schedules" and "Remove All Schedules" to the main menu (this edits 003's file) in `src/bazzite_scheduler/ui/app.py`.
- [x] T128 [US5] Build the "Managed by systemd" section (unit names, timer state, last and next trigger, "Copy diagnostics" button, "Off until reviewed" for untrusted workflows) in `src/bazzite_scheduler/ui/schedule_header.py`.
- [x] T129 [P] [US5] Add the README section "Removing schedules" (use "Remove all schedules" before uninstalling, and the manual removal commands from `contracts/units.md`) in `README.md`.
- [ ] T130 [US5] [Bazzite] Run quickstart B2 rows US5 in the real app (banner, Repair, import, delete, Remove all schedules) and record the results in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T131 [US5] [Bazzite] Rebuild the Flatpak with a changed unit template and check that `schedules status` reports `unit_out_of_date` and `schedules sync` fixes it, and that units survive a Flatpak reinstall (FR-041), and record it in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Stories 1 to 5 work independently.

---

## Phase 8: User Story 6 - Expert calendar expression (Priority: P3)

**Goal**: The Advanced kind accepts a systemd calendar expression, validates it with systemd itself, shows a plain summary when possible and the next 5 run times, and refuses invalid or never-running expressions.

**Independent Test**: Type `Mon..Fri 08:00`, `bogus`, and `*-02-30 08:00` and check the validity line, summary, and next 5 times.

### Tests for User Story 6 (write first, they MUST fail)

- [x] T132 [P] [US6] Test the Advanced plain summary (only for `[days ]*-*-* HH:MM:00` with one or more times, otherwise none) in `tests/unit/triggers/test_schedule_summary_advanced.py`.
- [x] T133 [P] [US6] Test the Advanced form states (Valid with summary and 5 times, "This expression is not valid" with the reason, "This schedule never runs again.", none of the invalid states saved) in `tests/unit/ui_model/test_schedule_form_advanced.py`.
- [ ] T134 [P] [US6] [Bazzite] Test the expression entry and validity line in the header widget in `tests/ui/test_schedule_header_advanced.py`.
- [x] T135 [P] [US6] [Bazzite] Test `Mon..Fri 08:00`, `bogus`, and `*-02-30 08:00` against the real `systemd-analyze calendar` through the host bridge in `tests/bazzite/test_us6_advanced.py`.

### Implementation for User Story 6

- [x] T136 [US6] Add the Advanced summary rule to `summary()` in `src/bazzite_scheduler/triggers/schedule.py`, citing data-model.md `Schedule.expression`.
- [x] T137 [US6] Add the Advanced states (validity, summary, 5 times, never runs again, nothing saved) to the form view-model in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T138 [US6] Add the expression entry with the validity line and the next 5 times to `src/bazzite_scheduler/ui/schedule_header.py`.
- [ ] T139 [US6] [Bazzite] Run quickstart B2 row US6 in the real app and record the three cases in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: User Stories 1 to 6 work independently.

---

## Phase 9: User Story 7 - Sensible behavior on handhelds: battery, overlap, Gaming Mode (Priority: P3)

**Goal**: A run is skipped on battery when the user asks for it, overlapping runs follow "If still running", and schedules fire in Gaming Mode.

**Independent Test**: With "Only run when plugged in" on and the device on battery, the time passes with a skipped record "On battery".
With "Skip the new run", a run longer than the interval gives one skipped record "Already running", not a pile of runs.

### Tests for User Story 7 (write first, they MUST fail)

- [x] T140 (done by 007 under A17) [P] [US7] Test `on_battery(root)` on every fake tree (desktop gives False, laptop on AC gives False, laptop discharging gives True, handheld with a gamepad battery of `scope=Device` charging gives True when the main battery discharges, unreadable file gives False) in `tests/unit/triggers/test_power.py`.
- [x] T141 (battery portion done by 007 under A17) [P] [US7] Test the overlap and battery decisions (overlapped elapse in skip mode gives `Skip("already_running")`, queue mode gives `WAIT_AND_RUN`, on battery with `only_on_ac_power` gives `Skip("on_battery")` and is not caught up, battery check runs before the lock, one decision per overlap) in `tests/unit/triggers/test_schedule_run_overlap.py`, citing data-model.md `RunRecordReasons`.
- [x] T142 (battery portion done by 007 under A17) [P] [US7] Test that `run --trigger Schedule` exits 7 with a skipped `already_running` record and exits 0 with a skipped `on_battery` record, in `tests/integration/test_cli_schedule_skip.py`.
- [x] T143 [P] [US7] Add the Running state to the status text tests in `tests/unit/ui_model/test_schedule_status.py`.
- [x] T144 (battery portion done by 007 under A17) [P] [US7] Test the "If still running" choices and the plugged-in switch in the form view-model (inline choice for 2 items, defaults skip and off) in `tests/unit/ui_model/test_schedule_form_overlap.py`.
- [ ] T145 [P] [US7] [Bazzite] Test that pressing Run in the editor while a scheduled run is active shows "This workflow is already running" with a Stop button that ends the run `stopped` through `stop_run`, in `tests/ui/test_already_running_toast.py`.
- [ ] T146 [P] [US7] [Bazzite] Test on the host that a long scheduled run in skip mode gives exactly one skipped `already_running` record and in queue mode gives one more run and no skipped record, in `tests/bazzite/test_us7_overlap.py`.

### Implementation for User Story 7

- [x] T147 (done by 007 under A17) [P] [US7] Implement `on_battery(root)` (sysfs rule of research S11, no readable supply means plugged in) in `src/bazzite_scheduler/triggers/power.py`.
- [x] T148 (battery portion done by 007 under A17) [US7] Add the overlap check (skip gives `Skip`, queue gives `WAIT_AND_RUN`) and the battery check to `before_start` in `src/bazzite_scheduler/triggers/schedule_run.py`, citing data-model.md `Schedule.if_running` and `Schedule.only_on_ac_power`.
- [x] T149 [US7] Add the Running state to `src/bazzite_scheduler/ui/model/schedule_status.py`.
- [x] T150 (battery portion done by 007 under A17) [US7] Add the "If still running" inline choice and the "Only run when plugged in" switch to the form view-model in `src/bazzite_scheduler/ui/model/schedule_form.py`.
- [x] T151 (battery portion done by 007 under A17) [US7] Add the "If still running" inline choice and the plugged-in switch to More options in `src/bazzite_scheduler/ui/schedule_header.py`.
- [x] T152 (done by 007 under A17) [US7] [Bazzite] Run quickstart B2 row US7 battery (unplug a laptop or handheld, watch the skipped `on_battery` record, confirm no catch-up later) and record the result in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T153 [US7] [GamingMode] Verify on a Bazzite deck image that a schedule fires while in Gaming Mode and the record has trigger `Schedule` (SC-002, quickstart B2 row US7), and record it in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T154 [US7] [GamingMode] Read `WAYLAND_DISPLAY` and `DISPLAY` in the user manager environment while in Gaming Mode (001 research R14, research S14) and record the result in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T155 [US7] [GamingMode] Verify that a person-needing action follows "If nobody can answer" in a Gaming Mode scheduled run (US7.4, FR-044) and record it in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T156 [US7] [GamingMode] Verify whether a Desktop Mode to Gaming Mode switch restarts the user manager and so fires "At login" (spec Assumptions, research S6), and record the answer in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.
- [ ] T157 [US7] [GamingMode] Check whether the failure notification shows in Gaming Mode and record the result as the documented limit in a note in this story's section of `specs/004-scheduled-workflows/tasks.md`.

**Checkpoint**: All user stories work independently.

---

## Phase 10: Polish and Cross-Cutting Concerns

**Purpose**: Gates, documentation, security review, and the levels reached.

- [x] T158 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` and fix every failure in the files this feature touches.
- [x] T159 Confirm the architecture test (`tests/unit/test_architecture.py`) passes: no `gi` import in `triggers` or `storage`, no process started outside `host/bridge.py`, and `engine` imports nothing from `triggers`.
- [x] T160 [P] Review unit rendering and the Advanced expression pattern with the vendored security audit skill in guidance mode (`.agents/skills/security-audit/`, `AGENTS.md`) and fix confirmed findings in `src/bazzite_scheduler/triggers/units.py`.
- [x] T161 [P] Confirm the "Removing schedules" section of `README.md` matches `contracts/units.md` "Manual removal" and `schedules remove-all`.
- [ ] T162 [Bazzite] Run quickstart part B3 (journal lines for quiet ends and missing workflow, diagnostics section matches `systemctl --user list-timers --all 'bazzite-scheduler-*'`) and record the result.
- [ ] T163 [Bazzite] Time the header preview (target 0.5 s after the last keystroke), the Schedule start check overhead (target 0.1 s), and the app-start status check for 50 workflows (target 1 s) on the test machine and record the numbers.
- [ ] T164 [Bazzite] Run the 24 hour test of SC-002 (every scheduled run fires with the app closed across one reboot) and check SC-003 (shown next run matches the actual start within 1 minute plus delay).
- [ ] T165 [Bazzite] Run `BS schedules remove-all --yes` and confirm `ls ~/.config/systemd/user/` shows no `bazzite-scheduler-*` file after all Bazzite tests.
- [ ] T166 Check SC-001 (daily schedule in under 1 minute and at most 5 clicks) and SC-008 (9 of 10 users read last run, result, and next run from the list) with a short manual session and record the outcome.
- [x] T167 Run quickstart part A (`uv run pytest tests/unit/triggers tests/unit/storage`) and write the report of the highest level reached (builds, tested, run), naming every row that could not be checked, including each `[GamingMode]` row and the KDE check.

### Verification status

Highest level for the feature is **tested**. The default suite passed with 1,447 tests and 52 skips before the final focused checks. Ten calendar cases also passed against local systemd 262.2. T070's unit-manager verification stopped before loading the units because the sandbox denied the manager socket operation.

The randomized-delay overlap policy in research S10 remains open. The implementation covers the verified immediate reactivation and subsequent ordinary tick. The desktop socket and current user systemd bus were inaccessible, so the remaining desktop and installed-Flatpak checks stay open, including the stop probe (T003), widget interactions (T052, T069, T084, T085, T099, T116, T134, T145), host workflow runs and lifecycle checks (T053, T062, T078, T079, T086, T092–T094, T106, T117, T130, T131, T139, T146), and logs, timing, reboot, cleanup, and usability (T162–T166). KDE login (T080) and Gaming Mode (T153–T157) also remain open.

---

## Dependencies and Execution Order

### Phase Dependencies

- **Phase 1 Setup and Spike**: no dependencies.
  The first task is the S10 spike and it gates everything.
  Tasks that capture fixtures run after the spike units exist and before they are removed.
- **Phase 2 Foundational**: depends on Phase 1.
  Blocks all user stories.
- **Phase 3 US1**: depends on Phase 2.
  This is the MVP.
- **Phase 4 US2** (P1): depends on Phase 2 and extends the files of US1 (`schedule_header.py`, `schedule_form.py`, `schedule_status.py`, `schedule_run.py`), so run it after US1.
- **Phase 5 US3**, **Phase 6 US4**, **Phase 7 US5**: depend on Phase 2 and extend US1 files.
  They are independent of each other as stories but share files, so do them in order unless different people own different files.
- **Phase 8 US6** and **Phase 9 US7**: depend on Phase 2 and on the header and form from US1 and US2.
- **Phase 10 Polish**: depends on the stories wanted for release.

### Within Each Story

- Unit tests first and failing, then engine code, then view-model, then widget, then the `[Bazzite]` and `[GamingMode]` checks.
- `schedule.py`, `schedule_run.py`, `unit_sync.py`, `schedule_form.py`, `schedule_status.py`, `schedule_header.py`, and `cli/main.py` each get several tasks across the plan, so their tasks are never `[P]` with each other.
- Tests marked `[P]` touch one new file each, so they can be written together.

### Parallel Opportunities

- Phase 1: the analyze capture, the manifest permission, the markers, the fakes, and all fixtures.
- Phase 2: all test tasks together, then `unit_files.py`, `schedule_state.py`, and the parsers in `systemd.py`.
- Each story: all of its test tasks together, and the view-model files (`schedule_form.py`, `schedule_status.py`, `run_history.py`) once their tests exist.

### Parallel Example: Phase 2 tests

```text
Task: "Test Schedule parsing in tests/unit/triggers/test_schedule_model.py"
Task: "Test check() messages in tests/unit/triggers/test_schedule_check.py"
Task: "Test calendar_expression() in tests/unit/triggers/test_calendar_expression.py"
Task: "Test storage/unit_files.py in tests/unit/storage/test_unit_files.py"
Task: "Test sync idempotence in tests/unit/triggers/test_unit_sync_apply.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1.
Run the S10 spike and the other spikes, capture fixtures, remove the throwaway units.
2.
Complete Phase 2 (tests first).
3.
Complete Phase 3 (US1).
4.
Stop and validate: US1 on the test machine with the app closed, including a reboot.

### Incremental Delivery

1.
Setup, spike, and Foundation, then US1 gives the MVP.
2.
Add US2 (plain kinds), which completes the P1 scope.
3.
Add US3 (catch-up, pause, random delay), US4 (history, notifications), and US5 (lifecycle, Repair) for the P2 scope.
4.
Add US6 (Advanced) and US7 (battery, overlap, Gaming Mode).
5.
Polish and report the level reached.

### Report rule

Every report of finished work names the highest level reached: builds, tested, run, released (constitution, Development Workflow).
Rows that need a Gaming Mode session or a KDE machine stay open and are named.

---

## Notes

- [P] tasks touch different files and have no dependency on an unfinished task.
- The spike creates throwaway units named `bs-spike-*` on the Bazzite test machine, outside the app's `bazzite-scheduler-` prefix, and removes them in the same phase.
  This needs the owner's agreement because the planning probes were read-only.
- Plan additions that the plan did not list: `ui/model/schedule_form.py`, `ui/model/schedule_status.py`, and `ui/model/run_history.py` hold the pure view-model logic that 003's rules require, and `tests/bazzite/` holds the Bazzite integration tests.
- Edits to 003 files (`ui/start_page.py`, `ui/editor_page.py`, `ui/app.py`) are needed because 003's `TypeSupport` has no row-menu, bottom-pane tab, or main-menu hook.
- 001 research R26 says the app syncs silently at start and Repair is a manual re-run, while spec FR-038 and US5.5 describe a banner for every difference.
  These tasks follow R26 and show the banner only for problems that remain after the silent sync.
- A task is done when its tests pass and the file is formatted, linted, and type checked.
