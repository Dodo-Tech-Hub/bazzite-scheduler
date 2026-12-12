# Feature Specification: Event Triggers and Run Conditions

**Feature Branch**: `007-event-triggers`

**Created**: 2026-12-04

**Status**: In progress

**Input**: Owner request: "Triggers like the cronjob or some event occurs (idle, startup, battery levels, etc) like what the iOS Shortcuts app has, and constraints."

## Context and Boundaries

This spec adds two things, modelled on the personal automations of the iOS Shortcuts app and adapted to Bazzite:

1. The **Event** workflow type: the workflow runs when something happens on the computer (idle, battery level, charger, wake from sleep, network, an app or game opens or closes, a drive or controller is connected, Gaming Mode).
2. **Conditions** for every triggered workflow type (Scheduled, Event, Folder Action): checks that must all be true at the moment of the trigger, otherwise the run is skipped (battery, charger, time window, days, network, idle, an app or game running, Desktop or Gaming Mode).

It builds on and does not redefine:

- `001-workflow-core`: workflow file, trust, runner, command line, run records, trigger hooks (`before_start` decides run, wait, skip, or fail), notifications.
- `003-workflow-editor`: type picker, the type header above the first card, the workflow list, the review screen.
- `004-scheduled-workflows`: unit management (`sync`, owned files, Repair), "At login" and "After start" schedule kinds, "If still running", failure notifications. 004's "Only run when plugged in" (FR-020) becomes the "Plugged in" condition of this spec (see Clarifications).
- `005-folder-actions`: Folder Actions get the Conditions section too.

Time-based triggers stay in 004. File-manager and launcher triggers stay in 006.

## Clarifications

### Session 2026-12-05 (planning, analysis A17)

- Q: Does "Battery falls below 20%" fire at exactly 20%? → A: Yes, as US1.1 says; the edge-case wording was aligned. "Rises above N%" fires when the level reaches N.

### Session 2026-12-04

- Q: Does 004's "Only run when plugged in" stay a separate option? → A: No. It becomes the "Plugged in" condition of this spec, shown in the same Conditions section. 007 ships in the MVP release (`v0.1.0`) together with 004, so no file migration is needed.
- Q: Can one Event workflow react to several events? → A: Yes, a list of events joined by "or" (any one starts the run), like several triggers of one iOS automation. Conditions are joined by "and" (all must be true).
- Q: Is a run with unmet conditions recorded? → A: Yes, as a skipped run with reason "Conditions not met" and the names of the failed conditions. It never sends a notification.
- Q: Should events that happen while the user is logged out be caught up later? → A: No. Events are moments, not schedules: an event missed while logged out, while the computer slept, or while the workflow was paused is not replayed. The one exception is "Wake from sleep", which fires after waking.
- Q: Do event triggers work in Gaming Mode? → A: Yes, the event watcher runs in any session of the user. "Ask before running" and other questions follow the headless rules of `specs/README.md` (nobody can answer in Gaming Mode).
- Q: Does the app have to run for events to fire? → A: No. A small background event watcher, started at login by systemd, listens for events while at least one Event workflow is on. The editor does not need to be open.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a workflow when the battery gets low (Priority: P1)

A handheld user builds a workflow "Power saver" (lower the screen brightness with a shell command, close the launcher, show a notification) and picks the Event type with the event "Battery falls below 20%". When the battery drops below 20%, the workflow runs once. It does not run again until the battery has gone back above 20% and falls below it again.

**Why this priority**: Battery events are the most-asked automation on handhelds and prove the event watcher end to end.

**Independent Test**: On a laptop or handheld, set the threshold just under the current level, unplug the charger, wait until the level crosses it: one run record with trigger "Event: Battery falls below 20%" exists.

**Acceptance Scenarios**:

1. **Given** an enabled Event workflow with "Battery falls below 20%", **When** the battery level goes from 21% to 20%, **Then** the workflow runs once and the run record names the event.
2. **Given** the same workflow ran at 20%, **When** the level goes to 15% and then 10%, **Then** no new run starts.
3. **Given** the level rose to 25% after charging, **When** it falls below 20% again, **Then** the workflow runs again.
4. **Given** a desktop computer with no battery, **When** the user picks a battery event, **Then** the event row shows "This computer has no battery" and the workflow cannot be switched on.

---

### User Story 2 - Run a workflow when I step away (idle) and when I come back (Priority: P1)

A user wants downloads paused and a backup started when they have not touched the keyboard, mouse, or controller for 15 minutes, and wants the backup stopped when they come back.

