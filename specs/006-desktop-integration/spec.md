# Feature Specification: Desktop Integration (Quick Action and Application workflow types)

**Feature Branch**: `006-desktop-integration`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "Milestone 3: two workflow types. Quick Action: a workflow that appears in the file manager's right-click menu (KDE Dolphin service menus and GNOME Files scripts) and receives the selected files and folders, filtered by kind. Application: a workflow saved as a launcher entry that runs when launched and accepts files dropped on it or opened with it. Cover what gets created where, updates on rename and save, removal on delete or type change, untrusted import, progress and errors when launched from a menu, run records, both desktops, Flatpak permissions, and injection safety for file names."

## Overview

This feature adds the last two workflow types from the shared list (`specs/README.md`): **Quick Action** and **Application**.
Both let a person start a workflow from the desktop instead of from the editor, and both hand the workflow a list of `file` items.
The workflow model, runner, run records, trust review, and command line come from 001 (workflow-core). The editor window, the type picker, and the area where a type header sits come from 003 (workflow-editor). This spec only adds what is new: the two type headers, the desktop entries the app creates and removes, how a desktop-started run reports progress and errors, and the sandbox permissions this needs.

The Linux mapping follows the research (`docs/research/automator.md`, sections 4.3, 6 and 8.2):

| Automator | Bazzite Scheduler | Where the person sees it |
|-----------|-------------------|--------------------------|
| Quick Action in the Services menu and Finder | Quick Action | Right-click menu of Dolphin (KDE) and Files (GNOME) |
| Application (droppable app) | Application | App grid or start menu, "Open With" list, launcher icons that accept dropped files |
| "Output replaces selected text" and text services | Not offered | Linux desktops have no system-wide services menu for selected text, so Quick Actions accept files and folders only |

## Clarifications

### Session 2026-12-04

- Q: (Consistency with 001) What happens when an entry is used while a run of the same workflow is still active? → A: 001 allows one run per workflow at a time. The new start is refused, a run record with result "skipped" and reason "Already running" is written, and a notification says the workflow is already running. This replaces "runs do not wait for each other".
- Q: (Consistency with 001) How do entries hand over files and the trigger name? → A: `bazzite-scheduler run <workflow-id> --trigger "<trigger name>" -- <paths>`: each argument after `--` becomes one `file` item (001 FR-047), and the trigger names of FR-030 are part of 001's list (FR-073). 001 stores the input items of every run in its run record (001 FR-042), which FR-031 needs.
- Q: (Consistency with 001 and 004) How does the Stop button of the running notification stop the run? → A: With `bazzite-scheduler stop <workflow-id>` (001 FR-071, 004 FR-048).
- Q: (Consistency with README) Which file access do paths outside the entry folders use? → A: The shared permissions `--filesystem=home`, `--filesystem=/run/media`, and `--filesystem=/var/mnt` (`specs/README.md`, Permissions). 006 depends on 001 and 003 only, as in the README table.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run a workflow on selected files from the file manager (Priority: P1)

A person has a workflow that resizes images. They set its type to Quick Action, choose "image files", and save it. In Dolphin or Files they select three photos, right-click, and pick the workflow by its name. The workflow runs on those three photos.

**Why this priority**: This is the main value of the feature: automations right where the person works with files, without opening the editor. It also proves the shared mechanism (desktop entry, safe hand-off of file names, desktop-started run) that the Application type reuses.

**Independent Test**: Create a Quick Action that receives "files and folders" and contains one action that lists its input in the run log. Save. In Dolphin and in Files, select two files, run the entry, and check the run record shows exactly those two paths.

**Acceptance Scenarios**:

1. **Given** a saved Quick Action named "Resize Photos" that receives image files in Dolphin and Files, **When** the person right-clicks a selection of image files in Dolphin, **Then** "Resize Photos" appears in the menu and choosing it starts a run whose input is exactly the selected files.
2. **Given** the same Quick Action, **When** the person right-clicks a selection of image files in Files, **Then** "Resize Photos" appears in the Scripts menu and choosing it starts a run whose input is exactly the selected files.
3. **Given** the same Quick Action, **When** the person right-clicks a PDF in Dolphin, **Then** "Resize Photos" does not appear in the menu.
4. **Given** the same Quick Action, **When** the person runs it in Files on a selection that includes a PDF, **Then** no action runs and a notification says the Quick Action works only on image files.
5. **Given** a Quick Action set to "in Dolphin" only, **When** it is saved, **Then** it appears in Dolphin and not in Files.
6. **Given** a selection whose file names contain spaces, quotes, newlines, a leading dash, or non-Latin letters, **When** the Quick Action runs, **Then** every path arrives unchanged as one item and no part of any name is treated as a command or an option.

