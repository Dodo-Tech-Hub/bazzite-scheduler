# Feature Specification: Action Library

**Feature Branch**: `002-action-library`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "The built-in actions shipped in the MVP, grouped in categories (Files and Folders, Text, Internet, Apps and System, Utilities, Notifications and Dialogs, Flow Control, Variables). For each action: category, description, accepted and provided item kinds, settings with defaults, behavior per item, edge cases, whether it needs a person, whether it runs on the host, and the Flatpak permission or portal it needs. Decide the `--filesystem=home` question."

## Overview

This feature defines the set of built-in actions a user can add to a workflow in the MVP, and how each one behaves. It does not define the action contract, the runner, item kinds, kind matching, variables, Ignore input, Disable, Show When Run, timeouts, or run records: those belong to [001 workflow-core](../001-workflow-core/spec.md) and the shared decisions in [specs/README.md](../README.md). This spec only uses them.

The set is chosen for a Bazzite gaming and desktop PC: back up game saves, clean up Downloads, prepare the PC before playing, launch a Steam game, run the user's own scripts, and tell the user what happened.

## Clarifications

### Session 2026-12-04

- Q: How do removable drives and SD cards work in headless runs (FR-023)? → A: Static read-write permissions `--filesystem=/run/media` and `--filesystem=/var/mnt`, in addition to `--filesystem=home`. Portal grants stay only for picking paths in the editor.
- Q: Is `--filesystem=home` confirmed (A1)? → A: Yes. 001's user-folder built-in variables also read `user-dirs.dirs` through it, so no extra permission.
- Q: What prefix do variables get in scripts (FR-020)? → A: `BS_VAR_<name>`, the same in 001 (FR-070). Script text is never `${name}`-substituted. Names need no cleaning because 001 limits them to ASCII letters, digits, and underscores.
- Q: (Consistency with 001) Which built-in variable names do the examples use? → A: Only 001's names. `${HOME}/Downloads` became `${downloads_folder}`, `${HOME}/Documents` became `${documents_folder}`, and Display Notification's title default is empty (it shows the workflow name), because `workflow_name` and `item_count` are not 001 built-ins.
- Q: (Consistency with 001 and 003) How does each action declare what it touches for the review, and which actions can be shown when run? → A: FR-024 lists the touches per action using 001 FR-072; FR-025 lists the actions that opt out of Show when run. Launch Application and Quit Application use 001's App field type; Run Workflow uses the Workflow field type.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Back up game saves on a schedule (Priority: P1)

A user wants a copy of a game's save folder every night. They build the workflow Get Specified Files (the save folder) → Create Archive → Copy Files (to a backup folder) → Display Notification, and attach a schedule (004).

**Why this priority**: Save backup is the most requested automation on gaming PCs and needs only file actions and a notification. It proves the file category, name clash handling, and headless runs.

**Independent Test**: Build the workflow in the editor or as a workflow file, run it from the command line with a test save folder, and check that one archive with the expected files is in the backup folder and that the run record shows each action succeeded.

**Acceptance Scenarios**:

1. **Given** a save folder with 3 files and an empty backup folder, **When** the workflow runs, **Then** the backup folder holds one archive that contains the 3 files, and the notification is requested with the workflow name as its title.
2. **Given** the backup folder already holds an archive with the same name, **When** the workflow runs with the default clash setting, **Then** a second archive is created with a number added to its name and the first archive is unchanged.
3. **Given** the save folder no longer exists, **When** the workflow runs, **Then** Get Specified Files fails, the run stops there, and the run record names the missing path.

---

### User Story 2 - Clean up old downloads safely (Priority: P1)

A user wants files in Downloads older than 30 days removed every week. They build Get Specified Files (Downloads) → Get Folder Contents → Filter Files (modified more than 30 days ago) → Move to Trash.

**Why this priority**: Cleanup is the second most common automation, and it is where data loss can happen. It proves that delete goes to the trash by default (constitution, Safe Automation).

**Independent Test**: Run the workflow on a test folder with files whose modified dates are set to 10 and 40 days ago, then check that only the 40-day-old files are in the trash and can be restored.

**Acceptance Scenarios**:

1. **Given** 2 files modified 40 days ago and 1 modified 10 days ago, **When** the workflow runs, **Then** the 2 old files are in the user's trash and the new file is untouched.
2. **Given** the trash cannot be used for a file (for example a drive without trash support), **When** Move to Trash runs with the default setting, **Then** the action fails and the file is not deleted.
3. **Given** no file matches the filter, **When** the workflow runs, **Then** Move to Trash receives an empty list, does nothing, and the run succeeds.

---

### User Story 3 - Get ready to play and launch a game (Priority: P2)

A user wants one button that closes the chat and browser apps, sets up their game, and starts a Steam game. They build Ask for Confirmation ("Close apps and start the game?") → Quit Application (chat app) → Quit Application (browser) → Launch Application (Steam game by app ID).

**Why this priority**: It is the clearest gaming use case and proves the host actions (apps) and a dialog, but it is less critical than file safety.

