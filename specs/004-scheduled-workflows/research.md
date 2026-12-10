# Research: Scheduled Workflows (004)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. It follows the architecture of `specs/001-workflow-core/research.md` (R1 to R18) and does not change it; needed 001 additions are listed in `plan.md`, "Changes needed in 001".

Facts marked **[probed]** were checked read-only on 2026-12-04 on the Bazzite test machine (`ssh dodolab@dodolab`): Bazzite 45.20261125, image `bazzite-gnome` (Silverblue), systemd 262 (262.1-1.fc45), Flatpak 1.18.4, linger off, time zone `Asia/Ho_Chi_Minh`, no unit folder `~/.config/systemd/user` yet, no Gaming Mode session installed (only `gnome.desktop` in `/usr/share/wayland-sessions`). Facts marked **[verify]** need a check during implementation (quickstart part B), because the probe rules forbid creating units on the test machine.

## S1. Unit names, folder, and ownership marker

- **Decision**: per Scheduled workflow, files in `~/.config/systemd/user/` (the real home path, not `$XDG_CONFIG_HOME`, which points into `~/.var/app/<app-id>/config` inside Flatpak; same reasoning as 001 R15):
  - `bazzite-scheduler-<workflow-id>.service`: always.
  - `bazzite-scheduler-<workflow-id>.timer`: for every kind except At login.
  - The first line of each file is the marker `# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file.` (001's shared owned-file marker, 001 research R24; the workflow id was added at reconciliation so units and 006's desktop entries share one rule).
- **Ownership rule**: the app reads, rewrites, or removes a unit file only when its name matches `^bazzite-scheduler-<uuid v4>\.(service|timer|path)$` **and** 001's `owner_of` returns the same id (regular file, marker on line 1). Enable symlinks in `timers.target.wants/`, `paths.target.wants/` (005), and `default.target.wants/` are recognized by the name pattern alone (symlinks have no content). Nothing else in the folder is touched (FR-030).
- **Writing**: the app writes the files itself through the sandbox permission `--filesystem=xdg-config/systemd/user:create` (the `:create` suffix creates the folder, which does not exist yet on a fresh Bazzite **[probed]**). It uses 001's atomic write (R9). `systemctl --user daemon-reload`, `enable`, and `disable` run on the host through the host bridge (001 R13); `systemctl` creates and removes the enable symlinks itself.
- **Out-of-date check**: the app renders the expected text of each file and compares it byte for byte with the file on disk. No hash, no version key: any template change in a new app version shows as out of date (FR-041).
- **Rationale**: the ID never changes, so rename needs no unit rename (FR-033). Name pattern plus marker means a user's own unit that happens to start with `bazzite-scheduler-` is never touched.
- **Alternatives considered**: an `X-BazziteScheduler-*=` key in `[Unit]` (systemd ignores `X-` keys, but a comment line is simpler to check and to read); a template unit `bazzite-scheduler@.service` with one instance per workflow (a timer cannot change the instance it starts, and per-workflow content such as the description would be lost); a subfolder (systemd does not load units from subfolders of the user unit folder).

## S2. How schedule kinds map to systemd

| Kind | Timer `[Timer]` lines | Service `[Install]` | Notes |
|------|-----------------------|---------------------|-------|
| Once | `OnCalendar=YYYY-MM-DD HH:MM:00` | none | After it fired, the timer has no next elapse: state "Finished". |
| Every N minutes | `OnCalendar=*-*-* *:00/N:00` | none | N in 1, 2, 5, 10, 15, 20, 30: lines up with the clock (FR-003). `*:0/15` **[probed]** gives :45, :00, :15. |
| Every N hours | `OnCalendar=*-*-* 00/N:00:00` | none | N in 1, 2, 3, 4, 6, 8, 12. |
| Every day | `OnCalendar=*-*-* HH:MM:00` | none | |
| Weekly | `OnCalendar=Mon,Fri *-*-* HH:MM:00` | none | Days in Monday-first order. |
| Monthly, day D | `OnCalendar=*-*-DD HH:MM:00` | none | Months without day D are skipped by systemd (`*-*-31` gives Dec 31, then Jan 31 **[probed]**): FR-006 holds with no code. |
| Monthly, last day | `OnCalendar=*-*~01 HH:MM:00` | none | `*-*~01` **[probed]** (the form `*-*-~01` is refused). |
| Advanced | `OnCalendar=<normalized form>` | none | The normalized form printed by `systemd-analyze calendar` (S4), not the raw text. |
| After the computer starts | `OnBootSec=<D>min` (D = 0 written as `OnBootSec=1s`) | none | See S7 for "once per boot". |
| At login | no timer | `WantedBy=default.target` | See S6. |