---

### User Story 2 - Know what a menu-started run is doing, stop it, and see why it failed (Priority: P1)

A person starts a Quick Action that converts 200 videos. There is no editor window open. They need to know that it is running, be able to stop it, and learn about a failure without searching for it.

**Why this priority**: A run started from a menu has no editor window. Without feedback the person cannot tell if anything happened, and a failure would be silent. This is required for story 1 and story 3 to be usable.

**Independent Test**: Create a Quick Action with a Pause action of 30 seconds and a Run Shell Script that fails. Start it from the file manager. Check the running notification appears, Stop works, and a later run shows a failure notification that opens the run record.

**Acceptance Scenarios**:

1. **Given** a desktop-started run that lasts longer than 3 seconds, **When** 3 seconds have passed, **Then** a notification "<workflow name> is running" appears with a Stop button.
2. **Given** that notification, **When** the person presses Stop, **Then** the run stops as described in 001, its record shows the result "stopped", and the running notification is removed.
3. **Given** a desktop-started run that fails, **When** it fails, **Then** a notification names the workflow and the failed action, gives the error in one sentence, and has a "Show Details" button that opens the run record in the app.
4. **Given** a desktop-started run that succeeds, **When** it ends, **Then** the running notification (if any) is removed and no other notification is shown, unless the workflow itself contains a notification action.
5. **Given** a workflow with "Show progress window" switched on, **When** it is started from the desktop, **Then** a small window shows the workflow name, the current action, the count of finished actions, and a Stop button, and it closes itself when the run succeeds.
6. **Given** any desktop-started run, **When** the person opens the workflow's run history, **Then** the run record shows the trigger name (see FR-030) and the list of items it received.

---

### User Story 3 - Save a workflow as an application in the launcher (Priority: P2)

A person has a workflow that backs up a game's save folder. They set its type to Application, pick an icon, and save it. It appears in the app grid (GNOME) or the start menu (KDE) under its name. Clicking it runs the workflow. Another workflow, set to receive PDF files, also appears in the "Open With" list when the person right-clicks a PDF, and runs on the files opened with it or dropped on its launcher icon.

**Why this priority**: It turns a workflow into something that feels like an app, which is the most familiar way to start a task. It depends on the same mechanism as story 1 and adds the launcher entry.

**Independent Test**: Create an Application that receives "nothing" and contains a Display Notification action. Save. Find it in the app grid or start menu, launch it, and check the notification and the run record. Then create one that receives PDF files and use "Open With" on a PDF.

**Acceptance Scenarios**:

1. **Given** a saved Application named "Back Up Saves", **When** the person opens the app grid or start menu, **Then** "Back Up Saves" is listed with the chosen icon, and launching it starts a run with an empty item list.
2. **Given** an Application that receives PDF files, **When** the person right-clicks a PDF and opens "Open With", **Then** the Application is listed, and choosing it starts a run whose input is that PDF.
3. **Given** the same Application, **When** the person drops PDF files on its launcher where the desktop allows dropping on a launcher (for example a launcher on the KDE desktop or panel), **Then** a run starts with those files as input.
4. **Given** an Application that receives nothing, **When** the person opens "Open With" for any file, **Then** the Application is not listed.
5. **Given** an Application pinned to the dock or panel, **When** the person renames the workflow and saves, **Then** the pinned launcher keeps working and shows the new name.

---

### User Story 4 - Entries follow the workflow: rename, change, delete (Priority: P2)

The person renames a Quick Action, changes the kind it receives, changes an Application into a Quick Action, and later deletes a workflow. The menus and the launcher always match what is saved, with no leftovers.

**Why this priority**: Stale or duplicate menu entries are confusing and can run the wrong thing. This keeps the desktop clean, as the constitution requires for systemd units ("the app manages only what it created").

