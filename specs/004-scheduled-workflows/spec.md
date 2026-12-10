# Feature Specification: Scheduled Workflows

**Feature Branch**: `004-scheduled-workflows`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "The Scheduled workflow type, the main purpose of Bazzite Scheduler: schedule kinds for non-technical users plus an advanced calendar expression, missed runs, random delay, pause without delete, the schedule header in the editor, next run and last result in the workflow list, run history, failure notifications, lifecycle of the generated systemd user units (save, rename, delete, import, uninstall, Bazzite update, repair), overlapping runs, battery, Gaming Mode, time zones and DST, and the Flatpak permissions needed."

## Context and Boundaries

This spec adds the "Scheduled" workflow type (see the vocabulary in `specs/README.md`).

It builds on two specs written in parallel and does not redefine them:

- `001-workflow-core`: workflow file and its trigger settings, trust state of imported workflows, the runner and its command line (`bazzite-scheduler run <workflow-id>`), run records, timeout and stop, the host bridge.
- `003-workflow-editor`: the editor window, the workflow list, the place above the first action card where a type header goes, the log view, the import review screen.

The workflow file is the single source of truth for a schedule. The systemd user units are generated copies of it, and the app can always rebuild them from the file.

Waking the computer from sleep to run a schedule is out of scope (`specs/README.md`, Out of scope).

## Clarifications

### Session 2026-12-04

- Q: Should a skipped trigger appear in the run history (FR-021)? → A: Yes. Run records get a fourth result "skipped" with a reason (001 FR-035). Results are: succeeded, failed, stopped, skipped.
- Q: How does "Run after the current one" work when 001 allows only one run per workflow? → A: The scheduler side waits for the active run to end and then starts the run; the runner never runs two at once. A start that is refused writes a skipped record with reason "Already running" (001 FR-069).
- Q: How does the app stop a run that runs in another process? → A: With `bazzite-scheduler stop <workflow-id>` (001 FR-071), so the run ends "stopped" and its record is completed (FR-048).
- Q: How is a run that passes the timeout recorded? → A: As failed with reason "Timed out" (001 FR-037), not as stopped. It sends the failure notification.
- Q: Do autosaved edits take effect at the next timer run? → A: Yes. The timer always runs the saved workflow file; there is no Apply button; a run in progress keeps the version it started with (003 FR-061). Schedule settings still reach the system units on save (FR-014, FR-032).
- Q: (Owner decision at plan reconciliation) What happens on the day clocks go forward and the scheduled time does not exist? → A: That day's run is skipped. This is how systemd timers behave; the app's help text and the schedule header say so. When clocks go back and the time happens twice, the run happens once (FR-046).
- Q: (Owner decision) A long run overlaps several scheduled times. How many skipped records are written? → A: One. systemd collapses the missed times into one start after the run, which is recorded as one skipped run with reason "Already running" (FR-021).
- Q: (Owner decision) With autosave, what does "saving is blocked" mean for an invalid schedule? → A: The invalid schedule is not saved; the file keeps the last valid schedule. The rest of the workflow still autosaves. The schedule header shows the error until the schedule is fixed (FR-010, FR-014).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a workflow every day at a set time, even with the app closed (Priority: P1)

A user builds a workflow (for example "back up my saves folder"), picks the Scheduled type, chooses "Every day at 08:00", and saves. They close the app. Every day at 08:00 the workflow runs, and the next time they open the app they see when it last ran and whether it worked.

**Why this priority**: This is the product. A scheduler that only works while its window is open is not a scheduler (constitution, Runs When Closed).

**Independent Test**: Create a daily schedule two minutes in the future, save, close the app, wait, reopen: a new run record exists with trigger "Schedule" and the list shows the result and the next run tomorrow.

**Acceptance Scenarios**:

1. **Given** a new Scheduled workflow, **When** the user sets "Every day at 08:00" and saves, **Then** the header shows "Next run: tomorrow at 08:00" (or today if 08:00 has not passed) and the schedule is on.
2. **Given** a saved daily schedule and the app window closed, **When** 08:00 arrives, **Then** the workflow runs without the editor, and a run record with trigger "Schedule" is written.
3. **Given** the computer was restarted after saving, **When** 08:00 arrives and the user is logged in, **Then** the workflow runs.
4. **Given** a scheduled run has finished, **When** the user opens the app, **Then** the workflow list shows the last run time, its result (succeeded, failed, stopped, skipped), and the next run time.

---

### User Story 2 - Choose a schedule in plain words (Priority: P1)

A user who does not know cron or systemd picks how often a workflow runs from simple choices: once, every few minutes or hours, daily, weekly on chosen days, monthly, at login, or after the computer starts.

**Why this priority**: The users (`specs/README.md`, Product) may not know systemd. Without plain schedule kinds the app fails its main audience.

**Independent Test**: For each schedule kind, set it in the header and check that the plain-language summary and the next 3 run times shown are correct for a fixed test clock.

**Acceptance Scenarios**:

1. **Given** the schedule header, **When** the user picks "Weekly" and ticks Monday and Friday at 18:30, **Then** the summary reads "Every Monday and Friday at 18:30" and the next runs listed fall on those days.
2. **Given** "Weekly" with no day ticked, **When** the change is autosaved, **Then** the schedule is not saved (the last valid one stays in effect) and the header shows "Pick at least one day."
3. **Given** "Once" with a date and time in the past, **When** the change is autosaved, **Then** the schedule is not saved and the header shows "Pick a time in the future."
4. **Given** "Monthly on day 31", **When** the user picks it, **Then** a note says "Months with fewer days are skipped. Pick 'Last day' to run every month."
5. **Given** "After the computer starts" with a 5 minute delay, **When** the user saves, **Then** the summary reads "5 minutes after the computer starts".

---

### User Story 3 - Missed runs, pause, and random delay (Priority: P2)

A laptop or handheld is often off or asleep at the scheduled time. The user wants a missed run to happen once when the device is back on, or to be skipped. They also want to pause a schedule for a while without losing it, and to spread runs a little so several workflows do not all start at the same second.

**Why this priority**: Bazzite runs on handhelds and laptops that sleep often. Without catch-up, daily jobs on those devices would rarely run.

**Independent Test**: With "Catch up missed runs" on, schedule a run, power off past the time, power on and log in: exactly one run happens within 2 minutes. With it off, no run happens until the next scheduled time. Pause the schedule: no run happens at the scheduled time and the settings stay.

**Acceptance Scenarios**:

1. **Given** a daily schedule with "Catch up missed runs" on and the device asleep through 08:00 on two days, **When** the device wakes, **Then** the workflow runs once, not twice.
2. **Given** "Catch up missed runs" off, **When** the device wakes after the scheduled time, **Then** no run happens until the next scheduled time.
3. **Given** an active schedule, **When** the user turns the schedule switch off, **Then** the list shows "Paused", no run happens at the scheduled times, and all schedule settings are kept.
4. **Given** a paused schedule, **When** the user turns it on again, **Then** the next run is shown and runs resume.
5. **Given** "Random delay up to 15 minutes", **When** the scheduled time arrives, **Then** the run starts between 0 and 15 minutes after it, and the header explains "Starts up to 15 minutes later than set."

---

### User Story 4 - See what ran while I was away (Priority: P2)

A user opens a workflow and looks at its run history: a list of past runs with time, how it was started, duration, and result. They open one run to read its log. When a scheduled run fails, they get a desktop notification (if they kept that option on) that opens that run.

**Why this priority**: Unattended runs need to be visible, or failures go unnoticed (constitution, Runs When Closed: every run writes a run record that the user can read).

**Independent Test**: Run a workflow that fails on schedule with the app closed: a notification appears; clicking it opens the app on that run's log; the history lists the run as failed.

**Acceptance Scenarios**:

