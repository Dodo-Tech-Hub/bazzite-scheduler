---

description: "Task list for feature 007-event-triggers"
---

# Tasks: Event Triggers and Run Conditions

**Input**: Design documents from `/specs/007-event-triggers/`

**Prerequisites**: plan.md, spec.md, research.md (E1 to E20), data-model.md, contracts/ (event-api.md, units.md, cli.md, trigger.schema.json), quickstart.md.
Foundation: `specs/001-workflow-core/` (plan, research R1 to R26, data-model, contracts) and `specs/004-scheduled-workflows/` (unit sync, schedule hooks, diagnostics).
`specs/analysis.md` decisions override older text, in particular A12 (test markers), A13 (view-model modules), and A16 (007 owns the plugged-in condition and `power.py`).

**Assumption**: features 001, 002, 003, and 004 are complete before the first task here (analysis order).
The runner with `TriggerHooks`, the workflow store, the host bridge, the notification path, the CLI, 002's actions, 003's editor window with `ui/types.py`, and 004's `unit_sync`, `schedule_run.py`, and schedule header already exist and pass their own tests.
This feature changes some of their documents and files; those tasks are in Phase 3.
005 is implemented after 007 and applies its own part of the plan ("Changes needed in 005") by reusing 007's pieces, so no task here touches 005.

**Tests**: Required (constitution, Relevant Tests).
Unit tests come before the code they cover and MUST fail first.
Unit tests use fakes at the file, host-bridge, clock, and launcher boundaries and never call the real host.
Integration tests that need the Bazzite test machine carry `[Bazzite]`.

**Organization**: Tasks are grouped by user story. Each story phase is independently testable once Phase 3 is done.

## Format: `[ID] [P?] [Story?] [Tag?] Description with file path`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[US1] to [US7]**: the user story of `spec.md` (story phases only)
- **[Bazzite]**: needs the Bazzite test machine (`ssh dodolab@dodolab`, `AGENTS.md`), real systemd, or the built Flatpak
- **[KDE]**: needs a Bazzite KDE machine, which the current test machine is not
- **[GamingMode]**: needs a Bazzite image with a Gaming Mode session, which the current test machine does not have
- **[RemovableDrive]**: needs a USB drive or SD card
- **[Hardware]**: needs a battery, a Wi-Fi adapter, or a Bluetooth adapter. `[Hardware]` tasks stay open and are reported "not run" when the machine lacks the hardware (same rule as AGENTS.md for `[KDE]` and `[GamingMode]`)
- Citation names for `data-model.md`: `EventSettings`, `Event`, `Condition`, and `TriggerSettings` are the entities of that name (`TriggerSettings` is "Trigger settings (`trigger`)", fields added by 007), `RunRecords` is the table "Run records", `EventRunState` is "Event run state", `PendingEvent` is "Pending event", `WatcherState` is "Watcher state", `AnswerFile` is "Answer file".
  A citation like `Event.battery_below` means that table row is the canonical constraint and the task adds nothing to it.

## Path Conventions

Single project, src layout (001 plan, 007 plan "Project Structure").
Engine code in `src/bazzite_scheduler/triggers/` and `src/bazzite_scheduler/storage/` imports no `gi`.
UI code in `src/bazzite_scheduler/ui/` (the only package that imports `gi`), pure view-models in `src/bazzite_scheduler/ui/model/`.
Unit tests in `tests/unit/`, widget tests in `tests/ui/` (`@pytest.mark.ui`), Bazzite tests in `tests/bazzite/` (`@pytest.mark.bazzite`), other integration tests in `tests/integration/`, fixtures in `tests/fixtures/`.

<!--
  Task IDs below are numbered once, in execution order, after the list is final.
-->

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Mark the spec in progress, register the new test markers, and prepare fakes and fixtures that every later phase uses.

- [x] T001 Set the `**Status**:` line of `specs/007-event-triggers/spec.md` to `In progress` (AGENTS.md "Spec status"), as the first change of the implementation branch `feature/007-event-triggers`.
- [x] T002 [P] Register the pytest markers `hardware` and `kde` in `pyproject.toml` next to `bazzite`, `gamingmode`, and `removable_drive` (analysis A12), skipped unless `BAZZITE_TESTS=1` is set, so unit runs on macOS stay green.
- [x] T003 [P] Extend the fakes in `tests/unit/triggers/fakes.py` with a fake clock that also returns a `ClockPair(monotonic, boottime)`, a fake launcher that records every `Occurrence`, and a scripted fake host bridge reply per argv for `gdbus`, `nmcli`, `systemctl`, `busctl`, `lsblk`, `pgrep`, and `systemd-run` (never the real host, plan "Testing").
- [x] T004 [P] Add fake sysfs trees under `tests/fixtures/sysfs/` (desktop with no battery, laptop on AC at 80%, laptop discharging at 21%, handheld with two batteries, a gamepad battery with `scope=Device` that must be ignored, Bluetooth `hci0` present and absent, `net/wlan0/wireless` present and absent), reusing 004's `tests/fixtures/power_supply/` trees where they fit and adding `capacity`.
- [x] T005 [P] Add `/proc/net` route fixtures (default route on `eth0`, default route on `wlan0`, no default route, IPv6-only default route) under `tests/fixtures/proc_net/`.
- [x] T006 [P] Write Steam fixtures under `tests/fixtures/steam/`: `registry.vdf` with `RunningAppID` 0 and with N, `libraryfolders.vdf` with two libraries (one under a fake `/run/media` folder), `appmanifest_*.acf` for a game, for Proton, for `Steam Linux Runtime`, and for `Steamworks Common Redistributables`.
- [x] T007 [P] Add v1 workflow fixtures under `tests/fixtures/workflows/v1/`: `event_battery.json`, `event_all_kinds.json` and `event_all_kinds_2.json` (all 20 kinds across two workflows to respect the 10-event limit), `scheduled_with_conditions.json`, `folder_action_with_conditions.json`, `event_empty_trigger.json` (`trigger: {}`), and invalid ones (bad percent, empty weekday list, `start == end`, 11 events, 11 conditions, stray field on an event).
- [x] T008 [P] Add run record fixtures under `tests/fixtures/runs/v1/`: `event_run.json` (trigger `Event`, `event` label), `skipped_conditions_not_met.json`, `skipped_by_you.json`, `skipped_no_answer.json`; delete 004's `tests/fixtures/runs/v1/skipped_on_battery.json`.

**Checkpoint**: markers, fakes, and fixtures are in place; host-output fixtures are captured in Phase 2.

---

## Phase 2: Bazzite Verification of Open Host Facts (quickstart B1)

**Purpose**: Check every **[verify]** item of `research.md` on the test machine (`ssh dodolab@dodolab`) before the code that depends on it is written.

**Verify rule**: each task records the command output and the result in `specs/007-event-triggers/research.md` in place of the **[verify]** mark of that item, and copies a sample of the real output into `tests/fixtures/host_output/`.
If an item fails and research lists a fallback, switch to the fallback in research.md and in `plan.md`'s item list before any dependent task, and say so in the task note.
If an item with no fallback fails, STOP: report to the owner and start no later task that depends on it.
A `[Hardware]`, `[KDE]`, `[GamingMode]`, or `[RemovableDrive]` task that the machine cannot run stays open and is reported "not run".
Phase 3 tasks that do not use host output (schema, models, labels, run records, CLI options) may start while this phase runs; tasks that parse host output wait for its fixture.

