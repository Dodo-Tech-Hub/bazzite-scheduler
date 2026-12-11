# Feature Specification: Folder Actions

**Feature Branch**: `005-folder-actions`

**Created**: 2026-12-04

**Status**: In progress

**Input**: User description: "The Folder Action workflow type, like Automator's: the workflow receives the files and folders added to a chosen folder. Cover choosing the folder, which events count, reliable detection with systemd path units that do not report which file changed, files still being written, batching, temporary and partial download files, subfolders, loops when the workflow writes into the watched folder, folders that are deleted or unmounted, runs while the app is closed and after reboot, files added while the machine was off, enable and pause, delete cleanup, untrusted imports, and Flatpak permissions for folders outside home. Reuse the Scheduled type mechanics from 004 where they fit."

Milestone 2. Depends on 001 workflow-core (runner, run records, headless command line, host bridge), 003 workflow-editor (window, type header area), and 004 scheduled-workflows (systemd user units, enable and pause switch, Repair, run history, failure notifications). Vocabulary and shared decisions: `specs/README.md`. Research: `docs/research/automator.md` sections 4.3, 6, 8.2, 8.5.

## Overview

A Folder Action is a workflow whose trigger is a folder. When files or folders are added to that folder, the workflow runs once and receives the added items as a list of `file` items. It keeps working when the app is closed and after a reboot, like a Scheduled workflow.

The folder is watched by a systemd user path unit that the app creates. A path unit only says "something in this folder changed", not what. So the runner keeps, per workflow, a remembered list of the names it has already seen in the folder, and on each check it compares the folder's current contents with that list. The rules below describe what the user sees as a result.

```mermaid
flowchart TD
    A[Folder changes, or user session starts] --> B[Path unit starts the runner]
    B --> C{Folder available?}
    C -- no --> X[Show 'Folder not available'. No run. Remembered list unchanged.]
    C -- yes --> D[Wait for the settle time]
    D --> E[List top-level names in the folder]
    E --> F[New = names not in remembered list, minus ignored names]
    F --> G{Any new items?}
    G -- no --> Z[Forget names that are gone. Stop.]
    G -- yes --> H[Wait until each new item stops changing]
    H --> I[Run the workflow once with all ready items]
    I --> J[Add the run's input items to the remembered list]
    J --> E
```

## Clarifications

### Session 2026-12-04

- Q: On resume after a pause, are items added while paused processed (FR-020)? → A: No, they are skipped. On resume the current folder contents are remembered as seen, like a fresh enable. The user can run the workflow manually on the folder if needed.
- Q: How are folders outside home reached (FR-029)? → A: With static read-write permissions `--filesystem=/run/media` and `--filesystem=/var/mnt`, in addition to `--filesystem=home` (shared with 002). Portal grants stay only for picking paths in the editor.
- Q: (Consistency with 001) What happens when the folder trigger fires while another run of the workflow is active (for example a manual run)? → A: 001 allows one run per workflow at a time: the start is refused and recorded as skipped with reason "Already running". The new items are not remembered, so the next check processes them.
- Q: (Consistency with 001) How does the runner know it was started by the folder trigger? → A: The service unit passes `--trigger "Folder change"` (001 FR-047, FR-073).
- Q: (Owner decision at plan reconciliation) What counts as "triggered" for the loop guard (FR-016)? → A: A run with new items was started. A check that finds nothing new (a file changed or deleted, a hidden file added) does not count.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Process files added to a folder (Priority: P1)

A user creates a new workflow, picks the Folder Action type, and chooses a folder (for example `~/Downloads`) in the header above the first card: "Folder Action receives files and folders added to [folder]". They add actions (for example "Move Files" to `~/Pictures/Screenshots` for images), enable the workflow, and close the app. Later, each time files land in the folder, the workflow runs with those files as input.

**Why this priority**: This is the whole feature. Without it there is no Folder Action.

**Independent Test**: Create a Folder Action on an empty test folder with one action that writes the input paths to a text file, enable it, close the app, copy three files into the folder, and check that one run record exists with those three paths as input.