1. **Given** a workflow with past runs, **When** the user opens its history, **Then** runs are listed newest first with start time, trigger, duration, and result.
2. **Given** the history list, **When** the user opens a run, **Then** its per-action log is shown in the log view from 003.
3. **Given** "Notify me when a run fails" on, **When** a scheduled run fails, **Then** a desktop notification names the workflow and the failed action, and activating it opens that run.
4. **Given** "Notify me when a run fails" off, **When** a scheduled run fails, **Then** no notification is sent, and the failure is still shown in the list and the history.

---

### User Story 5 - Schedules stay correct through save, rename, delete, import, updates, and uninstall (Priority: P2)

The user changes, renames, deletes, imports, and exports workflows, updates Bazzite and the app, and may one day uninstall the app. Schedules follow these changes and never run something the user did not approve.

**Why this priority**: Leftover or out-of-date schedules run code without the user knowing. Imported files are untrusted (constitution, Safe Automation).

**Independent Test**: Import a scheduled workflow: no schedule exists on the system until the user reviews it and turns it on. Delete a scheduled workflow: no unit of it remains. Remove a unit file by hand: the app reports it and "Repair schedules" restores it.

**Acceptance Scenarios**:

1. **Given** an active schedule, **When** the user changes the time and saves, **Then** the system schedule is updated and the next run reflects the new time.
2. **Given** an active schedule, **When** the user renames the workflow, **Then** the schedule keeps running without a gap and diagnostics show the new name.
3. **Given** an active schedule, **When** the user deletes the workflow and confirms, **Then** the schedule is removed from the system and no further run happens.
4. **Given** an imported Scheduled workflow, **When** the import finishes, **Then** the workflow is marked "Needs review", its schedule is off, and nothing is added to the system until the user reviews it and turns the schedule on.
5. **Given** the schedule units on the system differ from the workflow files (missing, extra, or out of date), **When** the user opens the app, **Then** a banner says "Some schedules need repair" with a "Repair schedules" button that brings the system back in line with the workflow files.
6. **Given** the user wants to uninstall the app, **When** they choose "Remove all schedules" in the app, **Then** every unit the app created is removed and the workflow files are kept.

---

### User Story 6 - Expert calendar expression (Priority: P3)

An expert user wants a schedule the plain kinds cannot express, for example "weekdays at 08:00 and 13:00". They choose "Advanced", type a calendar expression, and see if it is valid, what it means in plain words, and the next 5 run times.

**Why this priority**: Covers the long tail without making the simple choices more complex.

**Independent Test**: Type a valid and an invalid expression; check the validity message, the plain summary, and the next 5 times.

**Acceptance Scenarios**:

1. **Given** "Advanced", **When** the user types `Mon..Fri 08:00`, **Then** the header shows "Valid", a summary such as "Monday to Friday at 08:00", and the next 5 run times.
2. **Given** "Advanced", **When** the user types an invalid expression, **Then** the header shows "This expression is not valid" with the reason, and the schedule is not saved.
3. **Given** a valid expression that never occurs again, **When** the change is autosaved, **Then** the schedule is not saved and the header shows "This schedule never runs again."

---

### User Story 7 - Sensible behavior on handhelds: battery, overlap, Gaming Mode (Priority: P3)

On a handheld, the user wants heavy workflows to skip when on battery. A slow workflow on a short interval must not pile up runs. Schedules still fire while the user plays in Gaming Mode.

**Why this priority**: Bazzite targets handhelds; these rules avoid drained batteries and runaway runs, but the core schedule works without them.

**Independent Test**: With "Only run when plugged in" on and the device on battery, the scheduled time passes without a run. With "If still running: skip", a run that lasts longer than the interval causes later triggers to be skipped, not stacked.

**Acceptance Scenarios**:

