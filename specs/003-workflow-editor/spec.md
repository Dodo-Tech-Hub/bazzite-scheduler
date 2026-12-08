# Feature Specification: Workflow Editor

**Feature Branch**: `003-workflow-editor`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "The GTK 4 / libadwaita desktop window that imitates the macOS Automator layout where possible and follows the GNOME HIG where that suits Linux better: workflow list and opening workflows, import and export, new-workflow type picker (Manual and Scheduled in the MVP), library pane (Actions and Variables, categories, search, description), workflow canvas of stacked action cards with connection notches, card header, body, footer and menu, drag and keyboard editing, type header bar, bottom Log and Variables pane, Run, Step and Stop toolbar, status line, Show when run dialog, run feedback on cards, autosave, untrusted-import review, keyboard and screen reader use, light and dark styles, 1280x800 minimum and narrow-width behavior, undo and redo."

## Scope and related specs

This spec covers what the user sees and does in the desktop window. It does not define behavior that other specs own:

| Topic | Owner | What this spec does with it |
|-------|-------|-----------------------------|
| Workflow model, file format, IDs, trust flag, variables, item kinds and kind matching, runner (run, step, stop, timeout), run records, schema migration | 001 workflow-core | Shows and edits them. Starts runs and shows their progress and records. |
| Action definitions: names, categories, descriptions, settings schemas, accepted and provided kinds, whether an action can be shown when run, what each action touches (commands, paths, apps, addresses) | 002 action-library | Lists them in the library, renders their settings, and lists what they touch in the review screen. |
| Schedule settings, timers, next run, schedule-specific run history | 004 scheduled-workflows | Shows the schedule summary in the type header and opens the schedule editor that 004 defines. |
| Folder Action, Quick Action, Application types | 005, 006 | The type picker and type header are built so those types can be added later. Nothing for them ships here. |

Words follow the vocabulary in `specs/README.md` (workflow, action, settings, items, item kind, workflow type, trigger, run, run record, variable).

## Clarifications

### Session 2026-12-04

- Q: How do users find and open workflows when there are no document files to double-click? A: The window opens on a Workflows start view that lists every workflow in the app's data folder. Opening one replaces the start view with the editor in the same window; a back button returns to the list. This replaces Automator's one-window-per-document model, because the app owns the storage folder and the GNOME HIG prefers one main window with in-place navigation.
- Q: Save model? A: Autosave. Every change is written to the workflow file shortly after it is made. There is no Save command and no "unsaved changes" prompt. Undo and redo replace "Revert". This follows the GNOME HIG and removes a dialog (Low-Effort UX).
- Q: Delete a workflow with a confirmation or with an undo toast? A: With a confirmation dialog, because deleting also removes the workflow's schedule (004) and cannot be undone after the app closes. Removing an action card inside a workflow uses an undo toast instead, because it is undoable.
- Q: Multiple selection of cards? A: Not in the MVP. Commands apply to one card at a time.
- Q: Do autosaved edits to an enabled Scheduled workflow take effect at its next timer run, or only after an Apply button (FR-061)? → A: At the next run. The timer always runs the saved file. There is no Apply button. A run already in progress keeps the version it started with.
- Q: (Consistency with 001) How is a timeout shown? → A: As 001 records it: result failed, reason "Timed out". The card shows failed with "Timed out" and the status line "Workflow failed: Timed out".
- Q: (Consistency with 001) Which run results does the start view show? → A: 001's results succeeded, failed, stopped, skipped, plus Never run and Running. A start refused because the workflow is already running is recorded as skipped (001 FR-069).
- Q: (Consistency with 001 and 002) Where do the review dialog's touches, Show when run, and the live run events come from? → A: Touches are declared per setting by 001 FR-072 and listed per action in 002 FR-024; Show when run is 001 FR-074 with opt-outs in 002 FR-025; live events are 001 FR-040. Setting controls also cover 001's Text list, Variable, App, and Workflow field types. The action "Trash Files" is named Move to Trash, as in 002.
- Q: Can a workflow's type be changed (Automator's "Convert To")? 004, 005 and 006 rely on it. → A: Yes, from the MVP. The old type's triggers are removed and the new type's triggers are created by that type's rules; actions and variables are kept (FR-014).

## Layout

### Window sketch (editor view, 1280x800)