**Independent Test**: With a test app running, run the workflow from the editor, answer the dialog, and check that the test app quits and that a Steam launch request is made for the given app ID.

**Acceptance Scenarios**:

1. **Given** the chat app is running, **When** the user confirms the dialog, **Then** the chat app is asked to quit and the Steam game is started.
2. **Given** the user presses the cancel button in the dialog, **When** the workflow runs, **Then** no app is quit, nothing is launched, and the run result is "stopped".
3. **Given** the browser is not running, **When** Quit Application runs for it, **Then** the action succeeds and logs that the app was not running.
4. **Given** the workflow runs headless with nobody to answer and "If nobody can answer" is "Fail the run", **When** Ask for Confirmation runs, **Then** the run fails at that action and no app is quit.

---

### User Story 4 - Run my own script with my data (Priority: P2)

A user who knows some shell scripting wants to process items from earlier actions with their own script on the host, for example compress the files that Filter Files found.

**Why this priority**: Run Shell Script covers everything the built-in actions do not. It is also the riskiest action, so its rules on passing values must be specified.

**Independent Test**: Run a workflow Get Specified Files (2 files, one with a space and a `;` in its name) → Run Shell Script (pass input as arguments, print each argument) and check that the output holds the 2 paths exactly, with nothing executed from the file names.

**Acceptance Scenarios**:

1. **Given** input items `a b.txt` and `x;rm -rf ~.txt`, **When** the script prints its arguments one per line, **Then** the output is exactly the 2 paths and no other command runs.
2. **Given** a script that exits with code 3, **When** it runs, **Then** the action fails, the run stops, and the log shows the exit code and the last lines the script wrote to its error output.
3. **Given** the chosen shell is not installed on the host, **When** the user opens the workflow, **Then** the card shows a warning, and a run fails at that action with a message that names the missing shell.

---

### User Story 5 - Repeat, reuse, and remember values (Priority: P3)

A user wants to reuse one workflow inside another (Run Workflow), repeat a step a few times (Loop), wait between steps (Pause), and keep a value for later actions (Set and Get Value of Variable).

**Why this priority**: These make workflows reusable and shorter, but every P1 and P2 story works without them.

**Independent Test**: Run a workflow Get Specified Files → Set Value of Variable (`files`) → Run Workflow (a saved workflow that renames its input) → Get Value of Variable (`files`) and check that the final output equals the original file list and the child workflow's run is in the log.

**Acceptance Scenarios**:

1. **Given** a Loop set to 3 times, **When** the workflow runs, **Then** the actions before the Loop run 3 times in total and the log groups each pass.
2. **Given** a workflow that runs itself through Run Workflow, **When** it runs, **Then** the run fails with a message that the workflow calls itself, before any nested run starts.
3. **Given** a Pause of 10 minutes, **When** the user presses Stop during the pause, **Then** the run stops within 1 second with result "stopped".

### Edge Cases

These apply to every action in the library. Action-specific cases are in each action's subsection.

- Empty input: an action that processes items does nothing for an empty list and outputs an empty list, unless its subsection says otherwise. It never fails only because the list is empty.
- Missing file in the input: an action that reads or changes the file fails and names the path, unless its subsection says otherwise. A missing file is never silently dropped by a file-changing action.
- Name clash at the destination: decided by the action's "If the name exists" setting. The default is always "Keep both" (add a number before the extension, for example `save (2).zip`). "Replace" moves the old file to the trash first; it never deletes it permanently.
- A setting that holds `${name}` for a variable that has no value: the action fails before it changes anything, and names the variable.
- A setting left empty that the action needs (for example a destination folder): the card shows a warning before the run, and the run fails at that action if it is not fixed.
- The user presses Stop during a long action (copy, download, archive, pause, script): the action stops within 2 seconds, a partly written output file is removed, and files already finished stay in place.
- Paths with spaces, quotes, line breaks, or shell characters work in every action and are never interpreted as commands.

## Requirements *(mandatory)*

### Functional Requirements

**Library**

- **FR-001**: The MVP MUST ship exactly the 23 actions listed in the Action catalog below, each in the category shown. No other action appears in the library.
- **FR-002**: Every action MUST have a description with these parts, shown in the library description pane (003): summary, input, result, settings, requires, and note (only where there is a note).
- **FR-003**: Every action MUST declare the item kinds it accepts and provides as listed in the catalog, using only the item kinds from the shared vocabulary (`text`, `file`, `url`, `any`) or "nothing".
- **FR-004**: Every setting MUST have the default listed in its action's subsection. A setting marked "required" has no default and shows a warning on the card until filled.
- **FR-005**: Every text and path setting MUST accept `${name}` variables as defined in 001, except the script text of Run Shell Script (see FR-020).
- **FR-006**: Each action MUST log one line per item it processes (for example "Copied a.txt to /home/user/Backup/a.txt") and one summary line, without values the user marked as secret.

**Files and safety**