1. **Given** "Only run when plugged in" on and the device on battery, **When** the scheduled time arrives, **Then** the run is skipped, a run record with result "skipped" and reason "On battery" is written, and it is not caught up later.
2. **Given** "If still running: Skip the new run" and a run still going, **When** the next trigger arrives, **Then** no second run starts and a run record with result "skipped" and reason "Already running" is written; if several scheduled times pass during the run, one such record is written.
3. **Given** "If still running: Run after the current one" and a run still going, **When** two more triggers arrive, **Then** exactly one more run starts after the current one ends.
4. **Given** the user is in Gaming Mode, **When** a schedule fires, **Then** the workflow runs, and actions that need a person follow the "If nobody can answer" setting (`specs/README.md`, Headless runs).

---

### Edge Cases

- The device sleeps at the scheduled time and catch-up is on: one run on wake, not one per missed time.
- The user is not logged in at the scheduled time: nothing runs (see Assumptions). With catch-up on, a calendar schedule runs once after the next login.
- Daylight saving starts and the scheduled time does not exist that day (for example 02:30): the run happens once, right after the clock change. Daylight saving ends and the time occurs twice: the run happens once.
- The user changes the system time zone: next run times follow the new local time and the list updates the next time it is shown.
- The user changes the system clock by hand: next run times are recalculated; a jump forward past a run time counts as a missed run.
- "Once" schedule after it has run: the schedule becomes "Finished", stays in the workflow, and does not run again until the user picks a new date.
- "Once" schedule whose time passed while the device was off: with catch-up on it runs once at the next start; with catch-up off it becomes "Finished" without running.
- "Monthly on day 29, 30, or 31": skipped in shorter months (the user is told; "Last day" exists for that case).
- A run lasts longer than the workflow timeout (001): the run is ended and recorded as failed with the reason "Timed out"; the failure notification is sent and the schedule continues.
- The user presses Run in the editor while a scheduled run of the same workflow is going: the editor says "This workflow is already running" and offers Stop.
- A unit file exists for a workflow file that is gone (deleted outside the app): the app lists it under "needs repair" and Repair removes it. The runner, if started for a missing workflow, ends with a clear error in the system log and no run record.
- A workflow file is edited outside the app so its schedule changed: the units are out of date; the app reports it and Repair updates them, unless the file is untrusted.
- The app is uninstalled without "Remove all schedules": the leftover units fail to start at their next time and do nothing else; the README documents how to remove them by hand.
- The workflow type is changed from Scheduled to Manual and saved: its units are removed.
- Invalid schedule changes: nothing on the system changes while the schedule is invalid; the last valid schedule stays in effect and the header shows the error until it is fixed (FR-014).
- The schedule is on but the workflow has warnings that fail the run (003, kind mismatch): saving is allowed, the header warns "This workflow will fail when it runs."
- Many workflows scheduled at the same time: each runs independently; random delay is the user's tool to spread them.

## Schedule States

```mermaid
stateDiagram-v2
    state "Not saved" as Draft
    state "Needs review" as NeedsReview
    state "Active (waiting)" as Active
    state "Running" as Running
    state "Paused" as Paused
    state "Finished (once)" as Finished
    state "Needs repair" as NeedsRepair

    [*] --> Draft: new Scheduled workflow
    [*] --> NeedsReview: imported
    NeedsReview --> Paused: user reviews and accepts
    Draft --> Active: save with schedule on
    Draft --> Paused: save with schedule off
    Active --> Running: time reached, conditions met
    Active --> Active: time reached, skipped (still running or on battery)
    Running --> Active: run ends (repeating schedule)
    Running --> Finished: run ends (once schedule)
    Active --> Paused: user turns schedule off
    Paused --> Active: user turns schedule on
    Finished --> Active: user picks a new date and saves
    Active --> NeedsRepair: units missing or out of date
    Paused --> NeedsRepair: units missing or out of date
    NeedsRepair --> Active: Repair (schedule on)
    NeedsRepair --> Paused: Repair (schedule off)
    Active --> [*]: workflow deleted or type changed
    Paused --> [*]: workflow deleted or type changed
    Finished --> [*]: workflow deleted or type changed
```

