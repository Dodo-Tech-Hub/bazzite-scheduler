# Feature Specification: Workflow Core

**Feature Branch**: `001-workflow-core`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "The workflow engine without GUI: workflow model and JSON file format (schema_version, migration), action definition contract (name, category, description sections summary/input/result/options/requires/note, accepted and provided item kinds, settings schema with field types the editor renders automatically, needs a person, runs on host), action registry, typed item passing with kind matching and converters, Ignore input and Disable, variables (`${name}` substitution, built-in variables, `-D` overrides), the runner (sequential, stop, timeout, step and pause hooks for the editor, per-action log with durations, events the editor can observe), run records storage and retention, the headless command line (`bazzite-scheduler run <workflow-id|path> [-i items|-] [-D name=value] [-v] [--no-interaction] [--json]`, `list`, exit codes, clig.dev rules), untrusted import marking, and the host bridge (single module, argument arrays, environment variables, timeouts, stop). Actions themselves belong to 002; only the contract plus one or two trivial test actions."

## Context

This feature is the engine that every other feature builds on: 002 adds real actions through the contract defined here, 003 shows and edits workflows and observes runs through the events defined here, 004 to 006 start runs through the headless command line defined here.

It has no window. Everything in it can be used and tested from the command line and from automated tests without a display (constitution, Testable Without a Desktop).

Shared vocabulary and decisions come from `specs/README.md`; this spec does not repeat them unless it adds detail.

Two test actions exist only to prove the engine in tests and are not part of the shipped action library:

| Test action | Accepts | Provides | Settings | Behavior |
|-------------|---------|----------|----------|----------|
| Emit Text | nothing | `text` | Text (multi-line text) | Outputs one text item per line of its Text setting, after variable substitution. |
| Run Test Command | `text` | `text` | Program (text), Arguments (text list) | Runs on the host through the host bridge: the program gets the Arguments, then each input item as one more argument. Each line of the program's output becomes one text item. A non-zero exit fails the action. |

Contract tests may also use throwaway definitions (for example one marked "needs a person"); these never ship.

## Clarifications

### Session 2026-12-04

- Refinement of the shared decision "Variable: a named value used as `${name}` inside text settings": settings of the field type Script are never substituted, because putting a value into script text is joining it into a shell string (constitution, Safe Automation) and because shell scripts use `${...}` themselves. Actions that run scripts receive variable values as environment variables named `BS_VAR_<name>` instead (FR-070). Copied to `specs/README.md`.
- Q: What happens when a workflow is started while a run of it is still active (for example a timer fires during a manual run)? → A: The start is refused. One run per workflow at a time. The refused attempt writes a run record with result "skipped" and reason "Already running", and the command line exits with code 7. 004's "Run after the current one" option is done by the scheduler side waiting, not by the runner allowing parallel runs (FR-069).
- Q: Where are secret variable values stored? → A: In the workflow file, which is written readable and writable only by the user (0600). Secret values are blanked on export and masked in logs and run records. No keyring, because it may be locked during scheduled runs (FR-068).
- Q: Should skipped starts be visible as runs? → A: Yes. Run records get a fourth result "skipped", with a reason. Results are: succeeded, failed, stopped, skipped (FR-035).
- Q: How do variables reach scripts? → A: Script text is never `${name}`-substituted. Every workflow variable and built-in variable reaches the script as the environment variable `BS_VAR_<name>`. Variable names are limited to ASCII letters, digits, and underscores, so the name is used unchanged (FR-028, FR-070).
- Q: How is a run stopped from another process (for example the editor stopping a scheduled run)? → A: 001 provides the mechanism: an active run is registered in the app's runtime folder and `bazzite-scheduler stop <workflow-id>` asks it to stop (FR-069, FR-071). 004 defines when the app uses it.
- Q: How is a timeout recorded? → A: Result "failed" with reason "Timed out", exit code 5 (FR-037).
- Q: How do the user-folder built-ins read the user's folder settings? → A: Through the home access confirmed in 002 (`--filesystem=home`), which covers `~/.config/user-dirs.dirs`. No extra permission.
- Q: (Consistency with 003, 005, 006) What must the contract and the run record carry for the other specs? → A: Each setting field declares what it touches (commands, paths with the operation, apps, addresses, workflows) for the review summary (FR-072); definitions declare whether input is optional and whether the action can be shown when run (FR-013, FR-014); each action has a Show when run switch (FR-002, FR-074); the run record keeps the input items the run started with (FR-042); trigger names are fixed (FR-073); the command line takes `--trigger` and file items after `--` (FR-047). Field types App and Workflow are added for 002's Launch Application, Quit Application, and Run Workflow (FR-016).
- Q: (Reconciliation of 002 to 006, owner decision) Do the trigger fields of 004 to 006 need new schema versions? → A: No. Nothing is released, so schema version 1 of the workflow file holds every trigger field (`enabled`, `notify_on_failure`, `schedule`, `folder`, `desktop`) and the optional action `title`, and run-record schema version 1 holds every reason code below. The migration mechanism (FR-005) ships with no steps and is tested with a test-only step.
- Q: (Reconciliation) May a trigger spec add failed reasons too? → A: Yes. 006's Quick Action input check fails a run with "Nothing selected" or "Input not accepted" (FR-035).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a saved workflow from the command line and see what happened (Priority: P1)

A user (or a systemd unit created by 004) runs a saved workflow without opening the editor: `bazzite-scheduler run <workflow-id>`. The actions run one after another, the final items are printed, the exit code tells scripts whether it worked, and a run record is kept so the user can later see what ran while they were away.

**Why this priority**: Without a headless runner nothing can be scheduled or triggered, which is the purpose of the product. Every other story plugs into this one.

**Independent Test**: Place a workflow file made of the Emit Text test action in the workflow store, run it with the command line, and check stdout, the exit code, and the run record.