- **FR-007**: Every action that writes a file MUST have an "If the name exists" setting with the choices Keep both (default), Replace, Skip, and Fail the run. Replace MUST move the existing file to the trash before writing.
- **FR-008**: Move to Trash MUST move items to the user's trash by default. Permanent deletion MUST be a separate, explicit setting that is off by default and shows a warning on the card when on (constitution, Safe Automation).
- **FR-009**: No action in this library may delete a file permanently except Move to Trash with permanent deletion turned on.
- **FR-010**: If the trash cannot be used for an item, Move to Trash and every Replace MUST fail for that item and MUST NOT fall back to permanent deletion.
- **FR-011**: File actions MUST read and write files in the user's home folder in headless runs without asking the user (see Assumption A1 on the filesystem permission).
- **FR-012**: File actions MUST NOT follow a symbolic link out of a folder when listing folder contents with subfolders, so a link cannot make a listing loop forever.

**People and headless runs**

- **FR-013**: The actions that need a person (Ask for Confirmation, Ask for Text, and Loop in "Ask to continue" mode) MUST have the "If nobody can answer" setting from the shared decisions: Fail the run (default) or Use the default answer.
- **FR-014**: When a person presses a cancel button in a dialog action, the run MUST end with result "stopped", not "failed".
- **FR-015**: Display Notification MUST NOT fail the run when the notification cannot be shown (for example in Gaming Mode); it logs a warning instead.

**Host and sandbox**

- **FR-016**: Actions marked "Runs on: host" in the catalog MUST reach the host only through the host bridge defined in 001.
- **FR-017**: Every value an action passes to a host command (paths, text, app IDs, variables) MUST be passed as a separate argument or environment variable, never joined into a command string (constitution, Safe Automation).
- **FR-018**: An action that needs a host tool that is missing MUST fail with a message that names the tool, and the card MUST show a warning before the run when the check is possible.

**Run Shell Script**

- **FR-019**: Run Shell Script MUST pass input items to standard input (one item per line) or as separate arguments, as the user chooses.
- **FR-020**: Run Shell Script MUST NOT replace `${name}` inside the script text. Workflow variables and built-in variables MUST reach the script only as environment variables named `BS_VAR_<name>` (001 FR-070, for example `BS_VAR_dest`), so a variable value can never change the script's code.

**Network**

- **FR-021**: Download URLs MUST accept only `https://` addresses and MUST refuse redirects to any other scheme (constitution, Transport). Each refused address fails the action and is named in the log.
- **FR-022**: Open URL MUST accept only `https://`, `http://`, and `steam://` addresses. Other schemes (for example `file://`) fail the action, so a workflow cannot open local files through the URL handler.

- **FR-024**: Each action MUST declare what it touches as defined in 001 (FR-072), so the review summary and 003's review dialog can list it:

| Action | Setting or input | Touch |
|--------|------------------|-------|
| Get Specified Files | Items | paths, read |
| Get Folder Contents, Filter Files, Read Text File | input items | paths, read |
| Copy Files | To folder; input items | path, write; paths, read |
| Move Files | To folder; input items | path, write; paths, move |
| Rename Files | input items | paths, move (rename) |
| Move to Trash | input items | paths, move to trash; delete permanently when "Delete permanently instead" is on |
| Create Archive, New Text File | Save in | path, write |
| Open URL | Addresses | addresses |
| Download URLs | Save in; input items | path, write; addresses |
| Launch Application | App or App ID | app |
| Quit Application | App | app |
| Run Shell Script | Shell; Script | command; script text (always listed) |
| Run Workflow | Workflow | workflow |

- **FR-025**: Every action MUST allow Show when run (001 FR-074), except Ask for Confirmation and Ask for Text, which opt out because they already ask the person.

### Action catalog

Kinds: `text`, `file`, `url`, `any` from the shared vocabulary; "nothing" means the action takes no input or gives no output. "(opt)" means the action also runs with an empty list. "Passes input" means the output is the input unchanged. Person: whether a person must answer at run time. Runs on: "app" means inside the app sandbox, "host" means through the host bridge, "portal" means through a desktop portal.