- [ ] T009 [Bazzite] Verify research E4 on GNOME (quickstart B1.1): run `gdbus call --session --dest org.gnome.Mutter.IdleMonitor --object-path /org/gnome/Mutter/IdleMonitor/Core --method org.gnome.Mutter.IdleMonitor.GetIdletime` while idle and while active, record the `(uint64 <ms>,)` shape in research.md E4, and save both replies to `tests/fixtures/host_output/gdbus_idletime_gnome.txt`. No fallback for GNOME: if it fails, stop and report to the owner.
- [ ] T010 [Bazzite] Verify research E4 inhibitors on GNOME (quickstart B1.1): run `gdbus call --session --dest org.gnome.SessionManager --object-path /org/gnome/SessionManager --method org.gnome.SessionManager.IsInhibited 8` with and without a full-screen video playing, record the result in research.md E4, and save the replies to `tests/fixtures/host_output/gdbus_isinhibited_gnome.txt`. If the call fails, apply the research E4 fallback (count as not inhibited, the idle row notes that apps keeping the screen awake are not detected) and record it.
- [ ] T011 [P] [Bazzite] Verify research E6 (quickstart B1.2): run `nmcli -t -e yes -f NAME,TYPE,DEVICE connection show --active`, `nmcli -t -e yes -f NAME,TYPE connection show`, and `nmcli -t -f GENERAL.METERED device show <device>` (with a connection name that contains `:` and `\` if one can be made), record the shapes in research.md E6, and save the outputs to `tests/fixtures/host_output/nmcli_*.txt`. If the format differs, adapt the parser fixtures to the real output and record it; if `nmcli` is missing, stop and report to the owner.
- [ ] T012 [Bazzite] [Hardware] Verify research E9 Bluetooth (quickstart B1.3): run `busctl --system --json=short call org.bluez / org.freedesktop.DBus.ObjectManager GetManagedObjects` and `flatpak run --command=sh io.github.dodotechhub.bazzitescheduler -c 'ls /sys/class/bluetooth'`, record in research.md E9 whether `/sys/class/bluetooth` is visible in the sandbox (fallback: no `org.bluez.Adapter1` object in the `busctl` reply means no adapter), and save the reply to `tests/fixtures/host_output/busctl_bluez.json`. Without a Bluetooth adapter leave this task open and report "not run"; if the `busctl` call itself fails, stop and report to the owner.
- [ ] T013 [Bazzite] [RemovableDrive] Verify research E9 drives (quickstart B1.4): with a USB stick in, run `lsblk -J -o UUID,LABEL,MOUNTPOINTS` and `ls /run/media/$USER` inside the sandbox before and after inserting it, record in research.md E9 that the hot-plugged mount is visible in the sandbox, and save the output to `tests/fixtures/host_output/lsblk_usb.json`. If `lsblk -J` fails, apply the research E9 fallback (`findmnt -J -o TARGET,UUID,LABEL`); if the mount is not visible in the sandbox, stop and report to the owner (005 relies on the same fact).
- [ ] T014 [Bazzite] Verify research E8 Steam (quickstart B1.5): start and stop a Steam game and watch `grep RunningAppID ~/.steam/registry.vdf` and the file's mtime; record in research.md E8 whether the change appears within 5 s in Desktop Mode, and copy a real `registry.vdf` (with the account lines removed) to `tests/fixtures/steam/registry_real.vdf`. If it is not updated within 5 s, switch to the fallback `pgrep -a -f 'SteamLaunch AppId='` (record a sample reply in `tests/fixtures/host_output/pgrep_steamlaunch.txt`) and update research E8, `contracts/event-api.md` `running_app_id`, and the US4 tasks accordingly.
- [ ] T015 [Bazzite] [GamingMode] Verify research E8 Steam in Gaming Mode (quickstart B1.5): repeat the `RunningAppID` timing check in a Gaming Mode session on a deck image and record the result in research.md E8. Open until such an image is available; report "not run" otherwise.
- [x] T016 [Bazzite] Verify research E8 sessions (quickstart B1.6): run `systemctl --user is-active graphical-session.target`, `systemctl --user show-environment | grep XDG_CURRENT_DESKTOP`, and read `$XDG_CURRENT_DESKTOP` inside the sandbox from a systemd-started transient unit; record the results in research.md E8. If `graphical-session.target` is not reached, switch to the fallback of `contracts/units.md` (`WantedBy=default.target`, no `PartOf`, watcher detects session changes through `systemctl --user show-environment` every 30 s) and update research E8 and `contracts/units.md`.
- [ ] T017 [Bazzite] [GamingMode] Verify research E8 sessions in Gaming Mode (quickstart B1.6): on a deck image check that gamescope's session reaches `graphical-session.target`, that `XDG_CURRENT_DESKTOP` is `gamescope`, and that a switch between modes stops and starts the target; record the results in research.md E8 and apply the same fallback as above if it fails. Open until such an image is available.
- [x] T018 [Bazzite] Verify research E11 (quickstart B1.7): run `systemd-run --user --collect --quiet --unit=bazzite-scheduler-run-<32 hex> -- /usr/bin/flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler list` through `ssh dodolab@dodolab`, confirm it returns within 2 s and leaves no unit behind (`systemctl --user list-units 'bazzite-scheduler-run-*'`), and record the result in research.md E11. No fallback is listed: if it fails, stop and report to the owner.
- [ ] T019 [Bazzite] [KDE] Verify research E4 on KDE Plasma: run `gdbus call --session --dest org.freedesktop.ScreenSaver --object-path /ScreenSaver --method org.freedesktop.ScreenSaver.GetSessionIdleTime` and `... org.freedesktop.PowerManagement.Inhibit.HasInhibit`, and record the result in research.md E4. If `GetSessionIdleTime` is missing or always 0, apply the fallback (idle rows show "Does not work on this desktop" on KDE). Open until a KDE machine is available.
- [ ] T020 [Bazzite] Remove every throwaway unit and file made by the verification tasks (`systemctl --user list-units 'bazzite-scheduler-run-*'` and `ls ~/.config/systemd/user/` show nothing from this phase) and confirm the records in research.md leave no **[verify]** mark except those of open `[Hardware]`, `[KDE]`, `[GamingMode]`, and `[RemovableDrive]` tasks.

**Checkpoint**: every verified item is recorded in research.md, fallbacks are applied, and host-output fixtures exist.

---

## Phase 3: Foundational (Blocking Prerequisites)

**Purpose**: Apply the plan's changes to 001, 002, 003, and 004, then build the shared pieces every story needs: the event and condition models, labels, capabilities, power state, state files, the watcher unit, and the `pre_run` hook point.

**CRITICAL**: No user story work can begin until this phase is complete.

Changes needed in 005 are not tasks here: 005 is implemented after 007 and makes them itself by reusing 007's pieces (analysis A16, plan "Changes needed in 005").

### Tests for Foundation (write first, they MUST fail)

- [x] T021 [P] Test that the v1 fixtures validate against the shipped `workflow.schema.json` and load (Event, Scheduled and Folder Action with conditions), that `event_empty_trigger.json` loads with issue `missing_event`, and that `schedule.only_on_ac_power` no longer validates, in `tests/unit/test_fixtures_007.py` (data-model.md `TriggerSettings.conditions`, `TriggerSettings.event`). Skip if already present.
- [x] T022 [P] Test that run records with trigger `Event`, a non-null `event` label, and reasons `conditions_not_met`, `skipped_by_you`, and `no_answer` validate, and that reason `on_battery` no longer validates, in `tests/unit/test_run_record_007.py` (data-model.md `RunRecords`). Skip if already present.
- [x] T023 [P] Test that `BUILTINS` contains the eight `event_*` names of FR-005, that each is empty in a run without event hooks, and that `event_battery_level` is empty on a computer with no battery, in `tests/unit/test_variables_event.py`. Skip if already present.
- [x] T024 [P] Test `RunWith(items, variables, wait)`: `variables` may set only `event_*` built-ins (any other name gives a run-level error), `wait=True` takes the lock like `WAIT_AND_RUN`, and the default value is `{}` and `False`, in `tests/unit/test_launch_hooks_variables.py`. Skip if already present.
- [x] T025 [P] Test that `run --trigger Event` without `--event`, `--event` without `--trigger Event`, a token not matching `^[0-9a-f]{32}$`, and `--check-conditions` together with `--trigger Schedule`, `Folder change`, or `Event` give exit 2, in `tests/integration/test_cli_event_options.py` (contracts/cli.md). Skip if already present.
- [x] T026 [P] Test that `owner_of` accepts the app-level marker line only for the exact file name `bazzite-scheduler-events.service`, rejects it for any other name and for a symlink, and that the owned symlink folder `graphical-session.target.wants/` is recognized, in `tests/unit/test_owned_files_watcher.py` (research R24 addition). Skip if already present.
- [x] T027 [P] Test that `Notification` accepts the id `ask-<workflow-id>` and the button action `app.answer-run` with a target, and rejects other actions, in `tests/unit/test_notifications_ask.py` (research R22 addition). Skip if already present.
- [x] T028 [P] Test `parse_event_settings`, `parse_options`, `default_event_settings` (battery default, and `network_connected` on a computer with no battery), and serialization round trip with unused fields absent, in `tests/unit/triggers/test_event_model.py`, citing data-model.md `EventSettings.events`, `EventSettings.if_running`, `EventSettings.cooldown_minutes`, `TriggerSettings.ask_before_running`, and `TriggerSettings.notify_when_run`.
- [x] T029 [P] Test `check()` issues `missing_event`, `bad_event` (percent not in 5 to 95 step 5, minutes not in the idle set, `app_id`, `game_id`, `network`, `drive.uuid`, and `device.address` patterns, a field that the kind does not use, more than 10 events), `bad_conditions` (percent, empty or repeated weekday list, `start == end`, more than 10 conditions), and `no_working_event`, in `tests/unit/triggers/test_event_check.py`, citing data-model.md `Event` field rules and `Condition`.
- [x] T030 [P] Test `event_label`, `condition_summary` (12 and 24 hour), `list_summary` ("When battery falls below 20% or 1 more"), and `review_lines` for every row of the data-model Event and Condition tables in `tests/unit/triggers/test_event_labels.py`.
- [x] T031 [P] Test `storage/event_state.py`: `events/<id>.json` (`last_start`), `events/watcher.json` (`armed`, `cooldown_hits`, `started`), `events/pending/<token>.json`, and `asks/<token>` read, atomic write, mode 0600, missing file as empty, a pending file with a wrong shape or over-long or control-character values refused (research E21), delete, and removal of pending files older than one hour, in `tests/unit/storage/test_event_state.py`.
- [x] T032 [P] Test `power_state(root)` on every fake sysfs tree (`has_battery`, `on_ac` by 004's rule, `level` from system batteries only, averaged for two, `scope=Device` ignored, no battery gives `level` None) in `tests/unit/triggers/test_power.py` (research E3).
- [x] T033 [P] Test `capabilities()` for `has_battery`, `has_wifi`, `has_bluetooth`, `has_steam`, `idle_source` (gnome, kde, none), and `session` from fake trees and environments, with no host call, in `tests/unit/triggers/test_probes_capabilities.py` (research E17).
- [x] T034 [P] Test `probes.running_apps()` on a saved `systemctl --user list-units -o json 'app-*'` sample (unescaping `\x2d`, `gnome`, `flatpak`, `glib`, `kde` prefixes, `@<random>.service`), moved from the Quit Application tests of 002, in `tests/unit/triggers/test_probes_running_apps.py`, and that the Quit Application tests now use it.
- [x] T035 [P] Write the golden watcher unit file under `tests/fixtures/units/bazzite-scheduler-events.service` and test the render (marker line, `PartOf` and `WantedBy` `graphical-session.target`, `Restart=on-failure`, `RestartSec=4`, no user text) in `tests/unit/triggers/test_units_watcher.py` (contracts/units.md).
- [x] T036 [P] Test `sync` for the watcher unit: written and enabled with the first trusted, enabled Event workflow that has a working event; removed when the last goes off, is untrusted, or has `no_working_event`; `only=<id>` recomputes it with one `is-enabled` call; idempotent; owned-file rule; and `remove_all` removes it and switches Event workflows off, in `tests/unit/triggers/test_unit_sync_watcher.py`.
- [x] T037 [P] Test `status` problem codes `watcher_missing`, `watcher_out_of_date`, `watcher_not_active` on the line of every Event workflow that is on, the watcher restart count and last start from the `show` output, and `schedules status` lines for Event workflows (`<state>` words, last line `event watcher`, `--json` `watcher` object), in `tests/unit/triggers/test_unit_sync_watcher_status.py`.
- [x] T038 [P] Test the 004 changes: `Schedule` no longer has `only_on_ac_power` (parse, default, round trip), the Schedule hook calls a fake `pre_run` after the quiet and overlap checks and before the lock, a `Skip` from `pre_run` becomes the record, and 004's form view-model has no plugged-in switch, in `tests/unit/triggers/test_schedule_pre_run.py` and by editing `tests/unit/triggers/test_schedule_model.py`, `tests/unit/triggers/test_schedule_run_base.py`, and `tests/unit/ui_model/test_schedule_form_overlap.py`.
- [x] T039 [P] Test the `pre_run` skeleton: with no conditions, no ask, and no notify it returns `None` and starts no host call, in `tests/unit/triggers/test_automatic_conditions.py`.
- [x] T040 [P] Test that `io.github.dodotechhub.bazzitescheduler.yml` `finish-args` equal the set listed by 001 plus 002 and 004 and contain no permission added by 007 (FR-031), in `tests/unit/test_manifest_permissions.py`.

### Implementation for Foundation

**Changes to 001 code** (plan "Changes needed in 001" items 1 to 8). 001's documents already carry these changes (schemas, data model, runner events, CLI contract, research R22 and R24), so no task edits them. Each task below says: skip if already present, and check it off with a note.

- [x] T041 Copy the updated `specs/001-workflow-core/contracts/workflow.schema.json` to `src/bazzite_scheduler/storage/schemas/workflow-v1.schema.json` (`event` type, trigger `conditions`, `ask_before_running`, `notify_when_run`, `event`, the `event_settings`, `event`, and `condition` definitions, no `only_on_ac_power`) and make the loader know the issue codes `missing_event`, `bad_event`, `bad_conditions`, `no_working_event` in `src/bazzite_scheduler/storage/workflows.py` (001 change 1, FR-001, FR-021, FR-030). The shipped schema already matches the source contract. Issue codes live in the engine check; the loader preserves repairable workflows.
- [x] T042 Copy the updated `specs/001-workflow-core/contracts/run-record.schema.json` to `src/bazzite_scheduler/storage/schemas/run-record-v1.schema.json` and make `src/bazzite_scheduler/storage/runs.py` write and read the nullable `event` field and the reasons `conditions_not_met`, `skipped_by_you`, `no_answer` (and no `on_battery`) (001 change 2, FR-007, FR-019, FR-024). Already present and verified by the run record fixtures.
- [x] T043 Add the eight `event_*` names to `BUILTINS` in `src/bazzite_scheduler/engine/variables.py`, empty unless the run's hooks supply them (001 change 3, FR-005). Already present in the engine and verified by the event variable defaults test.
- [x] T044 Change `RunWith` to `RunWith(items, variables: Mapping[str, str] = {}, wait: bool = False)` in `src/bazzite_scheduler/engine/hooks.py`, and make `src/bazzite_scheduler/engine/launch.py` accept only `event_*` names in `variables` (else a run-level error) and take the lock like `WAIT_AND_RUN` when `wait` is true (001 change 4). Skip if already present.
- [x] T045 Add `--event TOKEN` and `--check-conditions` to `run`, accept `--trigger Event`, make the trigger-to-hooks rule pass the token to the Event factory, and add the hidden command `watch-events` (stub that exits 1 until US1) in `src/bazzite_scheduler/cli/main.py`, as in the 001 `contracts/cli.md` (001 change 5, FR-020); the `watch-events` handler imports nothing from `ui` (001 change 8). Skip if already present.
- [x] T046 Add the app-level marker `# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file.`, valid only for `bazzite-scheduler-events.service`, and the owned symlink folder `graphical-session.target.wants/` to `src/bazzite_scheduler/storage/owned_files.py` (001 change 6, research R24). Skip if already present.
- [x] T047 Add the notification id `ask-<workflow-id>` and the button action `app.answer-run` to `src/bazzite_scheduler/engine/notifications.py` (001 change 7, research R22). Already present and verified by the Ask notification tests.

**Changes to 002 and 003**

- [x] T048 Move the unit-name to app-ID mapping from Quit Application into `running_apps()` in `src/bazzite_scheduler/triggers/probes.py` and make `src/bazzite_scheduler/actions/apps.py` call it (002 change 1, research E7), checking off the matching 002 test update.

**Models, state, and probes**

- [x] T049 Implement `EventKind`, `ConditionKind`, `EventSpec`, `EventSettings`, `ConditionSpec`, `AutomaticOptions`, `DriveRef`, `DeviceRef`, `parse_event_settings`, `parse_options`, `default_event_settings` in `src/bazzite_scheduler/triggers/event_model.py`, citing data-model.md `EventSettings.events`, `EventSettings.if_running`, `EventSettings.cooldown_minutes`, `Event`, `Condition`, `TriggerSettings.conditions`, `TriggerSettings.ask_before_running`, and `TriggerSettings.notify_when_run`.
- [x] T050 Implement `check(workflow, caps)` in `src/bazzite_scheduler/triggers/event_model.py` returning `missing_event`, `bad_event`, `bad_conditions`, `no_working_event` with the field rules of data-model.md `Event` and `Condition`, and register `TYPE_RULES[WorkflowType.EVENT]` in `src/bazzite_scheduler/triggers/__init__.py`.
- [x] T051 Implement `event_label`, `condition_summary`, `list_summary`, `review_lines`, and `conditions_review_line` as lookup tables keyed by kind in `src/bazzite_scheduler/triggers/event_model.py` (research E10, E15; FR-007, FR-026, FR-027).
- [x] T052 [P] Implement `src/bazzite_scheduler/storage/event_state.py` (`last_start`, `armed`, `cooldown_hits`, `started`, pending events, answer files, mode 0600, atomic writes, deletion, one-hour cleanup of pending files), citing data-model.md `EventRunState.last_start`, `WatcherState.armed`, `WatcherState.cooldown_hits`, `WatcherState.started`, `PendingEvent`, and `AnswerFile` (FR-030).
- [x] T053 [P] Implement `PowerState(has_battery, on_ac, level)` and `power_state(root)` in `src/bazzite_scheduler/triggers/power.py`, replacing the `on_battery(root)` that 004 T147 would have built (research E3, analysis A16).
- [x] T054 Implement `Capabilities` and `capabilities(env, root)` in `src/bazzite_scheduler/triggers/probes.py` with no host call, and `session_kind(env)` (research E8, E17; FR-008).
- [x] T055 Implement `running_apps()` in `src/bazzite_scheduler/triggers/probes.py` (one `systemctl --user list-units --type=scope,service --state=active --plain --no-legend -o json 'app-*'` call through `host.bridge.run`, raising `HostError` subclasses for the caller to turn into "cannot be checked").

**Watcher unit and sync (004 change 2)**

- [x] T056 Add the watcher service render (marker line, `PartOf`, `After`, `WantedBy`, `Type=exec`, `ExecStart=/usr/bin/flatpak run --die-with-parent --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler watch-events`, `Restart=on-failure`, `RestartSec=4`, `TimeoutStopSec=10`) and `is_owned_name` for it in `src/bazzite_scheduler/triggers/units.py` (contracts/units.md, FR-010, FR-014).
- [x] T057 Make `sync`, `status`, and `remove_all` cover the watcher unit in `src/bazzite_scheduler/triggers/unit_sync.py` (desired when any workflow is trusted, enabled, of type `event`, and has no `no_working_event`; `only=<id>` still recomputes it; problem codes `watcher_missing`, `watcher_out_of_date`, `watcher_not_active`; restart count and last start from `show`; deleting a workflow deletes `events/<id>.json`; `remove_all` also switches Event workflows off), with the host commands of contracts/units.md.
- [x] T058 Add Event lines, the `event watcher` line, and the `--json` `watcher` object to `schedules status`, and "schedules, folder watches, and event triggers" to the help text of `schedules sync` and `schedules remove-all`, in `src/bazzite_scheduler/cli/main.py` (contracts/cli.md).

**Changes to 004** (plan "Changes needed in 004" items 1 and 4; the header part of item 3 is built in US3 and US7)

- [x] T059 Remove `only_on_ac_power` from `Schedule`, its default, its parse and serialize helpers, and its `check` in `src/bazzite_scheduler/triggers/schedule.py`, and the battery branch and `on_battery` reason from `src/bazzite_scheduler/triggers/schedule_run.py` (004 change 1, FR-021). 004's documents already carry this change (analysis A17), so no document edit is needed. The obsolete option was already absent from the implementation.
- [x] T060 Make `ScheduleRunHooks.before_start` call `triggers.automatic.pre_run` after the quiet and overlap checks and before returning the decision, in `src/bazzite_scheduler/triggers/schedule_run.py` (004 change 1, research E14).
- [x] T061 Create `src/bazzite_scheduler/triggers/automatic.py` with `AskResult`, the `pre_run(workflow, now, *, can_ask, trigger_line, ask)` signature of contracts/event-api.md, and the three steps as no-ops returning `None`; US3 fills conditions and US7 fills ask and notify.
- [x] T062 Remove the plugged-in switch from `src/bazzite_scheduler/ui/model/schedule_form.py` and `src/bazzite_scheduler/ui/schedule_header.py` (004 change 1). The form already omitted the switch.
- [x] T063 Make 004's `review_line` for `SCHEDULED` append `conditions_review_line(options)` when the workflow has conditions, in `src/bazzite_scheduler/triggers/schedule.py` (004 change 4, research E20).
- [x] T064 Run the new tests of this phase and `uv run pytest tests/unit && uv run ruff check . && uv run ruff format --check . && uv run mypy`, and fix every failure in the files this phase touched.

**Checkpoint**: 001 to 004 documents and code carry the 007 changes, the models parse every kind, the watcher unit syncs, and the `pre_run` hook point exists.

---

## Phase 4: User Story 1 - Run a workflow when the battery gets low (Priority: P1) MVP

**Goal**: An Event workflow with "Battery falls below N%" runs once per crossing through the event watcher, with the editor closed, and the trust, list, and diagnostics rules hold.

**Independent Test**: On a laptop or handheld, set the threshold just under the current level, unplug the charger, wait for the crossing: one run record "Event: Battery falls below N%" exists. On a desktop: the row shows "This computer has no battery" and the switch is off.

### Tests for User Story 1 (write first, they MUST fail)

- [x] T065 [P] [US1] Test `step()` for `battery_below` with fake readings (21 to 20 fires once, 15 and 10 do not, 25 then 19 fires again, 22 to 18 jump fires once, first reading never fires, a battery at 15% at start arms only after a reading above 20%, edited settings reset the arm flag by hash, two events of one workflow in one tick give the first in order) in `tests/unit/triggers/test_event_detect_battery.py`, citing research E10 and data-model.md `WatcherState.armed`.
- [x] T066 [P] [US1] Test the watcher loop with fake clock, fake probes, and fake `launch`: a workflow file change is picked up within one tick (folder mtime), untrusted and paused workflows are ignored, host-call probes run only for watched kinds, arm flags persist to `events/watcher.json` and a restart does not re-fire, the start line is logged, and a missing workflows folder returns 1, in `tests/unit/triggers/test_event_watch.py` (FR-012, FR-013, FR-015, research E2, E13).
- [x] T067 [P] [US1] Test `launch_run`: a pending file with mode 0600 and the fields of data-model.md `PendingEvent`, and exactly the contract `systemd-run` argv with separate entries, a UUID workflow id and a 32 hex token, refusing any other value before a host call, in `tests/unit/triggers/test_event_launch.py` (research E11, contracts/units.md).
- [x] T068 [P] [US1] Test `EventRunHooks`: missing, unreadable, or foreign pending file gives `Quiet`, switched-off or non-Event workflow gives `Quiet`, success gives `RunWith(items, variables, wait=(if_running == "queue"))`, the pending file is deleted, `last_start` is written only when the run starts, and `after_run` sends the failure notification only when `notify_on_failure` is on, in `tests/unit/triggers/test_event_run.py` (research E14).
- [x] T069 [P] [US1] Test that `run <id> --trigger Event --event <token>` writes a record with trigger `Event` and the label, exits 0 with the cli.md message for a missing pending file or an inactive workflow, and exits 7 with a skipped `already_running` record while another run is active, in `tests/integration/test_cli_event_run.py`.
- [x] T070 [P] [US1] Test that an imported Event workflow (`enabled` forced false, untrusted) is never given to the watcher, never gets the watcher unit, is refused by the runner with `needs_review` even with a valid pending file, and that its review screen lines list the events and conditions, in `tests/unit/triggers/test_event_run.py` (FR-028, SC-006).
- [x] T071 [P] [US1] Test the event form view-model for the power group (grouped "Add event" menu of all 20 kinds, add, remove, at most 10 events, threshold choices 5 to 95, capability note "This computer has no battery", switch disabled when no event can work, "Run when" sentence) in `tests/unit/ui_model/test_event_form_power.py` (FR-002, FR-008, FR-026).
- [x] T072 [P] [US1] Test the Event workflow state words of data-model.md (Needs review, Cannot work, Needs repair, Running, Paused, Watching with the summary and last run result) and the list row text in `tests/unit/ui_model/test_event_status.py` (FR-027).
- [x] T073 [P] [US1] Test the `EVENT` `TypeSupport` entry (tile "Event: Run when something happens", picker order Manual, Scheduled, Event, header factory, `row_status`) in `tests/unit/ui_model/test_event_form.py` (FR-001).
- [ ] T074 [P] [US1] [Bazzite] Test the event header widget for a battery event (switch row "Run on events", event row with threshold dropdown and remove button, "Add event" menu, capability note, accessible names) with broadway in `tests/ui/test_event_header.py`.
- [ ] T075 [P] [US1] [Bazzite] Test end to end that `sync_all` for an Event workflow creates the watcher unit on the host, `systemctl --user is-active` shows it active, and killing it restarts it within 5 s, in `tests/bazzite/test_us1_watcher.py` (FR-010, FR-014).

### Implementation for User Story 1

- [x] T076 [US1] Implement `Readings`, `Occurrence`, `ArmState`, `needed_probes`, and `step()` with the lookup table and the `battery_below` rule, first-reading and jump handling, hash-keyed arm flags, and the one-occurrence-per-workflow rule in `src/bazzite_scheduler/triggers/event_detect.py`, citing data-model.md `Event.battery_below` and `WatcherState.armed` (FR-004, FR-015).
- [x] T077 [US1] Implement `watch()` (5 s tick, folder and file `st_mtime_ns` check, reload of trusted, enabled Event workflows that pass `check`, probes only for `needed_probes`, `events/watcher.json` persistence, one log line per start and per launched run, `SIGTERM` exit 0) in `src/bazzite_scheduler/triggers/event_watch.py`, with `ponytail: polling watcher, move the costly probes to D-Bus signals in ui/ if SC-005 fails on the test machine` (research E1, E2, E13).
- [x] T078 [US1] Implement `launch_run(occurrence)` (pending file 0600 with `secrets.token_hex(16)`, validated `systemd-run --user --collect --quiet --unit=bazzite-scheduler-run-<token> -- ...` through `host.bridge.run`; event names and labels cut to 64 characters with control characters removed before they become variables, research E21) in `src/bazzite_scheduler/triggers/event_watch.py`, citing data-model.md `PendingEvent` (research E11).
- [x] T079 [US1] Implement `EventRunHooks` (`before_start`, `on_event`, `after_run`) and the token factory in `src/bazzite_scheduler/triggers/event_run.py`, and register `TRIGGER_HOOKS[Trigger.EVENT]` in `src/bazzite_scheduler/triggers/__init__.py`, citing data-model.md `EventRunState.last_start` (research E14).
- [x] T080 [US1] Replace the `watch-events` stub with `watch(WorkflowStore())`, add the `--trigger Event` hook wiring and the cli.md stderr messages in `src/bazzite_scheduler/cli/main.py`.
- [x] T081 [P] [US1] Implement the event form view-model (grouped menu table of all 20 kinds, add and remove, capability notes, state words, summary) in `src/bazzite_scheduler/ui/model/event_form.py`.
- [x] T082 [US1] Append the `EVENT` `TypeSupport` (tile, icon, summary through `list_summary`, header factory, `row_status`) to `TYPES` in `src/bazzite_scheduler/ui/types.py` (003 change 1, FR-001, FR-027).
- [x] T083 [US1] Build the Event header ("Run on events" `Adw.SwitchRow`, "Run when" sentence, event rows joined by "or", grouped "Add event" `Gtk.MenuButton`, threshold `Gtk.DropDown`, capability note, remove button, "If still running" inline choice, "Notify on failure" in More options) in `src/bazzite_scheduler/ui/event_header.py`; later stories add the controls of their kinds to its lookup table (FR-002, FR-026).
- [x] T084 [US1] Call `triggers.sync_all(all, only=id)` after the autosave and the switch of an Event workflow, and show the Repair banner entry for `watcher_*` problems and the "Managed by systemd" line with the watcher restart count and last start, in `src/bazzite_scheduler/ui/event_header.py` and `src/bazzite_scheduler/ui/app.py` (FR-014, 004 diagnostics section). Existing autosave and repair paths cover Event workflows; live GTK and Bazzite checks remain open separately.
- [ ] T085 [US1] [Bazzite] Run quickstart B2 rows US1 (desktop: no-battery note, switch off), Trust (import an Event workflow, no run until reviewed), and Restart (`systemctl --user kill --signal=SIGKILL bazzite-scheduler-events.service`, back within 5 s, diagnostics show restarts) on the test machine and record the results in a note at the end of this phase (SC-006, FR-014).
- [ ] T086 [US1] [Bazzite] [Hardware] Run quickstart B2 row US1 on a laptop or handheld (threshold just under the level, unplug; one record, none while it keeps falling, a new one after charging above and falling again; run starts within 5 s) and record it in a note at the end of this phase. Without a battery leave open and report "not run" (SC-001).

**Checkpoint**: User Story 1 works alone. This is the MVP.

---

## Phase 5: User Story 2 - Run a workflow when I step away and when I come back (Priority: P1)

**Goal**: "Idle for N minutes" and "Back from idle" fire once per idle period on GNOME, honor idle inhibitors, and say they do not work in Gaming Mode.

**Independent Test**: Set "Idle for 2 minutes" and leave the computer alone: a run starts after 2 minutes; a "Back from idle" workflow runs when the mouse moves.

### Tests for User Story 2 (write first, they MUST fail)

- [ ] T087 [P] [US2] Test `idle_ms(source)` and `idle_inhibited(source)` on the saved GNOME and KDE `gdbus` replies, an unknown source returning None, and a host error giving None, in `tests/unit/triggers/test_probes_idle.py` (research E4).
- [x] T088 [P] [US2] Test `step()` for `idle` (fires once per period, re-arms when idle drops below N, inhibitor blocks it unless `ignore_inhibitors`) and `back_from_idle` (needs a previous idle period of at least N minutes, once per period, default 5), in `tests/unit/triggers/test_event_detect_idle.py`.
- [x] T089 [P] [US2] Test the idle poll cadence (`min(time to nearest threshold, 60 s)`, never under 5 s, every 5 s while idle with a Back from idle event waiting, no idle call while only other kinds are watched) in `tests/unit/triggers/test_event_watch_idle.py` (research E4, E13).
- [x] T090 [P] [US2] Test the idle part of the event form view-model (minutes choices 1, 2, 5, 10, 15, 30, 60, default 15 and 5, the "Count as idle even when an app keeps the screen awake" switch, note "Does not work in Gaming Mode" and "Does not work on this desktop") in `tests/unit/ui_model/test_event_form_idle.py`.
- [ ] T091 [P] [US2] [Bazzite] Test on the host that "Idle for 1 minute" fires once within 5 s of the minute and not again until input resumes, in `tests/bazzite/test_us2_idle.py`.

### Implementation for User Story 2

- [x] T092 [US2] Implement `idle_ms` and `idle_inhibited` in `src/bazzite_scheduler/triggers/probes.py` with the `gdbus` argv of research E4 per `idle_source`.
- [x] T093 [US2] Add the `idle` and `back_from_idle` rules and the last idle period to `step()` in `src/bazzite_scheduler/triggers/event_detect.py`, citing data-model.md `Event.idle` and `Event.back_from_idle`.
- [x] T094 [US2] Add the adaptive idle polling and the "idle probe needed" rule to `needed_probes` and `watch()` in `src/bazzite_scheduler/triggers/event_detect.py` and `src/bazzite_scheduler/triggers/event_watch.py`.
- [x] T095 [US2] Add the idle controls (minutes dropdown, ignore-inhibitors switch, capability note) to the lookup tables of `src/bazzite_scheduler/ui/model/event_form.py` and `src/bazzite_scheduler/ui/event_header.py`.
- [ ] T096 [US2] [Bazzite] Run quickstart B2 row US2 (idle 2 minutes, back from idle with 1 minute minimum, then a full-screen video) on the test machine and record the result in a note at the end of this phase (SC-001).
- [ ] T097 [US2] [GamingMode] Check on a deck image that the idle rows show "Does not work in Gaming Mode" and never fire, and record it in a note at the end of this phase.
- [ ] T098 [US2] [KDE] Run the idle checks of quickstart B2 row US2 on a KDE machine and record the result, or the KDE fallback decision recorded by T019, in a note at the end of this phase.

**Checkpoint**: User Stories 1 and 2 work independently.

---

## Phase 6: User Story 3 - Only run when the conditions are right (Priority: P1)

**Goal**: Scheduled, Event, and Folder Action workflows check their conditions before an automatic run, skip with a record naming the failed conditions, and never notify; manual runs ignore conditions unless `--check-conditions` is given.

**Independent Test**: Add "Plugged in" and "No game is running" to a scheduled workflow, start a game, wait for the time: a skipped record "Conditions not met: No game is running" exists and no notification appeared.

### Tests for User Story 3 (write first, they MUST fail)

- [x] T099 [P] [US3] Test `evaluate()` true and false for each of the 17 condition kinds with a fake `Probe`, failed names in workflow order, probes read at most once per check and only when needed, in `tests/unit/triggers/test_conditions_evaluate.py` (FR-017, FR-018, research E15).
- [x] T100 [P] [US3] Test `time_between` (same day, across midnight with 23:30 in 22:00 to 07:00 passing, boundaries, `start == end` refused by `check`) and `weekdays` with a fixed local time in `tests/unit/triggers/test_conditions_time.py` (US3.4).
- [x] T101 [P] [US3] Test that a condition that cannot be evaluated (no battery, no Wi-Fi adapter, no idle source, Steam missing, host call failed) counts as not met and its name gets " (cannot be checked on this computer)" in `tests/unit/triggers/test_conditions_unavailable.py` (FR-022).
- [x] T102 [P] [US3] Test `default_route_interface`, `active_wifi_name`, `is_metered` (`yes`, `yes (guessed)`, `no`), `known_wifi_networks` (names with `:` and `\` unescaped), and `steam.parse_vdf` and `running_app_id` on the saved outputs, in `tests/unit/triggers/test_probes_network.py` and `tests/unit/triggers/test_steam_vdf.py` (research E6, E8).
- [x] T103 [P] [US3] Test the conditions step of `pre_run` (all true gives `None`, failures give `Skip("conditions_not_met", "Conditions not met: <names>")`, no notification on the skip, no conditions means always run) in `tests/unit/triggers/test_automatic_conditions.py` (FR-018, FR-019).
- [x] T104 [P] [US3] Test `ConditionCheckHooks` (conditions only, no ask, no notify, otherwise `RUN`) and that a manual run without `--check-conditions` never reads a probe, in `tests/unit/triggers/test_condition_check_hooks.py` (FR-020).
- [x] T105 [P] [US3] Test that `run <id> --check-conditions` with unmet conditions writes a skipped `conditions_not_met` record, prints the message to stderr, and exits 0, and that a workflow with no conditions runs as usual, in `tests/integration/test_cli_check_conditions.py`.
- [x] T106 [P] [US3] Test that the Schedule hook skips with `conditions_not_met` and not `on_battery` when "Plugged in" fails on a fake battery tree, in `tests/unit/triggers/test_schedule_conditions.py` (FR-021).
- [x] T107 [P] [US3] Test the conditions form view-model (grouped "Add condition" menu, add, remove, at most 10, weekday chips Monday first, time entries, capability warnings per FR-022, "Only if all of these are true" sentence, the note that "On these days" uses the date of the trigger moment when a "Between" window crosses midnight, research E15) in `tests/unit/ui_model/test_conditions_form.py` (FR-016).
- [x] T108 [P] [US3] Test Convert To between Scheduled, Event, and Folder Action keeps `conditions`, `ask_before_running`, and `notify_when_run` and replaces only the type object, in `tests/unit/ui_model/test_event_form.py` (FR-029).
- [ ] T109 [P] [US3] [Bazzite] Test the conditions section widget inside the event header and the schedule header (add, remove, weekday chips, time entries, warning row, accessible names) with broadway in `tests/ui/test_conditions_section.py`.
- [ ] T110 [P] [US3] [Bazzite] Test on the host that a scheduled workflow with an unmet condition leaves a skipped record naming it and sends no notification in 10 of 10 tries, in `tests/bazzite/test_us3_conditions.py` (SC-003).

### Implementation for User Story 3

- [x] T111 [US3] Implement `default_route_interface`, `active_wifi_name`, `is_metered`, `known_wifi_networks` in `src/bazzite_scheduler/triggers/probes.py` (with `-e yes` unescaping), and `parse_vdf` and `running_app_id` in `src/bazzite_scheduler/triggers/steam.py` (research E6, E8).
- [x] T112 [US3] Implement `Probe` and `evaluate()` as a lookup table per condition kind in `src/bazzite_scheduler/triggers/conditions.py`, citing data-model.md `Condition.time_between` and `Condition.weekdays` (research E15).
- [x] T113 [US3] Fill the conditions step of `pre_run` in `src/bazzite_scheduler/triggers/automatic.py`.
- [x] T114 [US3] Implement `ConditionCheckHooks` in `src/bazzite_scheduler/triggers/event_run.py` and the `--check-conditions` wiring in `src/bazzite_scheduler/cli/main.py` (FR-020).
- [x] T115 [P] [US3] Implement the conditions form view-model in `src/bazzite_scheduler/ui/model/conditions_form.py`.
- [x] T116 [US3] Build the shared Conditions section ("Only if all of these are true", rows joined by "and", grouped "Add condition" menu, weekday toggle chips, two time entries, remove buttons, warning rows) in `src/bazzite_scheduler/ui/conditions_section.py`.
- [x] T117 [US3] Include the Conditions section in the Event header (`src/bazzite_scheduler/ui/event_header.py`) and in 004's schedule header (`src/bazzite_scheduler/ui/schedule_header.py`, 004 change 3), and add the plugged-in explanation for users of the removed switch to its tooltip.
- [x] T118 [US3] Apply the Convert To exception (keep `conditions`, `ask_before_running`, `notify_when_run`; replace only `schedule`, `event`, or `folder`) in `src/bazzite_scheduler/ui/model/document.py` (003 change 2, FR-029).
- [ ] T119 [US3] [Bazzite] Run quickstart B2 row US3 (scheduled every minute with "No game is running" and "Plugged in", start a game; an Event workflow with an excluded "Between" window; Run button runs, `BS run <id> --check-conditions` skips) and record the result in a note at the end of this phase.
- [ ] T120 [US3] [Bazzite] [Hardware] Check "On battery", "Plugged in", and the battery level conditions against a real battery by unplugging and replugging, and record the result; without a battery leave open and report "not run".

**Checkpoint**: User Stories 1 to 3 (all P1) work independently. Conditions apply to Scheduled and Event workflows; 005 adds Folder Actions later.

---

## Phase 7: User Story 4 - Run a workflow when a game or app opens or closes (Priority: P2)

**Goal**: "App opened", "App closed", "Game started", and "Game closed" fire once per change with the app or game name as a variable and a text item on open or start.

**Independent Test**: Pick "Game started" with an installed Steam game and start it from Steam in Desktop Mode: a run starts within 5 s; quit it and a "Game closed" workflow runs.

### Tests for User Story 4 (write first, they MUST fail)

- [x] T121 [P] [US4] Test `installed_games(home, media)` (two libraries, Proton, `Steam Linux Runtime`, and redistributables left out) and `game_name` ("Non-Steam game" for an unknown ID) in `tests/unit/triggers/test_steam_games.py` (research E8). Covered by `tests/unit/triggers/test_steam_vdf.py` and its two-library fixtures.
- [x] T122 [P] [US4] Test `step()` for `app_opened`, `app_closed` (last unit gone), `game_started`, `game_closed` (specific game and Any, change to another ID counts as close then start), including `${event_app_name}`, `${event_game_name}`, `${event_game_id}` and the text item, in `tests/unit/triggers/test_event_detect_changes.py` (FR-005, FR-006).
- [x] T123 [P] [US4] Test that the watcher parses `registry.vdf` only when its mtime changed and runs `running_apps()` only while an app event is watched, in `tests/unit/triggers/test_event_watch_apps.py` (research E8, E13).
- [x] T124 [P] [US4] Test the apps and games part of the event form view-model (picker lists, "Any game", "Not installed" note keeping name and App ID, "Steam is not installed" note, switch rules) in `tests/unit/ui_model/test_event_form_apps.py` (FR-008, edge cases).
- [ ] T125 [P] [US4] [Bazzite] Test on the host that opening an app from the launcher fires "App opened" within 5 s and an app started from a terminal does not, in `tests/bazzite/test_us4_apps.py` (US4.4).

### Implementation for User Story 4

- [x] T126 [US4] Implement `installed_games` and `game_name` in `src/bazzite_scheduler/triggers/steam.py` and wire the registry-mtime cache (and the `pgrep` fallback only if T014 chose it) into the readings of `src/bazzite_scheduler/triggers/event_watch.py`.
- [x] T127 [US4] Add the four app and game rules, their variables, and the text item to `step()` in `src/bazzite_scheduler/triggers/event_detect.py`, citing data-model.md `Event.app_opened`, `Event.app_closed`, `Event.game_started`, and `Event.game_closed`.
- [x] T128 [US4] Build the app and game pickers (popover with search entry and "Any" for games, worker thread loading from 002's installed-app list and `installed_games`) in `src/bazzite_scheduler/ui/event_pickers.py` and add their rows to `src/bazzite_scheduler/ui/model/event_form.py` and `src/bazzite_scheduler/ui/event_header.py` (FR-026).
- [ ] T129 [US4] [Bazzite] Run quickstart B2 row US4 (App opened Text Editor, Game started and Game closed with an installed game, terminal start) on the test machine and record the result in a note at the end of this phase (SC-001).

**Checkpoint**: User Stories 1 to 4 work independently.

---

## Phase 8: User Story 5 - Run a workflow when a drive or controller is connected (Priority: P2)

**Goal**: Storage connected and removed events and Bluetooth connected and disconnected events fire once per change, with the mount folder as a file item and the drive or device name as a variable.

**Independent Test**: Choose "Storage connected: any" and insert a USB stick: a run starts after it is mounted with the mount folder as its input item.

### Tests for User Story 5 (write first, they MUST fail)

- [x] T130 [P] [US5] Test `mounted_drives` (`os.path.ismount` filter on a fake `/run/media/<user>`), `drive_ids` on the saved `lsblk -J` output, and `bluetooth_devices` on the saved `busctl --json=short` reply (address, name or alias, paired, connected; no `Adapter1` means no adapter) in `tests/unit/triggers/test_probes_devices.py` (research E9). Tests use simulated replies. The live host reply checks remain open in Phase 2.
- [x] T131 [P] [US5] Test `step()` for `storage_connected` (one file item, `event_drive_name`), `storage_removed` (UUID from the watcher's own memory, no items), `bluetooth_connected`, and `bluetooth_disconnected` (chosen or Any), in `tests/unit/triggers/test_event_detect_devices.py` (FR-006).
- [x] T132 [P] [US5] Test the devices part of the event form view-model (drive and device pickers with "Any", chosen drives kept in the list, "Not found on this computer" note, "This computer has no Bluetooth adapter") in `tests/unit/ui_model/test_event_form_devices.py`.
- [ ] T133 [P] [US5] [Bazzite] [RemovableDrive] Test on the host that inserting and removing a USB stick gives one run each, with the mount folder as input on insert, in `tests/bazzite/test_us5_storage.py`.

### Implementation for User Story 5

- [x] T134 [US5] Implement `mounted_drives`, `drive_ids`, and `bluetooth_devices` in `src/bazzite_scheduler/triggers/probes.py` (one `lsblk` call per new mount, one `busctl` call per tick only while a Bluetooth event is watched).
- [x] T135 [US5] Add the four device rules, the remembered mount-to-UUID map, and the items and variables to `step()` in `src/bazzite_scheduler/triggers/event_detect.py`, citing data-model.md `Event.storage_connected`, `Event.storage_removed`, `Event.bluetooth_connected`, and `Event.bluetooth_disconnected`.
- [x] T136 [US5] Add the drive and Bluetooth device pickers to `src/bazzite_scheduler/ui/event_pickers.py` and their rows to `src/bazzite_scheduler/ui/model/event_form.py` and `src/bazzite_scheduler/ui/event_header.py`.
- [ ] T137 [US5] [Bazzite] [RemovableDrive] Run quickstart B2 row US5 storage (connected Any, removed that stick) and record the result in a note at the end of this phase; leave open without a USB stick.
- [ ] T138 [US5] [Bazzite] [Hardware] Run quickstart B2 row US5 Bluetooth (connected and disconnected with `${event_device_name}`) and record the result; without a Bluetooth adapter leave open and report "not run".

**Checkpoint**: User Stories 1 to 5 work independently.

---

## Phase 9: User Story 6 - Power, sleep, network, and mode events (Priority: P2)

**Goal**: Battery rises above, charger connected and disconnected, wake from sleep, network and Wi-Fi events, and session started events fire once per occurrence.

**Independent Test**: Cause each event on the test machine and see one run record naming it.

### Tests for User Story 6 (write first, they MUST fail)

- [x] T139 [P] [US6] Test `step()` for `battery_above` (fires when the level reaches N, re-arms below N) and `charger_connected` and `charger_disconnected` (every change, `event_battery_level` set) in `tests/unit/triggers/test_event_detect_power.py`.
- [x] T140 [P] [US6] Test `sleep_gap` and the wake flow with fake clock pairs (30 s gap fires after the network wait of at most 10 s, a second gap during the wait cancels, a gap under 10 s is ignored) in `tests/unit/triggers/test_event_wake.py` (research E5, dark wake).
- [x] T141 [P] [US6] Test `step()` for `network_connected`, `network_disconnected`, `wifi_joined`, `wifi_left` (chosen name or Any, `event_network_name`), the `nmcli` call only on a route or interface change and every 60 s on Wi-Fi with a Wi-Fi event watched, in `tests/unit/triggers/test_event_detect_changes.py and test_event_watch_network.py`.
- [x] T142 [P] [US6] Test `session_started` (fires once at watcher start for the current `session_kind`, only for the matching kind) in `tests/unit/triggers/test_event_detect_session.py`.
- [x] T143 [P] [US6] Test the power, sleep, session, and network parts of the event form view-model (Wi-Fi picker with "Any", "This computer has no Wi-Fi adapter", session choice Desktop Mode or Gaming Mode) in `tests/unit/ui_model/test_event_form_network.py`.
- [ ] T144 [P] [US6] [Bazzite] Test on the host that unplugging and replugging the network cable gives one run each and that a suspend and wake gives one "Wake from sleep" run after the network is back, in `tests/bazzite/test_us6_network_wake.py`.

### Implementation for User Story 6

- [x] T145 [US6] Add the `battery_above`, charger, wake, network, Wi-Fi, and `session_started` rules to `step()` in `src/bazzite_scheduler/triggers/event_detect.py`, citing data-model.md `Event.battery_above`, `Event.charger_connected`, `Event.wake`, `Event.wifi_joined`, and `Event.session_started`.
- [x] T146 [US6] Implement `sleep_gap`, the `CLOCK_BOOTTIME` versus `monotonic` check, and the network wait in `src/bazzite_scheduler/triggers/probes.py` and `src/bazzite_scheduler/triggers/event_watch.py` (research E5).
- [x] T147 [US6] Fire "Session started: <kind>" once at watcher start (or use the session fallback if T016 or T017 chose it) in `src/bazzite_scheduler/triggers/event_watch.py`.
- [x] T148 [US6] Add the Wi-Fi picker (known networks, "Any") to `src/bazzite_scheduler/ui/event_pickers.py` and the rows of all events of this phase to `src/bazzite_scheduler/ui/model/event_form.py` and `src/bazzite_scheduler/ui/event_header.py`.
- [ ] T149 [US6] [Bazzite] Run quickstart B2 row US6 (network cable, suspend and wake, log out and in for Session started: Desktop Mode) on the test machine and record the result in a note at the end of this phase (SC-001).
- [ ] T150 [US6] [Bazzite] [Hardware] Run quickstart B2 row US6 for charger events and Wi-Fi joined and left on a machine that has them, and record the result; leave open and report "not run" otherwise.
- [ ] T151 [US6] [GamingMode] Check "Session started: Gaming Mode" on a deck image and record the result in a note at the end of this phase.

**Checkpoint**: all 20 event kinds work on supported hardware.

---

## Phase 10: User Story 7 - Ask before running, notify, and cooldown (Priority: P3)

**Goal**: "Ask before running" shows a notification with Run and Skip, "Notify when run" shows a running notification with Stop, and "Cooldown" blocks repeats without a record.

**Independent Test**: With "Ask before running" on, trigger the event, press Skip: a skipped record "Skipped by you" exists.

### Tests for User Story 7 (write first, they MUST fail)

- [x] T152 [P] [US7] Test `ask_by_notification` with a fake notify sender and answer file (Run, Skip, no answer after 120 s on a fake clock, one-second checks, answer file deleted, notification id `ask-<workflow-id>`, title, body, two buttons with targets `<token>/run` and `<token>/skip`) in `tests/unit/triggers/test_automatic_ask.py` (FR-024, research E16).
- [x] T153 [P] [US7] Test the order conditions, ask, notify in `pre_run`; `can_ask` false or Gaming Mode gives `no_answer` at once; reasons and messages "Skipped by you." and "No answer."; "<name> is running" notification with a Stop button and id `running-<workflow-id>`; no notification on any skip; a second trigger while a question for the same workflow waits ends `Quiet` with no record (`asks/<workflow-id>.waiting`, ignored when older than 3 minutes), in `tests/unit/triggers/test_automatic_order.py` (FR-019, FR-024, research E14).
- [x] T154 [P] [US7] Test `cooldown_blocks` (6 values, counted from `last_start`, no launch, no record, `cooldown_hits` counted, a skipped trigger does not start a cooldown) in `tests/unit/triggers/test_event_cooldown.py` (FR-025, research E12). Boundary, launch, and hit-count coverage exists in `test_event_watch.py`; complete the remaining cases.
- [ ] T155 [P] [US7] [Bazzite] Test that the `app.answer-run` action accepts only `^[0-9a-f]{32}/(run|skip)$`, writes `asks/<token>` with mode 0600, ignores any other target, and does nothing for a late press, in `tests/ui/test_answer_run_action.py`.
- [x] T156 [P] [US7] Test the options part of the form view-models ("Ask before running" and "Notify when run" for Event and Scheduled, "Cooldown" six values for Event only, defaults off) in `tests/unit/ui_model/test_automatic_options_form.py` (FR-023).
- [ ] T157 [P] [US7] [Bazzite] Test on the host that a cooldown of 10 minutes gives one run for three network events and no extra records, in `tests/bazzite/test_us7_cooldown.py`.

### Implementation for User Story 7

- [x] T158 [US7] Implement `ask_by_notification` (send through 001's `notify` command, poll `asks/<token>` every second for up to 120 s, the `asks/<workflow-id>.waiting` marker of research E16) and fill the ask and notify steps of `pre_run` in `src/bazzite_scheduler/triggers/automatic.py`, with `ponytail: stale ask notification, add a withdraw call to the notify command if users report confusion`. The running notice is sent on RunStarted after acquiring the lock, so a lock skip sends no notice.
- [x] T159 [US7] Implement `cooldown_blocks` and the `cooldown_hits` count in `src/bazzite_scheduler/triggers/event_watch.py`.
- [x] T160 [US7] Implement the app action `app.answer-run(s)` in `src/bazzite_scheduler/ui/app.py` (003 change 3), validating the target before writing the answer file.
- [x] T161 [US7] Add the options rows ("Ask before running", "Notify when run", "Cooldown" `Adw.ComboRow`) to the Event header and to "More options" of 004's schedule header in `src/bazzite_scheduler/ui/event_header.py`, `src/bazzite_scheduler/ui/schedule_header.py`, `src/bazzite_scheduler/ui/model/event_form.py`, and `src/bazzite_scheduler/ui/model/schedule_form.py`; show the cooldown hit count in the diagnostics lines.
- [ ] T162 [US7] [Bazzite] Run quickstart B2 row US7 (Ask on a USB or network event: Skip, then Run, then ignore for 2 minutes; Notify when run with Stop; cooldown 10 minutes) on the test machine and record the result in a note at the end of this phase.
- [ ] T163 [US7] [GamingMode] Check that "Ask before running" gives "No answer" at once in Gaming Mode and record it in a note at the end of this phase.

**Checkpoint**: All user stories work independently.

---

## Phase 11: Polish and Cross-Cutting Concerns

**Purpose**: Documentation, security review, resource and user checks, cleanup, and the quality gates.

- [x] T164 [P] Update `README.md` "Known limits" (create the section if it does not exist yet, analysis A15) with: idle events and conditions do not work in Gaming Mode; controller activity is not read directly (a game or Steam that keeps the screen awake counts as active); apps started from a terminal are not seen; KDE idle is untested until a KDE machine checks it (plan "Spec notes for the owner", spec US4.4, research E4).
- [x] T165 [P] Add the watcher to the "Removing schedules" section of `README.md` (`systemctl --user disable --now bazzite-scheduler-events.service` before `flatpak uninstall`, or `bazzite-scheduler schedules remove-all --yes`) as in `specs/007-event-triggers/contracts/units.md` "Manual removal".
- [x] T166 Confirm `tests/unit/test_architecture.py` passes: no `gi` import in `triggers` or `storage`, no process started outside `host/bridge.py`, `engine` imports nothing from `triggers`, and `cli.main`'s `watch-events` handler imports nothing from `ui`.
- [x] T167 Review the code of this feature (`src/bazzite_scheduler/triggers/event_watch.py`, `event_run.py`, `automatic.py`, `probes.py`, `steam.py`, the pending and answer files in `src/bazzite_scheduler/storage/event_state.py`, and the `app.answer-run` action) with the vendored security audit skill in guidance mode (`.agents/skills/security-audit/`, AGENTS.md "Security review") before the PR, fix confirmed findings, and summarize them in the PR without committing the raw run. Source review found no confirmed security findings; host-dependent behavior remains unverified.
- [ ] T168 [Bazzite] Run quickstart B3: ten Event workflows covering every kind the machine supports, all on, for one hour; record average CPU (`CPUUsageNSec` over elapsed time under 1%) and `MemoryCurrent` (under 50 MB) from `systemctl --user show bazzite-scheduler-events.service` in the PR (FR-013, SC-005). If the budget fails, raise the interval of the costly probe to 10 s as research E13 says and tell the owner.
- [ ] T169 [Bazzite] Run quickstart B2 row Reboot (editor closed, reboot, log in, trigger an event) and record that the run fires (SC-002, FR-009).
- [ ] T170 [Bazzite] Run the 10-of-10 repeat for one event kind of each group (power, activity, apps, network, devices) and record that each occurrence starts exactly one run within 5 s, listing the groups the hardware could not check (SC-001, FR-011).
- [ ] T171 Check SC-004 with a person new to the app: build "When the SD card is connected, copy photos, only if plugged in" in under 2 minutes without help, and note the time in the PR.
- [ ] T172 [GamingMode] Check that the watcher runs in Gaming Mode and a non-idle event fires there, and record it with the other `[GamingMode]` notes (FR-009).
- [ ] T173 [Bazzite] Run `BS schedules remove-all --yes` and confirm `ls ~/.config/systemd/user/` shows no `bazzite-scheduler-*` file and no `bazzite-scheduler-run-*` unit remains after all Bazzite tests.
- [x] T174 Run `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` and fix every failure in the files this feature touches.
- [x] T175 Run quickstart part A (`uv run pytest tests/unit/triggers tests/unit/ui_model`) and write the report of the highest level reached (builds, tested, run), naming every row that could not be checked: each `[Hardware]` row (battery, Wi-Fi, Bluetooth), each `[KDE]`, `[GamingMode]`, and `[RemovableDrive]` row.
  Tested in Cloud: 817 trigger and editor model tests passed. The full suite passed 1,892 tests with 53 skips; nine additional schedule-form cases passed in the focused follow-up. Ruff and mypy passed using the existing virtual environment because `uv run` could not reach its build dependency index. Live Bazzite, battery, Wi-Fi, Bluetooth, removable drive, KDE, Gaming Mode, and user-timing checks remain not run.

## Dependencies and Execution Order

### Phase Dependencies

- **Phase 1 Setup**: no dependencies.
- **Phase 2 Bazzite Verification**: needs the test machine. Tasks that parse host output wait for their fixture; schema, model, label, run-record, and CLI-option tasks of Phase 3 may start in parallel. A failed item without a fallback stops dependent work.
- **Phase 3 Foundational**: depends on Phase 1 and, for probe and sync tasks, on Phase 2. Blocks all user stories.
- **Phase 4 US1**: depends on Phase 3. This is the MVP (the event watcher end to end with battery events).
- **Phase 5 US2** and **Phase 9 US6** extend `event_detect.py`, `probes.py`, `event_watch.py`, `event_form.py`, and `event_header.py` from US1, so they run after US1.
- **Phase 6 US3** (conditions) depends on Phase 3 and on the header of US1 for the Event header; it fills the `pre_run` skeleton and builds probes and `steam.parse_vdf` that US4 and US6 reuse, so do US3 before US4 and US6.
- **Phase 7 US4** and **Phase 8 US5** depend on US1; US4 also uses the Steam parsing from US3.
- **Phase 10 US7** (ask, notify, cooldown) depends on US1 and on US3's `pre_run`.
- **Phase 11 Polish**: depends on the stories wanted for release.

### Within Each Story

- Unit tests first and failing, then engine code, then view-model, then widget, then the `[Bazzite]`, `[Hardware]`, `[KDE]`, `[GamingMode]`, and `[RemovableDrive]` checks.
- `event_detect.py`, `event_watch.py`, `probes.py`, `event_model.py`, `automatic.py`, `event_run.py`, `event_form.py`, `event_header.py`, `event_pickers.py`, and `cli/main.py` get several tasks across the plan, so their tasks are never `[P]` with each other.
- Tests marked `[P]` touch one new file each, so they can be written together.
- The header parts of 004 change 3 are split: the Conditions section is added in Phase 6 and the Ask and Notify switches in Phase 10, because those pieces are built there.

### Parallel Opportunities

- Phase 1: the markers, the fakes, and all fixtures.
- Phase 2: the `[P]` verification tasks that need different hardware.
- Phase 3: all test tasks together, then `event_state.py`, `power.py`, the 001 document edits, and the watcher unit render.
- Each story: all of its test tasks together, and the view-model files once their tests exist.

### Parallel Example: Phase 3 tests

```text
Task: "Test parse_event_settings in tests/unit/triggers/test_event_model.py"
Task: "Test check() issues in tests/unit/triggers/test_event_check.py"
Task: "Test labels and summaries in tests/unit/triggers/test_event_labels.py"
Task: "Test storage/event_state.py in tests/unit/storage/test_event_state.py"
Task: "Test power_state in tests/unit/triggers/test_power.py"
Task: "Test the watcher unit render in tests/unit/triggers/test_units_watcher.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Complete Phase 1 and the verification Phase 2 (stop at a failed item without a fallback).
2. Complete Phase 3 (tests first).
3. Complete Phase 4 (US1).
4. Stop and validate: US1 on the test machine with the editor closed, plus the Trust and Restart rows.

The release `v0.1.0` (analysis order) needs 004 and 007 together; the P1 stories (US1 to US3) are the 007 part of that MVP.

### Incremental Delivery

1. Setup, verification, Foundation, then US1 gives the event watcher.
2. Add US2 (idle) and US3 (conditions) to complete the P1 scope.
3. Add US4 (apps and games), US5 (drives and Bluetooth), and US6 (power, sleep, network, mode) for the P2 scope.
4. Add US7 (ask, notify, cooldown).
5. Polish, security review, and report the level reached.

### Report rule

Every report of finished work names the highest level reached: builds, tested, run, released (constitution, Development Workflow).
Rows that need a battery, Wi-Fi or Bluetooth adapter, a USB drive, a Gaming Mode session, or a KDE machine stay open and are named as "not run".

---

## Coverage: Requirement to tasks

| Requirement | Tasks |
|-------------|-------|
| FR-001 | T041, T073, T082 |
| FR-002 | T071, T081, T083 |
| FR-003 | T028, T030, T049, T051, T065, T093, T127, T135, T145 |
| FR-004 | T065, T076, T088, T122, T131, T139 |
| FR-005 | T023, T043, T122, T131, T141 |
| FR-006 | T122, T127, T131, T135 |
| FR-007 | T022, T042, T068, T069 |
| FR-008 | T029, T033, T050, T054, T071 |
| FR-009 | T017, T151, T169, T172 |
| FR-010 | T035, T036, T056, T057, T075 |
| FR-011 | T086, T091, T140, T170 |
| FR-012 | T066, T077 |
| FR-013 | T066, T077, T123, T168 |
| FR-014 | T037, T057, T075, T084, T085 |
| FR-015 | T065, T066, T076 |
| FR-016 | T107, T116, T117 |
| FR-017 | T099, T111, T112 |
| FR-018 | T099, T103, T113 |
| FR-019 | T103, T110, T113, T153 |
| FR-020 | T025, T045, T104, T105, T114 |
| FR-021 | T038, T059, T060, T062, T106 |
| FR-022 | T101, T107, T112 |
| FR-023 | T028, T041, T156, T161 |
| FR-024 | T152, T153, T155, T158, T160, T162, T163 |
| FR-025 | T154, T157, T159 |
| FR-026 | T030, T071, T083, T128, T136, T148 |
| FR-027 | T030, T051, T072, T082 |
| FR-028 | T051, T063, T070, T085 |
| FR-029 | T108, T118 |
| FR-030 | T031, T041, T052 |
| FR-031 | T040, T167 |
| SC-001 | T086, T096, T129, T149, T170 |
| SC-002 | T075, T169 |
| SC-003 | T110, T119 |
| SC-004 | T171 |
| SC-005 | T077, T168 |
| SC-006 | T070, T085 |

---

## Notes

- [P] tasks touch different files and have no dependency on an unfinished task.
- Changes needed in 005 are not tasks here: 005 is implemented after 007 and does them itself (analysis A16).
- 004's plugged-in tasks (T140, T141 battery part, T142 battery part, T144 plugged-in part, T147 to T152 plugged-in parts of `specs/004-scheduled-workflows/tasks.md`) are skipped there and done here (analysis A16); check them off with a note when 004 is merged without them.
- Plan additions that the plan did not list: `ui/model/convert.py` is the assumed home of 003's Convert To rule, and `tests/fixtures/host_output/` holds the real host outputs captured in Phase 2.
- A task is done when its tests pass and the file is formatted, linted, and type checked.

## Phase 12: Convergence

- [X] T176 [Convergence] HIGH — Reject pending occurrences when the saved event at the captured index has changed, including reorder and replacement. Pass an event identity through the watcher and pending store, and cover a save between detection and consumption. (source: FR-012, FR-015; gap: partial)
- [X] T177 [Convergence] HIGH — Keep workflow reloads on the five-second cadence when event probes or dispatch take time. Add a fake-clock regression for processing time and keep the resource and latency measurements on the Bazzite verification list. (source: FR-012, SC-005, T077, T168; gap: partial)
- [X] T178 [Convergence] MEDIUM — Show the stored event label in run history, logs, and the external run notification. Preserve a readable generic Event label for older records and test both cases. (source: FR-007; gap: partial)
- [X] T179 [Convergence] MEDIUM — Carry the watcher's last restart time into the app's Repair diagnostics and cover the display when systemd has no restart timestamp. (source: FR-014, T084; gap: partial)
- [X] T180 [Convergence] MEDIUM — Exercise import trust through the CLI with a valid Event workflow and pending token. Verify that automatic invocations cannot prompt to approve the workflow, and that a reviewed but paused import stays inactive. (source: FR-028, SC-006, T070; gap: partial)
- [X] T181 [Convergence] LOW — Show when a saved game or device is missing from the current picker inventory and preserve the saved identifier when reopening the editor. (source: T124, T132; gap: partial)