**Independent Test**: Save a Quick Action, rename it, change its type to Application, then to Manual, then delete it. After each save check the menus and the launcher.

**Acceptance Scenarios**:

1. **Given** a saved Quick Action, **When** the person renames it and saves, **Then** the menu shows only the new name.
2. **Given** a saved Quick Action, **When** the person changes the kind or the file managers and saves, **Then** the entries change to match, and entries for a file manager that was switched off are removed.
3. **Given** a saved Quick Action, **When** the person changes its type to Application and saves, **Then** its menu entries are removed and a launcher entry is created.
4. **Given** a saved Quick Action or Application, **When** the person changes its type to Manual, Scheduled, or Folder Action and saves, **Then** all its menu and launcher entries are removed.
5. **Given** a saved Quick Action or Application, **When** the person deletes the workflow, **Then** all its entries are removed.
6. **Given** an open workflow with unsaved changes, **When** the person starts it from the menu or launcher, **Then** the saved version runs, and entries change only when the person saves.

---

### User Story 5 - An imported workflow does not reach the desktop until reviewed (Priority: P2)

The person imports a Quick Action that a friend shared. It must not appear in any menu or launcher until the person has reviewed it.

**Why this priority**: A desktop entry is a trigger. The constitution (Safe Automation) says importing must not create triggers, and a menu entry with a friendly name is an easy way to trick someone into running a hostile workflow.

**Independent Test**: Import a Quick Action file. Check no menu entry exists. Complete the review from 001. Check the entry now exists.

**Acceptance Scenarios**:

1. **Given** an imported Quick Action or Application that is marked untrusted, **When** it is imported, opened, or saved, **Then** no menu or launcher entry is created.
2. **Given** that workflow, **When** the person completes the review described in 001 and it becomes trusted, **Then** its entries are created as for any saved workflow.
3. **Given** an untrusted workflow, **When** the person looks at its type header, **Then** the header says the entries will be created after the review.

---

### User Story 6 - The desktop stays in sync after outside changes (Priority: P3)

The person removed an entry by hand, restored workflows from a backup, or switched between the KDE and GNOME images of Bazzite. Entries must match the saved workflows again without manual work, and the person must be able to remove every entry the app made, for example before uninstalling.

**Why this priority**: These are rarer cases, but without them entries drift from the workflows over time, and a Flatpak uninstall does not remove files the app wrote in the home folder.

**Independent Test**: Delete a generated entry by hand, add a stray entry with the app's marker for a workflow that no longer exists, start the app, and check both are fixed. Then use "Remove all desktop entries" and check none of the app's entries remain and no other entries were touched.

**Acceptance Scenarios**:

1. **Given** a trusted Quick Action whose entry was deleted by hand, **When** the app starts, **Then** the entry is created again.
2. **Given** an entry made by the app for a workflow that no longer exists, **When** the app starts, **Then** that entry is removed.
3. **Given** entries made by other apps or by the person in the same folders, **When** the app syncs or removes its entries, **Then** those entries are not changed.
4. **Given** the person chooses "Remove all desktop entries" in the app preferences and confirms, **When** it finishes, **Then** every entry the app made is removed, and the person is told that entries come back on the next save or app start unless the workflows are changed to another type or deleted.

### Edge Cases