"Running" while paused is possible if the user pauses during a run: the current run finishes, then the state is Paused.

## Save to Timer to Run

```mermaid
sequenceDiagram
    actor User
    participant Editor as Editor (003)
    participant Store as Workflow file (001)
    participant Bridge as Host bridge (001)
    participant Systemd as systemd user manager (host)
    participant Runner as Headless runner (001)
    participant Records as Run records (001)

    User->>Editor: Set "Every day at 08:00", Save
    Editor->>Bridge: Validate schedule, ask for next 3 run times
    Bridge->>Systemd: Check calendar expression
    Systemd-->>Editor: Valid, next run times
    Editor->>Store: Write workflow file (schedule in trigger settings)
    Editor->>Systemd: Write prefixed timer and service unit files to ~/.config/systemd/user
    Editor->>Bridge: Reload units, enable and start timer
    Bridge->>Systemd: daemon-reload, enable --now timer
    Systemd-->>Editor: Timer active, next elapse
    Editor-->>User: "Next run: tomorrow at 08:00"
    Note over User,Editor: User closes the app, may reboot
    Systemd->>Runner: 08:00: start service (flatpak run ... run <workflow-id>)
    Runner->>Store: Read workflow file, check trust
    Runner->>Records: Write run record (trigger: Schedule)
    alt run failed and notifications on
        Runner->>User: Desktop notification (portal)
    end
    Runner-->>Systemd: Exit status
```

## Requirements *(mandatory)*

### Functional Requirements

**Schedule kinds**

- **FR-001**: The new-workflow picker MUST offer the Scheduled type (MVP, `specs/README.md`).
- **FR-002**: A Scheduled workflow MUST have exactly one schedule, of one of these kinds: Once (date and time); Every N minutes (N in 1, 2, 5, 10, 15, 20, 30); Every N hours (N in 1, 2, 3, 4, 6, 8, 12); Every day at a time; Weekly on chosen weekdays at a time; Monthly on day 1 to 31 or "Last day" at a time; At login; After the computer starts, with a delay from 0 to 60 minutes; Advanced (calendar expression).
- **FR-003**: "Every N minutes" and "Every N hours" runs MUST line up with the clock (for example every 15 minutes runs at :00, :15, :30, :45; every 6 hours at 00:00, 06:00, 12:00, 18:00), so the next run is predictable and survives restarts.
- **FR-004**: "At login" MUST run once each time the user's session manager starts (normally the first login after the computer starts); it MUST NOT run on screen unlock.
- **FR-005**: "After the computer starts" MUST run once per boot, the chosen delay after the computer starts, or right after the user logs in if that is later.
- **FR-006**: Monthly on day 29, 30, or 31 MUST skip months that do not have that day, and the header MUST say so when such a day is picked.
- **FR-007**: Times MUST be entered and shown in the system's local time zone, in the system's 12 or 24 hour format.

**Advanced expression**

- **FR-008**: The Advanced kind MUST accept a systemd calendar expression and validate it with the same rules the system scheduler uses, so what the user sees is what runs.
- **FR-009**: For a valid expression the header MUST show a plain-language summary (when one can be produced) and the next 5 run times; when no plain summary can be produced, it MUST show the next 5 run times only.
- **FR-010**: An invalid expression (with the reason) and any schedule that never runs again MUST NOT be saved; the last valid schedule stays in effect and the rest of the workflow still autosaves (FR-014).

**Header and editor**