| # | Action | Category | Accepts | Provides | Person | Runs on | Permission or portal |
|---|--------|----------|---------|----------|--------|---------|----------------------|
| 1 | Get Specified Files | Files and Folders | `file` (opt) | `file` | No | app | home access |
| 2 | Get Folder Contents | Files and Folders | `file` | `file` | No | app | home access |
| 3 | Filter Files | Files and Folders | `file` | `file` | No | app | home access |
| 4 | Copy Files | Files and Folders | `file` | `file` | No | app | home access |
| 5 | Move Files | Files and Folders | `file` | `file` | No | app | home access |
| 6 | Rename Files | Files and Folders | `file` | `file` | No | app | home access |
| 7 | Move to Trash | Files and Folders | `file` | nothing | No | app | home access |
| 8 | Create Archive | Files and Folders | `file` | `file` | No | app | home access |
| 9 | New Text File | Text | `text` (opt) | `file` | No | app | home access |
| 10 | Read Text File | Text | `file` | `text` | No | app | home access |
| 11 | Open URL | Internet | `url` (opt) | passes input | No | portal | OpenURI portal |
| 12 | Download URLs | Internet | `url` | `file` | No | app | `--share=network`, home access |
| 13 | Launch Application | Apps and System | `any` (opt) | passes input | No | host | host bridge (001) |
| 14 | Quit Application | Apps and System | `any` (opt) | passes input | No | host | host bridge (001) |
| 15 | Run Shell Script | Utilities | `text` (opt) | `text` | No | host (default) or app | host bridge (001) |
| 16 | Display Notification | Notifications and Dialogs | `any` (opt) | passes input | No | portal | Notification portal |
| 17 | Ask for Confirmation | Notifications and Dialogs | `any` (opt) | passes input | Yes | app | display (003) |
| 18 | Ask for Text | Notifications and Dialogs | `any` (opt) | `text` | Yes | app | display (003) |
| 19 | Pause | Flow Control | `any` (opt) | passes input | No | app | none |
| 20 | Loop | Flow Control | `any` (opt) | `any` | Only in "Ask to continue" mode | app | display (003) in ask mode |
| 21 | Run Workflow | Flow Control | `any` (opt) | `any` | No (the child workflow may) | app | none |
| 22 | Set Value of Variable | Variables | `any` (opt) | passes input | No | app | none |
| 23 | Get Value of Variable | Variables | `any` (opt) | `any` | No | app | none |

```mermaid
flowchart LR
    subgraph Files and Folders
        GSF[Get Specified Files] --> GFC[Get Folder Contents] --> FF[Filter Files]
        FF --> CF[Copy Files]
        FF --> MF[Move Files]
        FF --> RF[Rename Files]
        FF --> MT[Move to Trash]
        FF --> CA[Create Archive]
    end
    CA --> CF
    RSS[Run Shell Script] -->|text lines as paths| FF
    DU[Download URLs] --> FF
```

The diagram shows typical chains, not fixed rules: any action can follow any other when the kinds match (001).

### Files and Folders

#### 1. Get Specified Files

- **Summary**: Gives a fixed list of files and folders that the user picks in the card.
- **Input**: Files (optional). Input files pass through first, then the picked items are added after them.
- **Result**: Files.
- **Settings**: Items (required): a list of paths picked with the file chooser or typed, each may contain variables, for example `${downloads_folder}`.
- **Behavior**: Checks that each picked path exists at run time and adds it to the output.
- **Edge cases**: A picked path that does not exist at run time fails the action and names the path. The same path listed twice appears once.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 2. Get Folder Contents

- **Summary**: Lists the files and folders inside each input folder.
- **Input**: Files (folders).
- **Result**: Files, in name order per folder.
- **Settings**: Include subfolders: off. Include hidden items (names that start with a dot): off.
- **Behavior**: For each input folder, adds its items to the output. With Include subfolders on, it also adds items of all subfolders, without following symbolic links to folders (FR-012).
- **Edge cases**: An input item that is a file, not a folder, is skipped with a warning in the log. A missing folder fails the action. An empty folder adds nothing. A folder the user cannot read fails the action and names it.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 3. Filter Files

- **Summary**: Keeps only the input items that match a set of rules.
- **Input**: Files.
- **Result**: Files that match, in input order.
- **Settings**: Match: All rules (default) or Any rule. Rules (at least 1): each rule is a property, a test, and a value. Properties and tests:

| Property | Tests | Value |
|----------|-------|-------|
| Name | contains, does not contain, starts with, ends with, is | text, case is ignored |
| Extension | is, is not | text without the dot, for example `zip` |
| Kind | is, is not | Folder, Image, Video, Audio, Text, Archive, Other file |
| Size | is more than, is less than | number and unit (KB, MB, GB) |
| Modified | is more than, is less than | number of days ago |

- **Behavior**: Checks each item against the rules and passes the matching ones.
- **Edge cases**: An input item that no longer exists is dropped with a warning (filtering does not change files, so this is not a failure). No match gives an empty list.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 4. Copy Files

- **Summary**: Copies each input item into a folder.
- **Input**: Files.
- **Result**: The new copies.
- **Settings**: To folder (required, may contain variables). If the name exists: Keep both (default), Replace, Skip, Fail the run.
- **Behavior**: Creates the destination folder if it is missing. Copies files and whole folders with their contents, and keeps modified dates.
- **Edge cases**: A missing source fails the action. Copying a folder into itself fails before copying. A full disk fails the action and removes the partial copy. Skip leaves the skipped item out of the output.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 5. Move Files

- **Summary**: Moves each input item into a folder.
- **Input**: Files.
- **Result**: The items at their new place.
- **Settings**: To folder (required). If the name exists: Keep both (default), Replace, Skip, Fail the run.
- **Behavior**: Same as Copy Files, then the source is removed only after the copy is complete. A move on the same drive is a rename.
- **Edge cases**: Same as Copy Files. If the move fails halfway across drives, the source stays in place.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 6. Rename Files

- **Summary**: Renames each input item in place.
- **Input**: Files.
- **Result**: The items with their new names.
- **Settings**: Mode (inline choice), with fields per mode:

| Mode | Fields and defaults |
|------|---------------------|
| Add text | Text (required); Where: before name, after name (default, before the extension) |
| Replace text | Find (required); Replace with (empty allowed); Match case: off |
| Change case | To: lower case (default), UPPER CASE, Title Case |
| Number in order | Base name (required); Start at: 1; Digits: 2; Where: after name (default), before name |

  If the name exists: Keep both (default), Skip, Fail the run. Replace is not offered, so renaming never removes another file.
- **Behavior**: Changes only the name, never the extension, except in Replace text when the user's text spans the extension.
- **Edge cases**: A new name that is empty, contains `/`, or is longer than the file system allows fails the action and names the item. A new name equal to the old one is not a clash and the item is left as is. Number in order uses input order.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 7. Move to Trash

- **Summary**: Moves each input item to the trash.
- **Input**: Files.
- **Result**: Nothing (an empty list).
- **Settings**: Delete permanently instead: off. When on, the card shows the warning "Files will be deleted for good and cannot be restored."
- **Behavior**: Moves each item to the user's trash, where it can be restored from the file manager.
- **Edge cases**: An item that is already gone is skipped with a warning (the goal is already met). An item whose drive has no trash fails the action (FR-010). Running with permanent deletion on in an imported workflow is shown in the review before the first run (constitution, Safe Automation; review screen is in 001 and 003).
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 8. Create Archive

- **Summary**: Packs the input items into one zip archive.
- **Input**: Files.
- **Result**: The archive file.
- **Settings**: Archive name: `Archive` (may contain variables, for example `saves-${date}`; the `.zip` extension is added). Save in: Same folder as the first item (default) or a chosen folder. If the name exists: Keep both (default), Replace, Skip, Fail the run.
- **Behavior**: Adds files and folders with their relative paths inside the archive.
- **Edge cases**: Empty input gives no archive and an empty output, with a warning. A missing item fails the action and removes the partial archive. Two items with the same name from different folders are both kept inside the archive under their folder names.
- **Person**: No. **Runs on**: app. **Needs**: home access.

### Text

#### 9. New Text File

- **Summary**: Writes the input text into a new file.
- **Input**: Text (optional). `file` and `url` items are written as their path or address (shared kind matching).
- **Result**: The file.
- **Settings**: File name (required, may contain variables). Save in (required, default `${documents_folder}`). If the name exists: Keep both (default), Replace, Append to the file, Skip, Fail the run.
- **Behavior**: Writes each input item as one line, in UTF-8, ending with a line break.
- **Edge cases**: Empty input creates an empty file. A file name with `/` fails the action.
- **Person**: No. **Runs on**: app. **Needs**: home access.

#### 10. Read Text File

- **Summary**: Reads text from each input file.
- **Input**: Files.
- **Result**: Text.
- **Settings**: Output: One item per line (default) or One item per file.
- **Behavior**: Reads each file as UTF-8. Line breaks at the end are not kept as empty items.
- **Edge cases**: A file that is not valid UTF-8 text fails the action. A file larger than 10 MB fails the action, so a wrong input cannot fill memory. A folder in the input fails the action.
- **Person**: No. **Runs on**: app. **Needs**: home access.

### Internet

#### 11. Open URL

- **Summary**: Opens addresses in the app the desktop uses for them: web pages in the browser, `steam://` links in Steam.
- **Input**: URLs (optional).
- **Result**: Passes input.
- **Settings**: Addresses: a list, empty by default, opened after the input addresses.
- **Behavior**: Asks the desktop to open each address through the OpenURI portal. The desktop may ask the user once which app to use.
- **Edge cases**: A scheme other than `https`, `http`, `steam` fails the action (FR-022). No addresses at all (empty input and empty setting) does nothing. In a headless run with no desktop session, the action fails because nothing can open the address.
- **Person**: No. **Runs on**: portal. **Needs**: OpenURI portal (no extra permission).

#### 12. Download URLs

- **Summary**: Downloads each address into a folder.
- **Input**: URLs.
- **Result**: The downloaded files.
- **Settings**: Save in: `${downloads_folder}`. If the name exists: Keep both (default), Replace, Skip, Fail the run.
- **Behavior**: Names each file from the server's suggested name or the last part of the address. Shows progress in the log for files larger than 10 MB.
- **Edge cases**: Not `https://`, or a redirect to another scheme, fails the action (FR-021). A server error (for example 404) fails the action and names the address and status. No network fails the action. A stopped download removes the partial file.
- **Person**: No. **Runs on**: app. **Needs**: `--share=network` and home access.

### Apps and System

#### 13. Launch Application

- **Summary**: Starts an app installed on the PC, or a Steam game.
- **Input**: Anything (optional). Files can be opened with the app.
- **Result**: Passes input.
- **Settings**: Launch (inline choice): An app (default) or A Steam game. For an app: App (required), picked from the apps in the desktop's app menu, including Flatpak apps; Open input files with the app: off. For a Steam game: App ID (required, a number, shown with a hint where to find it).
- **Behavior**: Starts the app the same way the desktop's app menu does. A Steam game is started by opening `steam://rungameid/<App ID>` on the host, so Steam handles login, updates, and Proton. The action does not wait for the app or game to close.
- **Edge cases**: An app that is no longer installed fails the action and names it. An App ID that is not a whole number shows a card warning and fails the run. Steam not installed fails the action. An app that is already running is handled by the app itself (most apps come to the front).
- **Person**: No. **Runs on**: host. **Needs**: host bridge (001).