- **Nautilus cannot filter by kind**: Files shows every script for every selection. The entry therefore always appears in Files, and the kind check happens when the run starts (scenario 1.4). The header says so when Files is selected with a kind other than "files and folders".
- **Mixed selection**: if any selected item does not match the kind, no action runs, and the notification names the kind the Quick Action needs. The workflow does not silently skip items.
- **Remote and virtual locations** (network shares opened through the file manager, Trash, Recent, search results without a local path): only local paths are accepted. Where the file manager can hide the entry for non-local items it does; otherwise the run does not start and a notification explains that only local files are supported.
- **Large selections**: a selection of at least 1,000 items reaches the run complete and in order, as one run.
- **Files deleted or moved between selection and run**: the item still carries the path; the first action that uses it fails or handles it as 001 and 002 describe.
- **Same name for two workflows**: both entries appear. Where the file manager uses the name as a file name (Files scripts), the second one gets a number suffix in the menu, for example "Resize Photos (2)", and the editor shows that menu name in the header.
- **Unusual workflow names**: names with a slash, a leading dot, newlines or other control characters, very long text (over 100 characters), right-to-left text, or emoji still produce a working entry. Control characters are removed, slashes are replaced, a leading dot is removed so the entry is not hidden, and the menu name is cut to 100 characters. The workflow name itself is not changed.
- **Empty name**: a Quick Action or Application cannot be saved with an empty or blank name; the editor asks for a name.
- **A non-app file already uses the entry's name**: the app never overwrites or deletes a file it did not create; it picks another name as for duplicate names.
- **A symbolic link where an entry should go**: the app never writes through or deletes the target of a link it did not create; it reports the problem in the header and creates no entry.
- **Entry folder missing**: the app creates the folder.
- **Entry cannot be written** (disk full, permission denied): the workflow is still saved; the header shows "Not added to <Dolphin / Files / launcher>: <reason>" with a "Try Again" button, and the next save or app start tries again.
- **Hand-edited entry**: the next save or app start writes it again from the saved workflow; manual changes are lost, as with any generated file.
- **Workflow started twice**: while a run of the workflow is active, a second menu or launcher use is refused (001: one run per workflow at a time); it writes a run record with result "skipped" and reason "Already running", and a notification says the workflow is already running.
- **The person logs out or the file manager closes during a run**: closing the file manager does not stop the run. Logging out ends it as any user process ends.
- **App uninstalled with entries left behind**: the entries no longer work. This is a known limit of Flatpak (no uninstall hook) and is why "Remove all desktop entries" exists. The README and the preferences row say to use it before uninstalling.
- **Actions that ask the person** (Ask for Confirmation, Ask for Text): a menu or launcher run has a desktop session, so these dialogs show as in a manual run. A run started with `--no-interaction` follows the shared "If nobody can answer" rule.
- **Gaming Mode**: not relevant to this feature. There is no file manager or launcher to start these workflows from in Gaming Mode.

## Requirements *(mandatory)*

### Functional Requirements

#### Types and headers

- **FR-001**: The new-workflow picker and the type control from 003 MUST offer Quick Action and Application in milestone 3 builds, as the shared decisions say.
- **FR-002**: A Quick Action MUST show a header that reads as one sentence: "Workflow receives [kind] in [Dolphin and Files | Dolphin | Files]", followed by an optional icon choice. The menu name is the workflow name.
- **FR-003**: An Application MUST show a header that reads as one sentence: "Application receives [kind] opened with it or dropped on it", followed by an optional icon choice. The launcher name is the workflow name.
- **FR-004**: The kind choice MUST offer exactly these options. Quick Action offers all except "nothing"; Application offers all.

| Kind label | Items the workflow receives | File types it matches |
|------------|-----------------------------|-----------------------|
| files and folders | `file` | any file or folder |
| files | `file` | any file that is not a folder |
| folders | `file` | folders |
| image files | `file` | image types |
| audio files | `file` | audio types |
| video files | `file` | video types |
| PDF files | `file` | PDF documents |
| text files | `file` | text types |
| nothing | empty list | none (Application only: launch only, not in "Open With") |

- **FR-005**: The items a Quick Action or Application hands to its first action MUST be of item kind `file`, so the shared kind-matching rules of 001 apply (for example a `text` action accepts them as paths).
- **FR-006**: The Quick Action header MUST NOT offer "Output replaces selected text", text input, or a choice of application other than the file managers, and the help text MUST say that Linux desktops have no system-wide menu for selected text.
- **FR-007**: The icon choice MUST offer the app's default icon (used when nothing is chosen), a short list of common themed icons, and an image file the person picks with the file chooser. A picked image MUST be copied into the app's own data so the entry keeps its icon if the original file moves. The header MUST say that Files does not show icons for scripts.
- **FR-008**: When Files is selected and the kind is not "files and folders", the header MUST show the note that the entry appears for every selection in Files and the kind is checked when the run starts.

#### Entries: what is created where

