# Quickstart: validate Event Triggers and Run Conditions (007)

How to prove the feature works. Part A runs anywhere (macOS or the Bazzite distrobox) and reaches the "tested" level. Part B runs on the Bazzite test machine with the built Flatpak and is the only way to reach the "run" level (constitution, Testable Without a Desktop). Shapes and rules: [data-model.md](data-model.md), [contracts/](contracts/). Build and install commands: `AGENTS.md`. `BS` means `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler`; inside the distrobox prefix host commands with `distrobox-host-exec`.

## Part A: engine tests (no host needed)

```bash
uv run pytest tests/unit/triggers tests/unit/ui_model && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected to pass, at minimum:

| Area | Check |
|------|-------|
| Schema and fixtures | v1 Event, Scheduled with conditions, and Folder Action with conditions fixtures validate against 001's schema and load; an Event file with `trigger: {}` loads with `missing_event`; bad percent, empty weekday list, `start == end`, 11 events give `bad_event` or `bad_conditions`; run records with `trigger: "Event"` and reasons `conditions_not_met`, `skipped_by_you`, `no_answer` validate; `only_on_ac_power` and `on_battery` no longer validate. |
| Labels and summaries | Every row of the data-model Event and Condition tables, 12 and 24 hour. |
| Edge detection | Research E10 table with fake readings: battery 21→20 fires once, 15 and 10 do not, 25 then 19 fires again; 22→18 jump fires once; first reading never fires; idle fires once per period; inhibitor blocks idle unless `ignore_inhibitors`; back from idle needs the minimum period; two events of one workflow in one tick give one occurrence (first in order); edited event settings reset its arm flag. |
| Probes | Fake sysfs trees (004's power trees plus capacity), fake `/proc/net/route` with and without default route, fake `/run/media/<user>` with mounts, sample outputs of `nmcli -t -e yes` (names with `:` and `\`), `gdbus` idle and inhibitor replies, `systemctl list-units -o json`, `busctl --json=short GetManagedObjects`, `lsblk -J`; a host error gives "cannot be checked". |
| Steam | Sample `registry.vdf` (RunningAppID 0 and N), `libraryfolders.vdf` with two libraries, app manifests including Proton (left out), unknown App ID gives "Non-Steam game". |
| Sleep | Fake clock pairs: 30 s gap fires after the network wait; a second gap during the wait cancels. |
| Conditions | Every kind true and false; time window same-day and across midnight (23:30 in 22:00–07:00 passes); missing capability counts as not met with the suffix; failed names joined in workflow order. |
| `pre_run` | Order conditions → ask → notify; Skip reasons and messages; `can_ask` false or Gaming Mode gives `no_answer` at once; fake ask returns RUN, SKIP, NO_ANSWER; no notification on any skip. |
| Event hooks | Missing or foreign pending file gives `Quiet`; switched-off workflow gives `Quiet`; success gives `RunWith` with items, `event_*` variables, and `wait` from `if_running`; `last_start` written only when the run starts. |
| Watcher | Fake clock, fake probes, fake `launch`: workflow file change picked up within one tick; untrusted and paused workflows ignored; cooldown blocks with no launch and counts a hit; launch writes a pending file (0600) and calls `systemd-run` with exactly the contract argv; host-call probes run only for watched kinds. |
| Sync | Fake unit folder: watcher unit written and enabled with the first trusted Event workflow on, removed when the last goes off or is untrusted; owned-file rule with the app-level marker; `remove-all` includes it; status problem codes. |
| CLI | `--event` without `--trigger Event`, bad token, `--check-conditions` with an automatic trigger give exit 2; `--check-conditions` with unmet conditions gives a skipped record and exit 0. |
| View-models | Event form: add, remove, grouped menu, capability notes, "Not found on this computer", "Not installed", switch disabled when no event can work; Conditions form: add, remove, weekday chips, time window; Convert To keeps conditions and options. |

## Part B: on Bazzite (`ssh dodolab@dodolab`)

Use test workflows only (Emit Text with `BAZZITE_SCHEDULER_TEST_ACTIONS=1`, or 002 actions). Each run's evidence is its run record (`BS list`, the app's Log) and `journalctl --user -u bazzite-scheduler-events.service`. Clean up with `BS schedules remove-all --yes`.

### B1. Verify the open host facts first ([verify] items of research)

Run each command on the host and inside the sandbox where noted; record the result in research.md in place of the [verify] mark. A failed item switches to its research fallback before the code that depends on it is written.

1. `gdbus call --session --dest org.gnome.Mutter.IdleMonitor --object-path /org/gnome/Mutter/IdleMonitor/Core --method org.gnome.Mutter.IdleMonitor.GetIdletime` while idle and active (E4); `... org.gnome.SessionManager.IsInhibited 8` while a video plays full screen.
2. `nmcli -t -e yes -f NAME,TYPE,DEVICE connection show --active`, `nmcli -t -f GENERAL.METERED device show <dev>` (E6).
3. `busctl --system --json=short call org.bluez / org.freedesktop.DBus.ObjectManager GetManagedObjects` (E9); `ls /sys/class/bluetooth` inside the sandbox (`flatpak run --command=sh io.github.Dodo_Tech_Hub.BazziteScheduler -c 'ls /sys/class/bluetooth'`).
4. `lsblk -J -o UUID,LABEL,MOUNTPOINTS` with a USB stick in; `ls /run/media/$USER` inside the sandbox before and after inserting it (E9).
5. Start a Steam game and stop it; watch `grep RunningAppID ~/.steam/registry.vdf` and the file's mtime (E8). If it is not updated within 5 s, use the `pgrep` fallback.
6. `systemctl --user is-active graphical-session.target`; `systemctl --user show-environment | grep XDG_CURRENT_DESKTOP`; inside the sandbox `echo $XDG_CURRENT_DESKTOP` from a systemd-started unit (E8).
7. `systemd-run --user --collect --quiet --unit=bazzite-scheduler-run-<32 hex> -- /usr/bin/flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler list` returns within 2 s and leaves no unit behind (E11).

### B2. User stories

| Story | Steps | Expected |
|-------|-------|----------|
| US1 | Laptop or handheld only (the test machine is a desktop: report "not run" if it has no battery). "Battery falls below N%" with N just under the level, unplug. | One record "Event: Battery falls below N%"; no second record while the level keeps falling; a new record after charging above N and falling again. On a desktop: the row shows "This computer has no battery" and the switch is off (US1.4). |
| US2 | "Idle for 2 minutes" and "Back from idle" (minimum 1 minute), leave the machine alone, then move the mouse. Repeat with a full-screen video playing. | One idle run after 2 minutes (within 5 s), one back-from-idle run within 5 s of the mouse move. With the video: no idle run unless "Count as idle…" is on. |
| US3 | Scheduled workflow every minute with "No game is running" and "Plugged in"; start a game. Event workflow with "Between" a window that excludes now. | Skipped records "Conditions not met: No game is running", no notification (SC-003, 10 of 10). Event fires but skips with the window name. Run button runs regardless; `BS run <id> --check-conditions` skips. |
| US4 | "App opened: Text Editor", "Game started: <installed game>", "Game closed: Any game"; open and close each from the launcher and Steam. Open the app from a terminal. | Runs within 5 s with `${event_app_name}`, `${event_game_name}`, `${event_game_id}`; no run for the terminal start. |
| US5 | "Storage connected: Any", "Storage removed: <that stick>", insert and remove a USB stick. Bluetooth connected/disconnected if the machine has an adapter. | Run after mount with the mount folder as input and `${event_drive_name}`; run on removal with no input; Bluetooth runs with `${event_device_name}` or "not run" without an adapter. |
| US6 | Charger events (laptop only), suspend and wake, Wi-Fi joined/left (machine with Wi-Fi), unplug the network cable, log out and in (Desktop Mode); Gaming Mode on a deck image. | One record per occurrence; wake run after the network is back (at most 10 s); Session started: Desktop Mode once per login; Gaming Mode rows "not run" on the test machine. |
| US7 | "Ask before running" on a USB event; press Skip, then Run, then ignore. "Notify when run"; cooldown 10 minutes with the network unplugged and plugged three times. | Skip gives "Skipped by you"; Run runs; no answer gives "No answer" after 2 minutes; the running notification has Stop; one run in 10 minutes and no extra records (cooldown hits visible in `BS schedules status --json` diagnostics). |
| Trust | Import an Event workflow file. | No run and no ask on any event until reviewed and switched on (SC-006). |
| Restart | `systemctl --user kill --signal=SIGKILL bazzite-scheduler-events.service`. | Restarted within 5 s; diagnostics show the restart count and time (FR-014). |
| Reboot | Editor closed, reboot, log in, trigger an event. | Run fires (SC-002). |
| SC-004 | A person new to the app builds "When the SD card is connected, copy photos, only if plugged in". | Under 2 minutes without help (note the time in the PR). |

### B3. Resources (SC-005)

Ten Event workflows covering every kind the machine supports, all on, for one hour of normal use. Then `systemctl --user show bazzite-scheduler-events.service -p CPUUsageNSec,MemoryCurrent,ExecMainStartTimestampMonotonic`: average CPU = CPUUsageNSec / elapsed time under 1%, memory under 50 MB. Record the numbers in the PR.

Report the level reached: "tested" after Part A; "run" only after Part B. List every row that could not be checked (battery and Bluetooth on a machine without them, KDE idle, Gaming Mode) as "not run".