#### 14. Quit Application

- **Summary**: Closes an app that is running.
- **Input**: Anything (optional).
- **Result**: Passes input.
- **Settings**: App (required), picked the same way as in Launch Application. How: Ask the app to quit (default) or Force quit. Wait up to: 10 seconds.
- **Behavior**: Asks every window or process of that app that belongs to the current user to quit, then waits until it is gone or the wait time ends.
- **Edge cases**: The app is not running: success, with a log line. The app is still running after the wait in "Ask" mode: the action fails with "The app did not quit" (an app may be showing a "save changes?" dialog, so it is not forced). The app cannot be this app itself; the picker leaves it out.
- **Person**: No. **Runs on**: host. **Needs**: host bridge (001).

### Utilities

#### 15. Run Shell Script

- **Summary**: Runs the user's own script and passes items to it.
- **Input**: Text (optional). Files and URLs arrive as their path or address.
- **Result**: Text: each line the script writes to its standard output becomes one item. Empty lines are dropped.
- **Settings**:

| Setting | Choices | Default |
|---------|---------|---------|
| Shell | bash, sh, zsh, fish, python3; only shells found on the host can be picked | bash |
| Pass input | To standard input (one item per line), As arguments | To standard input |
| Run on | This PC (host), Inside the app | This PC (host) |
| Script | multi-line text, with a sample that echoes the input for the chosen shell and input method | sample |

- **Behavior**: Runs the script once with all input items. Arguments are passed as separate values, never joined into the script (FR-017). Workflow variables are given as prefixed environment variables (FR-020). The working folder is the user's home folder. The script's error output goes to the run log, without values marked secret.
- **Edge cases**: A non-zero exit code fails the action and logs the code and the last 20 lines of error output. A script that runs past the run timeout is stopped with the run. A missing shell shows a card warning and fails the run (FR-018). "Inside the app" has only the tools in the app's own runtime, which the card's note states.
- **Person**: No. **Runs on**: host by default. **Needs**: host bridge (001).

### Notifications and Dialogs

#### 16. Display Notification

- **Summary**: Shows a desktop notification.
- **Input**: Anything (optional).
- **Result**: Passes input.
- **Settings**: Title: empty, which shows the workflow name. Message: empty (may contain variables, for example `Backup of ${date} done`).
- **Behavior**: Sends the notification through the notification portal and goes on at once.
- **Edge cases**: The notification cannot be shown (for example in Gaming Mode): a warning in the log, and the run goes on (FR-015). An empty title and message shows the workflow name.
- **Person**: No. **Runs on**: portal. **Needs**: Notification portal (no extra permission).

#### 17. Ask for Confirmation

- **Summary**: Shows a question with two buttons and stops the run if the person says no.
- **Input**: Anything (optional).
- **Result**: Passes input.
- **Settings**: Message (required). Continue button text: `Continue`. Stop button text: `Cancel`. If nobody can answer: Fail the run (default) or Use the default answer. Default answer: Stop (default) or Continue.
- **Behavior**: Shows the dialog on the user's desktop and waits. Continue passes the input on. Cancel ends the run with result "stopped" (FR-014).
- **Edge cases**: Nobody can answer (shared decisions, Headless runs): follows "If nobody can answer". The dialog is closed without a button: same as Cancel. Waiting counts toward the run timeout.
- **Person**: Yes. **Runs on**: app. **Needs**: a display (permissions listed in 003).

#### 18. Ask for Text

- **Summary**: Asks the person to type a value.
- **Input**: Anything (optional, ignored).
- **Result**: Text: one item, the answer.
- **Settings**: Question (required). Default answer: empty. Require an answer: on. Hide typing: off (when on, the answer is marked secret and never logged). If nobody can answer: Fail the run (default) or Use the default answer.
- **Behavior**: Shows a dialog with the question and an answer field filled with the default answer. OK passes the answer on. Cancel ends the run with result "stopped".
- **Edge cases**: Require an answer on and an empty field: the OK button is disabled. "Use the default answer" with an empty default and Require an answer on: the card warns, and a headless run fails.
- **Person**: Yes. **Runs on**: app. **Needs**: a display (permissions listed in 003).

### Flow Control

#### 19. Pause

- **Summary**: Waits for a time before the next action.
- **Input**: Anything (optional).
- **Result**: Passes input.
- **Settings**: Wait: 5. Unit: seconds (default), minutes, hours.
- **Behavior**: Waits, then passes the input on. Stop ends the wait within 1 second.
- **Edge cases**: A wait longer than the run timeout shows a card warning; the run is stopped by the timeout. A wait of 0 goes on at once.
- **Person**: No. **Runs on**: app. **Needs**: none.