- **FR-011**: For a Scheduled workflow, the editor MUST show a schedule header above the first action card (in the place 003 provides), with: an on/off switch, the schedule kind, the fields of that kind, a one-line plain summary, and the next run time.
- **FR-012**: The header MUST offer more options in place (expandable, no new window): catch up missed runs, random delay, if still running, only run when plugged in, notify me when a run fails, and the systemd diagnostics (FR-031).
- **FR-013**: The header MUST preview the next 3 run times for every repeating calendar kind before saving.
- **FR-014**: Schedule changes MUST take effect when they are autosaved (003 FR-061). An invalid schedule MUST NOT be saved; the rest of the workflow still autosaves, and the schedule header MUST show the error until the schedule is fixed.
- **FR-015**: Schedule kinds (9 options) MUST be a dropdown; option sets of 2 to 5 items MUST be inline choices (constitution, Low-Effort UX).

**Missed runs, random delay, overlap, battery**

- **FR-016**: "Catch up missed runs" (default on) MUST make a calendar schedule whose time passed while the device was off, asleep, or logged out run once at the next opportunity, no matter how many times were missed. It does not apply to At login and After the computer starts.
- **FR-017**: "Random delay" (None (default), up to 1, 5, 15, 30, or 60 minutes) MUST start each run at a random time between the set time and the set time plus the delay.
- **FR-018**: "If still running" MUST offer "Skip the new run" (default) and "Run after the current one". With the second, the scheduled start waits on the scheduler side until the active run ends and then starts the run, because the runner never runs two runs of a workflow at once (001 FR-069); at most one start waits, and further triggers while one waits are skipped.
- **FR-019**: The "If still running" rule MUST apply to scheduled triggers. A manual Run while a run of the same workflow is going MUST show "This workflow is already running" with a Stop option and MUST NOT start a second run (the refused start is recorded as skipped, 001 FR-069).
- **FR-020**: "Only run when plugged in" (default off) MUST skip a run when the device runs on battery at the trigger time; a run skipped this way MUST NOT be caught up later. The runner checks this at start when the trigger is "Schedule", so it can write the skipped record. **Superseded by 007 FR-021**: this option is the "Plugged in" condition of `specs/007-event-triggers`, and the skip reason is "Conditions not met: Plugged in".
- **FR-021**: A trigger that is skipped MUST write a run record with result "skipped" and its reason: "Already running" (001 FR-069) or "On battery" (FR-020). Skipped runs MUST show in the run history, the workflow list, and the diagnostics (FR-031), and MUST NOT send a failure notification. When a long run overlaps several scheduled times, one skipped record MUST be written, not one per time.

**Enable and pause**

- **FR-022**: The user MUST be able to pause and resume a schedule with the header switch or from the workflow list, without deleting the workflow or losing its schedule settings.
- **FR-023**: A paused schedule MUST NOT run; its units stay on the system in an inactive state.

**Workflow list and history**

- **FR-024**: The workflow list (003) MUST show, for each Scheduled workflow: the schedule summary, the next run time (or "Paused", "Finished", "Needs review", "Needs repair"), and the last run's time and result.
- **FR-025**: The next run time shown MUST come from the system scheduler when the schedule is saved and active, so it matches what will happen.
- **FR-026**: Each workflow (of any type) MUST have a run history that lists its run records (001), newest first, with start time, trigger, duration, and result; opening one MUST show its per-action log in the 003 log view, in the same window.
- **FR-027**: The history MUST hold the records that 001 keeps (last 100 per workflow, `specs/README.md`, Storage).

**Notifications**

- **FR-028**: Each Scheduled workflow MUST have a "Notify me when a run fails" switch (default on). When on, a failed or timed-out run MUST send a desktop notification through the notification portal naming the workflow and the failed action; activating it MUST open the app on that run's log.
- **FR-029**: Notifications MUST NOT include values the user marked as secret (constitution, Safe Automation). That notifications may not show in Gaming Mode is accepted and documented (`specs/README.md`, Headless runs).

**System units and their life cycle**