**Why this priority**: Idle is the first event the owner named and is a classic automation trigger.

**Independent Test**: Set "Idle for 2 minutes", leave the computer alone: a run starts after 2 minutes. A second workflow with "Back from idle" runs when the mouse moves.

**Acceptance Scenarios**:

1. **Given** an enabled workflow with "Idle for 15 minutes", **When** there is no keyboard, mouse, touch, or controller input for 15 minutes, **Then** the workflow runs once for this idle period.
2. **Given** a workflow with "Back from idle", **When** input resumes after an idle period of at least the length chosen on the event (default 5 minutes), **Then** the workflow runs once.
3. **Given** a game or video keeps the screen awake (an idle inhibitor is active), **When** the user does not touch anything, **Then** the computer is not treated as idle unless the event option "Count as idle even when an app keeps the screen awake" is on.

---

### User Story 3 - Only run when the conditions are right (Priority: P1)

A user's scheduled nightly backup must run only when the handheld is plugged in, on the home Wi-Fi, and no game is running. A user's "Idle for 15 minutes" workflow must only run between 22:00 and 07:00.

**Why this priority**: Conditions make every trigger safe on a gaming device: nobody wants a backup in the middle of a game or on battery.

**Independent Test**: Add the conditions "Plugged in" and "No game running" to a scheduled workflow, start a game, wait for the time: a skipped run record with reason "Conditions not met: No game running" exists and no notification appeared.

**Acceptance Scenarios**:

1. **Given** a Scheduled, Event, or Folder Action workflow, **When** the user opens its type header, **Then** a "Conditions" section offers "Add condition" and lists the conditions with a remove button each.
2. **Given** conditions "Plugged in" and "On Wi-Fi: HomeNet", **When** the trigger fires on battery, **Then** the run is skipped with reason "Conditions not met: Plugged in".
3. **Given** all conditions true, **When** the trigger fires, **Then** the run starts normally.
4. **Given** a time-window condition "Between 22:00 and 07:00", **When** the trigger fires at 23:30, **Then** the window is treated as crossing midnight and the run starts.
5. **Given** a workflow with conditions, **When** it is started with the Run button or from the command line by hand, **Then** conditions are not checked (they apply only to automatic triggers), and the command line has `--check-conditions` to check them on purpose.

---

### User Story 4 - Run a workflow when a game or app opens or closes (Priority: P2)

A user wants their controller profile script to run when a specific Steam game starts and a cleanup script when it closes; another user wants a notification sent when Discord opens.

**Why this priority**: Game start and end are the gaming-specific events that make the app worth having on Bazzite.

**Independent Test**: Pick "Game started" with a Steam game, launch it from Steam in Desktop Mode: a run starts within 5 seconds; quit the game: a "Game closed" workflow runs.

**Acceptance Scenarios**:

1. **Given** an event "App opened: <app>", chosen from the list of installed apps, **When** that app starts from the launcher, the dock, or Steam, **Then** the workflow runs once and receives the app's name as text input.
2. **Given** an event "Game started: <game>" chosen from the user's installed Steam games, or "Any game", **When** the game starts, **Then** the workflow runs, and the variables `${event_game_name}` and `${event_game_id}` hold its name and App ID.
3. **Given** "App closed" or "Game closed", **When** the last window or process of the app or game ends, **Then** the workflow runs once.
4. **Given** an app started from a terminal, **When** it opens, **Then** no event fires (same detection limit as Quit Application, accepted by the owner and listed in "Known limits").

---

### User Story 5 - Run a workflow when a drive or controller is connected (Priority: P2)

A user wants their photos copied when they insert the SD card, and the controller battery shown when their Bluetooth controller connects.

**Why this priority**: "Back up when the drive is plugged in" is a top automation request, and controllers are central on Bazzite.

**Independent Test**: Choose "Storage connected: any", insert a USB stick: a run starts after it is mounted, with the mount folder as its input item.

**Acceptance Scenarios**:

1. **Given** "Storage connected" with "Any" or a chosen drive (remembered by its label and ID), **When** that drive is mounted, **Then** the workflow runs with the drive's folder as a file item and `${event_drive_name}` set.
2. **Given** "Storage removed", **When** the chosen drive is unmounted or pulled out, **Then** the workflow runs (with no input items).
3. **Given** "Bluetooth device connected" with a device picked from the paired devices, **When** it connects, **Then** the workflow runs with `${event_device_name}` set.
4. **Given** "Bluetooth device disconnected", **When** the device disconnects, **Then** the workflow runs.

---

### User Story 6 - Power, sleep, network, and mode events (Priority: P2)