- **FR-010**: For a trusted, saved Quick Action with Dolphin selected, the app MUST create one Dolphin service menu entry in the person's KDE service menu folder (`~/.local/share/kio/servicemenus`), shown only when every selected item matches the kind and is local.
- **FR-011**: For a trusted, saved Quick Action with Files selected, the app MUST create one Files script in the person's Nautilus scripts folder (`~/.local/share/nautilus/scripts`), shown in the Scripts menu under the menu name.
- **FR-012**: For a trusted, saved Application, the app MUST create one launcher entry in the person's applications folder (`~/.local/share/applications`), shown in the app grid or start menu under the workflow name with the chosen icon, and listed in "Open With" for the file types of its kind (none for "nothing").
- **FR-013**: The app MUST create both Dolphin and Files entries regardless of which desktop is running, when both are selected, so switching between the KDE and GNOME images keeps Quick Actions working.
- **FR-014**: Entries MUST be marked executable where the file manager or desktop requires it to show or run them.
- **FR-015**: Every entry MUST start the workflow by its workflow ID through the app's runner (001 command line), never by its name or file path, so renaming the workflow does not break the entry.
- **FR-016**: The identity of a launcher entry (its file name) MUST be derived from the workflow ID and stay the same across renames, so launchers pinned to a dock or panel keep working.
- **FR-017**: Every entry MUST carry a marker that identifies it as made by this app and names the workflow ID. The app MUST only change or remove entries that carry its marker.
- **FR-018**: After creating, changing, or removing a launcher entry, the app MUST make the desktop refresh its list of launchers and "Open With" associations, so changes show without logging out.

#### Entries: lifecycle

- **FR-020**: Entries MUST be created or updated when the workflow is saved, and only then. Editing without saving MUST NOT change any entry.
- **FR-021**: On save, the set of entries MUST match the saved workflow exactly: create missing ones, update changed ones (name, kind, icon, file managers), and remove ones that no longer apply.
- **FR-022**: Changing the type away from Quick Action or Application and saving MUST remove all entries of that workflow. Changing between Quick Action and Application MUST remove the old entries and create the new ones.
- **FR-023**: Deleting a workflow MUST remove all its entries.
- **FR-024**: An untrusted workflow (001) MUST NOT have any entries. Entries MUST be created only after it becomes trusted and is saved.
- **FR-025**: On app start, the app MUST sync entries with the saved workflows: recreate missing entries for trusted Quick Actions and Applications, update outdated ones, and remove marked entries whose workflow is missing, untrusted, or of another type.
- **FR-026**: The preferences MUST offer "Remove all desktop entries", with a confirmation, which removes every marked entry and nothing else.
- **FR-027**: If an entry cannot be written or removed, saving the workflow MUST still succeed, and the header MUST show which entry failed, why in one sentence, and a "Try Again" button.

#### Runs started from the desktop

- **FR-030**: A run started from an entry MUST record one of these trigger names in its run record (001): "Quick Action (Dolphin)", "Quick Action (Files)", "Application".
- **FR-031**: The run record MUST list the items the run received.
- **FR-032**: A Quick Action run MUST check, before the first action, that every item is a local path that matches the kind. If any item fails the check, no action runs, the run record shows the result "failed" with the reason, and a notification explains it.
- **FR-033**: An Application started with no opened or dropped files MUST run with an empty item list. A Quick Action started with no items MUST run no action and fail with the reason "Nothing was selected".
- **FR-034**: Each use of an entry MUST start exactly one run with all selected or opened items, in the order the file manager gives them.
- **FR-035**: A desktop-started run that lasts longer than 3 seconds MUST show a notification "<workflow name> is running" with a Stop button. Stop MUST stop the run with `bazzite-scheduler stop <workflow-id>` (001 FR-071, 004 FR-048). The notification MUST be removed when the run ends.
- **FR-036**: A desktop-started run that fails MUST show a notification with the workflow name, the failed action, a one-sentence reason, and a "Show Details" button that opens the run record in the app.
- **FR-037**: A desktop-started run that succeeds MUST NOT show a notification of its own.
- **FR-038**: Quick Action and Application workflows MUST have a "Show progress window" switch, off by default. When on, a desktop-started run MUST show a small window with the workflow name, the current action, finished and total action counts, and a Stop button; the window closes when the run succeeds and stays open with the error when it fails.
- **FR-039**: Desktop-started runs MUST use the same runner, timeout, and stop behavior as every other run (001); this feature adds no second way to run a workflow.
- **FR-040**: Running a workflow from an entry MUST run the last saved version, even if the editor has unsaved changes.