**Acceptance Scenarios**:

1. **Given** a stored workflow whose only action is Emit Text with "a" and "b" on two lines, **When** the user runs `bazzite-scheduler run <id>`, **Then** stdout shows `a` and `b` on two lines, the exit code is 0, and a run record with result "succeeded" and one action log entry with its duration exists.
2. **Given** the same workflow, **When** the user adds `-v`, **Then** stderr also shows each action as it starts and finishes, with its duration, while stdout is unchanged.
3. **Given** the same workflow, **When** the user adds `--json`, **Then** stdout holds exactly one JSON document with the run id, workflow id, result, start and end time, output items, and the per-action log, and nothing else.
4. **Given** a workflow whose Run Test Command action runs a program that exits with status 1, **When** the user runs it, **Then** the run stops at that action, later actions are marked "not run", stderr shows a one-line reason, the exit code is 1, and the run record result is "failed" with the action's error message.
5. **Given** three stored workflows, **When** the user runs `bazzite-scheduler list`, **Then** each workflow is shown once with its id, name, and type, untrusted workflows are marked, and `list --json` prints the same as a JSON array.
6. **Given** an id that matches no stored workflow and no readable file, **When** the user runs it, **Then** stderr says the workflow was not found and the exit code is 3.
7. **Given** a workflow with 101 run records, **When** a new run finishes, **Then** only the 100 newest run records of that workflow remain.

---

### User Story 2 - Pass typed items from action to action (Priority: P1)

Each action receives the items the previous action produced. Kinds (`text`, `file`, `url`, `any`) decide whether the items fit. Where a converter exists it is applied automatically; where nothing fits, the user is warned before the run and the run fails if it is not fixed. Ignore input and Disable work as in Automator.

**Why this priority**: Data flowing down the stack is the core of the Automator model; without it a workflow is just a list of unrelated steps.

**Independent Test**: Build workflows from the two test actions and throwaway definitions with different kinds, run them, and check the items each action received in the action log and events.

**Acceptance Scenarios**:

1. **Given** Emit Text followed by Run Test Command running `echo`, **When** the workflow runs, **Then** Run Test Command receives the two text items as two separate arguments and outputs them.
2. **Given** an action that accepts `file` placed after Emit Text with the lines `/tmp/a` and `/tmp/b`, **When** the workflow is checked, **Then** no warning is shown, and at run time the text-to-file converter turns the two lines into two file items and the action log notes the conversion.
3. **Given** an action that provides `file` followed by an action that accepts `text`, **When** the workflow runs, **Then** the second action receives the paths as text without any converter.
4. **Given** an action that provides `url` followed by an action that accepts only `file`, **When** the workflow is checked, **Then** a kind-mismatch issue naming both actions is reported, and running it fails before the first action starts with exit code 3.
5. **Given** a workflow A, B, C where B is disabled, **When** it runs, **Then** B is logged as "skipped" and C receives A's items.
6. **Given** a workflow A, B where B has Ignore input on, **When** it runs, **Then** B receives an empty list and no kind check is made between A and B.
7. **Given** text input lines that cannot become a URL (no scheme), **When** the text-to-url converter is applied, **Then** the run fails with a message naming the line number.

---

### User Story 3 - Use variables in settings (Priority: P2)

A user declares variables in a workflow and writes `${name}` inside text and path settings, for example a destination of `${downloads_folder}/backup-${date}`. Built-in variables give common values. When running from the command line the user can override a variable for one run with `-D name=value`. Values marked secret never appear in logs or run records.

**Why this priority**: Variables make one workflow reusable for many cases and are part of the Automator model, but simple workflows work without them.

**Independent Test**: Run an Emit Text workflow whose text uses declared and built-in variables, with and without `-D`, and compare the output.

**Acceptance Scenarios**:

1. **Given** a variable `name` with value `World` and Emit Text with `Hello ${name}`, **When** the workflow runs, **Then** the output is `Hello World`.
2. **Given** the same workflow, **When** it runs with `-D name=Deck`, **Then** the output is `Hello Deck` and the workflow file still holds `World`.
3. **Given** Emit Text with `${home} ${user} ${year}-${month}-${day}`, **When** it runs, **Then** each built-in is replaced by the current user's home folder, user name, and the local date at run start, with zero-padded month and day.
4. **Given** Emit Text with `$${name}`, **When** it runs, **Then** the output is the literal text `${name}`.
5. **Given** Emit Text with `${missing}` and no such variable, **When** the workflow is checked, **Then** an issue names the unknown variable and the action, and the run fails before any action starts with exit code 3.
6. **Given** `-D missing=1` or `-D home=/x`, **When** the user runs the workflow, **Then** the command prints that the variable is not declared or is built-in and cannot be set, and exits with code 2 without running.
7. **Given** a variable `token` marked secret with value `s3cr3t` used in an argument of Run Test Command running `true`, **When** the workflow runs with `-v` and `--json`, **Then** `s3cr3t` appears in no log line, no JSON output, and no run record; `[hidden]` appears in its place.
8. **Given** a variable value `; rm -rf ~` used in a Run Test Command argument, **When** the workflow runs, **Then** the program receives exactly that text as one argument and no other command runs.

---

### User Story 4 - Control a run: stop, timeout, step, and pause (Priority: P2)

Every run can be stopped by the user and stops by itself after its timeout. The editor (003) can pause before the next action, step through one action at a time, resume, and follow progress through events.

**Why this priority**: Runs happen unattended and run user commands; a runaway run must always end (constitution, Safe Automation). Step and pause are needed by the editor but not by headless runs.

**Independent Test**: Use Run Test Command running `sleep 600`, then stop the run from the command line and through the runner's control functions, and check the result, timing, and that no host process is left.

**Acceptance Scenarios**:

1. **Given** a running workflow whose current action runs `sleep 600` on the host, **When** the user presses Ctrl-C or the process receives a termination signal, **Then** the host process ends, the run result is "stopped" within 10 seconds, the exit code is 4, and the run record says so.
2. **Given** a workflow with a timeout of 2 seconds running `sleep 600`, **When** 2 seconds pass, **Then** the host process ends, the run result is "failed" with the reason "Timed out", and the exit code is 5.
3. **Given** a workflow of three actions started with "pause before the next action" requested, **When** the editor asks for one step, **Then** exactly the first action runs, the run reaches "paused", and the events "action started", "action finished", and "paused" are emitted in that order.
4. **Given** a paused run, **When** the editor asks to resume, **Then** the remaining actions run and the time spent paused does not count toward the timeout.
5. **Given** a paused run, **When** the user stops it, **Then** the run result is "stopped" and the remaining actions are marked "not run".

---

### User Story 5 - Run host commands safely through one bridge (Priority: P2)

Actions that need the user's own tools run them on the host system, outside the Flatpak sandbox, through one host bridge. The bridge always passes values as separate arguments and environment variables, applies a time limit, and ends the command when the run stops.

**Why this priority**: Most useful automation on Bazzite needs host tools (002's Run Shell Script, app launching, `systemctl --user` for 004). Doing it in one audited place is a constitution rule.

**Independent Test**: Use Run Test Command with hostile argument values, a long-running program, a large output, and a missing program, inside and outside the sandbox.

**Acceptance Scenarios**:

1. **Given** Run Test Command with arguments `a b`, `"quoted"`, `$(id)`, and a value containing a newline, **When** it runs `printf '%s\n'`, **Then** the program receives four arguments with exactly those values.
2. **Given** an environment variable passed by the action, **When** the host program reads it, **Then** it sees exactly the passed value.
3. **Given** a program that does not exist on the host, **When** the action runs, **Then** the run fails with a message that the program was not found.
4. **Given** the app runs without permission to reach the host, **When** a host action runs, **Then** the run fails with a plain message that the host system cannot be reached, and no command runs inside the sandbox instead.
5. **Given** the app runs outside Flatpak (development and tests), **When** a host action runs, **Then** the command runs directly as a local process with the same argument, environment, timeout, and stop behavior.

---

### User Story 6 - Keep workflows safe across app updates (Priority: P2)

Workflows are stored as readable JSON files with a schema version. A newer app version opens older files without losing anything; a broken or newer file is never overwritten.

**Why this priority**: Users own their automations and must not lose them on an update (constitution, Open Local Data). It matters from the first release that changes the format.

**Independent Test**: Load fixture files for every earlier schema version, a broken file, and a file from a newer version, and check the results and the files on disk.

**Acceptance Scenarios**:

1. **Given** a workflow file with an older `schema_version`, **When** it is loaded, **Then** it is migrated in memory to the current version without losing actions, settings, or variables, and the file on disk is unchanged until the workflow is saved.
2. **Given** that migrated workflow, **When** it is saved, **Then** a backup of the old file is kept next to it and the new file has the current `schema_version`.
3. **Given** a file with a `schema_version` higher than the app knows, **When** it is loaded, **Then** it is refused with the message that it was made by a newer version, and the file is not changed.
4. **Given** a file that is not valid JSON or does not match the schema, **When** it is loaded, **Then** it is refused with a message naming the first problem and its location, and the file is not changed.
5. **Given** a workflow using an action id that is not in the registry, **When** it is loaded, **Then** it loads (so it can be viewed and fixed), the unknown action is reported as an issue, and running it fails before any action starts.
6. **Given** a save is interrupted (crash or power loss), **When** the app starts again, **Then** the workflow file is either the old or the new complete version, never a partial one.

---

### User Story 7 - Import a workflow without running it (Priority: P3)

A user gets a workflow file from someone else. Importing it stores a copy marked untrusted. Nothing runs and no trigger is created. Before its first run the user sees which commands and paths it will touch and confirms.

**Why this priority**: Sharing workflows is useful but not needed for the MVP's own workflows; the safety rule applies as soon as import exists (constitution, Safe Automation).

**Independent Test**: Import a fixture workflow containing a host action, try to run it with and without a terminal, and check that nothing ran before confirmation.

**Acceptance Scenarios**:

1. **Given** a workflow file, **When** it is imported, **Then** a copy is stored marked untrusted, no action runs, and no trigger is created; if its id already exists in the store it gets a new id instead of replacing the existing workflow.
2. **Given** an untrusted stored workflow, **When** its review summary is requested, **Then** it lists every action that runs on the host, every script and command setting with its text, every file and folder path setting, and every action that needs a person.
3. **Given** an untrusted stored workflow run from a terminal, **When** the command starts, **Then** it prints the review summary and asks "Run this workflow? [y/N]"; on yes the workflow is marked trusted and runs; on anything else nothing runs and the exit code is 6.
4. **Given** an untrusted workflow run with `--no-interaction` or without a terminal, **When** the command starts, **Then** nothing runs, stderr says the workflow must be reviewed first, and the exit code is 6.
5. **Given** a workflow file given by path that is not in the store, **When** it is run, **Then** it is treated as untrusted for that run in the same way, and confirming does not add it to the store.
6. **Given** a workflow with a secret variable, **When** it is exported, **Then** the exported file has the secret value empty.

---

### User Story 8 - Add an action by writing only its definition (Priority: P3)

An action author (the 002 work) adds an action by writing one definition: name, category, description sections, accepted and provided kinds, settings schema, whether it needs a person, whether it runs on host, and the run behavior. It appears in the registry with no change to the runner, the file format, or the editor.

**Why this priority**: It is the integration point for 002 and 003; the test actions prove it, and real actions come with 002.

**Independent Test**: Register a throwaway definition in a test, check the registry entry, run a workflow using it, and check its settings are validated from the schema.

**Acceptance Scenarios**:

1. **Given** a new valid definition, **When** the registry loads, **Then** it is listed with its name, category, description sections, kinds, and settings schema, and it can be used in a workflow.
2. **Given** two definitions with the same id, or a definition missing its name, category, or summary, **When** the registry loads, **Then** loading fails with a message naming the definition (a developer error, caught by tests).
3. **Given** a definition marked "needs a person", **When** it is registered, **Then** it has the setting "If nobody can answer" with the choices "Fail the run" (default) and "Use the default answer" without the author declaring it.
4. **Given** that action with "Fail the run" in a run started with `--no-interaction`, **When** it is reached, **Then** the run fails with the message that nobody can answer and the exit code is 1; with "Use the default answer" the action continues with its default.
5. **Given** a stored action whose settings were saved by an older version of its definition, **When** the workflow is loaded, **Then** the definition's settings upgrade is applied and nothing the user set is lost.

---

### Edge Cases

- An action returns items of a kind it did not declare, or a mix of kinds: the run fails at that action with a message about the action, since this is an action bug.
- A provider declares `any`: no kind warning is shown before the run; the actual kind of the returned items is checked when the next action starts, and a mismatch without a converter fails the run.
- The first action receives the trigger items (command line `-i`, empty for a plain Run); kind matching applies the same way as between actions.
- An action that accepts nothing drops the items it would have received; an action that provides nothing passes an empty list to the next action.
- All actions are disabled: the run succeeds and outputs the trigger items unchanged.
- The text-to-file converter skips empty lines and resolves a relative path against the run's working folder (the current folder for the command line, the home folder otherwise).
- `-i -` with empty stdin gives an empty list; a final line ending does not create an extra empty item.
- A `-D` value contains `=`: only the first `=` separates the name from the value.
- A substituted value contains `${other}`: it is inserted literally and not expanded again.
- A built-in user folder (for example Music) is not configured on the system: the built-in resolves to the home folder.
- The date and time built-ins are read once at run start, so a run crossing midnight uses one date throughout.
- A host program writes more than 16 MiB to stdout or stderr: the action fails with the message that the output is too large, and the program is ended.
- A failing host program writes a long error output: the action's error message keeps only the last 2,000 characters of it.
- The machine crashes or loses power during a run: the run record left unfinished is reported as "failed" with the reason "interrupted" once that run is no longer active.
- The workflow store or run records folder does not exist yet: it is created on first use.
- A stored workflow file exists but cannot be loaded when run by id: a run record with result "failed" and the load error is still written, so the user can see it in the app.
- The same workflow is started while a run of it is still active (for example a timer fires during a manual run): the start is refused, a run record with result "skipped" and reason "Already running" is written, and the command line exits with code 7 (FR-069).
- A stop request arrives while an action is in progress that ignores it: the run is still reported "stopped" after 10 seconds and the action's host processes are ended.

## Requirements *(mandatory)*

### Functional Requirements

#### Workflow model and file format

- **FR-001**: A workflow MUST have: an id (UUID v4), a name (1 to 100 characters), a workflow type (Manual, Scheduled, Folder Action, Quick Action, Application), a timeout, an ordered list of actions, a list of variables, a trust state (trusted or untrusted), trigger settings owned by the specs of each workflow type, and created and modified times.
- **FR-002**: Each action in a workflow MUST have: its own id (UUID v4), the id and version of its action definition, its settings values, an Ignore input switch, a Disable switch, and a Show when run switch (FR-074).
- **FR-003**: Each workflow MUST be stored as one human-readable JSON file at `$XDG_DATA_HOME/bazzite-scheduler/workflows/<workflow-id>.json` with an integer `schema_version` starting at 1; the format MUST be documented in the repository.
- **FR-004**: Loading MUST validate the whole file against the schema of its version and refuse a file that is not valid JSON, does not match the schema, or has unknown fields, with a message naming the first problem and where it is. A refused file MUST NOT be changed.
- **FR-005**: Loading a file with an older `schema_version` MUST migrate it in memory, step by step through every version, to the current one without losing data; every format change MUST ship with its migration step and a test fixture of the old version.
- **FR-006**: The first save of a migrated workflow MUST keep a backup copy of the old file next to it before it is replaced.
- **FR-007**: A file with a `schema_version` newer than the app knows MUST be refused with the message that it was made by a newer version of the app, and MUST NOT be changed.
- **FR-008**: Saving MUST replace the file completely or not at all, so a crash never leaves a partial file; workflow files and run records MUST be readable and writable only by the user.
- **FR-009**: The engine MUST report validation issues of a loaded workflow without refusing to load it: unknown action id, action version newer than its definition, missing required setting, setting value that does not match its field type, unknown variable in `${...}`, invalid or duplicate variable name, and kind mismatch without a converter. A workflow with issues MUST NOT run.
- **FR-010**: The timeout MUST default to 1 hour and be settable per workflow from 1 second to 24 hours.
- **FR-011**: Deleting a workflow through the engine MUST also delete its run records; the engine MUST also be able to delete all run records of one workflow without deleting the workflow.

#### Action definition contract and registry

- **FR-012**: Every action definition MUST declare: a stable id that is never reused, an integer version, a name, one category from the list defined by 002, search keywords, and description sections: summary (required), and optional input, result, options, requires, and note texts.
- **FR-013**: Every definition MUST declare the item kinds it accepts (a set of `text`, `file`, `url`, `any`; an empty set means it takes no input), whether its input is optional (it also does useful work with an empty list, so the editor does not warn when nothing is passed in), and the one item kind it provides (or none).
- **FR-014**: Every definition MUST declare whether it needs a person to answer while it runs, whether it runs on the host, and whether it can be shown when run (default yes; a definition may opt out).
- **FR-015**: Every definition MUST declare its settings as a schema of fields, each with: a key, a label, optional help text, a default value, whether it is required, and the attributes of its type. The editor MUST be able to show any action's settings from this schema alone, with no per-action screen.
- **FR-016**: The setting field types MUST be the ones in the table below; adding a type needs a change to this spec.

| Field type | Value | `${name}` substituted | Always listed in review summary (any field that declares a touch is listed too, FR-072) | What the editor shows (003 picks the control) |
|------------|-------|----------------------|--------------------------|-----------------------------------------------|
| Text | one line of text; may be marked secret | yes | no | a text entry, hidden characters when secret |
| Multi-line text | text with line breaks | yes | no | a multi-line text area |
| Text list | ordered list of text values | yes, per value | no | an editable list of entries |
| Script | program text run by an interpreter | no (see Clarifications) | yes, with its text | a monospace multi-line editor |
| Command | a program name or path to run | yes | yes | a text entry |
| Number | integer or decimal with optional minimum, maximum, and unit label | no | no | a number entry |
| Switch | on or off | no | no | a switch |
| Choice | one value from a fixed list of labeled options | no | no | inline choices for 2 to 5 options, a dropdown for more |
| File | one local file path | yes | yes | a path entry with a file picker |
| Folder | one local folder path | yes | yes | a path entry with a folder picker |
| Path list | ordered list of file or folder paths | yes, per value | yes | a list with add and remove |
| Variable | the name of one declared workflow variable | no | no | a dropdown of the workflow's variables |
| App | one installed desktop app, stored by its app ID | no | yes | a searchable list of the apps in the desktop's app menu |
| Workflow | the id of one saved workflow | no | yes | a dropdown of saved workflows, shown by name |

- **FR-072**: A definition MUST declare what it touches, for the review summary (FR-055) and 003's review dialog: for each setting field that names something the action uses, the kind of touch (command, path, app, address, or workflow) and, for paths, the operation (read, write, move, move to trash, or delete permanently); and the operation it applies to its input items, if any. An operation may depend on another setting's value (for example a "Delete permanently" switch), which the definition names. Items that arrive only at run time are not listed.
- **FR-017**: A definition marked "needs a person" MUST get the Choice setting "If nobody can answer" with the options "Fail the run" (default) and "Use the default answer", added by the registry.
- **FR-018**: A definition MAY provide a settings upgrade from each of its older versions; loading an action saved with an older definition version MUST apply it, and an action with a newer version than its definition MUST be a validation issue.
- **FR-019**: The registry MUST list all definitions with their contract and let callers look a definition up by id and list definitions by category; it MUST fail to load on a duplicate id or an incomplete definition, naming the definition.
- **FR-020**: An action MUST be addable by writing its definition and registering it, with no change to the runner, the file format, the command line, or the editor.
- **FR-021**: When it runs, an action MUST receive its input items, its settings with variables substituted, and a run context that lets it: write log entries, read and set declared variables, know whether a person can answer, know whether a stop was requested, and run host commands through the host bridge. It MUST return a list of items of its declared kind or a failure with a plain-language message.

#### Items, kinds, and conversion

- **FR-022**: Items MUST always be a list, possibly empty; all items in one list MUST have the same kind; an action that needs one item processes each item of the list (no single-item container).
- **FR-023**: Kind matching between the items passed in and the accepting action MUST follow this decision table, in order:

| Items passed in | Action accepts | Result |
|-----------------|----------------|--------|
| any kind | `any`, or the same kind | passed unchanged |
| `file` | `text` | passed as their paths |
| `url` | `text` | passed as their addresses |
| `text` | `file` (not `text` or `any`) | converted: each non-empty line becomes a path |
| `text` | `url` (not `text` or `any`) | converted: each non-empty line becomes an address; a line without a scheme fails the run |
| empty list | anything | passed unchanged, no check |
| any other pair | | kind-mismatch issue before the run; a run-time mismatch fails the run |

- **FR-024**: Every converter applied at run time MUST be noted in the action log of the receiving action.
- **FR-025**: Disable MUST skip the action and pass the items from the last enabled action (or the trigger) to the next action; kind matching MUST be checked against that last enabled provider.
- **FR-026**: Ignore input MUST give the action an empty list and skip kind matching for that action's input.
- **FR-027**: An action that accepts nothing MUST receive an empty list; an action that provides nothing MUST pass an empty list to the next action.

#### Variables

- **FR-028**: A workflow variable MUST have a name, a text value, and a secret flag; names MUST start with an ASCII letter (a to z, A to Z), contain only ASCII letters, digits, and underscores, be at most 64 characters, be case-sensitive, be unique in the workflow, and not equal a built-in name.
- **FR-029**: In settings whose field type is substituted (FR-016), `${name}` MUST be replaced by the variable's current value just before the action runs; `$${` MUST produce a literal `${`; any other `$` MUST be left as is; inserted values MUST NOT be expanded again.
- **FR-030**: These built-in variables MUST exist and be read-only: `home`, `user`, `host_name`, `date` (YYYY-MM-DD), `time` (HH:MM:SS), `year`, `month`, `day`, `hour`, `minute`, `second` (zero-padded), `weekday` (1 for Monday to 7 for Sunday), and the user folders `desktop_folder`, `documents_folder`, `downloads_folder`, `music_folder`, `pictures_folder`, `videos_folder`, `templates_folder`, `public_folder`. Date and time MUST be the local time of the machine read once at run start; paths MUST be the paths on the host, not inside the sandbox.
- **FR-070**: An action that runs a Script setting MUST give the script every workflow variable and every built-in variable as an environment variable named `BS_VAR_<name>` with its current value (for example `dest` becomes `BS_VAR_dest`). Names need no cleaning because FR-028 already limits them to ASCII letters, digits, and underscores; case is kept. Secret values are passed but never logged (FR-032, FR-067).
- **FR-031**: `-D name=value` MUST set a declared workflow variable for that run only and MUST NOT change the workflow file; naming an undeclared or built-in variable MUST be a usage error. `-D` may be repeated.
- **FR-032**: The value of every secret variable, and of every secret Text setting, MUST be replaced by `[hidden]` wherever it would appear in log entries, events sent to observers, command-line output in verbose or JSON mode, and run records. Final output items are not redacted.

#### Runner

- **FR-033**: The runner MUST check the workflow (FR-009) before the first action and fail the run without running any action if there are issues.
- **FR-034**: The runner MUST run enabled actions one at a time in list order and stop the run at the first failed action; later actions MUST be marked "not run". There is no continue-on-error.
- **FR-035**: The run MUST end with one result: "succeeded", "failed", "stopped", or "skipped". A failed run MUST carry a reason: an action failed (with its message), Timed out, not valid, nobody could answer, needs review, cannot load, or interrupted. A skipped run ran no action and MUST carry a reason: "Already running" (FR-069), or a reason defined by the spec of the trigger ("On battery" in 004, "Loop guard" in 005). A trigger spec may also define failed reasons ("Nothing selected" and "Input not accepted" in 006).
- **FR-069**: Only one run of a workflow MUST be active at a time. A start while a run of the same workflow is active MUST be refused: no action runs, a run record with result "skipped" and reason "Already running" is written, and the command line exits with code 7. While a run is active, the runner MUST register it in the app's runtime folder (shared by every instance of the app, unlike process IDs inside the sandbox) so another process of the app can find it and send it a stop request. A trigger spec that wants to wait for the current run (004's "Run after the current one") waits on its own side and starts the run after the active one ends.
- **FR-036**: A stop request MUST make the run reach "stopped" within 10 seconds: the current action is told to stop, the host processes it started are ended, and the remaining actions are marked "not run".
- **FR-037**: When the run's timeout passes, the runner MUST end it in the same way as a stop and record the result "failed" with the reason "Timed out". Time spent paused MUST NOT count toward the timeout.
- **FR-038**: The runner MUST let its caller request a pause before the next action, run exactly one more action and then pause (step), and resume. A pause MUST take effect between actions, never in the middle of one.
- **FR-074**: When an action's Show when run switch is on (only offered when its definition allows it, FR-014), the runner MUST pause before that action, emit "Show when run", and wait for the observer to answer Continue, with setting values for this run only, or Cancel, which ends the run "stopped". An action with Show when run on gets the "If nobody can answer" setting (FR-017); with nobody to answer, "Use the default answer" runs the action with its saved settings and "Fail the run" fails the run.
- **FR-039**: The runner MUST decide at run start whether a person can answer: no when started with `--no-interaction`, or when no desktop session of the user is reachable.
- **FR-040**: The runner MUST emit these events to any observer, in order, during the run:

| Event | Carries |
|-------|---------|
| Run started | run id, workflow id, trigger, start time |
| Action started | action index and id, name, input item count |
| Conversion applied | action index, from kind, to kind |
| Log entry | action index, level (info, warning, error), message |
| Action finished | action index, duration, output items |
| Action skipped | action index (disabled) |
| Action failed | action index, duration, message |
| Paused / Resumed | index of the next action |
| Show when run | action index (FR-074) |
| Run finished | result, reason, end time, final items |

- **FR-041**: For each action the runner MUST log: index, definition id, name, start, end, duration in milliseconds, input and output item counts, converter applied, outcome (succeeded, failed, skipped, not run), and its message. Item values passed between actions and output items MUST NOT be stored in the run record; they are only sent in events and printed by the command line. Only the input items the run started with are stored (FR-042).

#### Run records

- **FR-042**: Every run, manual or triggered, MUST write a run record in `$XDG_STATE_HOME/bazzite-scheduler/runs/` in a documented, human-readable JSON format with a `schema_version`: run id (UUID v4), workflow id, workflow name at run time, trigger, start and end time, result and reason, timeout used, the input items the run started with (so 005 and 006 can show what a triggered run received, and the user can rerun them), per-action log (FR-041), and log entries.
- **FR-073**: The trigger recorded in a run record MUST be one of: "Editor" (Run or Step in 003), "Command line", "Schedule" (004), "Folder change" (005), "Quick Action (Dolphin)", "Quick Action (Files)", "Application" (006).
- **FR-043**: The record MUST be written when the run starts and completed when it ends, so a record left unfinished by a crash is shown as "failed" with the reason "interrupted" once that run is no longer active.
- **FR-044**: After a run ends, only the 100 newest run records of that workflow MUST be kept; older ones MUST be deleted.
- **FR-045**: Run records MUST be readable per workflow, newest first, so the editor (003) and run history (004) can show them.

