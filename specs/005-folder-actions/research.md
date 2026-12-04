# Research: Folder Actions (005)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. It follows `specs/001-workflow-core/research.md` (R1 to R18) and `specs/004-scheduled-workflows/research.md` (S1 to S17) and builds on 004's proposed changes to 001 (trigger hooks in `start_run`, workflow schema v2, `sync`, notifications) as if applied. Needed additions to 001 and 004 are listed in `plan.md`.

Facts marked **[probed]** were checked read-only on 2026-12-04 on the Bazzite test machine (`ssh dodolab@dodolab`): systemd 262 (262.1-1.fc45), GNOME image, `man systemd.path` of systemd 262, user manager defaults `DefaultStartLimitIntervalUSec=10s` and `DefaultStartLimitBurst=5`, user `paths.target` active and wanted by `basic.target`, `/mnt -> var/mnt`, `/var/mnt` empty and on the `/var` file system (same `st_dev` as `/var`), `/run/media` holds only the symlink `media-automount -> /run/media/system` (not present yet), `/var/home` is its own btrfs mount, `ublue-os-media-automount.service` mounts internal labelled non-fstab disks with `systemd-mount` at boot and skips hotplug (removable) devices, which udisks mounts under `/run/media/<user>/<label>`. No unit was created. Facts marked **[verify]** need a check with real units (quickstart part B1).

## F1. Path unit condition: `PathChanged=`

From `man systemd.path` (systemd 262) **[probed]**:

| Condition | Fires when | At path unit start | After the triggered service ends |
|-----------|-----------|--------------------|----------------------------------|
| `PathExists=`, `PathExistsGlob=` | the path exists | fires at once if true | checked again, fires again if still true |
| `DirectoryNotEmpty=` | the folder has at least one entry | fires at once if not empty | checked again, fires again if still not empty |
| `PathChanged=` | a file in the folder was created, deleted, moved in or out, had attributes changed, or was closed after writing | does not fire ("Something similar does not apply to PathChanged= and PathModified=") | does not fire for changes made while the service ran (the watch is re-armed, not replayed) **[verify]** |
| `PathModified=` | as `PathChanged=`, plus every single write | does not fire | as `PathChanged=` |

The man page also says: "files whose name starts with a dot (i.e. hidden files) are generally ignored when monitoring these paths" **[probed]**, and a start-rate-limit hit on the service is propagated to the path unit, which fails and stops watching **[probed]**.

- **Decision**: one `PathChanged=<folder>` per Folder Action.
- **Rationale**: it fires on every way an item is added (create, copy, move in, rename, download finished) and fires only once per closed file, not per write. Changes made while the runner is active are not replayed, so the runner itself checks again before it exits (F6); systemd's "check again after the service ends" only helps the level-style conditions.
- **Rejected**: `DirectoryNotEmpty=` fires again after every run while the folder has any item, so a folder like `~/Downloads` would restart the runner in a busy loop until the start limit fails the unit. `PathModified=` starts the runner on every write of a large copy, for no gain, because the runner waits for writes to end anyway (F4). `PathExistsGlob=` cannot express "something new".
- **Accepted effects**: modifying an existing file or deleting one also starts the runner, which finds nothing new and ends quietly (spec FR-005: modified and deleted do not count). A hidden item added alone starts nothing until the next other change or session start; with "Include hidden and temporary files" on it is still processed then. This limitation goes into the user help.

## F2. Unit set and the first check after login

- **Decision**: per enabled Folder Action, two files in `~/.config/systemd/user/`, named and marked exactly like 004 (S1):
  - `bazzite-scheduler-<id>.path`: `PathChanged=<folder>`, `[Install] WantedBy=paths.target`.
  - `bazzite-scheduler-<id>.service`: the 004 service with `--trigger "Folder change"`, plus `[Install] WantedBy=default.target`.
  - Templates: [contracts/units.md](contracts/units.md).
- **How the first check after boot or login happens (FR-019)**: `PathChanged=` never fires when the path unit starts (F1), so the service is also enabled with `WantedBy=default.target`, the same mechanism as 004's At login kind (S6). When the user manager starts, the service runs once and the runner compares the folder with the remembered list, so items added while the machine was off are processed once. With `Type=exec` this does not hold up `default.target` (004 S3).
- **Enable commands**: `enable --now <path>` and `enable <service>` (no `--now`, so turning on does not start a check; the remembered list is already reset by `sync`, F9).
- **Rationale**: no new mechanism; 004's naming, marker, ownership, atomic write, and `sync` cover a third suffix.
- **Rejected**: `PathExists=<folder>` as a second condition to get a start-time trigger (fires again after every run, same busy loop as `DirectoryNotEmpty=`); a separate login timer (a third unit for what `WantedBy=default.target` does).