```text
+---------------------------------------------------------------------------------------+
| [<] [Library]        Backup Photos (editable)  Scheduled       [Run] [Step] [Stop] [=] |  header bar
+------------------------------+--------------------------------------------------------+
| [ Actions | Variables ]      |  +- type header -------------------------------------+ |
| [ Search actions...       ]  |  | Runs every day at 08:00. Next run: tomorrow 08:00 | |
| +-----------+--------------+ |  | [Edit Schedule]                                   | |
| | All       | Copy Files   | |  +---------------------------------------------------+ |
| | Files     | Move Files   | |  +- card 1 ------------------------------------------+ |
| | Text      | Rename Files | |  | [v] [icon] Get Specified Files   (ok)    [...] [x]| |
| | Apps      | Move to Trash| |  |   Files: [~/Pictures/Camera]  [Add] [Remove]      | |
| | Notify    | ...          | |  |   [Results] [Options]                             | |
| | Dialogs   |              | |  +----------------------( Files )-------------------+ |  connection notch
| | Flow      |              | |  +- card 2 ------------------------------------------+ |
| | Variables |              | |  | [v] [icon] Copy Files    (warning)       [...] [x]| |
| +-----------+--------------+ |  |   To: [Choose folder...]   [ ] Replace existing   | |
| Copy Files                   |  |   [Results] [Options]                             | |
| Copies each input file to a  |  +---------------------------------------------------+ |
| folder.                      |                                                        |
| Input: Files  Result: Files  +--------------------------------------------------------+
| Options: To, Replace...      | [ Log | Variables ]   Run: Today 08:00, Succeeded [v]  |
|                              | > Get Specified Files                          0.02 s  |
|                              | > Copy Files                                   1.30 s  |
+------------------------------+--------------------------------------------------------+
| [Log]  (spinner) Running: Copy Files (2 of 2)                [=========-----]  2 warn  |  status line
+---------------------------------------------------------------------------------------+
```

Regions, left to right and top to bottom: header bar (toolbar), library sidebar (Actions or Variables, category column, item column, description pane), canvas (type header, stacked cards), bottom pane (Log or Variables tab), status line.

Differences from Automator and why:

- The toolbar is the header bar of the window (GNOME HIG). Record and Media are dropped (out of scope in `specs/README.md`).
- The library is a sidebar that can be hidden and that overlays the canvas at narrow widths, so the layout works on a 1280x800 handheld screen.
- Variables are inserted as `${name}` text with an Insert Variable button or by drag, not as token chips (research section 8.6).
- Smart groups, user groups, relevance sorting, card resizing, Results Icon and Code views, "Show only selected items", and multiple selection are left out (research section 9, item 10).

### Start view sketch

```text
+---------------------------------------------------------------------------------------+
| [+ New] [Import]                 Workflows                              [Search] [=]   |
+---------------------------------------------------------------------------------------+
|  [icon] Backup Photos        Scheduled   Next run: tomorrow 08:00   Last: Succeeded [...]|
|  [icon] Clean Downloads      Manual                                 Last: Failed    [...]|
|  [icon] Imported Tool  (!)   Manual      Needs review                               [...]|
+---------------------------------------------------------------------------------------+
```

### Screen map

```mermaid
flowchart LR
    Start[Workflows start view] -->|New| Picker[Type picker dialog]
    Picker -->|Create| Editor[Editor view]
    Start -->|Open row| Editor
    Start -->|Import| ImportChooser[System file chooser]
    ImportChooser --> Editor
    Start -->|Row menu: Delete| DeleteConfirm[Delete confirmation dialog]
    Start -->|Row menu: Export| ExportChooser[System file chooser]
    Editor -->|Back| Start
    Editor -->|Run on untrusted workflow, or Review banner| Review[Review imported workflow dialog]
    Editor -->|Action with Show when run| ShowWhenRun[Show when run dialog]
    Editor -->|Edit Schedule| ScheduleEditor[Schedule editor, defined in 004]
    Editor -->|Main menu: Export| ExportChooser
    Editor -->|Main menu| Shortcuts[Keyboard shortcuts window]
    Editor -->|Main menu| About[About dialog]
```

### Windows and dialogs, with justification (Low-Effort UX)

| Window or dialog | Why it cannot be in place |
|------------------|---------------------------|
| Main window (start view and editor view) | The one window of the app. The two views swap in place. |
| Type picker dialog | The type must be chosen before an empty workflow exists, and it is a single short choice. It closes on Create. Double-click or Enter on a tile creates at once, so it costs one click. |
| Review imported workflow dialog | Required by the constitution (Safe Automation) before the first run of an imported workflow. It must interrupt Run, and the list of commands can be long. |
| Show when run dialog | The run is paused and waits for the user, as in Automator. It must be modal so the run cannot continue unseen. |
| Delete confirmation dialog | Deleting a workflow is destructive and cannot be undone (constitution allows confirmations only for this). |
| Stop run and close confirmation | Closing the window while an editor run is in progress would stop the run (destructive). |
| System file chooser (portal) | Picking a file outside the app is a system task. No own dialog is built. |
| Schedule editor | Defined and justified in 004. |
| Keyboard shortcuts window, About dialog | Standard GNOME app windows reached from the main menu. |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Build and run a manual workflow (Priority: P1)

A user creates a Manual workflow, adds actions from the library by drag or double-click, fills in their settings on the cards, and presses Run. Each card shows that it is running, then done or failed, the log lists every action with its duration, and the status line says the workflow completed.

**Why this priority**: This is the core loop of the product. Without it no other story has value.

**Independent Test**: With only the start view, type picker (Manual), library, canvas, card settings, Run, card feedback, log, and status line, a tester can build "Get Specified Files, then Copy Files" and see the files copied and the run logged.

**Acceptance Scenarios**:

1. **Given** the start view, **When** the user chooses New, picks the Manual tile, and presses Create, **Then** the editor opens with an empty canvas, a hint that says how to add actions, and the name field ready for a name.
2. **Given** an open workflow, **When** the user double-clicks an action in the library, **Then** a card for that action is added after the selected card, or at the end if no card is selected, and it becomes the selected card.
3. **Given** an open workflow, **When** the user drags an action from the library to a position between two cards, **Then** a drop marker shows the target position and the card is inserted there.
4. **Given** a workflow with valid cards, **When** the user presses Run, **Then** the running card is highlighted with a progress indicator, finished cards show a done mark and their duration, the status line shows "Running: <action> (<n> of <total>)", and at the end shows "Workflow completed" with the total time.
5. **Given** a run where the second action fails, **When** the failure happens, **Then** the run stops, the failed card shows an error mark and the error message in the card, the canvas scrolls to that card, the log shows the error row, and the status line shows "Workflow failed".
6. **Given** a finished run, **When** the user opens Results on a card footer, **Then** the items that action produced are listed with their kind and count.

---

### User Story 2 - Find and manage workflows (Priority: P1)

A user opens the app and sees all their workflows in one list with type, last result, and next run. They open, rename, export, import, and delete workflows from there.

**Why this priority**: Workflows live in the app's data folder, not in files the user browses, so the list is the only way to reach them.

**Independent Test**: With some workflow files present in the data folder, a tester opens the app, finds a workflow by search, opens it, goes back, exports it, imports the exported file, and deletes the copy.

**Acceptance Scenarios**:

1. **Given** saved workflows, **When** the app starts, **Then** the start view lists every workflow with its name, type, last run result, and for Scheduled workflows the next run time, sorted by most recently changed first.
2. **Given** no saved workflows, **When** the app starts, **Then** the start view shows an empty state with a short explanation and a New Workflow button and an Import button.
3. **Given** the start view, **When** the user types in search, **Then** the list shows only workflows whose name contains the text, ignoring case.
4. **Given** a workflow row, **When** the user chooses Export from its menu and picks a location in the system file chooser, **Then** a `.json` file of that workflow is written there.
5. **Given** the start view, **When** the user chooses Import and picks a workflow file, **Then** a new workflow appears in the list marked "Needs review", it opens in the editor with a review banner, and nothing runs and no trigger is created.
6. **Given** a workflow row, **When** the user chooses Delete and confirms, **Then** the workflow, its schedule (004), and its run records are removed and the row disappears.

---

### User Story 3 - Check data flow before running (Priority: P1)

A user arranges cards and sees at each connection notch whether the items from the card above fit the card below, and fixes problems before running.

**Why this priority**: The stacked, typed data flow is the main idea of the Automator model. Users must see mismatches before a run fails.

**Independent Test**: A tester places a card that provides nothing above a card that needs files, sees a warning at the notch and on the card, then inserts a provider and sees the warning clear.

**Acceptance Scenarios**:

1. **Given** two adjacent cards whose kinds match, **When** the canvas is shown, **Then** the notch between them shows the item kind name (for example "Files") in the normal style.
2. **Given** two adjacent cards where a converter applies (text to file, text to url, per 001), **When** the canvas is shown, **Then** the notch shows the conversion (for example "Text to Files") in a neutral style.
3. **Given** two adjacent cards whose kinds do not match and no converter applies, **When** the canvas is shown, **Then** the notch and the lower card show a warning icon and text that says what is expected and what is received, and the status line shows the number of warnings.
4. **Given** a card with Ignore input on, **When** the canvas is shown, **Then** its top notch shows that input is ignored and no mismatch is reported for it.
5. **Given** a disabled card, **When** the canvas is shown, **Then** the card is dimmed with a "Disabled" label, and the notch below it compares the card above it with the card below it.

---

### User Story 4 - Edit cards quickly (Priority: P2)

A user reorders, renames, duplicates, disables, collapses, and removes cards, and undoes mistakes.

**Why this priority**: Editing speed matters once workflows have more than a few steps, but a first workflow can be built without it.

**Independent Test**: A tester builds a 4-card workflow, reorders it by drag and by Move Up and Move Down, renames and duplicates a card, disables one, removes one, and undoes each step back to the start.

**Acceptance Scenarios**:

1. **Given** a card, **When** the user drags it by its header to another position, **Then** it moves there and the notches update.
2. **Given** a selected card, **When** the user chooses Move Up or Move Down from the card menu or presses the shortcut, **Then** the card moves one position.
3. **Given** a card, **When** the user chooses Rename, **Then** the title becomes editable in place, and the original action name stays visible as a subtitle.
4. **Given** a card, **When** the user presses its remove button, **Then** the card is removed and a toast "Removed <title>" with Undo appears.
5. **Given** any sequence of edits, **When** the user presses Undo repeatedly, **Then** each edit is reversed in order, and Redo reapplies them.

---

### User Story 5 - Review an imported workflow before it runs (Priority: P2)

A user imports a workflow file from someone else. Before it can run, the app shows every command, path, app, address, and trigger it uses, and the user decides to trust it.

**Why this priority**: Required by the constitution (Safe Automation). It is P2 only because the MVP can be used without import.