**Acceptance Scenarios**:

1. **Given** the new-workflow picker in a milestone 2 build, **When** the user picks Folder Action, **Then** the editor shows the header "Folder Action receives files and folders added to [Choose folder]" above the first card and the workflow cannot be enabled until a folder is chosen.
2. **Given** an enabled Folder Action on folder F and the app closed, **When** the user copies `a.jpg` into F, **Then** the workflow runs once with the single `file` item `F/a.jpg`, and a run record with trigger "Folder change" is written.
3. **Given** an enabled Folder Action on F that already contains `old.txt` from before it was enabled, **When** the user adds `new.txt`, **Then** the run receives only `F/new.txt`.
4. **Given** an enabled Folder Action, **When** the user modifies the content of an item already in the folder, or deletes an item, **Then** no run starts.
5. **Given** an enabled Folder Action, **When** the user moves a file into F from another folder, **Then** it counts as added and the workflow runs with it.
6. **Given** an enabled Folder Action, **When** the user renames `report.txt` to `report-final.txt` inside F, **Then** it counts as added and the workflow runs with `F/report-final.txt`.

---

### User Story 2 - Large and slow arrivals are handled as one batch, only when complete (Priority: P1)

A user downloads a large file with a browser, or copies 200 photos from a camera card into the watched folder. The workflow must not run on a half-written file or on the browser's temporary download file, and should not start 200 separate runs.

**Why this priority**: Running on incomplete or temporary files corrupts results and is the most common way folder watchers fail in practice.

**Independent Test**: Write a 1 GB file into the watched folder slowly (for example 10 MB per second) and check that the run starts only after the write ends and receives the complete file. Copy 200 small files at once and count runs.

**Acceptance Scenarios**:

1. **Given** a file is being written into F, **When** its size or modification time is still changing, **Then** it is not given to the workflow; it is given only after it has been unchanged for the settle time (default 5 seconds).
2. **Given** a browser downloads `movie.mkv` as `movie.mkv.part` (or `.crdownload`) and renames it when done, **When** the download is in progress, **Then** no run starts; **When** the rename happens, **Then** one run starts with `F/movie.mkv`.
3. **Given** 200 files are copied into F in one operation, **When** the copy finishes, **Then** they are passed to the workflow in one run as one list (or in a small number of consecutive runs if the copy pauses longer than the settle time), and no file is passed twice.
4. **Given** a run is in progress, **When** more files arrive, **Then** they are not lost; a follow-up run processes them right after the current run ends.
5. **Given** "Include hidden and temporary files" is off (the default), **When** `.hidden-file` or `notes.txt~` is added, **Then** it is ignored; **When** the option is on, **Then** it is treated like any other item.

---

### User Story 3 - Works when the app is closed, after reboot, and after the machine was off (Priority: P1)

A user enables a Folder Action and reboots. Files that another device synced into the folder while the machine was off must be processed once at next login. Files already processed before must not be processed again.

**Why this priority**: The constitution requires triggers to run when the app is closed and after a reboot (Runs When Closed).

**Independent Test**: Enable a Folder Action, log out, add two files to the folder from another account or over SSH, log in without opening the app, and check that exactly one run processed exactly those two files.

**Acceptance Scenarios**:

1. **Given** an enabled Folder Action and the app never opened since login, **When** a file is added, **Then** the workflow runs.
2. **Given** files were added to F while the machine was off or the user was logged out, **When** the user session starts, **Then** the folder is checked once and those files are processed in one run, once.
3. **Given** files that were already processed before the reboot, **When** the user session starts, **Then** they are not processed again.

---

### User Story 4 - Pause, resume, change folder, delete (Priority: P2)

A user pauses a Folder Action for a while, resumes it, points it at another folder, or deletes it. Each action has a clear and predictable effect on which files get processed, and deletion leaves nothing behind.

**Why this priority**: Users need control over an automation that touches their files; surprises here move or delete files the user did not expect.

**Independent Test**: Pause, add a file, resume, and check the rule in FR-020 holds. Delete the workflow and check that no unit file with the workflow's ID remains and that adding a file starts no run.