A user wants things to happen when the charger is plugged in or removed, after the computer wakes from sleep, when they join or leave a Wi-Fi network or lose the network, and when they switch between Gaming Mode and Desktop Mode.

**Why this priority**: These complete the iOS-like event list for a Linux gaming PC.

**Independent Test**: For each event, cause it on the test machine and see one run record naming the event.

**Acceptance Scenarios**:

1. **Given** "Charger connected" or "Charger disconnected", **When** the power source changes, **Then** the workflow runs once.
2. **Given** "Battery rises above N%", **When** the level crosses N going up, **Then** the workflow runs once (same re-arm rule as falling below).
3. **Given** "Wake from sleep", **When** the computer resumes from suspend, **Then** the workflow runs after the network had up to 10 seconds to come back.
4. **Given** "Wi-Fi joined: <network>" (picked from known networks, or "Any"), "Wi-Fi left", "Network connected", or "Network disconnected", **When** that happens, **Then** the workflow runs, and `${event_network_name}` holds the network name when there is one.
5. **Given** "Session started: Gaming Mode" or "Session started: Desktop Mode", **When** that session starts, **Then** the workflow runs once for that session.

---

### User Story 7 - Ask before running, notify, and cooldown (Priority: P3)

Like iOS, a user wants some automations to ask first ("Your SD card was connected. Copy photos?" with Run and Skip buttons), to show a notification when they run, and never to run more often than every N minutes when an event flaps (Wi-Fi dropping in and out).

**Why this priority**: These make events pleasant and safe, but the events work without them.

**Independent Test**: With "Ask before running" on, trigger the event: a notification with Run and Skip appears; press Skip: a skipped record with reason "Skipped by you" exists.

**Acceptance Scenarios**:

1. **Given** "Ask before running" on, **When** the trigger fires and conditions are met, **Then** a notification asks "<workflow name>: run now?" with Run and Skip buttons; Run starts the run; Skip or no answer within 2 minutes writes a skipped record ("Skipped by you" or "No answer").
2. **Given** "Ask before running" on and nobody can answer (Gaming Mode or no desktop, per `specs/README.md`), **When** the trigger fires, **Then** the run is skipped with reason "No answer".
3. **Given** "Notify when run" on, **When** the run starts, **Then** a notification "<workflow name> is running" appears with a Stop button.
4. **Given** a cooldown of 10 minutes, **When** the event fires again 3 minutes after the last run started, **Then** no run starts and no record is written (cooldown hits are only counted in the diagnostics).

---

### Edge Cases

- An event fires while the workflow is already running: the "If still running" setting from 004 applies (skip by default).
- Several events of one workflow fire at the same moment (charger connected and back from idle): one run starts; the record names the first event.
- A Bluetooth device or drive chosen on another computer (imported workflow) is not present: the event row shows "Not found on this computer"; the workflow can still be switched on and waits for it.
- A Steam game that is uninstalled: the event row keeps its name and App ID and shows "Not installed".
- The battery reports levels with jumps (from 22% to 18%): crossing is detected on any reading at or below the threshold after a reading above it ("falls below 20%" fires when the level reaches 20%, as in US1.1).
- A suspended computer wakes only briefly (dark wake): "Wake from sleep" fires only when the session becomes active.
- Rapid connect-disconnect of Wi-Fi: cooldown and the 004 "If still running" rule prevent piles of runs; without a cooldown each change starts a run.
- The event watcher crashes: systemd restarts it; events during the gap are lost and the diagnostics show the restart.
- An untrusted (imported) workflow: its events are not watched and it never asks or runs until reviewed (constitution, Safe Automation).
- Time zone or clock change: time-window conditions use the local time at the moment of the trigger.
- Idle while a full-screen game runs with a controller: controller input counts as activity, so the user is not idle while playing.

## Requirements *(mandatory)*

### Functional Requirements

**Event type and event list**

- **FR-001**: The type picker MUST offer an "Event" type ("Run when something happens") alongside Manual and Scheduled.
- **FR-002**: An Event workflow MUST have one or more events; any one of them starts a run. Events are added with "Add event" and removed with a remove button.
- **FR-003**: The event kinds MUST be, grouped in the "Add event" menu:
  - Power: Battery falls below N% (N 5–95 in steps of 5, default 20), Battery rises above N% (default 80), Charger connected, Charger disconnected.
  - Activity: Idle for N minutes (1, 2, 5, 10, 15, 30, 60; default 15), Back from idle (after an idle period of at least N minutes, default 5).
  - Sleep and sessions: Wake from sleep, Session started (Desktop Mode or Gaming Mode).
  - Apps and games: App opened, App closed (app picked from installed apps), Game started, Game closed (a Steam game picked from installed games, or "Any game").
  - Network: Network connected, Network disconnected, Wi-Fi joined (known network or Any), Wi-Fi left (known network or Any).
  - Devices: Storage connected, Storage removed (a drive or Any), Bluetooth device connected, Bluetooth device disconnected (a paired device or Any).