**Independent Test**: A tester imports a file containing a Run Shell Script action and a Move to Trash action, presses Run, sees the review dialog listing the script text and the paths, trusts it, and the run starts.

**Acceptance Scenarios**:

1. **Given** an imported workflow that is not trusted, **When** it is opened, **Then** a banner says it came from a file and must be reviewed, with a Review button.
2. **Given** an untrusted workflow, **When** the user presses Run or Step, **Then** the review dialog opens instead of running.
3. **Given** the review dialog, **When** it is shown, **Then** it lists, grouped by card in run order: full script text of every script action, every command and argument run on the host, every file and folder path read, written, moved, or deleted (with "deleted permanently" called out), every app launched, every address opened or downloaded, every other workflow it runs, and the trigger (for Scheduled, the schedule summary).
4. **Given** the review dialog, **When** the user chooses Trust and Run, **Then** the workflow is marked trusted, its trigger may now be created (004), and the run starts. **When** the user chooses Cancel, **Then** nothing runs and it stays untrusted.
5. **Given** an untrusted Scheduled workflow, **When** it is imported, **Then** its schedule is shown as "Off until reviewed" in the type header and no timer exists.

---

### User Story 6 - Use variables (Priority: P2)

A user defines workflow variables, inserts them into text settings as `${name}`, and sees their values in the bottom pane.

**Why this priority**: Variables make workflows reusable, but simple workflows work without them.

**Independent Test**: A tester adds a variable "dest", inserts `${dest}` into the Copy Files destination with Insert Variable, runs, and sees the files copied to the variable's value.

**Acceptance Scenarios**:

1. **Given** the bottom pane Variables tab, **When** the user adds a variable, **Then** a row with an editable name and value appears, and the name is checked for the rules defined in 001.
2. **Given** a text setting on a card, **When** the user presses its Insert Variable button and picks a variable, **Then** `${name}` is inserted at the cursor.
3. **Given** the library Variables tab, **When** the user double-clicks a variable or drags it onto a text setting, **Then** `${name}` is inserted in the last focused text setting, or at the drop point.
4. **Given** a variable marked secret, **When** it is shown anywhere in the editor, **Then** its value is masked and can be revealed only by the user on purpose in the Variables tab.
5. **Given** a text setting with `${name}` where no such variable exists, **When** the canvas is shown, **Then** the card shows a warning that names the unknown variable.

---

### User Story 7 - Step through a run and answer Show when run (Priority: P3)

A user debugs a workflow by running it one action at a time, and sets an action to show its settings when the workflow runs so they can change them before it runs.

**Why this priority**: Useful for debugging and for interactive workflows, not needed for a first workflow.

**Independent Test**: A tester presses Step three times on a 3-card workflow and sees one card run per press, then turns on Show when run on a card and sees a dialog with that card's settings during the run.

**Acceptance Scenarios**:

1. **Given** an idle workflow, **When** the user presses Step, **Then** the first action runs and the run pauses before the next one, the status line shows "Workflow paused", and the next card is marked as next.
2. **Given** a paused run, **When** the user presses Step, **Then** one more action runs; **When** the user presses Run, **Then** the run continues to the end; **When** the user presses Stop, **Then** the run ends as stopped.
3. **Given** a card with Show this action when the workflow runs on, **When** the run reaches it, **Then** a dialog shows that card's settings with its current values, Continue runs the action with the edited values for this run only, and Cancel stops the run as stopped.
4. **Given** an action whose definition (002) does not allow Show when run, **When** its Options footer is open, **Then** the Show when run switch is not shown.

---

### User Story 8 - Use the editor with keyboard only, screen reader, and small screens (Priority: P2)

A user who uses only the keyboard, a screen reader, or a 1280x800 handheld screen can do every task in stories 1 to 7.

**Why this priority**: Required by the constitution (Native and Familiar UI). P2 because it applies across the other stories rather than adding a new task.

**Independent Test**: A tester repeats stories 1 to 4 with keyboard only and Orca on, at 1280x800 and at a narrow window, in light and dark style.

**Acceptance Scenarios**:

1. **Given** the library has focus on an action, **When** the user presses Enter, **Then** the action is added as in story 1, scenario 2.
2. **Given** keyboard focus on a card, **When** the screen reader reads it, **Then** it announces position, title, action name, state (for example "disabled", "failed"), input kind, and any warning.
3. **Given** a window narrower than the width that fits library and canvas side by side, **When** the window is resized, **Then** the library hides and opens as an overlay from the Library button, and closes after an action is added.
4. **Given** a window of 1280x800, **When** the editor is shown, **Then** the library, the type header, at least two expanded cards of typical size, the bottom pane, and the status line are visible without horizontal scrolling.
5. **Given** the system switches between light and dark style, **When** the editor is open, **Then** all regions follow the style, and states (warning, failed, done, running, disabled) stay distinguishable by icon and text, not only by color.

---

### Edge Cases