#### Command line

- **FR-046**: `bazzite-scheduler run <workflow-id|path>` MUST run the stored workflow with that id, or else the workflow file at that path.
- **FR-047**: `-i <text>` MUST add one text item to the workflow input and may be repeated; `-i -` MUST read stdin, one item per line. Every argument after an end-of-options marker `--` MUST become one `file` item, unchanged and in order (used by 006's desktop entries). `--trigger <name>` MUST set the recorded trigger to one of the names in FR-073 (used by the app's own units and entries); the default is "Command line".
- **FR-048**: Without `--json`, the final items MUST be printed to stdout one per line, and messages and errors MUST go to stderr; with `-v`, each action's start, finish, duration, conversions, and log entries MUST also go to stderr as they happen.
- **FR-049**: With `--json`, stdout MUST contain only one JSON document: for `run`, the run record plus the final items; for `list`, an array of workflows. The JSON shape MUST be documented.
- **FR-050**: `--no-interaction` MUST mark the run as having nobody to answer (FR-039) and MUST NOT prompt on the terminal.
- **FR-071**: `bazzite-scheduler stop <workflow-id>` MUST send a stop request to the active run of that workflow, in any process of the app (FR-069), and wait until it ends; the run ends "stopped" as in FR-036. It exits 0 when the run stopped or when no run was active (the message says which), and 3 when the workflow is not found.
- **FR-051**: `bazzite-scheduler list` MUST print every stored workflow with its id, name, and type, marking untrusted ones, sorted by name.
- **FR-052**: The command line MUST follow the [clig.dev](https://clig.dev) rules: `-h` and `--help` show usage with examples, `--version` shows the version, prompts appear only on a terminal, color is off when stdout is not a terminal or `NO_COLOR` is set, Ctrl-C stops the run, and every failure prints a one-line reason to stderr.
- **FR-053**: The command line MUST use these exit codes:

| Code | Meaning |
|------|---------|
| 0 | Run succeeded (or `list` worked). |
| 1 | Run failed: an action failed or nobody could answer. |
| 2 | Usage error: unknown option, bad `-D`, missing argument. |
| 3 | Workflow not found, cannot be loaded, or not valid. |
| 4 | Run stopped by the user or a termination signal. |
| 5 | Run timed out. |
| 6 | Workflow needs review and was not confirmed. |
| 7 | Workflow already running: start refused, run record result "skipped" (FR-069). |

#### Untrusted import

- **FR-054**: Importing a workflow file MUST validate it (FR-004), store a copy marked untrusted with its trigger switched off (`trigger.enabled` false, used by 004 and 005), give it a new id if the id exists in the store, and MUST NOT run any action or create any trigger.
- **FR-055**: The engine MUST produce a review summary of a workflow, grouped by action in run order: every action that runs on the host, every Script and Command setting with its text, every File, Folder, Path list, App, and Workflow setting with its value, every other setting and input-item operation the definition declares as a touch (FR-072) with its operation (permanent deletion called out), every action that needs a person, and the trigger summary provided by the spec of the workflow type.
- **FR-056**: An untrusted workflow MUST NOT run until a person confirms after seeing the review summary; confirming marks a stored workflow trusted. The editor's review flow is defined in 003; the command line shows the summary and asks on a terminal, and refuses with exit code 6 otherwise.
- **FR-057**: A workflow file run by a path outside the store MUST be treated as untrusted for that run, and confirming MUST NOT store it.
- **FR-058**: Exporting a workflow MUST write a copy with every secret variable value and secret Text setting value left empty.
- **FR-059**: Workflows created in the app MUST be trusted.

#### Host bridge

- **FR-060**: Exactly one component MUST start processes on the host; no other part of the app may start host processes.
- **FR-061**: A host command request MUST consist of a program, a list of arguments, extra environment variables, a working folder (default: home), optional text for stdin, and a time limit. Each argument and environment value MUST reach the program exactly as given, never joined into a shell command string or split again.
- **FR-062**: The bridge MUST return the exit status, stdout, and stderr; output beyond 16 MiB on either stream MUST end the program and fail the request with the message that the output is too large.
- **FR-063**: When the time limit (at most the run's remaining time) passes or the run is stopped, the bridge MUST end the program and the processes it started: first asking them to end, then forcing them after 5 seconds.
- **FR-064**: Host programs MUST run with the user's normal host environment plus the extra variables of the request; they MUST NOT inherit variables that exist only inside the sandbox.
- **FR-065**: When the host cannot be reached, the request MUST fail with a plain message that the host system cannot be reached; it MUST NOT fall back to running inside the sandbox.
- **FR-066**: When the app is not running inside Flatpak (development and tests), the bridge MUST run the program directly as a local process with the same behavior.
- **FR-067**: Each host command MUST be logged with its program and arguments, with secret values redacted (FR-032).

#### Secret storage

- **FR-068**: Secret variable values and secret Text setting values MUST be stored in the workflow file, which MUST be written with owner-only permissions (0600, FR-008). They MUST be blanked on export (FR-058) and masked in logs and run records (FR-032). The desktop keyring is not used, because it may be locked when a scheduled run starts.

### Key Entities

- **Workflow**: an ordered list of actions with a name, type, timeout, variables, trust state, and trigger settings; one JSON file per workflow.
- **Action definition**: the contract of one kind of step: id, version, name, category, description sections, accepted and provided kinds, settings schema, needs a person, runs on host, settings upgrades, and run behavior. Lives in the registry, not in workflow files.
- **Setting field**: one entry of a settings schema: key, label, help, type, default, required, and type attributes (secret, options, minimum, maximum, unit).
- **Action**: one instance of a definition in a workflow, with the user's settings values and the Ignore input and Disable switches.
- **Item list**: the data passed between actions; a list of zero or more items of one kind.
- **Converter**: a fixed rule that turns a list of one kind into another (text to file, text to url).
- **Variable**: a workflow variable (name, value, secret flag) or a read-only built-in.
- **Run**: one execution of a workflow with its trigger, input items, state, and timeout.
- **Run record**: the stored result of a run with its per-action log and log entries.
- **Review summary**: the list of host actions, scripts, commands, paths, and person-needing actions of a workflow, shown before an untrusted workflow runs.
- **Host command**: a request to run one program on the host and its result.

```mermaid
erDiagram
    WORKFLOW ||--o{ ACTION : "ordered list"
    WORKFLOW ||--o{ VARIABLE : declares
    WORKFLOW ||--o{ RUN_RECORD : "history (100 newest)"
    ACTION }o--|| ACTION_DEFINITION : "instance of"
    ACTION_DEFINITION ||--o{ SETTING_FIELD : "settings schema"
    ACTION ||--o{ SETTING_VALUE : has
    SETTING_VALUE }o--|| SETTING_FIELD : "value of"
    SETTING_VALUE }o--o{ VARIABLE : "uses ${name}"
    RUN_RECORD ||--o{ ACTION_LOG : "one per action"
    RUN_RECORD ||--o{ LOG_ENTRY : contains
    ACTION_LOG }o--o| CONVERTER : applied

    WORKFLOW { int schema_version string id string name string type int timeout_seconds string trust }
    ACTION { string id string definition_id int definition_version bool ignore_input bool disabled }
    VARIABLE { string name string value bool secret }
    ACTION_DEFINITION { string id int version string name string category string accepts string provides bool needs_person bool runs_on_host }
    SETTING_FIELD { string key string label string type bool required bool secret }
    SETTING_VALUE { string key string value }
    RUN_RECORD { int schema_version string run_id string workflow_id string trigger string result string reason }
    ACTION_LOG { int index string outcome int duration_ms int input_count int output_count }
    LOG_ENTRY { string level string message }
    CONVERTER { string from_kind string to_kind }
```

Illustrative workflow file (the plan fixes the exact schema):

```json
{
  "schema_version": 1,
  "id": "6f1c2a8e-3b4d-4c5e-9f00-112233445566",
  "name": "Say hello",
  "type": "manual",
  "timeout_seconds": 3600,
  "trust": "trusted",
  "variables": [{ "name": "name", "value": "World", "secret": false }],
  "actions": [
    {
      "id": "0a9b8c7d-6e5f-4a3b-8c2d-1e0f99887766",
      "definition": "test.emit-text",
      "definition_version": 1,
      "settings": { "text": "Hello ${name}" },
      "ignore_input": false,
      "disabled": false
    }
  ],
  "trigger": {},
  "created": "2026-12-04T10:00:00+01:00",
  "modified": "2026-12-04T10:00:00+01:00"
}
```

### Run states

```mermaid
stateDiagram-v2
    [*] --> Checking
    Checking --> Skipped: already running
    Checking --> Failed: issues, needs review, or cannot load
    Checking --> Running
    Running --> Paused: pause or step requested
    Paused --> Running: resume or step
    Running --> Stopping: stop requested or timeout
    Paused --> Stopping: stop requested
    Running --> Succeeded: last action done
    Running --> Failed: action failed or nobody could answer
    Stopping --> Stopped: user stop
    Stopping --> Failed: timed out
    Succeeded --> [*]
    Failed --> [*]
    Stopped --> [*]
    Skipped --> [*]
```

## Flatpak Permissions

| Permission | Why |
|------------|-----|
| `--talk-name=org.freedesktop.Flatpak` | Host bridge (`flatpak-spawn --host`): run host commands for host actions. Already listed in `specs/README.md`. This is a sandbox escape; it is required because automating the user's own system is the product. |

No other permission is added. The workflow store and run records live in the app's own XDG folders inside the sandbox, which need no permission. The user-folder built-ins (FR-030) read `~/.config/user-dirs.dirs` through the home access added by 002 (`--filesystem=home`), so they need no extra permission.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can run any saved workflow headless with one command, and 100% of runs that get past argument parsing leave a run record the user can read, including failed, stopped, and timed-out runs.
- **SC-002**: In 100% of stop and timeout tests, the run reaches its final result within 10 seconds and no host process started by the run is left running.
- **SC-003**: Workflow files of every earlier schema version load with no lost actions, settings, or variables (one fixture per version).
- **SC-004**: In a test set of at least 20 hostile values (quotes, `;`, `$(...)`, backticks, newlines, leading dashes, globs), every value reaches the host program as exactly one unchanged argument, and no other command runs.
- **SC-005**: In tests with secret variables and settings, the secret values appear 0 times in run records, logs, events, and verbose or JSON output, apart from final output items an action produced.
- **SC-006**: Importing or opening a workflow runs 0 actions and creates 0 triggers.
- **SC-007**: The whole engine test suite runs and passes on a machine with no display.
- **SC-008**: A workflow of 20 trivial actions finishes within 2 seconds of starting the command on the Bazzite test machine.
- **SC-009**: A new action is added in tests by writing only its definition, with no change to any other part of the app.

## Assumptions

- Item kinds are only `text`, `file`, `url`, and `any` (shared decisions); images, audio, and rich text are files at this stage.
- Variables hold text; a variable set at run time by 002's Set Value of Variable also keeps the item list and its kind for Get Value of Variable, and `${name}` gives those items joined by line breaks. The variable actions are part of 002.
- The setting "Show this action when the workflow runs" is the Show when run switch (FR-002, FR-074); 003 shows its dialog and 002 says which actions opt out.
- Stopping a run that runs in another process (for example the editor stopping a scheduled run) uses `bazzite-scheduler stop <workflow-id>` (FR-071); 004 defines when the app uses it. A command-line run also stops by Ctrl-C or a termination signal, and an in-process run stops through the runner.
- Runs started by the app's own systemd units and desktop entries record their trigger with `--trigger` (FR-047, FR-073); plain command-line runs are recorded with the trigger "Command line".
- From a terminal, users start the command through `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler`; a shorter host wrapper is not part of this feature.
- A workflow file given by path must be readable inside the sandbox; files elsewhere in the home folder become readable once 002 adds its file permission. Until then such a path fails with "cannot read the file" (exit code 3).
- Hand-editing a stored workflow file does not change its trust state: the store sits in the app's private data folder, so only the user can change it.
- Values given with `-D` may be visible to other processes of the same user in the process list; users should not pass secrets that way. This is documented in the command help.
- The "desktop session reachable" check and the exact item JSON shapes are left to the plan.
- Run records store counts and messages, plus only the input items the run started with, to keep personal data to a minimum (constitution, Security Baseline).
- The category list and all shipped actions come from 002; the window, library, and review screen come from 003.

## Dependencies

- `specs/README.md` shared decisions and vocabulary.
- 002 (action library) supplies the category list and the real actions; this feature does not depend on it to be built or tested.
- The Bazzite test machine named in `AGENTS.md` is needed to reach the "run" level for the host bridge.