## F3. Remembered list and the diff

- **Decision**: per workflow a state file `$XDG_STATE_HOME/bazzite-scheduler/folders/<workflow-id>.json` ([contracts/folder-state.schema.json](contracts/folder-state.schema.json)) with the folder path and option it belongs to, the mount point (F7), the sorted list of remembered top-level names, and the recent run times for the loop guard (F8). A check is:
  1. `names_now = {entry.name for entry in os.scandir(folder)}`.
  2. `remembered &= names_now` (FR-007; only when the folder is available).
  3. `new = names_now - remembered - ignored(names_now)` (FR-005, FR-010).
- **Rename detection**: none beyond the name diff. A rename inside the folder makes a new name (counts as added, FR-005) and the old name is forgotten at the next check. Tracking inodes would only be needed to treat a rename as "not added", which the spec does not want.
- **Non-UTF-8 names**: `os.scandir` with a `str` path gives surrogate-escaped names; `json` writes them as `\udcXX` escapes and reads them back unchanged, so the list round-trips. **[verify]** such a name as a `file` item through the host bridge.
- **Scale (SC-006)**: 50,000 names is about 1 to 2 MB of JSON; scan, load, and set difference are each well under a second in CPython. Signatures (F4) are read only for new names, never for the whole folder.
- **Rejected**: storing the list in the workflow file (exported files would carry it, spec Key Entities); a SQLite database (one more format for a set of strings); storing `(name, inode)` pairs (see rename detection).

## F4. Settle time, readiness, and the 10 minute limit

- **Decision**: the wait happens inside the folder trigger's `before_start` hook (004's hook point, 001 change), in the runner process the path unit started, before the workflow lock. It is one poll loop with a 1 second tick:
  1. Check availability (F7); if not available, keep polling until the settle time has passed since the start, then end quietly (covers a drive that appears a moment before it is mounted).
  2. Re-read the workflow file; if it was deleted, paused, changed type, or changed folder or option, end quietly (covers pause, delete, and edits while the runner waits; no signal handling needed).
  3. List the folder and compute `new` (F3), minus the names given up earlier in this process.
  4. For each new name, read its signature: `(size, mtime_ns)` from `os.lstat` for a file or symlink (links are not followed); for a folder, `(entry count, total size, newest mtime_ns)` over a walk with `os.scandir` that does not follow links. Record the time the signature last changed.
  5. An item is ready when its signature has not changed for the settle time; it is given up when it is still not ready 10 minutes after it was first seen (FR-009). A name that disappears is dropped.
  6. The batch closes when at least one item is ready and no new name has appeared for the settle time; the hook returns `RunWith(ready items sorted by name)`. Items still changing stay for the follow-up check (F6).
  7. When nothing is left to wait for (no new names, or all given up), end quietly.
- **Given-up items** are kept only in memory for the rest of this runner process, so the follow-up loop does not wait on them again; they are not remembered and are checked again at the next start (FR-009).
- **Timing (SC-002)**: a file that finishes at time T is ready at T + settle, seen within 1 s, and the run starts about 1 s later: about 7 s with the default 5 s, inside the 15 s goal.
- **Rationale**: one loop handles settle, readiness, batching, and give-up with no extra unit. While the runner waits, the service is active, so the path unit does not start another runner (systemd starts a service at most once), and arrivals during the wait join the batch.
- **Rejected**: a timer unit to re-check later (a third unit and a second state machine for what a loop in an already-running process does); `inotify` inside the runner (not in the standard library and not needed with a 1 s poll of only the new names); a fixed sleep then one scan (a 200-file copy longer than the settle time would split into many runs).
- **Ponytail**: a folder added as an item is walked once per tick; a huge new folder tree costs a full walk every second until it settles. Upgrade to a walk every settle interval if a test shows CPU load.

## F5. Ignored names

- **Decision**: unless "Include hidden and temporary files" is on, a name is ignored when it starts with `.` or ends with `.part`, `.partial`, `.crdownload`, `.download`, `.tmp`, `.!qB`, or `~` (FR-010). Matching is case-sensitive and exactly this list, as a tuple constant in `triggers/folder.py`. Ignored names are never remembered, so turning the option on later treats them through the reset rule (FR-024).
- **Rationale**: the spec fixes the list and says it is not user-editable. `str.startswith` and `str.endswith` with a tuple are one line each.

## F6. Batching, follow-up runs, and one run at a time