- **FR-030**: For each Scheduled workflow, the app MUST manage one timer unit and one service unit in the user's systemd unit folder, named with the app prefix and the workflow ID (for example `bazzite-scheduler-<workflow-id>.timer`), whose service runs the headless runner through `flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <workflow-id>` (`specs/README.md`, Headless runs). The app MUST NOT create, change, or remove any other unit.
- **FR-031**: The header MUST show a "Managed by systemd" diagnostics section: unit names, whether the timer is active, the last and next trigger time as systemd reports them, and a "Copy diagnostics" button. It MUST NOT need a terminal.
- **FR-032**: On save of a trusted Scheduled workflow, the app MUST write or update its units, reload the user manager, and enable and start the timer if the schedule is on, or stop and disable it if off.
- **FR-033**: Renaming a workflow MUST NOT change its unit names (they use the ID); the unit description MUST be updated on save.
- **FR-034**: Deleting a Scheduled workflow MUST ask for confirmation, stop a run in progress (FR-048), remove its units, and delete its run records.
- **FR-035**: Changing the type of a workflow away from Scheduled and saving MUST remove its units.
- **FR-036**: Importing a workflow MUST NOT create, enable, or start any unit. An imported Scheduled workflow MUST be "Needs review" with the schedule off until the user completes the review (001, 003) and turns the schedule on.
- **FR-037**: The runner MUST refuse to run a workflow that is untrusted when it is started by a timer, and record that as a failed run with the reason "Needs review".
- **FR-038**: On start, the app MUST compare its units with the workflow files and, when they differ (unit missing, unit out of date, unit without a workflow file, timer state not matching the switch), show a banner "Some schedules need repair" with a "Repair schedules" button.
- **FR-039**: "Repair schedules" (also in the app menu) MUST rewrite the units of every trusted Scheduled workflow from its file, remove prefixed units that have no workflow file or belong to a non-Scheduled workflow, keep untrusted schedules off, and report what it changed.
- **FR-040**: The app menu MUST offer "Remove all schedules", which, after confirmation, removes every unit the app created and sets all schedules to Paused, keeping the workflow files. The project README MUST tell users to use it before uninstalling and MUST give the manual commands to remove leftover units.
- **FR-041**: Units MUST keep working across Bazzite (rpm-ostree) updates and app (Flatpak) updates without user action, because they live in the user's home and call the app by its ID. When a new app version changes the unit content, FR-038 MUST detect the out-of-date units.

**Runs and headless behavior**