#### Security

- **FR-050**: Selected and opened file paths MUST reach the runner as separate arguments, after an end-of-options marker, and MUST NOT be joined into a command string, read from a newline-separated list of raw paths, or placed into the entry text. If GNOME Files supplies a selection containing a percent sign, the script may recover it from the encoded local file URIs in `NAUTILUS_SCRIPT_SELECTED_URIS`. Each URI must remain a separate argument. Reject a count mismatch, a non-local URI, or malformed encoding before running any action. A path that contains spaces, quotes, newlines, a dollar sign, a backtick, a semicolon, a percent sign, a backslash, or a leading dash MUST arrive as one unchanged item.
- **FR-051**: The only variable parts in the command of an entry MUST be the workflow ID, checked to be a UUID before it is written, the fixed trigger name of FR-030 (passed with `--trigger`, 001 FR-047), and the file manager's placeholder for the selected files, placed after `--`.
- **FR-052**: The workflow name, icon path, and any other text written into an entry MUST be escaped by the rules of the entry format, and control characters MUST be removed, so a name cannot add lines, keys, or commands to the entry.
- **FR-053**: Where the workflow name becomes part of a file name (Files scripts), the file name MUST be cleaned as the edge cases describe and MUST stay inside the scripts folder.
- **FR-054**: The kind filter written into an entry MUST come only from the fixed list in FR-004, never from free text.
- **FR-055**: The app MUST NOT follow a symbolic link when writing or removing an entry, and MUST NOT write outside the three entry folders named in FR-010 to FR-012 and its own data.

### Flatpak permissions (`finish-args`) added by this feature

| Permission | Why |
|------------|-----|
| `--filesystem=xdg-data/kio/servicemenus:create` | Write, update, and remove the app's Dolphin service menu entries (FR-010). |
| `--filesystem=xdg-data/nautilus/scripts:create` | Write, update, and remove the app's Files scripts (FR-011). |
| `--filesystem=xdg-data/applications:create` | Write, update, and remove the app's launcher entries (FR-012). |

Each permission is limited to one folder. The app needs no permission to read or write anything else in `~/.local/share`. Notifications use the notification portal, which needs no extra permission. Refreshing the desktop's launcher list (FR-018) and handling paths outside the folders the app can reach both use what 001 and 002 already grant (the host bridge and file access); this feature adds no permission for them. These three folders also hold entries of other apps; FR-017 and FR-055 keep the app away from them.

### Key Entities

- **Quick Action settings**: part of a workflow of type Quick Action. Kind (from FR-004), file managers (Dolphin, Files, or both), icon (optional), show progress window (on or off).
- **Application settings**: part of a workflow of type Application. Kind (from FR-004, including "nothing"), icon (optional), show progress window (on or off).
- **Desktop entry**: a file the app writes for a workflow. Has a place (Dolphin service menus, Files scripts, applications), the owning workflow ID, the app's marker, and the shown name. It is derived from the saved workflow and can be rebuilt from it at any time; it is never the source of truth.
- **Trigger name**: the value recorded in a run record for a desktop-started run (FR-030).

### Entry lifecycle

```mermaid
stateDiagram-v2
    [*] --> NoEntries: workflow created or imported
    NoEntries --> NoEntries: saved while untrusted, or type is Manual, Scheduled, Folder Action
    NoEntries --> Installed: saved as Quick Action or Application and trusted
    Installed --> Installed: saved with new name, kind, icon, or file managers (entries rewritten)
    Installed --> Installed: app start finds missing or outdated entries (entries rewritten)
    Installed --> NoEntries: type changed to Manual, Scheduled, Folder Action
    Installed --> NoEntries: "Remove all desktop entries"
    Installed --> [*]: workflow deleted (entries removed)
    NoEntries --> [*]: workflow deleted
```

### Run started from the file manager