#### 20. Loop

- **Summary**: Runs the actions above it again.
- **Input**: Anything (optional).
- **Result**: Anything: the items of the last pass.
- **Settings**: Repeat (inline choice): A number of times (default, Times: 2, counting the first pass) or Ask to continue each time. Next pass uses: Current results (default) or Original input. For Ask mode: If nobody can answer: Fail the run (default) or Use the default answer; Default answer: Stop (default) or Continue.
- **Behavior**: After the first pass reaches the Loop, the runner goes back to the first action of the workflow and runs again with the chosen items, until the count is reached or the person chooses Stop. Stopping in Ask mode ends the loop and the run goes on below the Loop (it is not a "stopped" run). The log groups each pass.
- **Edge cases**: A workflow may hold only one Loop in the MVP; a second Loop shows a card warning and fails the run. Times less than 1 shows a warning and is treated as 1. The run timeout limits endless Ask loops.
- **Person**: Only in Ask mode. **Runs on**: app. **Needs**: a display in Ask mode.

#### 21. Run Workflow

- **Summary**: Runs another saved workflow as one step.
- **Input**: Anything (optional), given to the other workflow as its input.
- **Result**: Anything: the other workflow's output (default) or this action's input.
- **Settings**: Workflow (required), picked from saved workflows. Give items: All at once (default) or One at a time. Output: The workflow's results (default) or This action's input.
- **Behavior**: Runs the other workflow with the same runner rules (timeout, stop, log). Its log lines appear nested under this action in the run record. One at a time runs it once per item and joins the outputs in order. If the other workflow fails or is stopped, this action fails or stops the same way.
- **Edge cases**: A workflow that runs itself, directly or through others, fails before starting (User Story 5). A nesting depth over 5 fails. A workflow that was deleted fails and names it. An imported workflow that the user has not reviewed yet fails with "Review this workflow before running it" (constitution, Safe Automation). The other workflow's own type and trigger are ignored.
- **Person**: No, unless the other workflow has dialog actions. **Runs on**: app. **Needs**: none.

### Variables

#### 22. Set Value of Variable

- **Summary**: Stores the input items in a variable.
- **Input**: Anything (optional).
- **Result**: Passes input.
- **Settings**: Variable (required): picked from the workflow's variables, or a new name, which declares it in the workflow.
- **Behavior**: Stores the whole list in the variable (as defined in 001). Later `${name}` uses get the items joined by line breaks.
- **Edge cases**: Empty input stores an empty value.
- **Person**: No. **Runs on**: app. **Needs**: none.

#### 23. Get Value of Variable

- **Summary**: Gives the items stored in a variable.
- **Input**: Anything (optional).
- **Result**: Anything: the stored items.
- **Settings**: Variable (required). Add to input: off (when on, the output is the input followed by the stored items).
- **Behavior**: Outputs the stored items with their kinds.
- **Edge cases**: A variable that has no value fails the action and names it.
- **Person**: No. **Runs on**: app. **Needs**: none.

### Left out of the MVP

These were considered and left for later, so the MVP stays small (constitution, Keep It Simple).

| Action | Why it waits |
|--------|--------------|
| Choose from List | Ask for Text and Ask for Confirmation cover the MVP stories. |
| Copy to Clipboard, Get Contents of Clipboard | On Wayland the clipboard needs a focused window or a desktop-specific tool, and headless runs have neither. |
| Set Volume | Needs different host tools per desktop; low value for the MVP stories. |
| Take Screenshot | The screenshot portal asks the user each time on some desktops, so it does not suit unattended runs. |
| View Results | The card's Results view in the editor (003) covers debugging. |
| Wait until an app or game closes | Useful for "back up saves after playing", but Steam starts games in separate processes; needs its own research. |

### Filesystem permission decision

The shared decisions list `--filesystem=home` for 002, to be reviewed against portal-granted folders. The comparison:

| Need | Portal-granted folders only | `--filesystem=home` |
|------|----------------------------|---------------------|
| Headless scheduled runs (004) reach the same folders every time | Works only for folders granted earlier, and only while the grant lasts. | Works. |
| Paths with variables, for example `${downloads_folder}` or `saves-${date}` | Fails unless that exact folder was granted. | Works. |
| Paths that arrive at run time (Run Shell Script output, Get Folder Contents, Download URLs, text converted to files) | Fails for any path outside a granted folder. | Works inside home. |
| Paths in logs and given to host scripts | The sandbox sees portal paths (under `/run/user/<uid>/doc/`), which differ from the real paths the user and host scripts know. | Real paths. |
| Imported workflows from another PC | Every folder must be granted again. | Works. |
| Game saves in hidden folders (`~/.local/share/Steam`, `~/.config`) | Each must be granted by hand. | Works. |
| Security gain | Small: the app already has the host bridge (001), which can run any host command as the user. | No new reach beyond what the host bridge already gives. |

Decision: request `--filesystem=home` (Assumption A1), plus `--filesystem=/run/media` and `--filesystem=/var/mnt` for drives outside home (FR-023). The file chooser portal is used only to pick paths in the editor.