**Acceptance Scenarios**:

1. **Given** an enabled Folder Action, **When** the user turns the switch off (pause), **Then** adding files to F starts no run.
2. **Given** a paused Folder Action and files added to F while paused, **When** the user turns the switch on again, **Then** the files added while paused are remembered without a run (FR-020), and only items added after resuming are processed.
3. **Given** an enabled Folder Action on F, **When** the user changes the folder to G and saves, **Then** F is no longer watched, items already in G are not processed, and only items added to G from then on are processed.
4. **Given** a Folder Action, **When** the user deletes the workflow, **Then** its path unit and service unit are stopped and removed, its remembered list is deleted, and its run records are handled as in 004.

---

### User Story 5 - The workflow writes into its own folder without looping (Priority: P2)

A user builds a "Rename Files: add date prefix" action on the watched folder itself, or a script that creates a thumbnail next to each new image. The workflow's own output must not trigger it again and again.

**Why this priority**: An endless loop fills the disk, the run history, and the CPU, and can only be stopped by someone who knows systemd.

**Independent Test**: Build a Folder Action whose only action renames each input item in place, add one file, and check there is one run and the renamed file is not processed again. Build one with a shell script that creates a new randomly named file in F on every run, add one file, and check that the loop guard pauses the workflow and notifies the user.

**Acceptance Scenarios**:

1. **Given** a Folder Action whose actions output items located in F (renamed, converted, or created there), **When** the run ends, **Then** those output items are added to the remembered list and start no new run.
2. **Given** a Folder Action that creates files in F in a way the runner cannot see (for example inside a shell script), **When** it is triggered more than 10 times within 1 minute, **Then** the app pauses it, shows "Paused: it kept triggering itself" on the workflow, and sends one failure notification, using the 004 failure notification.
3. **Given** a Folder Action whose actions move the input items out of F, **When** the run ends, **Then** no new run starts.

---

### User Story 6 - Removable drives and missing folders (Priority: P2)

A Steam Deck user watches a folder on the microSD card, or a desktop user watches a folder on a USB drive. The card is removed, used in another device, and put back. Or the watched folder is deleted.

**Why this priority**: Handhelds rely on SD cards. Wrong handling here either loses files or reprocesses the whole card as "new".

**Independent Test**: Watch a folder on a USB drive, process two files, unmount the drive, add one file to the folder from another machine, remount, and check that exactly the one new file is processed and nothing ran while the drive was away.

**Acceptance Scenarios**:

1. **Given** an enabled Folder Action whose folder is missing (deleted or drive not mounted), **When** the folder is checked, **Then** no run starts, the remembered list is unchanged, and the workflow shows "Folder not available" in the app with the folder path.
2. **Given** a folder on a removable drive and the drive not mounted, **When** an empty mount-point folder exists at that path, **Then** it counts as "Folder not available", not as an empty folder.
3. **Given** the folder becomes available again, **When** it is checked, **Then** the watch resumes without user action, and items present that are not in the remembered list are processed once as added.
4. **Given** the folder is outside the home folder, **When** the user chooses it, **Then** the app can watch it and the workflow's actions can read the items, using only the permissions listed in this spec.

---

### User Story 7 - Imported Folder Actions stay off until reviewed (Priority: P2)

A user imports a Folder Action shared by a friend. It must not start watching any folder until the user has reviewed it.

**Why this priority**: Safe Automation: an imported workflow is untrusted and a Folder Action runs unattended on files.

**Independent Test**: Import a Folder Action file, add files to the folder named in it, and check no unit exists and no run starts until the user reviews and enables it.

**Acceptance Scenarios**:

1. **Given** an imported Folder Action, **When** it is imported, **Then** it is marked untrusted, its switch is off, and no units are created.
2. **Given** an untrusted Folder Action, **When** the user tries to enable it, **Then** the app first shows the review (per 001 and 003) including the watched folder path, and enables it only after the user confirms.
3. **Given** an imported Folder Action whose folder does not exist on this machine, **When** the user opens it, **Then** the header shows the path with "Folder not found" and asks the user to choose a folder before enabling.