- **FR-004**: Each event MUST fire at most once per occurrence: threshold events re-arm only after the value has crossed back; idle fires once per idle period; app, game, device, and network events fire once per change.
- **FR-005**: Event details MUST be available to the run as built-in variables that exist only in event-triggered runs: `${event_name}` (the event's label), and where relevant `${event_battery_level}`, `${event_app_name}`, `${event_game_name}`, `${event_game_id}`, `${event_drive_name}`, `${event_device_name}`, `${event_network_name}`. In other runs they are empty.
- **FR-006**: Storage connected MUST pass the mounted folder as one file item; App opened and Game started MUST pass the name as one text item; other events pass no items.
- **FR-007**: The run record's trigger MUST be "Event: <event label>" (for example "Event: Battery falls below 20%").
- **FR-008**: Event kinds that cannot work on this computer (no battery, no Bluetooth adapter, no Wi-Fi adapter, Steam not installed) MUST show why in the event row, and a workflow whose only events cannot work MUST NOT be switchable on.

**Event watching**

- **FR-009**: Events MUST be detected while the user is logged in, in Desktop Mode and in Gaming Mode, whether or not the editor is open.
- **FR-010**: Detection MUST be done by one background event watcher for all Event workflows, started by systemd at login, and running only while at least one trusted Event workflow is on. It MUST use the app's own systemd user units with the 004 marker and `sync` rules (Repair, remove all, owned files only).
- **FR-011**: The event watcher MUST start a run within 5 seconds of the event (except Wake from sleep, which waits for the network up to 10 seconds, and Idle, which fires at the end of the idle time).
- **FR-012**: The event watcher MUST react to workflow changes (switched on or off, events edited, workflow deleted or reviewed) within 5 seconds without a restart by the user.
- **FR-013**: The event watcher MUST use little resources: no polling more often than every 5 seconds, under 1% CPU on average and under 50 MB memory on the test machine.
- **FR-014**: If the event watcher stops unexpectedly, systemd MUST restart it, and the app's diagnostics (004 Repair section) MUST show the last restart time.
- **FR-015**: Events that happen while the user is logged out, while the computer sleeps, or while the workflow is paused MUST NOT be replayed later.

**Conditions (Scheduled, Event, Folder Action)**

- **FR-016**: Scheduled, Event, and Folder Action workflows MUST have a "Conditions" section in the type header: "Only run if all of these are true", with "Add condition" and a remove button per condition. No conditions means always run.
- **FR-017**: The condition kinds MUST be:
  - Power: Plugged in; On battery; Battery at least N%; Battery below N%.
  - Time: Between two times (may cross midnight); On these days (weekday chips).
  - Network: Connected to a network; On Wi-Fi (known network or Any); Not on a metered connection.
  - Activity: User is idle (for at least N minutes); User is active.
  - Apps and games: App is running; App is not running; Game is running (a game or Any); No game is running.
  - Session: In Desktop Mode; In Gaming Mode.
- **FR-018**: Conditions MUST be checked when the trigger fires, just before the run starts (in the runner's before-start step), using the state at that moment.
- **FR-019**: A run whose conditions are not all true MUST NOT start; it MUST write a run record with result "skipped" and reason "Conditions not met: <names of the failed conditions>", and it MUST NOT send a notification.
- **FR-020**: Conditions MUST NOT be checked for manual runs (Run button, command line without `--check-conditions`, Run Workflow action). The command line MUST offer `--check-conditions` to check them.
- **FR-021**: 004's "Only run when plugged in" (004 FR-020) MUST be offered as the "Plugged in" condition, and 004's skip reason "On battery" MUST become "Conditions not met: Plugged in".
- **FR-022**: A condition that cannot be evaluated on this computer (no battery, no Wi-Fi adapter) MUST be shown with a warning in the editor and MUST count as not met at run time, with the reason naming it.

**Options for automatic runs**

- **FR-023**: Event workflows MUST have the options "Ask before running" (default off), "Notify when run" (default off), and "Cooldown" (Off, 1, 5, 10, 30, 60 minutes; default Off). Scheduled and Folder Action workflows MUST have "Ask before running" and "Notify when run" too.
- **FR-024**: "Ask before running" MUST show a notification with Run and Skip buttons after conditions are met; no answer within 2 minutes or nobody able to answer MUST skip the run with reason "No answer"; Skip MUST skip with reason "Skipped by you".
- **FR-025**: A trigger blocked by the cooldown MUST NOT start a run and MUST NOT write a run record.

**Editor**

- **FR-026**: The Event type header MUST read as sentences: "Run when [event] or [event]", then "Only if [condition] and [condition]", then the options. Pickers for apps, games, drives, Bluetooth devices, and Wi-Fi networks MUST list what this computer knows and allow "Any" where FR-003 or FR-017 says so.
- **FR-027**: The workflow list MUST show for Event workflows a summary ("When battery falls below 20%") and the last run result, like the next-run time of Scheduled workflows.
- **FR-028**: Event and condition settings MUST follow the trust rules: an imported workflow's events are not watched and it cannot be switched on until reviewed; the review screen lists its events and conditions.
- **FR-029**: Convert To (003 FR-014) between Scheduled, Event, and Folder Action MUST keep the conditions and options.

**Storage and permissions**

- **FR-030**: Events, conditions, and options MUST be stored in the workflow file's trigger settings (schema v1, nothing released yet), and the event watcher's state (re-arm flags, last run times for cooldown) in the app's state folder.
- **FR-031**: The plan MUST list every new Flatpak permission (for example access to the power, login, network, disks, and Bluetooth services on the system bus, and the session idle service) with its reason, and use read-only access where the service allows it.

### Key Entities

- **Event**: a kind (from FR-003) and its options (threshold, minutes, app, game, drive, device, network, session kind).
- **Condition**: a kind (from FR-017) and its options.
- **Automatic run options**: ask before running, notify when run, cooldown.
- **Event watcher state**: per workflow and event, whether a threshold or idle event is armed, and the time of the last run for cooldown.

```mermaid
flowchart LR
    E[Event happens] --> W[Event watcher]
    T[Timer 004] --> R
    F[Folder change 005] --> R
    W -->|matches an enabled, trusted Event workflow| CD{Cooldown over?}
    CD -->|no| X[Nothing recorded]
    CD -->|yes| R[Runner before-start]
    R --> C{All conditions true?}
    C -->|no| S[Skipped: Conditions not met]
    C -->|yes| A{Ask before running?}
    A -->|no| RUN[Run]
    A -->|Run| RUN
    A -->|Skip or no answer| S2[Skipped: Skipped by you / No answer]
```

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the test machine, each event kind in FR-003 that the hardware supports starts exactly one run per occurrence, within the time in FR-011, in 10 out of 10 tries.
- **SC-002**: With the editor closed and after a reboot, Event workflows still fire.
- **SC-003**: A scheduled run with an unmet condition never starts, in 10 out of 10 tries, and always leaves a skipped record naming the condition.
- **SC-004**: A user new to the app can create "When the SD card is connected, copy photos, only if plugged in" in under 2 minutes without help.
- **SC-005**: The event watcher stays under 1% average CPU and 50 MB memory over one hour with 10 Event workflows on.
- **SC-006**: No event workflow from an unreviewed import ever runs or asks.

## Assumptions

- Event detection uses services already on Bazzite (power, login, network, disk, Bluetooth, and session idle services, and systemd's tracking of app units). The plan verifies each on the test machine.
- "Game" means a Steam game; non-Steam games added to Steam count when Steam reports them. Other launchers are apps.
- App detection has the same limit as Quit Application: apps started outside the launcher, dock, or Steam are not seen (owner-accepted known limit).
- Idle detection on Wayland depends on the desktop's idle service; GNOME is verified on the test machine, KDE needs a KDE machine.
- The test machine is a desktop or laptop; battery and Bluetooth events need hardware that has them. Unverifiable checks are reported as "not run".
- Location-based triggers (arrive or leave a place), NFC, messages, focus modes, and alarms from iOS have no Bazzite equivalent and are out of scope.

## Dependencies

- 001 (runner before-start hook, run records with skipped reasons, notifications with buttons), 003 (type picker, type header, list), 004 (unit sync, If still running, diagnostics). 005 adopts the Conditions section when it is built.

## Out of Scope

- Running a workflow before sleep or shutdown (the system gives too little time to run a workflow reliably).
- Waking the computer to run a workflow.
- Events from other computers or the internet (webhooks, email).
- Combining events with "and" (a run needs one event; use conditions for "and").
