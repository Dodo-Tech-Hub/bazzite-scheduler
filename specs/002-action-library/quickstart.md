# Quickstart: validate the Action Library (002)

Run guide that proves the feature end to end. Part A runs on macOS (or the Bazzite distrobox) without a display and reaches the "tested" level. Part B runs on the Bazzite test machine and is the only way to reach "run" for host, portal, dialog, and sandbox behavior (constitution, Testable Without a Desktop). Action definitions: [contracts/actions.md](contracts/actions.md); settings: [data-model.md](data-model.md); decisions: [research.md](research.md).

Prerequisites: 001 is implemented, including the changes listed in [plan.md](plan.md) "Changes needed in 001". Test fixtures live in `tests/fixtures/workflows/002/` (one workflow file per scenario below, ids fixed in the file names).

## Part A: macOS or distrobox (no display)

### A1. Gates

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected: all pass. The suite includes, per SC-004 and SC-005: one test per action normal case and per edge case in the spec, the library test (23 definitions, every description part present, this contract's tables equal the registry), the architecture test (no `gi` outside `ui`, no `subprocess` outside `host`), and the hostile-value test (SC-003) that feeds `;`, `$( )`, quotes, backticks, and line breaks through every host and in-app command and checks the exact `argv`.

### A2. Back up saves (US1), from the command line

```bash
export HOME=$(mktemp -d) && mkdir -p "$HOME/Saves" "$HOME/Backup" && printf a > "$HOME/Saves/1.sav" && printf b > "$HOME/Saves/2.sav" && printf c > "$HOME/Saves/3.sav"
uv run bazzite-scheduler run tests/fixtures/workflows/002/us1-backup.json --no-interaction   # twice
ls "$HOME/Backup"
```

Expected: first run `saves.zip`, second run adds `saves (2).zip`, first archive unchanged; `unzip -l` shows the 3 files; the run log has one line per item; Display Notification logs a warning (the hidden `notify` command cannot send without a desktop session or `gi` on macOS) and the run succeeds (FR-015). Removing `$HOME/Saves` then running again: exit 1, the record names the missing path.

### A3. Clean up downloads into the trash (US2)

```bash
mkdir -p "$HOME/Downloads" && touch -t $(date -v-40d +%Y%m%d0000) "$HOME/Downloads/old1" "$HOME/Downloads/old2" && touch -t $(date -v-10d +%Y%m%d0000) "$HOME/Downloads/new"
uv run bazzite-scheduler run tests/fixtures/workflows/002/us2-cleanup.json --no-interaction
ls "$HOME/.local/share/Trash/files" "$HOME/.local/share/Trash/info" "$HOME/Downloads"
```

Expected: `old1` and `old2` in `Trash/files` with matching `.trashinfo` files (`Path=` the original absolute path), `new` still in Downloads. Run again: Move to Trash gets an empty list and the run succeeds. (On the distrobox use `date -d '-40 days'`.)

### A4. Own script with hostile names (US4)

```bash
touch "$HOME/a b.txt" "$HOME/x;rm -rf ~.txt"
uv run bazzite-scheduler run tests/fixtures/workflows/002/us4-args.json --no-interaction
```

Expected: stdout is exactly the 2 paths; nothing else runs. `us4-exit3.json`: exit 1, the log shows status 3 and the last stderr lines.

### A5. Variables, nesting, pause (US5)

| Fixture | Expected |
|---------|----------|
| `us5-variables.json` (Get Specified Files, Set Value `files`, Run Workflow `us5-child`, Get Value `files`) | output equals the original list; log has `[Rename child 1] …` lines under action 3 |
| `us5-loop3.json` (Get Specified Files, Loop times 3) | log shows `Pass 2` and `Pass 3`; Get Specified Files ran 3 times |
| `us5-self.json` (Run Workflow pointing at itself) | exit 3 `not_valid` (direct self-call is a blocking check) |
| `us5-cycle-a.json` → `us5-cycle-b.json` → `a` | exit 1, "This workflow calls itself.", no nested action ran |
| `us5-pause.json` (Pause 10 minutes) started in the background, then `uv run bazzite-scheduler stop <id>` | run exits 4 within 1 s of the stop request being seen |

### A6. Stop during long actions (SC-007)

Start `stop-copy.json` (copy a 2 GB sparse file made with `mkfile -n 2g` or `truncate -s 2G`) and `stop-archive.json`, stop each after 1 s. Expected: exit 4 within 2 s, no `.bs-part-` item left in the destination.

## Part B: Bazzite (`ssh dodolab@dodolab`)

Build and install as in [001 quickstart part B](../001-workflow-core/quickstart.md) (B0, B2). Then:

```bash
flatpak info --show-permissions io.github.Dodo_Tech_Hub.BazziteScheduler
BS="flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler"
STORE=~/.var/app/io.github.Dodo_Tech_Hub.BazziteScheduler/data/bazzite-scheduler/workflows
```

Expected permissions: 001's talk name plus `home`, `/run/media`, `/var/mnt`, `network`, and the four window permissions (research A15); nothing else. Copy the 002 fixtures into `$STORE` with their ids; workflow paths inside them use `~/bs-test/…`.

### B1. Headless, started by systemd (SC-006, US1, US2)

```bash
systemd-run --user --wait --collect $BS run <us2-cleanup-id> --trigger Schedule
gio trash --list
systemd-run --user --wait --collect $BS run <us1-backup-id> --trigger Schedule
```

Expected: both succeed with no window and no prompt; `gio trash --list` on the host shows the old files with their real paths (restorable from Files); the US1 notification appears on the desktop (if not, record whether the app's desktop file was installed, research A10 **[verify]**).

### B2. Sandbox details

| Check | Expected |
|-------|----------|
| `$BS run <download-id>` with `https://example.com/` | `example.com` file in `~/bs-test/dl`; record has no secret or header values |
| same with `http://example.com/` | fails "Only https:// addresses can be downloaded" |
| `flatpak run --command=python3 io.github.Dodo_Tech_Hub.BazziteScheduler -c "import ssl; print(ssl.get_default_verify_paths())"` | CA file or folder under `/etc/ssl` exists (research A5 **[verify]**) |
| Trash on a removable drive or `/var/mnt` disk, if one is mounted | item in `<mount>/.Trash-1000/files`; a read-only mount fails and the file stays |
| `$BS run <script-in-app-id>` (`run_on` app, `bash`, prints `$BASH_VERSION`) | the runtime's bash version |
| `available_shells` (through `$BS run <shells-id>` test fixture, or the editor once 003 exists) | host: `bash sh fish python3`; in app: `bash sh python3` (probed 2026-12-04) |

### B3. Apps and Steam (US3), at the Bazzite desktop

Run from a terminal on the Bazzite desktop (or `systemd-run --user`), not plain SSH, so a desktop session is reachable.

| Fixture | Expected |
|---------|----------|
| Launch `org.gnome.Calculator` | Calculator opens; `systemctl --user list-units 'app-*Calculator*'` shows a unit for it (research A8) |
| Quit `org.gnome.Calculator` (Ask) | Calculator closes within 10 s; run succeeds |
| Quit an app that is not running | success, log "… was not running." |
| Launch Steam game with a non-number App ID | exit 3 `not_valid` |
| Launch Steam game with an installed game's App ID (owner picks) | Steam starts the game; the action returns at once |
| Open URL `steam://store/<id>` and `https://example.com` | Steam store page and browser open; `file:///etc/passwd` fails |

### B4. Dialogs (US3 scenarios 1, 2, 4; research A9)

| Run | Person does | Expected |
|-----|-------------|----------|
| US3 workflow from a desktop terminal | presses Continue | test app quits; game launch requested |
| same | presses Cancel or closes the window | nothing quits; exit 4, record `stopped` |
| same with `--no-interaction` | nothing | exit 1, reason `nobody_can_answer`, nothing quits |
| Ask for Text with Hide typing, answer `s3cr3t` | types and presses OK | `grep -r s3cr3t ~/.var/app/io.github.Dodo_Tech_Hub.BazziteScheduler/.local/state` prints nothing |
| Ask for Confirmation, then `$BS stop <id>` from another terminal | nothing | dialog closes, exit 4 within 10 s |
| Ask for Confirmation started by `systemd-run --user` | presses Continue | the dialog appears on the desktop (record whether it got focus, research A9 risk) |

### B5. KDE image (needs a KDE machine; the test machine runs the GNOME image)

Repeat B3 and B4 on a Bazzite KDE machine. Record: `command -v gtk-launch` on the host (research A7 **[verify]**) and the Plasma app unit names (research A8 **[verify]**).

## Reporting

State the level reached: "tested" after part A; "run" for each part B section that passed. List every **[verify]** result and any failed check, with the image used (GNOME or KDE).