```mermaid
sequenceDiagram
    actor P as Person
    participant FM as Dolphin or Files
    participant R as Runner (001)
    participant N as Notifications
    P->>FM: Right-click selection, choose "Resize Photos"
    FM->>R: Start workflow <id>, paths as separate arguments
    R->>R: Check every item is local and matches the kind
    alt check fails
        R->>N: "Resize Photos works only on image files"
    else check passes
        R->>R: Run actions, write run record (trigger: Quick Action (Dolphin) or Quick Action (Files))
        opt longer than 3 seconds
            R->>N: "Resize Photos is running" [Stop]
        end
        alt failed
            R->>N: Failed action and reason [Show Details]
        else succeeded
            R->>N: Remove running notification
        end
    end
```

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After saving a Quick Action, it is in the Dolphin and Files menus the next time the person opens the menu, within 5 seconds, without restarting the file manager or logging out.
- **SC-002**: After saving an Application, it is in the app grid or start menu and, for its kind, in "Open With", within 10 seconds, without logging out, on both the KDE and GNOME images.
- **SC-003**: With a test set of at least 20 hostile file names (spaces, quotes, newlines, `$( )`, backticks, `;`, `%`, `\`, leading `-` and `--`, non-Latin text, emoji), 100% of names arrive unchanged as items and no command or option is run from any name, in both file managers and through "Open With".
- **SC-004**: After any sequence of rename, kind change, type change, and delete, followed by a save, 0 stale or duplicate entries of the app remain.
- **SC-005**: 0 entries exist for an imported workflow before it is reviewed.
- **SC-006**: A failed desktop-started run shows its failure notification within 2 seconds of the failure, in 100% of failures.
- **SC-007**: A selection of 1,000 files reaches one run with all 1,000 items.
- **SC-008**: A person who knows the editor can turn an existing workflow into a Quick Action and run it from Dolphin or Files in under 1 minute.
- **SC-009**: "Remove all desktop entries" leaves 0 entries of the app and changes 0 entries of other apps.
- **SC-010**: Stories 1 to 6 pass on the Bazzite test machine (`AGENTS.md`) on both the KDE and GNOME images.

## Assumptions

- The file managers are those shipped by Bazzite: Dolphin on the KDE image and Files (Nautilus) on the GNOME image. Other file managers are out of scope.
- Dolphin reads user service menus from `~/.local/share/kio/servicemenus` (Plasma 6) and can filter them by file type and by local files. Where it puts the entry (top level or the "Actions" submenu) follows Dolphin's default; the app does not change it.
- Files shows user scripts from `~/.local/share/nautilus/scripts` in its Scripts menu for every selection, cannot filter by type, and does not show icons for scripts. This is why the kind check also runs when the run starts (FR-032).
- Not every desktop supports dropping files on a launcher (the GNOME dash may not). "Open With" works on both and is the dependable way to hand files to an Application; dropping is supported where the desktop offers it.
- Desktop-started runs have a desktop session, so notifications and dialogs work. Notification buttons (Stop, Show Details) work while the app is not open, by starting the app as needed.
- A Quick Action and an Application have one kind each, chosen from FR-004. Several kinds per workflow and custom file types are not offered until someone needs them.
- Success is silent (FR-037), like Automator. A person who wants a message adds a notification action.
- Selected files are reachable through the shared file access (`specs/README.md`, Permissions: `--filesystem=home`, `--filesystem=/run/media`, `--filesystem=/var/mnt`); an item elsewhere fails at the first action that uses it (001, 002). This spec requires only that the workflow receives the real paths.
- A workflow file changed by hand outside the app is trusted as it is saved; detecting outside edits is the job of 001's trust rules, not of this feature.
- Entries left behind after the Flatpak is uninstalled cannot be removed automatically, because Flatpak has no uninstall hook.

## Dependencies

- **001 workflow-core**: workflow model and type field, trust state and review of imported workflows, runner and its command line (start by workflow ID, stop, timeout, `--no-interaction`), run records with trigger and item list, host bridge.
- **003 workflow-editor**: type picker, the header area where these type headers are shown, the preferences window, opening a run record from a notification.
- Shared decisions in `specs/README.md`: file access (`--filesystem=home`, `/run/media`, `/var/mnt`, first decided in 002), which decides which selected paths actions can reach. This is not a build dependency on 002.

## Out of Scope

- Text input, "Output replaces selected text", and a system-wide services menu for selected text (none exists on Linux desktops).
- Quick Actions for apps other than Dolphin and Files, and for other file managers.
- Gaming Mode.
- Global keyboard shortcuts for workflows.
- Menu colours, submenu placement choices, and per-entry ordering.
