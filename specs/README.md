# Specs map

This file lists the features of Bazzite Scheduler, how they depend on each other, and the decisions every spec shares. Research behind these decisions: `docs/research/automator.md`. Rules: `.specify/memory/constitution.md`.

## Features

| # | Feature | Milestone | Depends on | Summary |
|---|---------|-----------|------------|---------|
| 001 | [workflow-core](001-workflow-core/spec.md) | MVP | none | Workflow model and file format, action contract and registry, typed data passing, variables, runner, run records, headless command line, host bridge. |
| 002 | [action-library](002-action-library/spec.md) | MVP | 001 | The built-in actions (files, text, shell, apps, notifications, dialogs, flow control, variables). |
| 003 | [workflow-editor](003-workflow-editor/spec.md) | MVP | 001, 002 | The GTK window that follows the Automator layout: library, stacked action cards, log and variables, toolbar, type picker. |
| 004 | [scheduled-workflows](004-scheduled-workflows/spec.md) | MVP | 001, 003 | The "Scheduled" workflow type: systemd user timers, next run, run history, runs when the app is closed. |
| 005 | [folder-actions](005-folder-actions/spec.md) | 2 | 001, 003, 004 | The "Folder Action" workflow type: run when files are added to a folder (systemd path units). |
| 007 | [event-triggers](007-event-triggers/spec.md) | MVP | 001, 003, 004 | The "Event" workflow type (battery, idle, wake, network, apps and games, drives, Bluetooth, Gaming Mode) and Conditions for every triggered type, like iOS Shortcuts automations. |
| 006 | [desktop-integration](006-desktop-integration/spec.md) | 3 | 001, 003 | The "Quick Action" type (Dolphin and Nautilus file menus) and the "Application" type (launcher entry that accepts dropped files). |

```mermaid
flowchart LR
    C[001 workflow-core] --> A[002 action-library]
    C --> E[003 workflow-editor]
    A --> E
    E --> S[004 scheduled-workflows]
    C --> S
    S --> F[005 folder-actions]
    E --> D[006 desktop-integration]
    S --> V[007 event-triggers]
    V --> F
```

Implementation order, shared-file ownership, and the final cross-feature decisions are in [analysis.md](analysis.md). It overrides older text in any spec, plan, or task file.

## Shared decisions

Every spec MUST follow these. A spec that needs to change one says so in its own Clarifications section and the change is copied here.

### Product

- Name: Bazzite Scheduler. Command: `bazzite-scheduler`. Flatpak app ID: `io.github.Dodo_Tech_Hub.BazziteScheduler`.
- Users: Bazzite owners on desktops, laptops, and handhelds who want to automate tasks without writing code. They know their desktop but may not know systemd or shell scripting.
- Platforms: Bazzite desktop mode (KDE Plasma and GNOME images), x86_64. Steam Gaming Mode is not a target for the editor; scheduled and triggered runs still fire there (see Headless runs).
- Distribution: a Flatpak bundle on GitHub Releases. Flathub is later and is not a design constraint now.

### Vocabulary (use these words in every spec and in the UI)

| Term | Meaning |
|------|---------|
| Workflow | An ordered list of actions with a type, variables, and trigger settings. |
| Action | One step in a workflow. A *definition* lives in the action library; an *action* in a workflow is an instance with the user's settings. |
| Settings | The options a user sets on an action (Automator calls them parameters). |
| Items | The data passed between actions. Always a list, possibly empty. |
| Item kind | The type of the items: `text`, `file` (a local file or folder path), `url`, `any`. |
| Workflow type | Manual, Scheduled, Event, Folder Action, Quick Action, Application. Decides the trigger. |
| Trigger | What starts a run: the Run button, the command line, a timer, an event (007), a folder change, a file manager menu, a launcher. Recorded names: Editor, Command line, Schedule, Event, Folder change, Quick Action (Dolphin), Quick Action (Files), Application. |
| Run | One execution of a workflow. Every run produces a run record. |
| Run record | Start and end time, trigger, result (succeeded, failed, stopped, skipped) with a reason, the input items the run started with, and the per-action log. |
| Variable | A named value used as `${name}` inside text settings (never inside script text), or read and written by the variable actions. |
| Host bridge | The one module that runs commands on the host through `flatpak-spawn --host`. |

### Data and execution