- A workflow file in the data folder cannot be read or fails validation (001): the start view shows the row with a "Cannot open" label and the reason. Opening is blocked. The row menu offers Export (to rescue the raw file) and Delete.
- A workflow file was saved by a newer app version (schema newer than supported, 001): the workflow opens read-only with a banner that says so. Run is allowed only if 001 allows it.
- A card refers to an action that is not in the library (for example from a newer version or a hand-edited import): the card shows "Unknown action: <id>" with its stored settings read-only, the card and status line show an error, and Run is blocked until it is removed.
- The workflow file changes on disk while it is open (for example edited by another instance or by hand): the editor reloads it and shows a toast "Workflow changed on disk and was reloaded". The undo history is cleared. If the user has unsaved edits at that moment, the editor keeps them and takes only the trust state and the on/off switch from the file, unless the user changed those too (a pause by the loop guard of 005 or a change from the command line is not undone by autosave; 001 research R21).
- The app is opened a second time: the existing window is raised; no second instance edits the same files.
- A Scheduled run of the open workflow starts while the user is editing: the editor is not locked, the Log run selector adds the new run, and a toast says a scheduled run started. Card run feedback is shown only for runs started from this editor.
- The user closes the window or goes back to the start view during an editor run: going back keeps the run going and the start view row shows "Running"; closing the window asks "Stop the run and close?".
- An action produces many items (for example 10,000 files): Results shows the first 200 and "and <n> more", the log is not slowed by item lists.
- A workflow has many cards (100 or more): scrolling, drag, and adding stay responsive (SC-006). Dragging near the top or bottom edge scrolls the canvas.
- Required settings are empty: the field is marked, the card shows a warning, and pressing Run shows the first problem card instead of starting (the runner rules in 001 still apply).
- The run reaches the timeout (001): the running card shows failed with "Timed out", status line "Workflow failed: Timed out".
- A workflow name is empty: it is shown and stored as "Untitled Workflow". Duplicate names are allowed.
- Import of a file that is not a workflow, or a workflow that fails validation: an error toast says the file is not a valid workflow; nothing is added.
- During a run the canvas is read-only (settings, order, add, remove are disabled) so the run matches what is shown; the library stays browsable.

## Requirements *(mandatory)*

### Functional Requirements

**Start view and workflow management**

- **FR-001**: The window MUST open on a Workflows start view that lists every workflow stored in the app's data folder (location per `specs/README.md`, Storage).
- **FR-002**: Each row MUST show the workflow name, type, last run result (Succeeded, Failed, Stopped, Skipped, Never run, or Running), and, for Scheduled workflows, the next run time or "Off" as provided by 004. Untrusted workflows MUST show "Needs review".
- **FR-003**: The list MUST be sorted by most recently changed first and MUST offer a search that filters by name, ignoring case.
- **FR-004**: When no workflows exist, the start view MUST show an empty state with a one-sentence explanation, a New Workflow button, and an Import button.
- **FR-005**: Activating a row with a single click or Enter MUST open the workflow in the editor view in the same window. The editor view MUST have a back button to the start view.
- **FR-006**: Each row MUST have a menu with Open, Rename, Export, and Delete. Rename MUST edit the name in place.
- **FR-007**: Delete MUST ask for confirmation in a dialog that names the workflow and says that its schedule and run history are removed too. Confirming MUST remove the workflow file, its run records (001), and its triggers (004).
- **FR-008**: Export MUST write the workflow to a `.json` file at a location the user picks in the system file chooser. Export MUST NOT include run records or editor layout state.
- **FR-009**: Import MUST read a `.json` file the user picks in the system file chooser, validate it (001), add it as a new workflow marked untrusted, and open it in the editor. It MUST NOT run the workflow or create any trigger (constitution, Safe Automation).
- **FR-010**: The app MUST allow one instance. Launching it again MUST raise the existing window.

**New-workflow type picker**

