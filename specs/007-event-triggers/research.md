# Research: Event Triggers and Run Conditions (007)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. It follows the architecture of `specs/001-workflow-core/research.md` (R1 to R26) and of `specs/004-scheduled-workflows/research.md` (S1 to S17) and does not change them except where `plan.md` lists a change. Decisions in `specs/analysis.md` override older text.

Facts marked **[probed]** were checked earlier on the Bazzite test machine (`ssh dodolab@dodolab`, Bazzite 45.20261125, image `bazzite-gnome`, systemd 262, Flatpak 1.18.4) by the 002, 004, and 005 plans; this plan cites them. This plan was written in a cloud session that cannot reach the test machine, so every new host fact is marked **[verify]** and is checked first in [quickstart.md](quickstart.md) part B1, before the code that depends on it. When a [verify] item fails, its listed fallback applies; a failed item with no fallback stops the feature and goes to the owner.

## E1. Where events are watched: one stdlib watcher process (FR-009, FR-010)

- **Decision**: a hidden command `bazzite-scheduler watch-events` runs a single-threaded loop written with the standard library only, in the GTK-free `triggers` package (`triggers/event_watch.py`). It reads machine state through small probe functions (E3 to E9), turns state changes into event occurrences with a pure edge detector (E10), matches them against the trusted, enabled Event workflows, and starts runs (E11). The loop wakes every 5 seconds; probes that cost a host call run only when a watched event or a condition needs them, and some run less often (E3 to E9).
- **Systemd unit**: one app-wide user service `bazzite-scheduler-events.service`, written and enabled by `sync` (004's `unit_sync`) while at least one trusted, enabled Event workflow has an event that can work on this computer, and disabled and removed otherwise ([contracts/units.md](contracts/units.md)). `Restart=on-failure`, `RestartSec=4` (FR-014). On Bazzite a five-second delay took 5.22 seconds including systemd overhead. `--die-with-parent` stops the sandboxed watcher when its launcher dies.
- **Why stdlib and no D-Bus client**: the services that publish these events (UPower, logind, NetworkManager, UDisks2, BlueZ, the compositor's idle monitor) speak D-Bus. The standard library has no D-Bus client (001 R3), `gi` is allowed only under `ui/` (001 R23), and 004 S11 already rejected a D-Bus client for the battery check. Every needed fact is available either from files the sandbox can already read (`/sys`, `/proc`, the home folder, `/run/media`) or from one short host command through the existing host bridge (`busctl`, `gdbus`, `nmcli`, `systemctl`, `lsblk`; all on the image **[probed]** in 002 for `gdbus` and `systemctl`, **[verify]** for `busctl --json`, `nmcli`, `lsblk -J`).
- **Rationale**: no new Flatpak permission (FR-031: least privilege), no second way to reach the host, one process for all Event workflows (FR-010), and the whole detection logic is unit tested on macOS with fake files and fake host output (constitution, Testable Without a Desktop).
- **Alternatives considered**:
  - Gio D-Bus proxies in a GLib main loop under `ui/` (signal-driven, zero polling): needs five `--system-talk-name` and two or three `--talk-name` permissions, puts a background daemon in the UI package, and needs `gi` mocks for every test. Kept as the upgrade path if the CPU budget (E13) fails: `ponytail: polling watcher, move the costly probes to D-Bus signals in ui/ if SC-005 fails on the test machine`.
  - Long-running host monitors (`gdbus monitor`, `nmcli monitor`, `udevadm monitor`) streamed through the bridge: needs a streaming mode in `host/bridge.py` (it runs commands to completion today) and parsing of human-oriented text formats.
  - `busctl monitor` on the system bus: needs root (it uses `BecomeMonitor`).
  - One systemd unit per event kind (`.path` units on sysfs files): sysfs attributes do not send inotify events, and most events have no file to watch.

## E2. How the watcher reacts to workflow changes (FR-012)

- **Decision**: each tick the watcher compares the `st_mtime_ns` of the workflows folder and of each workflow file with what it loaded last. 001 writes every workflow file atomically (temp file plus rename, R9), which changes the folder's mtime, so one `os.stat` of the folder per tick finds saves, toggles through `WorkflowStore.update_fields` (R21), deletions, imports, and trust changes. On a change it reloads the Event workflows with 001's `WorkflowStore`, keeps those that are trusted, enabled, and pass the engine check, and keeps the edge state of events whose settings did not change (E10).
- **Rationale**: within 5 seconds (FR-012) with no inotify code and no signal from the editor.
- **Alternatives considered**: inotify through `ctypes` (more code than one `stat`); the editor restarting the watcher unit on save (a host call per autosave, and CLI changes would be missed).

## E3. Power: battery level and charger (FR-003 Power, FR-017 Power)

- **Decision**: extend 004's `triggers/power.py` (sysfs rule of 004 S11, read inside the sandbox with no permission **[probed]**) to return one `PowerState(has_battery, on_ac, level)`: `on_ac` uses 004's rule (any `Mains` or `USB*` supply `online` = 1, or no discharging system battery); `level` is the `capacity` of the system batteries (`scope` not `Device`), averaged when there are two; `has_battery` is true when at least one such battery exists. The watcher reads it every tick (a few small file reads). Conditions use the same function at run time.
- **Ownership**: analysis A16 moves 004's plugged-in option to 007, so 007 builds `power.py` (004 tasks T140 and T147 move here) and 004 does not.
- **Alternatives considered**: UPower over D-Bus (004 S11 rejected it); `upower -d` through the bridge (a host process every 5 seconds for a file read).

## E4. Idle, back from idle, and idle inhibitors (FR-003 Activity, FR-017 Activity, US2)

- **Decision**: idle time comes from the desktop's idle service through one host call, chosen by `XDG_CURRENT_DESKTOP` of the user manager environment (E8):
  - GNOME: `gdbus call --session --dest org.gnome.Mutter.IdleMonitor --object-path /org/gnome/Mutter/IdleMonitor/Core --method org.gnome.Mutter.IdleMonitor.GetIdletime`, output `(uint64 <ms>,)` **[verify]**.
  - KDE Plasma: `gdbus call --session --dest org.freedesktop.ScreenSaver --object-path /ScreenSaver --method org.freedesktop.ScreenSaver.GetSessionIdleTime`, output `(uint32 <ms>,)` **[verify]** (needs a KDE machine; fallback below).
  - Gaming Mode (gamescope) and any other desktop: no idle source. Idle and Back from idle events and the idle conditions show "Does not work in Gaming Mode" and never fire there (known limit, README).
- **Inhibitors** (US2.3): GNOME `gdbus call --session --dest org.gnome.SessionManager --object-path /org/gnome/SessionManager --method org.gnome.SessionManager.IsInhibited 8` (8 = idle) **[verify]**; KDE `gdbus call --session --dest org.freedesktop.PowerManagement.Inhibit --object-path /org/freedesktop/PowerManagement/Inhibit --method org.freedesktop.PowerManagement.Inhibit.HasInhibit` **[verify]**. Fallback if the inhibitor call fails: count as not inhibited, and the idle row says that apps keeping the screen awake are not detected. While an inhibitor is active the computer counts as not idle, unless the event's option "Count as idle even when an app keeps the screen awake" is on. The inhibitor is asked only when the idle time has passed a threshold, so it costs nothing while the user is active.
- **Polling cadence**: the idle time tells the watcher how long until the next threshold; it asks again after `min(time to the nearest idle threshold, 60 s)`, but never sooner than 5 s, and every 5 s while the computer is idle and a Back from idle event is waiting. Idle fires at the end of the idle time with at most 5 s delay (FR-011).
- **Controller input** (edge case "Idle while a full-screen game runs with a controller"): the compositor's idle time counts keyboard, mouse, and touch. Controller input is not seen by it, but games and Steam inhibit idle while they run (SDL does by default), so a user playing with a controller is not idle by the inhibitor rule. Reading `/dev/input` would need `--device=input` and would see every key press, which the constitution's least-privilege rule does not justify. Owner note in `plan.md`.
- **KDE fallback** if `GetSessionIdleTime` is missing or always 0 on Plasma 6 Wayland: idle events show "Does not work on this desktop" on KDE; listed as not run until a KDE machine checks it.
- **Alternatives considered**: logind `IdleHint` (set only when the screen blanks, so "Idle for N minutes" could not be honored); the Wayland `ext-idle-notify-v1` protocol (needs a Wayland client in the watcher).

## E5. Wake from sleep (FR-003 Sleep, FR-011, edge case dark wake)

- **Decision**: no service call. Each tick the watcher reads `time.clock_gettime(time.CLOCK_BOOTTIME)` and `time.monotonic()`. `CLOCK_MONOTONIC` stops during suspend and `CLOCK_BOOTTIME` does not, so when the boottime step exceeds the monotonic step by more than 10 s since the last tick, the computer slept. The watcher then waits until the network is connected (E6) or 10 s have passed, and fires "Wake from sleep" only if no new sleep gap appeared during that wait (a dark wake that goes back to sleep at once never fires).
- **Rationale**: two clock reads, no permission, no host call, works in every session type.
- **Alternatives considered**: logind's `PrepareForSleep` signal (needs a D-Bus client, E1); a systemd user unit ordered after `sleep.target` (`sleep.target` is a system target; the user manager does not see it).

## E6. Network and Wi-Fi (FR-003 Network, FR-017 Network)

- **Decision**:
  - Connected: the sandbox shares the host network namespace (`--share=network`, 002), so the watcher reads `/proc/net/route` and `/proc/net/ipv6_route` every tick; "connected" means a default route exists on an interface other than `lo`. No host call.
  - Wi-Fi name and metered state: when the default-route interface or its `operstate` changes (and every 60 s while on Wi-Fi, to see a switch between networks on the same interface), one host call `nmcli -t -e yes -f NAME,TYPE,DEVICE connection show --active` gives the active connections; a `802-11-wireless` connection's NAME is the network name used by the app. Metered: `nmcli -t -f GENERAL.METERED device show <device>` (`yes`, `yes (guessed)` count as metered) **[verify]**.
  - Known networks (picker): `nmcli -t -e yes -f NAME,TYPE connection show`, Wi-Fi rows only. The stored value is the connection name, which is what "known network" means to the user; the picker shows the same names.
  - The `-e yes` output escapes `:` and `\` as `\:` and `\\`; the parser unescapes them and is tested with names that contain both.
  - No Wi-Fi adapter: no `/sys/class/net/*/wireless` folder (FR-008, FR-022).
- **Rationale**: route and interface files cost nothing; one host call per real change.
- **Alternatives considered**: NetworkManager D-Bus (E1); polling `nmcli` every tick (a host process every 5 s for a rare change); reading the SSID from `/proc/net/wireless` (it has signal levels, not the name).

## E7. Apps opened and closed (FR-003 Apps, FR-017 Apps, US4)

- **Decision**: reuse 002 A8. One host call `systemctl --user list-units --type=scope,service --state=active --plain --no-legend -o json 'app-*'` **[probed]** in 002, mapped to desktop app IDs with 002's pattern and unescaping (`\x2d`). Opened: an app ID that was not in the previous set appears. Closed: the last unit of an app ID is gone. The watcher calls it every tick only while an app event is watched; conditions call it once per check. The code that maps unit names to app IDs moves from 002's Quit Application into one shared function, `triggers/probes.py` `running_apps()`, which Quit Application then calls (DRY; 002 task note in `plan.md`).
- **Limit**: apps started from a terminal or by another program have no `app-*` unit and are not seen (spec US4.4, owner-accepted). A Steam game runs inside Steam's own unit, so it is seen as a game (E8), not as an app.
- **Picker**: 002's installed-app list (id, name, icon) through the bridge (003 R5 need), reused unchanged.

## E8. Games and sessions (FR-003 Apps and games, Sleep and sessions; FR-017 Apps and games, Session)

- **Running game**: Steam stores the App ID of the running game in its registry file as `RunningAppID` (`"HKCU" > "Software" > "Valve" > "Steam" > "RunningAppID"`, `0` when none) in `~/.steam/registry.vdf` **[verify]** on Bazzite (Steam is part of the image; the file is readable through `--filesystem=home`). The watcher checks the file's mtime every tick and parses it only when it changed. A change from 0 to N is "Game started: N"; from N to 0 (or to another ID) is "Game closed: N". Text VDF is parsed by a small stdlib parser (`triggers/steam.py`, nested `"key" "value"` and `{ }` blocks), tested on sample files.
  - **[verify]** that Steam writes the file within 5 s of a game start and end, in Desktop Mode and Gaming Mode. Fallback: one host call per tick while a game event is watched, `pgrep -a -f 'SteamLaunch AppId='` (Steam's reaper process carries the App ID in its arguments), parsed for `AppId=<n>`.
- **Installed games** (picker, "Not installed" note): `~/.local/share/Steam/steamapps/libraryfolders.vdf` lists the library folders; each library's `steamapps/appmanifest_<id>.acf` gives `appid` and `name`. Libraries on removable drives are read through the existing `/run/media` permission. Proton, Steam runtime, and redistributable entries (manifests with `"StateFlags"` but names starting with `Proton`, `Steam Linux Runtime`, or `Steamworks Common Redistributables`) are left out of the picker.
- **Steam not installed** (FR-008): neither `~/.steam/steam` nor `~/.local/share/Steam` exists.
- **Non-Steam games** added to Steam report a large generated App ID; their name is not in an app manifest, so the variable `event_game_name` is "Non-Steam game" (spec Assumptions: "count when Steam reports them").
- **Session kind**: Gaming Mode when `XDG_CURRENT_DESKTOP` of the user manager environment is `gamescope` **[verify]** on a deck image, Desktop Mode otherwise. The watcher and the runner inherit the user manager environment (they are started by systemd); the value is read from `os.environ` (**[probed]** 2026-12-12: both the Bazzite user manager and a systemd-launched Flatpak reported `GNOME`).
- **Session started**: the watcher unit is `PartOf=graphical-session.target` and `WantedBy=graphical-session.target`, so systemd starts it with every graphical session and stops it when the session ends. The watcher saves the target’s `InvocationID` before dispatch so a restart cannot repeat the login event. **[probed]** on Bazzite GNOME 2026-12-12: `graphical-session.target` was active and its ID stayed constant across a watcher restart; **[verify]** on a deck image that Gaming Mode's gamescope session reaches it too and that a switch between modes stops and starts the target. Fallback: `WantedBy=default.target` and a check of `XDG_CURRENT_DESKTOP` through `systemctl --user show-environment` every 30 s (one host call); a change fires "Session started".

## E9. Drives and Bluetooth devices (FR-003 Devices, US5)

- **Drives**: udisks mounts removable drives under `/run/media/<user>/<label>` and removes the folder on unmount **[probed]** in 005 research. Each tick the watcher lists `/run/media/<user>` (readable through the existing `--filesystem=/run/media`) and keeps entries where `os.path.ismount` is true. A new mount point starts one host call `lsblk -J -o UUID,LABEL,MOUNTPOINTS` **[verify]** to find the drive's filesystem UUID (the stored ID) and label (fallback if `lsblk -J` fails: `findmnt -J -o TARGET,UUID,LABEL`). "Storage connected" passes the mount folder as one file item (FR-006); "Storage removed" fires when a remembered mount point is gone (the UUID comes from the watcher's own memory, since the drive is no longer listed). Picker: drives listed by `lsblk` now, plus the drives already chosen in the workflow.
  - **[verify]** that a hot-plugged mount under `/run/media` is visible inside the sandbox (005 relies on the same fact).
- **Bluetooth**: one host call `busctl --system --json=short call org.bluez / org.freedesktop.DBus.ObjectManager GetManagedObjects` **[verify]** lists adapters and devices with `Address`, `Name` (or `Alias`), `Paired`, and `Connected`. Connected and disconnected events compare the set of connected addresses between calls. The watcher calls it every tick only while a Bluetooth event is watched. The stored device is its address plus its name for display. No adapter (FR-008): `/sys/class/bluetooth` has no `hci*` entry **[verify]** inside the sandbox; fallback: the same `busctl` call returns no `org.bluez.Adapter1` object.
- **Alternatives considered**: `bluetoothctl` text output (interactive tool, text format changes between versions); udev events (need a netlink socket and do not carry the paired name).

## E10. Edge detection, re-arm, and "once per occurrence" (FR-004, FR-015, edge cases)

- **Decision**: a pure function `step(previous: Readings | None, current: Readings, armed: ArmState) -> (list[Occurrence], ArmState)` in `triggers/event_detect.py`, one rule per kind, as a lookup table:

| Kind | Fires when | Re-arms when |
|------|-----------|--------------|
| Battery falls below N% | armed and level ≤ N | level > N |
| Battery rises above N% | armed and level ≥ N | level < N |
| Charger connected / disconnected | `on_ac` changes to true / false | every change |
| Idle for N min | armed and idle ≥ N min (inhibitor rule, E4) | idle time drops below N min (input resumed) |
| Back from idle (N min) | the previous idle period lasted ≥ N min and idle time dropped below it | every idle period |
| Wake from sleep | E5 | every wake |
| Session started | watcher start | every start |
| App opened / closed, Game started / closed | set membership changes | every change |
| Network connected / disconnected | default route appears / disappears | every change |
| Wi-Fi joined / left | active Wi-Fi name changes to / from the chosen name (or any) | every change |
| Storage connected / removed, Bluetooth connected / disconnected | set membership changes (chosen ID or any) | every change |

- **First reading** after the watcher starts, after a wake, or after a workflow was switched on only sets the state and the arm flags; it never fires (FR-015: nothing is replayed). The one exception is "Session started", which is the start itself. Example: a battery already at 15% when the watcher starts arms "falls below 20%" only after the level has been at or above 20%.
- **Threshold reached counts** (US1.1: 21% to 20% fires "falls below 20%"): falling fires at a level at or under N, rising at or over N. The spec's edge-case wording "below the threshold" is read the same way (analysis A17).
- **Jumps** (edge case 22% to 18%): the rule compares with the threshold, not with the exact value, so jumps fire once.
- **Switched on while already past the threshold** (battery at 15% when "falls below 20%" is switched on): the first reading only arms after the level has been above N; no run until the level goes above 20% and falls again (FR-015).
- **Several events of one workflow at once**: the matcher keeps the first fired event in the workflow's event order and starts one run (edge case).
- **Persistence**: arm flags and the last idle period are kept in memory and saved to `events/watcher.json` (data-model) after each change, so a watcher restart does not re-fire a threshold that already fired. A restart loses events that happened in the gap (edge case: "events during the gap are lost").

## E11. How the watcher starts a run (FR-007, FR-011, edge case "already running")

- **Decision**: for each occurrence that matches a workflow and passes the cooldown (E12), the watcher:
  1. writes the event to `$XDG_STATE_HOME/bazzite-scheduler/events/pending/<token>.json` (mode 0600, atomic, `token` = `secrets.token_hex(16)`), holding the workflow ID, the event index, the event label, the event variables, and the input items;
  2. starts the runner in its own transient systemd unit through the host bridge: `systemd-run --user --collect --quiet --unit=bazzite-scheduler-run-<token> -- /usr/bin/flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <workflow-id> --trigger Event --event <token>`.
- The runner's Event hooks read and delete the pending file (E14). Event details never travel in the command line, so user text (network names, drive labels) never reaches `systemd-run`'s argument parsing; the only variable parts are the validated workflow UUID and the hex token.
- **Why a transient unit**: a run started as a child of the watcher would be killed when the watcher stops or restarts (systemd stops the whole control group). A transient unit lives on its own, is tracked and stoppable like 004's services (001 `stop` still works through the run registry), and `--collect` removes it when it ends, so the app has no unit file to manage per Event workflow.
- **Already running**: the run goes through 001's lock: "If still running: Skip the new run" (the default) gives 001's skipped record "Already running"; "Run after the current one" makes the hook return a waiting decision (E14). The setting is the Event workflow's own `if_running` (data-model), same words and default as 004 (edge case).
- **[probed]** Bazzite GNOME 2026-12-12: `systemd-run --user --collect --quiet` returned in 9 ms for the Flatpak `list` command and left no unit behind. The watcher launched a successful Desktop Mode session workflow through the host bridge.
- **Alternatives considered**: one service unit per Event workflow started with `systemctl --user start` (a second start of an active unit is silently dropped, so "Already running" would never be recorded, and each workflow needs unit files); passing event details as `--event-json` (user text in a `systemd-run` command line).

## E12. Cooldown (FR-023, FR-025)

- **Decision**: the watcher skips an occurrence when the workflow's `cooldown_minutes` is set and `now - last_start < cooldown`, where `last_start` is the time the runner last actually started a run of that workflow from an event, written by the Event hooks to `events/<workflow-id>.json` (data-model). Nothing is written and no run is started; the watcher keeps a count per workflow (`cooldown_hits`) in `events/watcher.json` for diagnostics (US7.4).
- **Rationale**: the spec counts the cooldown from the last run start, which only the runner knows (conditions and Ask may skip after the watcher launched). Two files with one writer each avoid write races.

## E13. Resource budget (FR-013, SC-005)

- **Decision**: one Python process, one thread, a 5 s tick, and host calls only for watched kinds:

| Probe | Cost per call | When |
|-------|---------------|------|
| Power, route files, clocks, workflow folder stat, `/run/media/<user>` listing, Steam registry mtime | file reads in the sandbox | every tick |
| Running apps (`systemctl`) | one host call | every tick, only while an app event is watched |
| Bluetooth (`busctl`) | one host call | every tick, only while a Bluetooth event is watched |
| Idle (`gdbus`) | one or two host calls | adaptive, E4 |
| Wi-Fi name (`nmcli`) | one host call | on a route or interface change, and every 60 s while on Wi-Fi with a Wi-Fi event watched |
| Drive ID (`lsblk`) | one host call | on a new mount |

- **[verify]** with 10 Event workflows covering every kind for one hour (quickstart B3): average CPU under 1% and memory under 50 MB (`systemctl --user show bazzite-scheduler-events.service -p CPUUsageNSec,MemoryCurrent`). If an always-on host call breaks the budget, its interval grows to 10 s for that kind first (still within the spirit of FR-011 for app and device events: the run starts within 10 s), and the owner is told; the D-Bus upgrade (E1) is the next step.

## E14. Runner side: Event hooks and the shared automatic-run checks (FR-018 to FR-025)

- **Decision**: one shared function, `triggers/automatic.py` `pre_run(workflow, now, *, can_ask) -> StartDecision | None`, is called by every automatic trigger's `before_start` after that trigger's own checks: 004's Schedule hooks (after the quiet and overlap checks, instead of the battery check), 005's Folder hooks (after the batch is ready, before `RunWith`), and 007's Event hooks. It does, in order:
  1. **Conditions** (E15): all true, or `Skip("conditions_not_met", "Conditions not met: <names>")`.
  2. **Ask before running**: if on, ask (E16); Skip gives `Skip("skipped_by_you", ...)`, no answer or nobody can answer gives `Skip("no_answer", ...)`.
  3. **Notify when run**: if on, send "<workflow name> is running" when the runner emits `RunStarted` after acquiring its lock with a Stop button (`app.stop-run`, 001 R22, notification id `running-<workflow-id>`).
  4. Returns `None` (go on with the trigger's own decision).
- **Event hooks** (`triggers/event_run.py`, `TRIGGER_HOOKS[Trigger.EVENT]`): `before_start` reads and deletes `events/pending/<token>.json` (missing, unreadable, or for another workflow: `Quiet`), ends `Quiet` when the workflow is no longer an enabled Event workflow, calls `pre_run`, writes `last_start` to `events/<id>.json`, and returns `RunWith(items, variables=event_variables, wait=(if_running == "queue"))`. `after_run` sends 004's failure notification for a failed run when `notify_on_failure` is on (004 S15) and returns `False`.
- **Skipped records** never send a notification (FR-019). The record's trigger is `Event` and its `event` field holds the label, shown as "Event: <label>" (FR-007, data-model).
- **Manual runs**: no `pre_run` (FR-020). `run --check-conditions` passes `ConditionCheckHooks`, whose `before_start` runs step 1 only (no Ask, no notification) and otherwise returns `RUN`.

## E15. Conditions: evaluation (FR-017, FR-018, FR-022)

- **Decision**: `triggers/conditions.py` holds one pure evaluator per condition kind in a lookup table, each taking a lazily filled `Probe` object (each probe is read at most once per check, and only when a condition needs it: power from sysfs, network and metered from `nmcli`, idle from E4, apps from E7, game from E8, session kind from E8, local time from `now`). Result: the names of the failed conditions, in the workflow's order.
- **Network connected**: the same rule as the event (E6): a default route on an interface other than `lo`. It does not test internet access.
- **Not metered**: NetworkManager's `GENERAL.METERED` of the default-route device; `yes` and `yes (guessed)` are metered; unknown or no network counts as "cannot be checked" (not met).
- **Days with a window across midnight**: "On these days" uses the local date at the moment of the trigger, not the day the window started (a Friday 22:00–07:00 window with "On Friday" does not pass at 01:00 Saturday). The editor shows this under the days chips when both conditions are present.
- **Apps**: "App is running" has the same detection limit as the app events (E7, apps started from a terminal are not seen).
- **Time window**: start and end in local `HH:MM`; `start < end` means `start ≤ now < end`; `start > end` crosses midnight: `now ≥ start or now < end` (US3.4); `start == end` is refused by the engine check (`bad_conditions`). Local time is read at the moment of the trigger (edge case time zone).
- **Cannot be evaluated** (no battery, no Wi-Fi adapter, no idle source, Steam missing, or a probe's host call failed): counts as not met, and the failed name gets the suffix " (cannot be checked on this computer)" (FR-022).
- **Names** in the reason use the condition's plain summary (data-model), for example "Conditions not met: Plugged in, No game running".

## E16. Ask before running (FR-024, US7.1, US7.2)

- **Decision**: `pre_run` asks only when `can_ask` is true (001 R14: no `--no-interaction`, a desktop session reachable) and the session is not Gaming Mode (notifications may not show there, `specs/README.md`); otherwise it skips at once with "No answer". To ask, it sends a notification through 001's one path (the hidden `notify` command, R22) with id `ask-<workflow-id>`, title "<workflow name>: run now?", the trigger line as body (for example "Event: Storage connected" or "Schedule"), and two buttons, Run and Skip, both using a new app action `app.answer-run(s)` with target `<token>/run` or `<token>/skip`. The editor app (003, D-Bus activatable) validates the target (`^[0-9a-f]{32}/(run|skip)$`) and writes the answer to `$XDG_STATE_HOME/bazzite-scheduler/asks/<token>` (0600). `pre_run` checks that file every second for up to 120 s (FR-024), then deletes it.
- **One question at a time**: while a question for a workflow is waiting, a new trigger of the same workflow ends `Quiet` ("is waiting for your answer") with no record; `pre_run` marks the wait with `asks/<workflow-id>.waiting` (removed when the wait ends, ignored when older than 3 minutes).
- **Rationale**: reuses the notification path and D-Bus activation that 004 and 006 already depend on; the answer travels through a file in the app's own state folder, the same way 001's stop file works (R10).
- **Ponytail**: the question notification is not withdrawn after a timeout (the `notify` command cannot withdraw); a late press finds no waiting run and does nothing. `ponytail: stale ask notification, add a withdraw call to the notify command if users report confusion`.
- **Alternatives considered**: 002's `ask` dialog window (a window popping up over a game; the spec asks for a notification like iOS); waiting on D-Bus in the runner (no D-Bus client, E1).

## E17. Capability checks (FR-008, FR-022, edge cases "Not found", "Not installed")

- **Decision**: `triggers/probes.py` `capabilities()` returns `has_battery`, `has_wifi`, `has_bluetooth`, `has_steam`, and `idle_source` (gnome, kde, or none) from sandbox files and the environment (E3 to E9), no host call. The editor shows the reason in the event or condition row; the engine check (`TYPE_RULES[event].check`) adds issue `no_working_event` when every event of the workflow needs a missing capability, and 003's switch stays off (FR-008). A chosen drive, device, app, or game that this computer does not know is not an error: the row says "Not found on this computer" or "Not installed", and the workflow can be on (edge cases).

## E18. Storage of event settings and watcher state (FR-030)

- **Decision**: events, conditions, and options live in the workflow file's `trigger` object, in 001's schema version 1 (owner decision: nothing released, no migration; this plan adds the fields to `specs/001-workflow-core/contracts/workflow.schema.json`). 004's `schedule.only_on_ac_power` is removed and becomes the condition `plugged_in` (FR-021); the run-record reason `on_battery` is replaced by `conditions_not_met`. Watcher and runner bookkeeping lives under `$XDG_STATE_HOME/bazzite-scheduler/events/` (data-model).
- **Privacy**: stored network names, drive labels, and Bluetooth addresses are the user's own settings and stay in the workflow file. They are not secrets, so export keeps them (a shared workflow needs them to work); the export note in the editor already says a workflow may contain paths and names. Run records log the event label and variables, never more.

## E19. Editor (FR-026 to FR-029)

- **Decision**: 007 appends the `EVENT` `TypeSupport` (003 R12) with the tile "Event: Run when something happens" and its header, and adds a shared Conditions section and an Automatic options section that 004's and 005's headers include.
  - Event header: sentence rows "Run when" + event rows joined by "or", an "Add event" menu button (`Gtk.MenuButton` with one section per group of FR-003; 20 kinds is a large set, so a grouped menu, constitution Low-Effort UX), each event row with its option controls inline (threshold `Gtk.DropDown` 5 to 95 step 5, minutes `Gtk.DropDown`, pickers in a popover with a search entry and "Any"), the capability note, and a remove button.
  - Conditions section: "Only if all of these are true" with condition rows joined by "and", "Add condition" menu (grouped by FR-017), weekday chips (toggle buttons) for "On these days", two time entries for "Between", remove buttons.
  - Options: `Adw.SwitchRow` "Ask before running", `Adw.SwitchRow` "Notify when run", and for Event "If still running" (inline choice of two, as 004) and "Cooldown" (`Adw.ComboRow`, six values).
  - No new window or dialog (FR-026, constitution). Pickers are popovers.
- **Workflow list** (FR-027): summary "When <first event summary>" plus " or <n> more" and the last run result from 001 run records.
- **Convert To** (FR-029): converting between Scheduled, Event, and Folder Action keeps `conditions`, `ask_before_running`, and `notify_when_run` (they sit at the `trigger` level, data-model) and replaces only the type object (`schedule`, `event`, `folder`). This is the one change to 003's Convert To rule ("replace `trigger` with the new type's default"), listed in `plan.md`.

## E20. Trust and review (FR-028, SC-006)

- **Decision**: no new rule. Import forces `trigger.enabled` false (001 FR-054); `sync` gives the watcher unit only trusted, enabled Event workflows; the watcher loads only trusted, enabled workflows (E2); the Event hooks end `Quiet` for anything else, and 001 refuses an untrusted workflow before any hook (`needs_review`). `TYPE_RULES[event].review_line` lists the events ("Runs when: Battery falls below 20%, or Charger connected") and the shared conditions line ("Only if: Plugged in and Between 22:00 and 07:00"), which 004's and 005's review lines also append.

## E21. Event values are untrusted text

- **Decision**: app names, game names, drive labels, Bluetooth device names, and Wi-Fi names come from the system and can be chosen by someone else (a USB stick's label, a hotspot's name). They are treated like any other outside input (constitution, Untrusted input): stored and passed only as data, through the built-in `event_*` variables and items. 001's rules already keep them out of code: script text is never `${name}`-substituted and variables reach scripts only as `BS_VAR_<name>` environment variables (001 FR-028, FR-070); host actions pass values as arguments, never through a shell string. Pending event files are validated against the data-model shape and lengths before use; names longer than 64 characters or with control characters are cut and cleaned before they become variables. The editor's variable help says that event values come from outside and should be quoted in scripts.
