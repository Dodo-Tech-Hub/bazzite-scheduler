# Quickstart: validate Folder Actions (005)

How to prove the feature works. Part A runs anywhere (macOS or the Bazzite distrobox) and reaches the "tested" level. Part B runs on the Bazzite test machine with the built Flatpak and is the only way to reach the "run" level (constitution, Testable Without a Desktop). Shapes and rules: [data-model.md](data-model.md), [contracts/](contracts/). Build and install commands: `AGENTS.md`.

## Part A: engine tests (no systemd needed)

```bash
uv run pytest tests/unit/triggers tests/unit/storage && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected to pass, at minimum:

| Area | Check |
|------|-------|
| Diff | Baseline `{a, b}`; folder `{b, c, c.part, .x, d~}`: new is `{c}`, remembered becomes `{b}` (FR-005, FR-007, FR-010); with include hidden on, new is `{c, c.part, .x, d~}`. Rename `b` to `b2`: new `{b2}`. |
| Readiness | Fake clock and a file whose size grows every second for 20 s: not ready until 5 s after the last change; a file still changing after 10 minutes is given up, not remembered, and not waited on again in the same process (FR-008, FR-009). |
| Batching | 200 names appearing over 3 s give one `RunWith` with 200 sorted absolute paths; a 10 s pause in the middle gives two (SC-004). |
| Folder item | A new subfolder whose inner file keeps changing is ready only after the inner file settles; a symlink is checked with `lstat` only. |
| Follow-up | After a run with input `{c}` and an output `F/c-renamed`, both are remembered and the next round ends quietly (FR-014, FR-015); with a skipped `already_running` outcome nothing is remembered and no round follows. |
| Loop guard | Fake clock, 10 runs within 60 s, then an 11th: `update_fields(enabled=False)` called, `sync` called, `Skip("loop_guard")`, one notification; runs 61 s apart never trip it (FR-016, SC-005). |
| Availability | Fake `ismount`: folder under `/var/mnt/data` with mount `/var/mnt/data` available; same folder with nearest mount `/var/mnt` or `/var` not available; missing folder not available; nothing changes in the state (FR-022, US6.2). |
| Reset | Enable from off, folder change, and option change reset the list; pause keeps it; delete and type change remove the file; reset while unavailable stores `names: null` and the first available check takes a baseline with no run (FR-006, FR-020, FR-024, FR-025). |
| Path rules | Refused: relative path, `/etc`, the app's `~/.var/app/<app-id>` folders, `~/.config/systemd/user`, a name with `\`, a newline, or a trailing space. Accepted: `/var/home/<user>/Downloads`, `/run/media/<user>/SD card/DCIM`, `/var/mnt/data/100%`. `/mnt/x` is stored as `/var/mnt/x` (FR-004, research F11). |
| Units | Golden `.path` and Folder Action `.service`; `%` in the folder becomes `%%`; a non-UUID id raises; ownership accepts `.path` and `paths.target.wants/`. |
| Sync | 004's sync cases with Folder Actions: save, pause, resume (state reset), folder change, untrusted, type change, delete, failed path unit (reset-failed then enable), unavailable folder not reported. |
| Fixtures | Folder Action fixtures validate against 001's workflow schema version 1 and load; one with `trigger: {}` loads with issue `missing_folder`; a run record with reason `loop_guard` validates. |
| Scale | 50,000 names: load, scan, diff, save under 1 s on the development machine (SC-006 target 5 s on the Deck). |

## Part B: on Bazzite (`ssh dodolab@dodolab`)

Build and install the Flatpak as in `AGENTS.md`. `BS` means `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler`; inside the distrobox prefix host commands with `distrobox-host-exec`. Use a test folder such as `~/bs-test/in` and a test workflow whose action writes its input paths to `~/bs-test/out.txt` (001 test action or 002's Run Shell Script). Logs: `journalctl --user -u 'bazzite-scheduler-*'`. Clean up with `BS schedules remove-all --yes` and `rm -r ~/bs-test`.

### B1. Verify the open facts first ([verify] items of research)

1. **No replay (F1, F6)**: action sleeps 30 s; add `a`, then during the run add `b`. Expect two runs (`a`, then `b` by the runner's follow-up round), not a third start after the service ends. If `b` is only processed at the next change, the follow-up loop is broken.
2. **Re-arm gap (F6)**: a shell loop adds one file every 0.5 s for 60 s. Expect every file in exactly one run record. If a file is missing, apply the F6 ponytail upgrade.
3. **Mounts in the sandbox (F7, F12)**: watch a folder on a USB stick under `/run/media/<user>/<label>`; process two files; unmount; add a file from another machine; plug in again. Expect no run while out, "Folder not available" in the app, then exactly the new file processed after it mounts (US6 test). Also: with the stick out, run `BS schedules sync`; the path unit must not end up failed only because the drive is missing (implicit mount dependency).
4. **Fixed mount (F7)**: only if a `/var/mnt` fstab disk exists: unmount and remount during a session; note whether a check runs before the next login.
5. **Path text (F11)**: a folder named `a b%c`; `systemctl --user cat bazzite-scheduler-<id>.path` shows `PathChanged=` with `%%`, and adding a file starts a run.
6. **Odd names (F3)**: create a file whose name is not valid UTF-8 (`touch $'\xff.txt'`); expect one run with that item and no crash.

### B2. User stories

| Story | Steps | Expected |
|-------|-------|----------|
| US1 | Create a Folder Action on `~/bs-test/in` with `old.txt` already there, enable, close the app, copy in three files; move one in; rename one inside. | One run with the three files (trigger "Folder change"); `old.txt` never processed; the moved and the renamed item each processed once; modifying or deleting a file starts no run. |
| US2 | Write a 1 GB file at about 10 MB/s (`pv -L 10m`); download a large file with Firefox into the folder; copy 200 small files at once. | Run starts only after the write ends, within 15 s (SC-002); the `.part` file never appears as input, the final name does; 200 files in at most 3 runs (SC-004). |
| US2 | Add `.hidden` and `notes.txt~`; then turn on "Include hidden and temporary files" and add another `notes2.txt~`. | Ignored while off; processed when on (the option change itself processes nothing already there). |
| US3 | Enable, log out, add two files over SSH, log in without opening the app. | Exactly one run with those two files; already processed files not repeated after reboot. |
| US4 | Pause, add a file, resume, add another; change the folder; delete the workflow. | Only the file added after resume is processed; old folder no longer watched and items already in the new folder not processed; after delete no `bazzite-scheduler-<id>.*` unit, symlink, or `folders/<id>.json` remains (SC-007). |
| US5 | Action renames each input in place; separately, a script that creates a new random file in the folder each run. | One run for the rename case; the script case stops after at most 10 runs, shows "Paused: it kept triggering itself", and one notification appears (SC-005). |
| US6 | Delete the watched folder; create it again with a file in it. | "Folder not available" while gone; the file in the recreated folder is processed once. |
| US7 | Import a Folder Action file whose folder exists, then one whose folder does not. | No unit until review and switch on; the review shows the folder path; the missing folder shows "Folder not found" and blocks the switch. |
| Repair | `systemctl --user stop bazzite-scheduler-<id>.path` by hand, open the app. | Banner "needs repair"; Repair restores watching. |
| Gaming Mode | Deck image only (the test machine has no Gaming Mode session). | Adding a file runs the workflow; record trigger "Folder change". |

Report the level reached: "tested" after Part A; "run" only after Part B on Bazzite. State any row that could not be checked (USB stick, fstab disk, Gaming Mode).