- **FR-042**: Scheduled runs MUST run with the app window closed, after a reboot, and in Gaming Mode, as long as the user is logged in (constitution, Runs When Closed).
- **FR-043**: Every scheduled run MUST produce a run record with trigger "Schedule" (001 FR-073, set by the unit with `--trigger`), and MUST obey the workflow timeout (001).
- **FR-048**: When the app stops a run that runs in another process (the Stop option of FR-019, the editor or workflow list showing a scheduled run, deleting a workflow during a run, the Stop button of 006's running notification), it MUST use `bazzite-scheduler stop <workflow-id>` (001 FR-071), so the run ends "stopped" and its run record is completed. Stopping the systemd unit also ends the run as "stopped" (001 handles the termination signal) and is the fallback when the stop command cannot reach the run.
- **FR-049**: Edits saved in the editor MUST take effect at the next scheduled run, because the service runs the saved workflow file (003 FR-061); a run in progress keeps the version it started with.
- **FR-044**: Actions that need a person MUST follow the "If nobody can answer" setting when no desktop session is reachable (`specs/README.md`, Headless runs).

**Time zones and clock changes**

- **FR-045**: Schedules MUST follow the system's local time zone; after a time zone change, next run times MUST follow the new local time without the user saving again.
- **FR-046**: When a daylight-saving change removes the scheduled time (clocks go forward), that day's run MUST be skipped, as systemd timers do, and the app's help text and the schedule header MUST say so; when it repeats the scheduled time (clocks go back), the run MUST happen once.

**Permissions**

- **FR-047**: This feature MUST NOT add Flatpak permissions beyond those in the table below, all already listed in `specs/README.md`.

| Permission | Why this feature needs it |
|------------|---------------------------|
| `--filesystem=xdg-config/systemd/user:create` | Write the app's own timer and service units to `~/.config/systemd/user` on the host. Narrower than the research's `xdg-config/systemd` (README wins). |
| `--talk-name=org.freedesktop.Flatpak` (from 001) | Through the host bridge: `systemctl --user` to reload, enable, start, stop, and query the units; `systemd-analyze calendar` to validate expressions and compute next runs. |
| Notification portal (no `finish-args` entry) | Failure notifications (FR-028). |

Missed-run tracking is done by systemd on the host. The battery state is read by the runner at start (FR-020) from the power supply state the sandbox can see, or through the host bridge; the plan picks, and neither needs a new permission.

### Key Entities

- **Schedule**: part of a workflow's trigger settings (stored in the workflow file, 001). Attributes: kind, kind fields (date, time, interval, weekdays, day of month, delay, expression), on/off, catch up missed runs, random delay, if still running, only when plugged in, notify on failure.
- **Schedule units**: a timer and a service unit generated from a Schedule, named with the app prefix and workflow ID. Derived data; always rebuildable from the workflow file.
- **Run record**: defined in 001. This feature reads it for the history, the list, and the notifications, and adds the trigger value "Schedule".
- **Schedule state**: what the user sees (Not saved, Needs review, Active, Running, Paused, Finished, Needs repair), computed from the workflow file, its trust state, and the units on the system.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user who has never used systemd sets up a daily schedule on an existing workflow in under 1 minute, in at most 5 clicks after opening the workflow.
- **SC-002**: On the Bazzite test machine, 100% of scheduled runs in a 24-hour test fire with the app closed, including across one reboot and one session spent in Gaming Mode.
- **SC-003**: The next run time shown in the app matches the time the run actually starts within 1 minute (plus the chosen random delay).
- **SC-004**: After the device was off or asleep through one or more scheduled times with catch-up on, exactly one run starts within 2 minutes of waking or logging in.
- **SC-005**: Importing any number of scheduled workflows adds zero units to the system until the user reviews and turns on each one.
- **SC-006**: After deleting a workflow or using "Remove all schedules", zero units of the affected workflows remain on the system.
- **SC-007**: After deleting or corrupting any of the app's unit files by hand, "Repair schedules" restores the system to match the workflow files in one click.
- **SC-008**: 9 of 10 test users can say, from the list alone, when each scheduled workflow last ran, whether it worked, and when it runs next.

## Assumptions

- Schedules run only while the user is logged in (any session, desktop or Gaming Mode). The app does not enable systemd "linger" to run without a login; Bazzite handhelds usually log in automatically at boot, which covers the common case.
- Waking the device from sleep to run a schedule is out of scope (`specs/README.md`).
- One schedule per workflow. Users who need two unrelated schedules use the Advanced kind or a second workflow.
- Interval kinds use a fixed list of values that divide evenly into an hour or a day, so runs line up with the clock; other intervals use Advanced.
- "At login" means the start of the user's systemd session manager. Switching between Desktop Mode and Gaming Mode may or may not count as a new login; this is checked on the test machine and documented.
- "After the computer starts" counts from the machine boot; if the user logs in later than the delay, the run happens right after login.
- Failure notifications are on by default because scheduled runs are unattended.
- Deleting a workflow deletes its run records, so the user can remove their data (constitution, Security Baseline).
- The workflow list, history view placement, and log view come from 003; the run record, trust state, runner command, and host bridge come from 001.
- Flatpak uninstall cannot run app code, so cleanup on uninstall depends on the user using "Remove all schedules" first; leftover units only fail to start and do nothing else.
- systemd does not start a service unit that is still active, so a timer trigger during a scheduled run does not reach the runner by itself. The plan picks a unit layout that lets such a trigger be recorded as skipped (FR-021) or wait (FR-018).
- Next run times are computed by the system scheduler through the host bridge; the plain-language summary is produced by the app for the plain kinds and for common Advanced patterns.