- Items are always a list. An action that needs one item receives the list and processes each item; there is no Single container.
- Kind matching: `file` and `url` items can be used where `text` is accepted (they become their path or address). `any` accepts all. Other mismatches are shown as a warning on the card before the run and fail the run if not fixed. Converters: text to file (each line is a path), text to url (each line is an address).
- Each action in a workflow has two switches from Automator: Ignore input (the action receives an empty list) and Disable (the action is skipped and the previous items pass through).
- A run stops at the first failed action. There is no "continue on error" in the MVP.
- One run per workflow at a time. A start while a run of the same workflow is active is refused: it writes a run record with result "skipped" and reason "Already running", and the command line exits with its own exit code (7, see 001). A trigger that wants to wait (004's "Run after the current one") waits on its own side.
- Every run has a timeout (default 1 hour, settable per workflow); a run that passes it is recorded as failed with reason "Timed out". A run can be stopped by the user from the editor or the command line; a run in another process is stopped with `bazzite-scheduler stop <workflow-id>` (mechanism in 001, used as 004 defines).
- Script text is never `${name}`-substituted. Variables reach scripts as environment variables named `BS_VAR_<name>`; variable names are limited to ASCII letters, digits, and underscores, so the name is used unchanged.
- Saved edits take effect at the next run; a timer always runs the saved file, and a run in progress keeps the version it started with.
- Run Shell Script and other host actions run on the host through the host bridge by default, so the user's own tools work. The bridge passes values as arguments and environment variables, never by joining them into a shell string (constitution, Safe Automation).

### Headless runs

- Scheduled and triggered runs start the runner without the editor (`bazzite-scheduler run <workflow-id>`), launched by a systemd user unit through `flatpak run --command=bazzite-scheduler`.
- Actions that need a person (Ask for Confirmation, Ask for Text, Loop in "Ask to continue" mode, and any action with Show when run on) have a setting "If nobody can answer": Fail the run (default) or Use the default answer. A run has nobody to answer when it is headless and no desktop session is reachable, or when it is triggered with `--no-interaction`.
- Desktop notifications go through the notification portal and may not show in Gaming Mode. That is accepted and documented.
- One notification path for the whole app (001 research R22): every notification is sent by `ui/notifications.py` with `Gio.Application.send_notification`. Code without `gi` (actions, trigger hooks, the Files script) runs the app's hidden `bazzite-scheduler notify` command. Buttons use the app actions `app.show-run` (opens the run's log) and `app.stop-run`; the app is D-Bus activatable so they work with the window closed.
- Questions from person-needing actions are shown by the app's hidden `bazzite-scheduler ask` command, a small dialog process inside the app (002), in editor and headless runs alike.
- Trigger behavior plugs into one contract (001 research R20): `TriggerHooks` (`before_start`, `on_event`, `after_run`) per recorded trigger, `TYPE_RULES` per workflow type (checks and review line), and one `triggers.sync_all` that keeps systemd units (004, 005) and desktop entries (006) in line with the workflow files.

### Storage

- Workflows: one JSON file per workflow in `$XDG_DATA_HOME/bazzite-scheduler/workflows/<workflow-id>.json` (inside the sandbox this is under `~/.var/app/<app-id>/`). The file has a `schema_version`. IDs are UUID v4.
- Schema version 1 of the workflow file and the run record holds every field of 001 to 006 (owner decision: nothing is released, so no migrations yet). The single source of truth is `001-workflow-core/contracts/workflow.schema.json` and `run-record.schema.json`. After the first release every format change is a new version with a migration.
- Only `trust` and the trigger switch (`trigger.enabled`) are written outside the editor (command line, Remove all schedules, the folder loop guard), always with `WorkflowStore.update_fields`; the editor merges them before each autosave, so they are never undone (001 research R21).
- Files the app writes outside its own data (systemd units, Dolphin service menus, Files scripts, launcher entries) carry one marker line, `# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file.`, on line 1 (line 2 after `#!`). The app changes or removes only regular files with that marker and never follows a link (001 research R24).
- Run records: `$XDG_STATE_HOME/bazzite-scheduler/runs/`. Keep the last 100 runs per workflow, older ones are deleted.
- Secret variable values are stored in the workflow file, which is written with owner-only permissions (0600). They are blanked on export and masked in logs and run records. The desktop keyring is not used (it may be locked during scheduled runs).
- Import and export: a workflow can be exported to and imported from any `.json` file the user picks with the file chooser portal. An imported workflow is marked untrusted until the user reviews it (constitution, Safe Automation).

### Permissions (Flatpak `finish-args`)

Each spec lists only what it adds. Known so far:

| Permission | Needed by | Why |
|------------|-----------|-----|
| `--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, `--device=dri` | 003 (also used by 002's `ask` dialog and 006's progress window) | Show the window and dialogs. |
| `--talk-name=org.freedesktop.Flatpak` | 001 | Host bridge (`flatpak-spawn --host`): run host commands and `systemctl --user`. This is a sandbox escape; it is required because automation of the user's own system is the product. |
| `--filesystem=xdg-config/systemd/user:create` | 004, 005 | Write the app's own systemd user units: `.service` and `.timer` (004), `.path` (005). |
| `--filesystem=home` | 002 | File actions on the user's files in headless runs with real paths. Also lets 001 read `~/.config/user-dirs.dirs` for the user-folder built-in variables. |
| `--filesystem=/run/media`, `--filesystem=/var/mnt` | 002, 005 | Read and write removable drives, SD cards, and other disks in headless runs and watch folders on them. The file chooser portal is used only to pick paths in the editor. |
| `--share=network` | 002 | Download URLs. Hosts are only the ones the user puts in a workflow. |
| `--filesystem=xdg-data/kio/servicemenus:create`, `--filesystem=xdg-data/nautilus/scripts:create`, `--filesystem=xdg-data/applications:create` | 006 | Write the app's own Dolphin service menus, Files scripts, and launcher entries. |

007 (event triggers and conditions) adds no permission: it reads `/sys`, `/proc/net`, the home folder (Steam files), and `/run/media` through the permissions above and asks the host through the host bridge (007 research E1). No `finish-args` entry is needed for the notification portal, the file chooser portal, or the app's own hidden `ask` and `notify` commands, which run inside the sandbox through the host bridge's in-app mode.

### Workflow types per milestone

The new-workflow picker shows only types that work in the current build. MVP: Manual, Scheduled, Event (with Conditions on Scheduled and Event). Milestone 2 adds Folder Action. Milestone 3 adds Quick Action and Application.

### Out of scope (from the research, section 9)

Recording user actions (Watch Me Do), dictation commands, print and image capture plugins, per-app actions (mail, calendar, contacts, music, photos), AppleScript and JavaScript actions, loading third-party action plug-ins, a system-wide Services menu for selected text, waking the machine from suspend.
