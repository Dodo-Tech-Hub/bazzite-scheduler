# Quickstart: validate Scheduled Workflows (004)

How to prove the feature works. Part A runs anywhere (macOS or the Bazzite distrobox) and reaches the "tested" level. Part B runs on the Bazzite test machine with the built Flatpak and is the only way to reach the "run" level (constitution, Testable Without a Desktop). Shapes and rules: [data-model.md](data-model.md), [contracts/](contracts/). Build and install commands: `AGENTS.md`.

## Part A: engine tests (no systemd needed)

```bash
uv run pytest tests/unit/triggers tests/unit/storage && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected to pass, at minimum:

| Area | Check |
|------|-------|
| Calendar mapping | Each kind of research S2 renders the expected `OnCalendar=` (golden files under `tests/fixtures/units/`). |
| Unit rendering | Name with `%`, `\`, a newline, and quotes gives a safe `Description=`; a non-UUID id raises. |
| Ownership | A file with an owned name but no marker, a marker whose id differs from the name, a symlink, and a user's `bazzite-scheduler-backup.service` are never listed as owned (001 research R24). |
| Parsers | `systemd-analyze calendar` outputs saved from the research probes (valid, never, invalid with hint, host in UTC) and a `list-timers --output=json` sample parse to the expected values. |
| Schedule check | Weekly with no day, Once in the past, bad expression characters, interval not allowed for the kind are refused with the spec messages. |
| Summary | Every row of the data-model summary table, in 12 and 24 hour format. |
| Hooks | Every path of the research S10 flowchart with a fake clock, fake `analyze_calendar`, fake power folder, and fake state file. |
| Battery | Fake `/sys/class/power_supply` trees: desktop (none), laptop on AC, laptop discharging, handheld on battery with a gamepad battery (`scope=Device`) charging. |
| Sync | With a fake unit folder and a fake `systemd` module: save, rename (description only), pause, resume (state reset), type change, delete, untrusted, orphan file, dangling symlink, not-owned file, Remove all. |
| Fixtures | v1 Manual and v1 Scheduled fixtures validate against 001's workflow schema version 1 and load; a Scheduled file with `trigger: {}` loads with issue `missing_schedule`; a run record with reason `conditions_not_met` validates (analysis A17). |
| DST note | `Europe/Berlin` with daily 02:30 gives the note; 08:00 gives none. |

## Part B: on Bazzite (`ssh dodolab@dodolab`)

Build and install the Flatpak as in `AGENTS.md`. `BS` below means `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler`; inside the distrobox prefix host commands with `distrobox-host-exec`. Use test workflows only (001 test actions with `BAZZITE_SCHEDULER_TEST_ACTIONS=1`, or 002 actions when present). Clean up with `BS schedules remove-all --yes` at the end.

### B1. Verify the open systemd facts first ([verify] items of research)

1. Create a Scheduled workflow "every minute" whose action sleeps 150 s (Run Test Command `sleep 150`), "If still running: Skip the new run". Expect: the first run, then exactly one run record "skipped / already_running" right after it ends, then the next run on time. This confirms research S10 (systemd fires once after a long run). If instead no skipped record appears, the S10 assumption is wrong: stop and revisit the design.
2. Same with "Run after the current one": two runs back to back, no skipped record.
3. Pause, wait past a time, resume: no immediate run (`clean --what=state`, research S8).
4. `systemctl --user show bazzite-scheduler-<id>.service -p ActiveState` during a run is `active`; `systemctl --user stop` on it gives a record "stopped" (research S3).
5. A Once schedule after it fired: note the `next` value in `systemctl --user list-timers --all --output=json` (research S5).

### B2. User stories

| Story | Steps | Expected |
|-------|-------|----------|
| US1 | Daily schedule 2 minutes ahead in the app, close the app, wait. Reboot, log in, repeat for the next minute. | Run records with trigger "Schedule" both times; list shows last result and next run (SC-002, SC-003 within 1 minute). |
| US2 | Each kind in the header. | Summaries and next 3 times as in the data model; blocked saves show the spec messages. |
| US3 | Catch-up on: daily time, suspend through it, wake. Catch-up off: same. | On: exactly one run within 2 minutes of wake (SC-004). Off: no run and no record; the system log has the "missed its time" line (`journalctl --user -u bazzite-scheduler-<id>.service`). |
| US3 | Random delay 5 minutes on every-15-minutes. | Starts between 0 and 5 minutes after each quarter hour. |
| US4 | A schedule whose action fails, app closed. | Notification appears; activating it opens the app on that run's log. Turn the switch off: no notification, history still shows the failure. |
| US5 | `BS schedules status`, then delete `~/.config/systemd/user/bazzite-scheduler-<id>.timer` by hand; open the app. | Banner "Some schedules need repair"; Repair restores it; `schedules status` exits 0 (SC-007). |
| US5 | Import a Scheduled workflow file. | `ls ~/.config/systemd/user/` shows no new unit until review and switch on (SC-005). |
| US5 | Delete a scheduled workflow; Remove all schedules. | No `bazzite-scheduler-*` file or symlink left for it (SC-006). |
| US6 | Advanced `Mon..Fri 08:00`, `bogus`, `*-02-30 08:00`. | Valid with 5 times; "not valid" with reason; "never runs again". |
| US7 | Condition "Plugged in" (007), unplug a laptop or handheld. | Record "skipped / conditions_not_met"; no catch-up later. Checked in 007 quickstart. |
| US7 | Gaming Mode (deck image only; the test machine has no Gaming Mode session). | Run fires; record trigger "Schedule" (SC-002). |

### B3. Logs and diagnostics

- `journalctl --user -u 'bazzite-scheduler-*'` shows the runner's stderr lines (quiet ends, missing workflow).
- The header's "Managed by systemd" section shows the same unit names, states, and times as `systemctl --user list-timers --all 'bazzite-scheduler-*'`.

Report the level reached: "tested" after Part A; "run" only after Part B on Bazzite. State any row that could not be checked (for example Gaming Mode).