Every calendar timer also gets `AccuracySec=1s` (systemd's default of 1 minute would make runs start up to a minute late, which breaks SC-003 when random delay is none), `Persistent=` from "Catch up missed runs" (S8), and `RandomizedDelaySec=<n>min` when a random delay is set (FR-017). Every timer has `[Install] WantedBy=timers.target`.

- **Rationale**: every plain kind is a systemd calendar expression, so validation, next-run times, and missed-run tracking all come from systemd (FR-008, FR-025). The mapping is a lookup in one function, unit tested per kind.
- **Alternatives considered**: `OnUnitActiveSec=` for intervals (drifts and does not line up with the clock, against FR-003); computing next runs in Python (two rule sets that can disagree, against FR-008).

## S3. Service unit and the `ExecStart` line

- **Decision**: `Type=exec`, `ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <workflow-id> --trigger Schedule`, `TimeoutStopSec=30`. Template in [contracts/units.md](contracts/units.md).
- **Safety**: the only variable parts of `ExecStart` are the workflow ID, which must match the UUID v4 pattern of 001 before any rendering (else the render raises), and constants. No `%` specifier, no quoting, no shell. The only user text in any unit is `Description=`, made safe by S12.
- **Why `Type=exec`**: with `Type=oneshot` an At login service would hold `default.target` until the whole workflow ends (targets order themselves after the units they want). `exec` is active as soon as the program started, and systemd still tracks the run until it exits.
- **`/usr/bin/flatpak`**: absolute path **[probed]**; it is part of the Bazzite image and survives rpm-ostree updates (FR-041).
- **No `--no-interaction`**: whether a person can answer is decided by 001 R14 from `WAYLAND_DISPLAY`. The user manager environment on the GNOME image has `WAYLAND_DISPLAY=wayland-0`, `DISPLAY=:0` **[probed]**, so services started by timers inherit it.
- **[verify]** Flatpak moves the app into its own `app-flatpak-…scope`; check that the service still shows `active` for the whole run and that `systemctl --user stop` ends the run as "stopped" (FR-048 fallback). The primary stop path is 001's `bazzite-scheduler stop`, which does not depend on this.

## S4. Validation, next runs, and the preview: `systemd-analyze calendar` through the host bridge

- **Decision**: every calendar kind (plain and Advanced) is checked with one host call: `systemd-analyze calendar --iterations=<N> [--base-time=@<epoch>] -- <expression>` with `LC_ALL=C`, through `host.bridge.run` (timeout 10 s). Plain kinds are first checked in Python for the simple rules (no weekday ticked, Once in the past) so the message is immediate.
- **Output parsing** **[probed]**:
  - Valid: exit 0; lines `Normalized form: …`, `Next elapse: …`, `Iteration #k: …`; each followed by `(in UTC): Mon 2026-12-07 01:00:00 UTC` when the host time zone is not UTC. The parser reads the `(in UTC)` lines; when there are none, the host is in UTC and the main lines are UTC.
  - Never runs again: exit 0 and `Next elapse: never` (`*-02-30 08:00`, a past date) → "This schedule never runs again." (FR-010).
  - Invalid: exit 1, stderr `Failed to parse calendar specification '<expr>': Invalid argument`, sometimes plus a `Hint:` line. The reason shown is the hint line when present, else "systemd cannot read this expression".
  - One expression per call, because the exit code is 1 when any of several expressions is invalid.
  - `--json` is not supported for `calendar` in systemd 262 **[probed]**; text parsing is the only way.
- **Advanced input rule** (before the host call, to keep unit files safe): 1 to 200 characters matching `^[A-Za-z0-9 ,.:*/~+_-]+$` (no `%`, backslash, quote, or control character; time zone names such as `Europe/Berlin` still fit). The stored text is the user's; the unit gets the normalized form.
- **Plain summary** of Advanced (FR-009): produced only when the normalized form is `[<days> ]*-*-* HH:MM:00` (one or more times joined by commas); otherwise only the next 5 times are shown.
- **Rationale**: same parser as the scheduler (FR-008); one way for every kind; about 0.1 s per call, so the header debounces input by 300 ms.
- **Alternatives considered**: a Python calendar parser (would drift from systemd); calling the timer's `NextElapseUSecRealtime` before save (needs a unit on the system before the user saved, against FR-014).

## S5. Next run and last result in the app

- **Decision**: the workflow list reads all timers with one call: `systemctl --user list-timers --all --output=json 'bazzite-scheduler-*.timer'`. **[probed]** keys: `unit`, `activates`, `next`, `left`, `last`, `passed`; times are microseconds since the epoch. The header's diagnostics (FR-031) use `systemctl --user show <timer> <service> --timestamp=unix -p Id,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,Result` (`--timestamp=unix` gives `@<seconds>`, easy to parse). `NextElapseUSecRealtime` is empty for a timer with no calendar elapse **[probed]** on a monotonic timer, so At login and After the computer starts show "At next login" and "After the next start" instead.
- **Last result**: from 001's run records (newest record), not from systemd.
- **"Running"**: 001's `active_run(workflow_id)`.
- **[verify]** the `next` value of an elapsed Once timer (null or 0) and whether `next` includes the random delay.

## S6. At login

- **Decision**: no timer; the service has `[Install] WantedBy=default.target` and is enabled. The user manager starts `default.target` when it starts, which is the first login after boot, or the next login after all sessions ended (linger is off **[probed]**). Screen unlock does not start the user manager (FR-004).
- **Rationale**: this is the spec's definition (Assumptions: "the start of the user's systemd session manager") with zero code.
- **Risk**: at that moment the desktop may not have imported `WAYLAND_DISPLAY` into the manager yet, so actions that need a person may follow "If nobody can answer". **[verify]** on KDE and GNOME. If it matters, the planned upgrade is `WantedBy=graphical-session.target` plus `After=graphical-session.target` (runs per graphical session, which also counts Desktop/Gaming Mode switches); that changes FR-004's meaning and needs the owner.
- **[verify]** whether a Desktop Mode to Gaming Mode switch restarts the user manager (spec Assumptions); cannot be checked on the test machine, which has no Gaming Mode session **[probed]**.

## S7. After the computer starts

- **Decision**: timer `OnBootSec=<D>min`. When the user manager starts after that moment (login later than the delay), systemd fires it at once, which gives FR-005's "or right after the user logs in if that is later" with no code. Because a second login in the same boot activates the timer again, the runner keeps the boot ID (`/proc/sys/kernel/random/boot_id`, readable in the sandbox) of its last scheduled start in the schedule state file (data-model) and ends quietly when it matches (S10).
- **Alternatives considered**: `OnStartupSec=` (counts from the user manager start, not from boot); a marker under `/run/user/<uid>` (removed at logout when linger is off, so it does not survive a re-login).

## S8. Catch up missed runs (`Persistent=`) and missed triggers on wake

- **Decision**: "Catch up missed runs" on writes `Persistent=true`, off writes `Persistent=false`. systemd then runs one missed elapse at the next timer start (boot or login), never one per missed time (FR-016, SC-004).
- **Gap**: calendar timers use the real-time clock, so a time that passed while the device was **asleep** fires right after wake even with `Persistent=false`. That breaks US3.2. The runner closes the gap with its lateness check (S10): a late Schedule start with catch-up off ends quietly with no run.
- **Pause and schedule edits**: with `Persistent=true`, enabling a timer again would catch up the times missed while paused, and moving a time earlier on the same day could fire at once. The app runs `systemctl --user clean --what=state <timer>` (with the timer stopped) when the schedule was off and is turned on, and when the timer file content changed. **[verify]** that `clean` removes the timer stamp in systemd 262.
- **Rationale**: systemd tracks missed runs on the host (spec, Permissions note); the app adds one check for the case systemd does not cover.

## S9. Random delay

- **Decision**: `RandomizedDelaySec=<n>min` for n in 1, 5, 15, 30, 60; nothing for None. `FixedRandomDelay` stays off, so each run gets a new random offset (FR-017).
- The lateness grace (S10) grows by the delay, so a randomly delayed start never counts as late.

## S10. "If still running" when systemd does not start an active service

How systemd behaves: a timer that elapses while its service is still active does not start a second instance. The timer stays in its running state; when the service ends, the timer computes its next elapse from the last trigger time, which is already in the past, so it fires once more right away. Several elapses during one long run therefore become exactly one extra start right after the run ends. This is systemd's timer logic (`timer_enter_waiting` uses the last trigger as the base) **[verify]** on Bazzite with a 1-minute timer and a 3-minute run.

- **Decision**: no extra unit. "Run after the current one" is this native behavior, and "Skip the new run" is a check in the runner. The runner (001's `run --trigger Schedule`) calls the 004 Schedule hooks ([contracts/schedules-api.md](contracts/schedules-api.md)) before it takes the workflow lock:

```mermaid
flowchart TD
    A[Schedule start, workflow loaded and trusted] --> B{Workflow is Scheduled and switch on?}
    B -- no --> Q1[End quietly: no record, one line in the system log]
    B -- yes --> C{Kind}
    C -- At login --> P
    C -- After the computer starts --> D{Boot ID already used?}
    D -- yes --> Q1
    D -- no --> P
    C -- calendar kind --> E{"On time? next elapse after (now - grace) is not later than now"}
    E -- yes --> P
    E -- no, late --> F{"Previous scheduled run overlapped an elapse? next elapse after its start is not later than its end"}
    F -- yes --> G{If still running}
    G -- Skip the new run --> S1[Skipped record: Already running]
    G -- Run after the current one --> P
    F -- no, missed while off or asleep --> H{Catch up missed runs}
    H -- on --> P
    H -- off --> Q1
    P{007 pre_run: conditions, ask, notify} -- skip --> S2[Skipped record: Conditions not met / Skipped by you / No answer]
    P -- go on --> L[Take the workflow lock: skip mode refuses, queue mode waits]
```

- Grace is 2 minutes plus the random delay. "On time" and "overlapped" each cost one `systemd-analyze calendar --base-time=@<t> --iterations=1` call (S4); `--base-time` is supported **[probed]**. The previous scheduled run's start and end come from the schedule state file, which the hooks write.
- **Overlap with a run from another trigger** (the editor or the command line holds the lock): the timer start is on time; with "Skip the new run" 001 refuses it with a skipped record "Already running" (001 FR-069); with "Run after the current one" the runner waits for the lock (bounded by the workflow timeout plus 15 s, since the active run cannot last longer). While it waits, the service is active, so further elapses collapse into one more start after it, as above.
- **Several elapses during one long run** give one skipped record, not one per elapse, because systemd itself collapses them. The owner accepted this as spec behavior (FR-021 amended, Clarifications 2026-12-04).
- **Alternatives considered**: a second "trigger" service that starts the run in a transient unit with `systemd-run` (a third unit per workflow, transient units the app must also clean up, more host calls); `ExecCondition=` (not run when the service is already active, so it cannot see the overlap); comparing `LastTriggerUSec` after each run (would double-start in queue mode, because systemd already fires once after the run).

### Implementation review: which occurrence counts as overlapping?

The existing runner lock serializes concurrent starts. It has already been released when systemd reactivates a service after a long scheduled run, so that callback needs separate handling. T001 verifies systemd reactivation; T081 must independently verify how the runner treats it.

Consider a 12:00 calendar occurrence with a four-minute randomized delay while a previous run lasts until 12:02. Using the nominal time produces a skipped run; using the actual firing time starts the workflow at 12:04. The current grace-window test cannot distinguish these cases. The user-visible choice is open.

| Option | Consequence | Verification needed |
|--------|------------|---------------------|
| Keep two units and base Skip on nominal times | Use systemd's `DeferReactivation=yes` for Skip and account for one missed nominal occurrence at completion. Queue can retain native reactivation. | A skipped record is recorded once, including after interruption or restart; normal later ticks still run. |
| Observe actual firings with a short dispatcher and a separate worker | Keep the timer target free while the worker runs. Coalesce overlaps against the active run ID, so Skip and Queue observe the delayed firing. This adds unit lifecycle and recovery work. | Concurrent launches, worker failure, suspend, timer edits, and cleanup preserve one active run and at most one queued start. |

Systemd describes the reactivation options in [systemd.timer](https://www.freedesktop.org/software/systemd/man/262/systemd.timer.html#DeferReactivation=). The design decision affects unit rendering, runner hooks, diagnostics, cleanup, and acceptance tests.

## S11. Battery check

- **Decision**: the runner reads `/sys/class/power_supply/*` inside the sandbox; it is visible in `org.gnome.Platform//51` with no extra permission **[probed]** (`ACAD` type `Mains` online `1`, `BAT1` type `Battery` status `Full`). Rule: on battery means no supply of type `Mains` or `USB*` has `online` = 1 **and** at least one supply of type `Battery` whose `scope` is not `Device` has status `Discharging`. No readable supply, or a read error, means plugged in (a desktop PC never skips).
- **Rationale**: `scope=Device` excludes gamepad and mouse batteries, which also appear there. No host call, no D-Bus, no UPower client in the engine (001 R3).
- **Alternatives considered**: UPower over D-Bus (needs a D-Bus client in the engine); `upower` through the host bridge (a host process for one file read).

## S12. Repair, markers, and the sync algorithm

- **Decision**: one function, `triggers.unit_sync.sync(workflows, only=None)`, does Save, Repair, type change, delete, and Remove all, for timers and 005's path units; the editor reaches it through 001's `triggers.sync_all` (001 research R20). It builds the desired set of unit files (name to text, plus enabled or not) from the workflow files, lists the owned files on disk (S1), and applies the difference: write changed files, remove unwanted ones (after `disable --now`), remove owned enable symlinks that point to nothing, `daemon-reload` once if any file changed, `clean --what=state` where S8 says so, then `enable --now` or `disable --now`.
- **Desired set**: only trusted workflows of type Scheduled with a valid schedule get units. An untrusted workflow never has units, so Repair keeps it off (FR-039). A paused workflow keeps its files but is disabled (FR-023).
- **Status** (for the banner, FR-038): out of date when any owned file is missing, different, or has no matching workflow, or when the enabled state differs from the switch (`systemctl --user is-enabled` for all names in one call) or, for repeating timers that are on, the timer is not `active`.
- **Description text**: the workflow name with control characters and backslashes removed and `%` written as `%%` (systemd expands specifiers in `Description=`), prefixed by `Bazzite Scheduler: `.
- **Remove all schedules** (FR-040): `sync` with an empty desired set, then every Scheduled and Folder Action workflow gets its switch off through `WorkflowStore.update_fields` (001 research R21), so an open editor does not undo it. The README gives this command and the manual fallback ([contracts/cli.md](contracts/cli.md)).
- **Rationale**: one code path for every life-cycle event means Repair is tested every time the user saves.

## S13. Time zones and daylight saving

- **Decision**: calendar expressions carry no time zone, so systemd evaluates them in the host's local zone and follows a zone change (FR-045). Times shown in the app are UTC from systemd converted with the sandbox's local zone (Flatpak follows the host's `/etc/localtime`); the app calls `time.tzset()` before it formats times so a zone change is picked up without a restart.
- **Daylight saving, probed with `TZ=Europe/Berlin`**:
  - Clocks go back (`2027-10-31`, 02:30 happens twice): one run at the first 02:30, then the next day **[probed]**. FR-046 second half holds.
  - Clocks go forward (`2027-03-28`, 02:30 does not exist): systemd **skips that day** (next run 03-29) **[probed]**. The original FR-046 first half ("run once just after the change") did not hold; the owner amended FR-046 to this behavior.
- **Decision for the gap**: keep systemd's behavior and tell the user. When a daily, weekly, or monthly time falls into a daylight-saving gap of the local zone in the next 12 months (checked in Python with `zoneinfo`), the header says "On the day the clocks go forward, this time does not exist and that run is skipped." The same sentence is in the app's help text for schedules. FR-046 was amended accordingly by the owner (spec Clarifications, 2026-12-04).
- **Alternatives considered**: adding a second `OnCalendar=` line one hour later on gap days (changes per year and per zone, must be rewritten every year); writing the expression in UTC (breaks "08:00 local" across daylight saving).
- **[verify]** systemd re-arms calendar timers after a time zone change without a reboot.

## S14. Gaming Mode

- **Decision**: nothing special. The Gaming Mode session is a login of the same user, so the user manager and its timers run (FR-042). Notifications may not show there (accepted in `specs/README.md`).
- **[verify]** on a Bazzite deck image (SC-002); the test machine is a desktop GNOME image with no Gaming Mode session **[probed]**. Also check `WAYLAND_DISPLAY` and `DISPLAY` in the manager environment while in Gaming Mode (001 R14).

## S15. Failure notification

- **Decision**: after a Schedule run ends `failed` (any reason, including "Timed out" and "Needs review") and "Notify me when a run fails" is on, the runner sends one notification through the notification portal, using 001's one notification path (001 research R22): title `"<workflow name>" failed`, body `Action <n> "<action name>" failed.` or `It took longer than <timeout> and was stopped.`, default action `app.show-run` with target `(workflow-id, run-id)`. No message text from the run is included (FR-029). Skipped runs send nothing (FR-021).
- **Where** (changed at reconciliation): `triggers/failure_notice.py` (no `gi`, shared with 005) builds a 001 `Notification` and runs the hidden `bazzite-scheduler notify` command in the app through the bridge; that command sends it with `ui/notifications.py` (`Gio.Application.send_notification`). 002's Display Notification and 006's desktop runs use the same module (one way per job). The `portal` package first proposed here is dropped. A failure to send is one warning line in the system log; the run result is not changed.
- **Activation**: the portal starts the app through D-Bus activation and calls `app.show-run`, which opens the workflow on that run's log. This needs the app to be D-Bus activatable and to have that action (003, plan "Needs from 003").

## S16. Times in 12 or 24 hour format (FR-007)

- **Decision**: read `clock-format` of `org.gnome.desktop.interface` through the Settings portal; if the portal has no such key (it can be missing under KDE), use the locale (`locale.nl_langinfo(locale.T_FMT)` contains `%I` or `%r` means 12-hour).
- **Ponytail**: two sources for one setting; drop the portal read if KDE users report no difference.

## S17. "Save" with autosave

- **Decision** (owner decision, spec FR-014 amended): 003 autosaves every change within about 1 s (003 FR-061). For the schedule header, "save" means that autosave: a valid schedule draft is written with the rest of the workflow and `sync_all` runs right after the write; an invalid draft (no weekday, Once in the past, invalid or never-running expression) is not saved, the file keeps the last valid schedule, the rest of the workflow still autosaves, and the header shows the error until it is fixed. There is no "apply when you save" note.
- **Rationale**: keeps 003's one save model; the spec's "saving is blocked" becomes "the schedule part is not saved", which is the user-visible effect.
- 003's "Edit Schedule" button (003 FR-042) expands the header in place (FR-012: no new window).