- **FR-011**: New (from the start view or the editor main menu) MUST open a type picker dialog that shows one large tile per workflow type available in the current build. In the MVP the tiles are Manual and Scheduled only (`specs/README.md`, Workflow types per milestone).
- **FR-012**: Each tile MUST show an icon, the type name, and one sentence on how the workflow starts (Manual: "Runs when you press Run or from the command line." Scheduled: "Runs at the times you set, even when the app is closed."). The selected tile MUST show a longer description next to the tiles.
- **FR-013**: Create, or double-click or Enter on a tile, MUST create an empty workflow of that type named "Untitled Workflow", open it in the editor, and put focus in the name field. Cancel MUST create nothing.
- **FR-014**: The user MUST be able to change the type of an existing workflow (Automator's "Convert To") from the type header or the workflow menu, choosing among the types the current build offers. The change removes the triggers of the old type (for example its timer or menu entries) and creates those of the new type, following each type's own rules (an untrusted workflow gets no triggers until reviewed). The actions and variables are kept.

**Header bar (toolbar)**

- **FR-015**: The editor header bar MUST contain: back button, Library toggle, the workflow name as an editable title with the type as subtitle, Run, Step, Stop, and a main menu. Run MUST be the suggested (highlighted) action. Each button MUST show an icon and a text label, except back and the main menu (constitution, Low-Effort UX).
- **FR-016**: Run, Step, and Stop MUST be enabled only when the runner (001) allows them: Run and Step when idle or paused, Stop when running or paused.
- **FR-017**: The main menu MUST offer New Workflow, Import, Export, Show Log Pane, Keyboard Shortcuts, and About.

**Library pane**

- **FR-018**: The library MUST be a sidebar on the left with a two-option switch "Actions | Variables" at the top, a search field, a category column, an item column, and a description pane at the bottom.
- **FR-019**: In Actions mode, the category column MUST list "All Actions" first, then every category defined in 002, each with icon and label. The item column MUST list the actions of the selected category by name with icon, sorted by name.
- **FR-020**: Typing in search MUST filter actions by name, keywords, and description text (002) across all categories, and MUST switch the category column to "All Actions". Clearing search MUST restore the previous category. A search with no results MUST say so.
- **FR-021**: The description pane MUST show for the selected action: icon, name, summary, Input (accepted item kinds), Result (provided item kinds), Options (settings names), Requires, and Notes, using the texts from 002. Sections with no text MUST be left out. The description pane MUST be collapsible.
- **FR-022**: In Variables mode, the item column MUST list the workflow's variables and the built-in variables defined in 001, in two labelled groups, and the description pane MUST explain the selected variable and show its `${name}` form. Secret values MUST be masked.
- **FR-023**: Actions MUST be added to the workflow by drag to a position on the canvas, by double-click, or by Enter. Double-click and Enter MUST insert after the selected card, or at the end if none is selected.
- **FR-024**: The library MUST be hideable with the Library toggle. Its width MUST be adjustable by dragging its edge, and the width and shown or hidden state MUST be remembered across app restarts.

**Canvas and cards**

- **FR-025**: The canvas MUST show the workflow's actions as cards stacked top to bottom in run order, scrolling vertically. An empty canvas MUST show a hint: "Drag actions here, or double-click an action in the library."
- **FR-026**: Between adjacent cards the canvas MUST show a connection notch. A card that accepts no input (002) MUST have no top notch; a card that provides no items MUST have no bottom notch.
- **FR-027**: Each notch MUST show one of these states, decided by the kind matching rules of 001, using icon and text, not color alone:

| State | When (per 001) | Shown as |
|-------|----------------|----------|
| Match | Provided kind is accepted | Kind name, for example "Files" |
| Converted | A converter applies (text to file, text to url) | "Text to Files" or "Text to URLs" |
| Mismatch | No match and no converter | Warning icon and "Expects <kind>, gets <kind>" |
| Ignored | Lower card has Ignore input on | "Input ignored" |
| No input | Upper card provides nothing, lower card needs input | Warning icon and "Expects <kind>, gets nothing" |

- **FR-028**: A disabled card MUST be skipped for notch evaluation: the notch below it compares the nearest enabled card above with the card below (001: previous items pass through).
- **FR-029**: Each card header MUST show: collapse toggle, action icon, title (custom name if set, else the action name), status icon, a card menu button, and a remove button. A renamed card MUST also show the action name as a subtitle.
- **FR-030**: The card status icon MUST show one of: none (ready), warning (mismatch, missing required setting, unknown variable), next (paused before this card), running (with progress indicator), done (with duration), failed (with the error in the card body), skipped (disabled or not reached).
- **FR-031**: The card body MUST render the action's settings from its settings schema (001, 002), one row per setting with a label and a control suited to the setting kind: single-line text, multi-line text or script, number with unit, on or off, choice (inline for 2 to 5 options, dropdown for more, per constitution), file or folder (system file chooser plus a text path), list of files or folders with add and remove, editable list of text entries, dropdown of the workflow's variables, searchable list of installed apps, dropdown of saved workflows, and secret text (masked). The editor MUST NOT need per-action screen code.
- **FR-032**: Every text setting MUST offer an Insert Variable button that opens a searchable list of variables and inserts `${name}` at the cursor. Dropping a variable from the library on a text setting MUST insert it at the drop point.
- **FR-033**: Invalid or missing required settings MUST be marked on the control with a short reason and counted as a card warning.
- **FR-034**: The card footer MUST have two tabs: Results and Options. Results MUST show the items the action produced in the last run of this editor (kind, count, and a list of the first 200 items), or "No results yet". Options MUST show the switches "Show this action when the workflow runs" (only if 002 allows it for the action) and "Ignore this action's input" (only if the action accepts input).
- **FR-035**: The card menu MUST offer: Rename, Duplicate, Disable or Enable, Ignore Input (same switch as in Options), Move Up, Move Down, Show in Library, and Remove. Move Up and Move Down MUST be unavailable at the ends.
- **FR-036**: Duplicate MUST insert a copy of the card, with the same settings and switches, directly below it.
- **FR-037**: Cards MUST be reordered by dragging the card header to a new position, with a visible drop marker. Dragging near the canvas edges MUST scroll.
- **FR-038**: Collapsing a card MUST hide its body and footer and keep the header with status visible. Collapsed state MUST be remembered per card for the session.
- **FR-039**: Remove MUST delete the card without a dialog and show a toast "Removed <title>" with Undo.
- **FR-040**: The selected card MUST be visibly highlighted. Show in Library MUST select the card's action in the library and show its description.

**Type header**

- **FR-041**: For workflow types that have trigger settings, a type header bar MUST appear above the first card and stay in place when cards are added. Manual workflows MUST have no type header.
- **FR-042**: For Scheduled workflows the type header MUST show a one-sentence schedule summary, the next run time, whether the schedule is on, and an Edit Schedule button that opens the schedule editor defined in 004. For untrusted workflows it MUST show "Off until reviewed".

**Bottom pane and status line**

- **FR-043**: Below the canvas there MUST be a bottom pane with two tabs, Log and Variables. It MUST be resizable and collapsible, and its size and shown state MUST be remembered across app restarts.
- **FR-044**: The Log tab MUST show, for the selected run record (001), one row per log entry with message and duration. Entries of a Loop iteration or a Run Workflow sub-run MUST be nested under a parent row that can be expanded. Errors and warnings MUST have an icon and text label.
- **FR-045**: The Log tab MUST have a run selector that lists this workflow's stored run records (001) by start time, trigger, and result, newest first, and shows the current or latest run by default. Schedule-specific history views are defined in 004.
- **FR-046**: The Log tab MUST offer Copy Log, which copies the shown run's log as plain text. Secret values MUST NOT appear (constitution, Safe Automation; masking per 001).
- **FR-047**: The Variables tab MUST list the workflow's variables with name, value, and a Secret switch, and allow add, rename, edit value, and remove. Removing a variable that is used in a setting MUST show the affected cards' warnings.
- **FR-048**: A status line MUST be shown at the bottom of the editor with a toggle for the bottom pane, a progress indicator during a run, and a status text: "Ready", "Running: <action> (<n> of <total>)", "Workflow paused", "Workflow completed in <time>", "Workflow failed: <action>", "Workflow stopped", plus the count of warnings when there are any. Activating the warning count MUST scroll to the first card with a warning.

**Running from the editor**

- **FR-049**: Run and Step MUST use the same runner as headless runs (001), so editor runs behave like triggered runs and write a run record.
- **FR-050**: Before starting, Run and Step MUST check for warnings. If there are mismatches or missing required settings, the editor MUST NOT start and MUST scroll to the first problem card and show its reason.
- **FR-051**: During a run, card states and the status line MUST update as each action starts and ends, the running card MUST be scrolled into view unless the user scrolled away during the run, and the canvas MUST be read-only.
- **FR-052**: Step MUST run one action and pause before the next (001). The next card MUST be marked "next". Run MUST resume, Stop MUST end the run.
- **FR-053**: When an action with Show when run on is reached in an editor run, the editor MUST show a modal Show when run dialog with the card title and its settings rendered as in the card, Continue and Cancel. Values changed there apply to this run only. Cancel MUST stop the run with result stopped. For runs without an editor, the "If nobody can answer" rule in `specs/README.md` applies.
- **FR-054**: When a run ends, the status change MUST be announced to screen readers, and, if the window is not focused, a desktop notification MUST say the result.
- **FR-055**: Card run states from the last editor run MUST stay until the next edit or run.

**Untrusted workflows**

- **FR-056**: An untrusted workflow MUST show a banner at the top of the canvas: "This workflow came from a file. Review what it does before it runs." with a Review button.
- **FR-057**: Run or Step on an untrusted workflow MUST open the review dialog instead of running.
- **FR-058**: The review dialog MUST list, grouped by card in run order, everything the actions touch as declared by 002: full script text, host commands and arguments, file and folder paths with the operation (read, write, move, move to trash, delete permanently), apps launched, addresses opened or downloaded, other workflows run, and the trigger summary. Permanent deletion and host commands MUST be visually called out with icon and text.
- **FR-059**: The review dialog MUST offer "Trust and Run" and "Cancel". Trust marks the workflow trusted (001) and allows its trigger to be created (004). Opening the dialog from the banner MUST offer "Trust" instead of "Trust and Run".
- **FR-060**: Editing an untrusted workflow MUST NOT make it trusted.

**Saving, undo, and redo**

- **FR-061**: Every change MUST be saved to the workflow file automatically within 2 seconds, without a Save command. Saved edits take effect at the next run of any trigger; a Scheduled timer always runs the saved file, and there is no Apply button. A run already in progress keeps the version it started with.
- **FR-062**: Leaving the editor, closing the window, or quitting MUST save pending changes first. If saving fails, the editor MUST show an error that keeps the user's changes and offers Try Again and Export.
- **FR-063**: Undo and Redo MUST cover every edit in the editor: add, remove, move, duplicate, rename, settings values, switches, variables, and workflow name. The history MUST last while the workflow stays open in this app session.
- **FR-064**: Editor layout state (pane sizes, shown or hidden panes, window size) MUST be stored in the app's own settings, not in the workflow file, so exported workflows contain only workflow data (constitution, Open Local Data).

**Keyboard, accessibility, and appearance**

- **FR-065**: Every task in this spec MUST be possible with the keyboard alone. Every drag MUST have a keyboard alternative (Enter to add, Move Up and Move Down to reorder, Insert Variable to insert).
- **FR-066**: The editor MUST provide at least these shortcuts and list them in the Keyboard Shortcuts window:

| Command | Shortcut |
|---------|----------|
| New workflow | Ctrl+N |
| Import | Ctrl+O |
| Search library | Ctrl+F |
| Show or hide library | F9 |
| Show or hide bottom pane | Ctrl+J |
| Run | Ctrl+R |
| Step | Ctrl+Shift+R |
| Stop | Ctrl+Period |
| Undo, Redo | Ctrl+Z, Ctrl+Shift+Z |
| Duplicate card | Ctrl+D |
| Remove card | Delete |
| Move card up, down | Alt+Up, Alt+Down |
| Rename card | F2 |
| Back to Workflows | Alt+Left |

- **FR-067**: Every control MUST have an accessible name. Each card MUST expose to screen readers its position ("Step 2 of 5"), title, action name, state, input kind, and warnings; each notch state MUST be part of the description of the card below it.
- **FR-068**: Run state changes, toasts, and validation messages MUST be announced to screen readers.
- **FR-069**: The editor MUST follow the system light or dark style and the system text scale, and MUST meet WCAG 2.2 AA contrast in both styles. No state may be shown by color alone.

**Window size**

- **FR-070**: At 1280x800 the editor MUST show library, canvas, bottom pane, and status line side by side without horizontal scrolling.
- **FR-071**: When the window is narrower than needed for library and canvas side by side, the library MUST become an overlay sidebar, hidden by default and opened with the Library toggle. It MUST close after an action is added. The window MUST stay usable down to 600 pixels wide.
- **FR-072**: When the window is too short for the canvas and the bottom pane, the bottom pane MUST collapse to the status line, and the user can open it on demand.

**Permissions**

- **FR-073**: This feature MUST use only the window permissions listed for 003 in `specs/README.md` (`--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, `--device=dri`). Import and export MUST use the file chooser portal, which needs no extra permission. Desktop notifications use the notification portal.

### Key Entities

- **Workflow** (defined in 001): what the editor shows and edits: name, type, ordered actions with settings and switches, variables, trust state, trigger settings (004).
- **Action definition** (defined in 002): what the library lists: name, icon, category, description texts, settings schema, accepted and provided kinds, Show when run support, and declared touches used by the review dialog.
- **Run record** (defined in 001): what the Log tab and card Results show.
- **Editor session**: per open workflow in this app session: selected card, collapsed cards, undo and redo history, last editor run results per card. Not stored in the workflow file.
- **Editor preferences**: window size, library width and shown state, bottom pane size and shown state, last library category. Stored in the app's own settings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a usability test, at least 4 of 5 first-time users who know their desktop but not Automator build and run a 3-action Manual workflow (choose files, copy them to a folder, show a notification) in under 5 minutes without help.
- **SC-002**: A tester completes every acceptance scenario of stories 1 to 7 with keyboard alone, and with a screen reader that announces every control by name, with no blocked step.
- **SC-003**: Every kind mismatch that would fail a run (per 001) is shown on the canvas before the run in 100% of test cases.
- **SC-004**: At 1280x800, the library, the type header, two expanded cards of typical size, the bottom pane, and the status line are visible at once with no horizontal scrolling, in light and dark style.
- **SC-005**: After any edit, killing the app process 3 seconds later loses no edit.
- **SC-006**: A workflow with 100 cards opens in under 2 seconds and adding, moving, or removing a card shows the result in under 200 milliseconds on the Bazzite test machine.
- **SC-007**: Card state changes during a run appear within 0.5 seconds of the action starting or ending.
- **SC-008**: An imported workflow never runs and never gets a trigger before the user confirms the review dialog, in 100% of test cases.
- **SC-009**: Each user task in stories 1 to 7 needs at most one dialog, except the review and delete confirmations required by the constitution.

## Assumptions

- The window opens one workflow at a time in a single main window. Opening several workflows side by side (Automator's one window per document) is not in the MVP.
- Library categories, action icons, descriptions, and settings kinds come from 002. If 002 adds a setting kind not listed in FR-031, 002 or the plan adds its control.
- The runner (001, FR-040) reports run start, action start, finish, failure, and skip, conversions, log entries, item results, pause, resume, Show when run, and run end as live events that the editor can show, and runs in a way that does not freeze the window. Progress is shown as the action number of the total and an indeterminate indicator on the running card.
- The trust flag, variable name rules, secret masking, kind matching, converters, and run record retention are defined in 001; the editor only shows them.
- What each action "touches" for the review dialog is declared by each action in 002.
- The Scheduled type header, schedule editor, and the start view's next run time get their data from 004.
- Card Results show only results of runs started from this editor in this session, not of headless runs, because run records (001) are not expected to store full item lists.
- The 600-pixel minimum width and the narrow-width overlay are for desktop windows that are snapped or resized; Steam Gaming Mode is not a target for the editor (`specs/README.md`).
- No new Flatpak permissions are needed beyond the window permissions already listed for 003.
- Deferred, not in this spec: smart groups and user groups in the library, arranging actions by app, card resizing, Results Icon and Code views, "Show only the selected items", multiple card selection, changing the workflow type, copying cards between workflows, exporting the log to a file (Copy Log covers it), Record.