- **Decision**: each Folder Action has at most one runner process at a time, because systemd does not start the service again while it is active. After a run, the hook's `after_run` adds the run's input items and its in-folder output items to the remembered list (FR-014, FR-015) and asks for another round; the CLI then calls `start_run` again with the same hooks, which runs `before_start` again (F4). The loop ends when `before_start` ends quietly. Each round is its own run with its own run record.
- **Output items (FR-015)**: the hooks object receives the runner events (001 change: hooks also act as an observer) and collects the values of every `ActionFinished.output` of kind `file` whose parent folder is the watched folder.
- **Already running**: when the lock is held by another run (a manual run from the editor), 001 writes the skipped record; `after_run` then remembers nothing and asks for no further round (spec Clarifications), so the items are processed at the next change or session start.
- **Gap**: between the last check and the moment systemd re-arms the watch after the service ends, an arrival is not seen until the next folder change or session start (F1). The window is the time from the last directory scan to process exit, a few milliseconds plus Flatpak shutdown. **[verify]** with a copy loop in quickstart B1.
- **Ponytail**: that gap is accepted; if B1 shows lost items, make the runner end with `systemctl --user start` of its own path unit check, or add a `PathExistsGlob=` safety net.
- **Rejected**: running inside `after_run` (the hook cannot start runs); restarting the service from itself (it is active, so systemd ignores the start).

## F7. Folder not available and removable drives

- **Decision**: the folder is available when it is a directory and its nearest mount point (walk up from the folder to the first path where `os.path.ismount` is true) equals the `mount_point` stored with the remembered list. When the folder is under `/run/media` or `/var/mnt`, the mount point must also be strictly below that root, otherwise the folder counts as an empty mount-point folder and is not available (FR-022, US6.2).
- **Why mount points, not `st_dev`**: a USB stick or SD card can get another device number on each insert, so a stored `st_dev` would mark a re-inserted drive as unavailable forever. The mount-point path is stable for the same drive label.
- **Why it works in the sandbox**: on the host an unmounted `/var/mnt/data` is a plain folder on `/var` (`st_dev` equal to `/var`) **[probed]**; in the sandbox `/var/mnt` is itself a bind mount, so an unmounted `/var/mnt/data` has nearest mount `/var/mnt`, which is not strictly below the root. Both give "not available". Each runner is a new process, so mounts made since the last run are visible. **[verify]** inside the Flatpak with a USB stick.
- **Baseline while unavailable**: if the list must be reset while the folder is not available (for example enabled while the card is out), the state stores `names: null` and `mount_point: null`; the first check that finds the folder available stores the mount point and takes the current names as the baseline with no run.
- **systemd side**: with the folder missing, systemd watches the nearest existing parent and fires when the folder appears or disappears (path exists changes). udisks creates `/run/media/<user>/<label>` when it mounts and removes it when it unmounts, so insert and remove each start one check; the runner keeps polling for up to the settle time if the folder exists but is not mounted yet (F4 step 1). After every run systemd re-arms the watch on the folder as it is now, so the watch follows the newly mounted drive.
- **Known limit**: for a fixed mount point that always exists (an fstab mount under `/var/mnt`), unmounting and remounting during a session creates no event, and the watch stays on the covered empty folder until the next session start, where the login check (F2) processes what was missed. Fixed disks are normally mounted at boot, before login. **[verify]**; documented in the user help.
- **[verify] implicit mount dependency**: systemd adds `Requires=` and `After=` on the mount unit of a watched path (`man systemd.path`, Implicit Dependencies) **[probed]**. If a path unit under `/run/media` then fails to start while the drive is out, the app shows "Folder not available" for it (computed from the folder, not from systemd) and the status check must not report "Needs repair" for an unavailable folder. Fallback if this breaks starts: none in this feature; report to the owner.
- **No notification** for an unavailable folder (FR-022). The state is computed by the app when it shows the workflow, with the same function; nothing is stored.

## F8. Loop guard