- **FR-023**: File actions on drives mounted outside the home folder (for example an SD card or a second game drive under `/run/media/` or `/var/mnt/`) MUST work in headless runs with real paths, through the static read-write permissions `--filesystem=/run/media` and `--filesystem=/var/mnt`. Portal grants are used only to pick paths in the editor.

### Permissions added by this feature

| Permission | Needed by | Why |
|------------|-----------|-----|
| `--filesystem=home` | Actions 1 to 10, 12 | Read and write the user's files in headless runs with real paths (see decision above). |
| `--filesystem=/run/media`, `--filesystem=/var/mnt` | Actions 1 to 10, 12 | Read and write removable drives, SD cards, and other disks in headless runs with real paths (FR-023). |
| `--share=network` | Download URLs | Download files. The hosts are the ones the user puts in the workflow; the app adds none of its own. |
| Notification portal, OpenURI portal, file chooser portal | Display Notification, Open URL, path pickers | Allowed by default for Flatpak apps; no `finish-args` entry. |

The host bridge (`--talk-name=org.freedesktop.Flatpak`) is added by 001. The display permissions for dialogs are added by 003.

### Key Entities

- **Action definition**: one entry in the library. Has a name, one category, a description (summary, input, result, settings, requires, note), the kinds it accepts and provides, whether input is optional, its settings with defaults, whether it needs a person, and where it runs (app, host, or portal). The structure itself is defined in 001.
- **Category**: a named group in the library: Files and Folders, Text, Internet, Apps and System, Utilities, Notifications and Dialogs, Flow Control, Variables.
- **Name clash rule**: the "If the name exists" choice shared by every action that writes a file: Keep both, Replace (old file to the trash), Skip, Fail the run.
- **Filter rule**: one row of Filter Files: property, test, value.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can build the save-backup workflow from User Story 1 from an empty workflow in under 3 minutes, using only the library and the cards.
- **SC-002**: 100% of the file-deleting paths in the library (Move to Trash default, every Replace) leave the removed file restorable from the trash, checked by an automated test per action.
- **SC-003**: 0 commands are run from item values: a test suite feeds paths and text with shell characters (`;`, `$( )`, quotes, line breaks) through every host action and checks that only the intended program runs.
- **SC-004**: Every one of the 23 actions has at least one automated test for its normal case and one for each edge case listed in its subsection, and all run without a display, except the dialog actions, which are tested headless for their "If nobody can answer" behavior.
- **SC-005**: Every one of the 23 actions shows a complete description (summary, input, result, settings, requires) in the library, checked by one test over the whole library.
- **SC-006**: A scheduled run of the User Story 2 cleanup workflow on the Bazzite test machine completes with no window open and no prompt.
- **SC-007**: Stopping a run during a copy, download, archive, script, or pause ends it within 2 seconds and leaves no partial output file.

## Assumptions

- **A1 (filesystem permission)**: The app requests `--filesystem=home`, not portal-granted folders only. Reasons: headless runs, variable paths, run-time paths, and real paths in logs and scripts need it, and the host bridge already gives the app the user's reach, so portal-only access adds almost no safety. This narrows nothing in the shared decisions table; it confirms the `--filesystem=home` row and removes its "reviewed in 002" note. The constitution's ban covers `--filesystem=host`, which is not requested.
- **A2**: Item kinds, kind matching, converters (text to file, text to url), variables and `${name}`, Ignore input, Disable, Show When Run, run timeout, stop, and run records behave as defined in 001 and the shared decisions. This spec does not change them. Built-in variable names used in examples here (`${downloads_folder}`, `${documents_folder}`, `${date}`) come from 001, which owns the list of built-in variables.
- **A3**: "Nobody can answer" is detected by 001 (headless with no reachable desktop session, or `--no-interaction`). Dialog actions only follow their setting.
- **A4**: Download URLs accepts only `https://` because the constitution requires TLS for network transport. Open URL may open `http://` pages because the browser, not this app, makes that connection.
- **A5**: Archives are zip only, because zip opens on every desktop without extra tools.
- **A6**: Text files are read and written as UTF-8 only.
- **A7**: Steam games are started only through `steam://rungameid/<App ID>`; the app does not read Steam's library or game state (research 8.5).
- **A8**: Quit Application acts only on apps run by the current user and never on system services.
- **A9**: Run Shell Script runs on the host by default (shared decisions), and its shell list is limited to shells found on the host. Bazzite ships bash on both images; the plan checks which of zsh, fish, and python3 are present.
- **A10**: Workflow variables reach scripts only as `BS_VAR_<name>` environment variables (FR-020), not by `${name}` text replacement inside the script; 001 makes Script settings an exception to `${name}` replacement (001 FR-016, FR-070).
- **A11**: A workflow holds at most one Loop in the MVP, and Run Workflow nesting is limited to depth 5.
- **A12**: Display Notification and Open URL depend on a running desktop session; in Gaming Mode a notification may not show (accepted in the shared decisions) and Open URL may fail.