---

### Edge Cases

- **Item renamed inside the folder**: counts as added under its new name (FR-005). This is what makes "download as `.part`, rename when done" work.
- **Item deleted and later re-added with the same name**: counts as added again, because deleted names are forgotten at the next check.
- **Item replaced with a new item of the same name between two checks** (for example overwritten by a copy): not detected, because the name is already remembered. Documented limitation; it matches "modified does not count".
- **Item added and removed before the settle time ends**: no run.
- **Item that keeps changing for more than 10 minutes** (for example a log file still being written): left out of the run, not remembered, and checked again at the next folder change.
- **Folder added to the watched folder**: one `file` item for the folder itself. Its contents are not separate items. It is ready when nothing inside it has changed for the settle time.
- **Changes inside existing subfolders**: ignored (subfolders are not watched).
- **Symbolic link added**: one `file` item with the link's own path; the link is not followed for readiness checks.
- **Two Folder Actions on the same folder**: allowed. Each has its own remembered list and each runs with the same new items.
- **Two Folder Actions that write into each other's folders**: the loop guard (FR-016) stops whichever keeps triggering.
- **Run fails**: the input items are still remembered and are not retried automatically, so a broken workflow does not rerun forever. The failure is notified as in 004. The run record lists the items, so the user can rerun them by hand.
- **Run stopped by the user or by the timeout**: same as a failure: items remembered, not retried.
- **Watched folder is the app's own data folder or a folder the app writes run records to**: the app refuses that choice with a short message.
- **Folder contains tens of thousands of items**: the remembered list and each check scale to at least 50,000 top-level names (SC-006).
- **Too many folder changes too fast for systemd**: if systemd stops the path unit (its trigger limit), the workflow shows the "needs Repair" state from 004 and Repair restarts it.
- **Folder chosen through the file chooser portal resolves to a sandbox document path**: the app stores and watches the real host path, and shows that path in the header.
- **Another run of the workflow is active when the folder changes** (for example a manual run from the editor): the start is refused and recorded as skipped with reason "Already running" (001). The new items are not remembered, so they are processed at the next check (next folder change or session start).
- **Gaming Mode**: runs fire as in Desktop Mode; actions that need a person follow the shared "If nobody can answer" rule.

## Requirements *(mandatory)*

### Functional Requirements

#### Type and folder choice

- **FR-001**: The new-workflow picker MUST offer the Folder Action type from milestone 2 builds on.
- **FR-002**: A Folder Action MUST show a header above the first card that reads "Folder Action receives files and folders added to [folder]", where [folder] is a button showing the chosen folder's name (full path in its tooltip and accessible name) that opens the folder chooser. The header is keyboard reachable and has an accessible name.
- **FR-003**: Users MUST choose exactly one folder per Folder Action. A Folder Action without a valid folder MUST NOT be enabled, and the editor MUST say why in place.
- **FR-004**: The app MUST refuse as watched folder the app's own data, state, and config folders and the systemd user unit folder, and say why.

#### What counts as added

- **FR-005**: An item counts as added when a top-level name appears in the folder that is not in the workflow's remembered list. This covers, as the user sees it:

| Event in the watched folder | Counts as added? |
|-----------------------------|------------------|
| File or folder created, copied, downloaded, or synced in | Yes |
| File or folder moved in from elsewhere | Yes |
| Item renamed inside the folder | Yes, under the new name |
| Content of an existing item modified | No |
| Item deleted or moved out | No |
| Change inside a subfolder | No |
| Name ignored by the temporary-file rule (FR-010) | No, unless the option is on |

- **FR-006**: Items already in the folder when the Folder Action is first enabled, or when its folder is changed, MUST be remembered without being processed.
- **FR-007**: At every check, names that are no longer in the folder MUST be removed from the remembered list, so an item that is re-added later counts as added again. This MUST NOT happen when the folder is not available (FR-022).

#### Readiness and batching