- **Decision**: `before_start`, before it returns `RunWith`, drops run times older than 60 s from `recent_runs` in the state file. If 10 remain, this would be the 11th run within a minute (FR-016): the hook sets `trigger.enabled` to `false` with `WorkflowStore.update_fields` (001 research R21, so an open editor's autosave does not undo it), calls `unit_sync.sync(all, only=id)` (which disables the units), and returns `Skip("loop_guard", ...)`, so 001 writes a skipped run record; `after_run` then sends one failure notification for that record and asks for no further round. Otherwise it appends the current time and returns `RunWith`.
- **What counts**: only rounds that start a run with items. A start that finds nothing new (a modified file, a deleted file, a hidden file) does not count, so a folder where an existing log file is rewritten every second never pauses the workflow.
- **Bound (SC-005)**: at most 10 runs, then the pause; within the spec's "at most 11".
- **Shown to the user**: "Paused: it kept triggering itself" is computed: the switch is off and the newest run record of the workflow has reason `loop_guard`. Turning the switch on is a normal resume (F9).
- **Rejected**: counting every path unit start (would pause busy but healthy folders); a separate "paused by loop guard" flag (a second source of truth for the switch).
- **Ponytail**: a run that takes longer than 6 s can never reach 11 runs per minute, so a slow self-feeding loop keeps running; the spec defines the limit this way. Upgrade to a per-hour limit if users hit it.

## F9. Reset of the remembered list (enable, resume, folder or option change)

- **Decision**: `folder_state.reset(workflow)` lists the folder now and stores those names as remembered (or `names: null` if not available, F7), with the folder, option, and mount point it belongs to, and clears `recent_runs`. `sync` calls it for a Folder Action when it is about to enable a path unit that is not enabled (first enable, resume after pause, FR-006, FR-020), and when the state's `folder` or `include_hidden` differ from the workflow (FR-024).
- **Safety net**: the runner treats a state whose `folder` or `include_hidden` differ from the workflow, or a missing state file, as "baseline needed": it resets quietly with no run.
- **Pause keeps the list** (FR-020): `sync` disables the units and leaves the file.
- **Delete and type change** (FR-025): `sync(only=id)` deletes `folders/<id>.json` when the workflow no longer exists or is no longer a Folder Action.
- **Rationale**: the reset happens in the app process before the watch is on, so an item added one second after enabling is processed (US1.2), which a reset at the runner's first start would miss.
- **Accepted**: Repair that has to re-enable a path unit someone disabled by hand also resets the list; items added while it was off are skipped like after a pause.

## F10. Start limits

- **Decision**: the service gets `StartLimitIntervalSec=60` and `StartLimitBurst=30` in `[Unit]`; the path unit keeps systemd's trigger limit defaults (2 s, 200 **[probed]**).
- **Rationale**: the user manager's default is 5 starts per 10 s **[probed]**, and a hit fails the path unit (F1). Each runner start lasts at least about the settle time plus Flatpak start-up, so with the minimum settle time of 1 s a busy folder can start about 30 runners per minute; 30 per minute keeps that working, while a real start storm still fails the unit and shows "Needs repair" (spec edge case). The trigger limit is not reached because the path unit does not watch while the service is active.
- **Repair** of a failed path unit: `systemctl --user reset-failed <path> <service>` then `enable --now <path>` (004 change).

## F11. Folder path in the unit file and allowed folders

- **Decision**: the stored folder is the real host path: `os.path.realpath` of the chosen path, so `/mnt/x` becomes `/var/mnt/x` and `/run/media/media-automount/...` becomes `/run/media/system/...` **[probed]**. It must be absolute, at most 4096 bytes, under the home folder, `/run/media`, or `/var/mnt` (the only places the app can read, README Permissions), not the app's own data, state, or config folders under `~/.var/app/io.github.Dodo_Tech_Hub.BazziteScheduler` and not `~/.config/systemd/user` (FR-004), and it must not contain a control character or `\` or end with whitespace.
- **In the unit**: `PathChanged=<path>` with `%` written as `%%`. systemd takes the rest of the line as the path, so spaces are fine; leading and trailing whitespace would be stripped and a trailing `\` would continue the line, which is why those are refused. **[verify]** a folder name with spaces and `%`.
- **Portal**: the file chooser portal returns the real path for folders the app can already read with its static permissions, so no document-portal path is stored (spec edge case). If a `/run/user/<uid>/doc/` path comes back anyway, the editor refuses it with "Choose a folder in your home folder or on a drive."
- **`MakeDirectory=`** is never set: creating the folder would create empty mount points.

## F12. Permissions

- **Decision**: no new permission. 005 uses `--filesystem=xdg-config/systemd/user:create` (004), `--filesystem=home` (002), `--filesystem=/run/media` and `--filesystem=/var/mnt` (002, README), and `--talk-name=org.freedesktop.Flatpak` (001) for `systemctl`.
- **Note**: `/run/media/<user>` is usually mode 0750 with an ACL for the user; the app runs as the user, so it reads it like the user does. **[verify]** with a USB stick inside the Flatpak.

## F13. Failure notifications and run records

- **Decision**: `after_run` sends 004's failure notification (`triggers.failure_notice.send_run_failed`, which uses 001's one notification path, 001 research R22) when the run failed and `notify_on_failure` is on, exactly as 004 S15. The loop guard sends the same notification with the body "Paused: it kept triggering itself." (004 change: body for reason `loop_guard`).
- **Run records**: trigger `Folder change`, input = the batch (001 already records input items). New reason `loop_guard` (result `skipped`) needs a run-record schema bump (001 R8 rule); see plan.
- **Exit codes**: as 004: a quiet end exits 0; a round loop exits with the last round's code.

## F14. Untrusted imports

- **Decision**: nothing new. Import sets `trigger.enabled` to `false` (004's 001 change) and `sync` never renders units for untrusted workflows (004 S12). The review summary's trigger line (001 FR-055) for a Folder Action is `Runs when files are added to <path>`.