- **FR-008**: After a folder change, the runner MUST wait the settle time and then pass an item to the workflow only after its size and modification time (for a folder: of everything inside it) have been unchanged for the settle time. The settle time defaults to 5 seconds and is settable per workflow from 1 to 300 seconds.
- **FR-009**: Items still changing after 10 minutes MUST be left out of the run, MUST NOT be remembered, and MUST be checked again at the next folder change or session start.
- **FR-010**: By default the runner MUST ignore hidden items (name starts with `.`) and temporary or partial download names: ending in `.part`, `.partial`, `.crdownload`, `.download`, `.tmp`, `.!qB`, or `~`. A per-workflow option "Include hidden and temporary files" (off by default) MUST turn this rule off.
- **FR-011**: All items that are ready at one check MUST be passed to the workflow in one run, as one list of `file` items with absolute paths, sorted by name.
- **FR-012**: Runs of the same Folder Action MUST NOT overlap. After a triggered run ends, the runner MUST check the folder again and start a follow-up run if new ready items exist, so items that arrived during a run are not lost.
- **FR-013**: Subfolders MUST NOT be watched. A folder added to the watched folder is one item.

#### Remembered list and loops

- **FR-014**: After each triggered run, whatever its result, its input items MUST be added to the remembered list. Failed or stopped runs MUST NOT be retried automatically.
- **FR-015**: After each triggered run, items output by any action of the run that are located directly in the watched folder MUST be added to the remembered list, so they do not start a new run.
- **FR-016**: Loop guard: if a Folder Action is triggered more than 10 times within 1 minute ("triggered" means a run with new items was started by the folder trigger; checks that find nothing new do not count), the app MUST pause it, show "Paused: it kept triggering itself" on the workflow, write this in its run history, and send one failure notification. It stays paused until the user turns it on again.
- **FR-017**: Manual runs (the editor's Run button, or the command line without the folder trigger) MUST NOT read or change the remembered list. From the editor they run with an empty list of items unless input is given as defined in 001.

#### Running in the background

- **FR-018**: An enabled Folder Action MUST be watched by a systemd user path unit and service unit created by the app, named with the app prefix and the workflow ID like the 004 units, that start the headless runner (`bazzite-scheduler run <workflow-id> --trigger "Folder change"`, 001). It MUST keep working when the app is closed, after logout and login, and after reboot.
- **FR-019**: At each start of the user session, every enabled Folder Action MUST be checked once, so items added while the machine was off or the user was logged out are processed once (US3).
- **FR-020**: Pausing (switch off) MUST stop and disable the units but keep the remembered list. On resume, items added while paused MUST be skipped: the folder's current contents are remembered without a run, as on a fresh enable (FR-006). The user can run the workflow manually on the folder if needed.
- **FR-021**: Each triggered run MUST write a run record with trigger "Folder change" and the list of input items. Failure notifications, run history, the "needs Repair" state, and the Repair action MUST work as in 004.

#### Folder availability

- **FR-022**: When the watched folder is missing, or it is on a removable drive that is not mounted (even if an empty mount-point folder exists at the path), the folder is "not available": no run starts, the remembered list is not changed, and the app shows "Folder not available" and the path on the workflow. No notification is sent, because removing a drive is normal.
- **FR-023**: When the folder becomes available again, watching MUST resume without user action, and the next check MUST follow FR-005 (items not in the remembered list are processed once).

#### Lifecycle and trust

- **FR-024**: Changing the folder or the "Include hidden and temporary files" option MUST reset the remembered list to the folder's current contents (no run for items already there).
- **FR-025**: Deleting a Folder Action, or changing its type to another type, MUST stop and remove its units and delete its remembered list. Run records follow 004.
- **FR-026**: Importing a Folder Action MUST NOT create units or watch anything. It MUST stay off and untrusted until the user reviews it; the review MUST show the watched folder path. If the folder does not exist on this machine, the user MUST choose one before enabling.
- **FR-027**: All user-facing text added by this feature MUST use plain words; no systemd terms appear in the UI except inside the Repair details defined by 004.

#### Permissions

- **FR-028**: This feature adds no Flatpak permission for folders inside the home folder; it relies on `--filesystem=xdg-config/systemd/user:create` (shared with 004) and the home access decided in 002.
- **FR-029**: For folders outside the home folder (removable drives under `/run/media`, other disks under `/var/mnt`, which `/mnt` points to on Bazzite, the Steam Deck microSD card), the app MUST be able to read the folder in the runner and pass host paths to actions. It uses the static read-write permissions `--filesystem=/run/media` and `--filesystem=/var/mnt` (shared with 002 FR-023). Portal grants are used only to pick the folder in the editor; the real host path is stored.

### Folder Action states

```mermaid
stateDiagram-v2
    [*] --> NeedsFolder: created or imported without a valid folder
    [*] --> Untrusted: imported
    Untrusted --> Paused: user reviews and confirms
    NeedsFolder --> Paused: user chooses a folder
    Paused --> Watching: switch on
    Watching --> Paused: switch off
    Watching --> FolderNotAvailable: folder missing or drive unmounted
    FolderNotAvailable --> Watching: folder back
    Watching --> LoopPaused: more than 10 triggers in 1 minute
    LoopPaused --> Watching: user switches on
    Watching --> NeedsRepair: units missing or stopped by systemd
    NeedsRepair --> Watching: Repair
```

### Key Entities

- **Folder Action settings** (part of the workflow file from 001): watched folder (host path), settle time in seconds, "Include hidden and temporary files" flag. Enabled or paused state is shared with 004.
- **Remembered list**: per workflow, the set of top-level names seen in the watched folder, plus the identity of the drive the folder was on (to tell an unmounted drive from an empty folder). Stored in the app's state folder next to run records, not in the workflow file, so exported workflows do not carry it. Deleted with the workflow.
- **Folder units**: one path unit and one service unit per enabled Folder Action, named with the app prefix and the workflow ID.
- **Run record** (from 001): trigger "Folder change", input items listed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can create, configure, and enable a Folder Action on an existing folder in under 1 minute on first try, without reading documentation.
- **SC-002**: With the default settle time, a run starts within 15 seconds after a file finishes arriving, with the app closed.
- **SC-003**: In a test of 1,000 items added in mixed ways (copy, move, rename, browser download, 200-file batches, across 3 reboots and 2 drive unmounts), every item is processed exactly once and no item is processed while incomplete.
- **SC-004**: A 200-file copy into the folder results in at most 3 runs.
- **SC-005**: A workflow that creates one untracked file in its own folder on every run is stopped by the loop guard after at most 11 runs, and the user is notified.
- **SC-006**: A check of a folder with 50,000 items completes in under 5 seconds on the Steam Deck.
- **SC-007**: After deleting a Folder Action, no unit, remembered list, or watch for it remains, and adding files to its old folder starts no run.

## Assumptions

- 004 defines the enable and pause switch, unit naming, the "needs Repair" state and Repair action, run history view, and failure notifications; this spec reuses them and only adds the folder-specific parts. If 004 differs, 005 follows 004.
- 001 defines the runner, the run record, untrusted import review, and how input items are given to a manual or command-line run.
- Home folder access is `--filesystem=home` and drives outside home use `--filesystem=/run/media` and `--filesystem=/var/mnt` (002, `specs/README.md` Permissions); 005 adds no permission of its own.
- Renamed items count as added (decided here) because partial downloads finish with a rename.
- Watching subfolders recursively is out of scope for this feature; a later spec may add it.
- A failed run is not retried automatically; the user reruns by hand from the run record. Automatic retry is out of scope.
- An item replaced by another of the same name between two checks is not detected. This is accepted because "modified" does not count.
- Running the workflow once per item instead of once per batch is out of scope; actions already process each item of the list.
- The settle time default (5 s), the 10-minute limit for still-changing items, and the loop guard limit (10 triggers in 1 minute) are starting values to tune on the Bazzite test machine.
- The temporary-name list in FR-010 covers Firefox, Chromium-based browsers, generic `.tmp`, qBittorrent, and editor backups; it is not user-editable in this feature.
- The editor runs in Desktop Mode; triggered runs also fire in Gaming Mode.
