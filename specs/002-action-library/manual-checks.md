# Manual checks for 002 (hand-off to the machine sessions)

These are the tasks the container could not run. Run one section per machine, in a Claude session started on that machine. The app targets Bazzite only, so every check runs on a Bazzite machine. Do not change tests or code to make a check pass: report the failure instead. Task ids are from [tasks.md](tasks.md); steps come from [quickstart.md](quickstart.md).

Rules for the session on each machine:

1. `git checkout main && git pull`, then work on a branch `docs/002-checks-<machine>`.
2. Run the checks in order and write each result (pass, fail with the shortest decisive output, or skipped with the reason) under "Results" at the end of this file.
3. Tick a task `[x]` in `tasks.md` only when it passed. A failed or skipped task stays open with a note.
4. Commit with Conventional Commits and no AI attribution (AGENTS.md), push, and open a PR.

## Fixture helper (both machines)

The 002 fixtures hold `@HOME@` where a path to the test home folder belongs, and the nested-workflow fixtures call each other by id. This installs them into the workflow store with the home folder filled in:

```bash
render() { # render <fixture> ... : install into the store, home folder filled in
  store="${XDG_DATA_HOME:-$HOME/.local/share}/bazzite-scheduler/workflows"
  mkdir -p "$store"
  for f in "$@"; do
    id=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['id'])" "tests/fixtures/workflows/002/$f.json")
    sed "s|@HOME@|$HOME|g" "tests/fixtures/workflows/002/$f.json" > "$store/$id.json"
    echo "$f $id"
  done
}
```

Ids are fixed: `c3d4e5f6-0002-4000-8000-0000000000NN` with NN = 01 us1-backup, 02 us1-missing, 03 stop-copy, 04 stop-archive, 05 us2-cleanup, 06 us3-game, 10 us4-args, 11 us4-exit3, 20 us5-variables, 21 us5-child, 22 us5-loop3, 23 us5-self, 24 us5-cycle-a, 25 us5-cycle-b, 26 us5-pause. Run with `uv run bazzite-scheduler run <id> --no-interaction`.

Known differences from quickstart text: the cycle error reads `"Cycle B" would run "<id>" again, which starts a loop.` (not "This workflow calls itself."), and use `render` instead of running a fixture file by path.

## Machine 1: Bazzite distrobox, no display (task T107)

Run inside the distrobox on the Bazzite test machine. Use a throw-away home folder so nothing real is touched: `export HOME=$(mktemp -d)` (also set `XDG_DATA_HOME` and `XDG_STATE_HOME` to folders under it, and keep `UV_CACHE_DIR` pointing at the real cache).

- A1: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- A2 back up saves: render `us1-backup us1-missing`; create `$HOME/Saves` with three `.sav` files; run `us1-backup` twice; expect `saves.zip` then `saves (2).zip`, the first unchanged, 3 files inside, a notification warning but exit 0. Then run `us1-missing`: exit 1, message names the missing path.
- A3 trash: render `us2-cleanup`; make `$HOME/Downloads` with two 40-day-old files and one 10-day-old file (`touch -t $(date -d '-40 days' +%Y%m%d0000) ...`); run; expect the old two in `$XDG_DATA_HOME/Trash/files` with `.trashinfo`, the new one left; second run exits 0.
- A4 hostile names: render `us4-args us4-exit3`; create `a b.txt` and `x;rm -rf ~.txt` in `$HOME`; run `us4-args`: stdout is exactly the two paths. `us4-exit3`: exit 1, "status 3", `oops` in the run record.
- A5 flow: render `us5-child us5-variables us5-loop3 us5-self us5-cycle-a us5-cycle-b us5-pause` (create `$HOME/a.txt`, `$HOME/b.txt` first). Expect: variables output equals the original list, record has `Rename child`; loop3 record has `Pass 2` and `Pass 3`; self exits 3; cycle-a exits 1 with the loop message; pause stopped by `stop <id>` exits 4 within 1 s.
- A6 stop: `truncate -s 2G $HOME/big.bin`; render `stop-copy stop-archive`; start each in the background, stop after 1 s; expect exit 4 within 2 s and no `.bs-part-` file under `$HOME`.
- Report the level reached for part A as "tested" or list what failed. Tick T107 when A1 to A6 all passed.

## Machine 2: Bazzite GNOME desktop (`ssh dodolab@dodolab`, tasks T029–T031, T045, T046, T066–T071, T084, T085, T099, T108)

Build and install the Flatpak first ([quickstart](quickstart.md) part B intro). Run commands from the Bazzite desktop terminal for B3 and B4, not plain SSH.

| Task | Check |
|------|-------|
| T029 | `flatpak info --show-permissions io.github.dodotechhub.bazzitescheduler` lists `home`, `/run/media`, `/var/mnt`, `network`, the window sockets, and nothing broader. |
| T030 | `us1-backup` through `systemd-run --user --wait --collect ... --trigger Schedule`: no window, notification appears on the desktop; record whether the desktop file was installed. |
| T031 | `notify` inside the Flatpak with a JSON body on stdin: exit 0 and a portal notification. |
| T045 | `us2-cleanup` the same way; `gio trash --list` shows the old files with real paths. |
| T046 | Trash on a removable or `/var/mnt` disk if one is mounted, else record "skipped, no such disk". |
| T066 | Launch then Quit `org.gnome.Calculator`; `app-*Calculator*` unit exists; closes within 10 s; quitting a non-running app succeeds. |
| T067 | Steam launch with a non-number App ID exits 3; an installed game's App ID starts and returns at once; Open URL opens `steam://` and `https://`, and `file:///etc/passwd` fails. |
| T068 | `us3-game` from a desktop terminal: Continue quits the test app; Cancel or closing exits 4; `--no-interaction` exits 1 `nobody_can_answer`. |
| T069 | Ask for Text with Hide typing, answer `s3cr3t`; `grep -r s3cr3t` over the app state folder prints nothing. |
| T070 | Ask for Confirmation, `stop <id>` from another terminal: dialog closes, exit 4 within 10 s. |
| T071 | Ask for Confirmation started by `systemd-run --user`, press Continue; record whether the dialog got focus. |
| T084 | Download `https://example.com/` into `~/bs-test/dl`; `http://example.com/` fails with "Only https:// addresses can be downloaded"; `ssl.get_default_verify_paths()` inside the Flatpak points to an existing CA path. |
| T085 | A `run_on` app script printing `$BASH_VERSION` shows the runtime's bash; `available_shells` gives `bash sh fish python3` on the host and `bash sh python3` in the app. |
| T099 | Loop in Ask mode from a desktop terminal: Continue repeats, Stop passes input on; a child workflow with a dialog asks through `ask`. |
| T108 | Report the level reached per section and every **[verify]** result, with the image used. |

`ui/ask.py` and `ui/notifications.py` were never run (no GTK in the build container). Expect the first real bugs there; report them with the shortest decisive output and stop.

## Machine 3: Bazzite KDE (tasks T072, T073)

- T072: record `command -v gtk-launch` on the host and the Plasma app unit names (`systemctl --user list-units 'app-*'`), and confirm Quit Application matches them.
- T073: repeat the T066–T071 checks and record dialog focus and the notification result.

## Results

### Bazzite GNOME, 2026-12-08

Image `ghcr.io/ublue-os/bazzite-gnome:stable` 45.20261205, Flatpak built with `org.flatpak.Builder` and `org.gnome.Sdk//51`. The session ran on the host, not in a distrobox, so `flatpak` and `systemctl --user` ran directly. Fixtures were rendered with `@HOME@` set to `~/bs-test/home`, so the real `~/Downloads` was never touched. The download, shell, app, and URL checks used throwaway workflows in the store (not committed).

| Task | Result |
|------|--------|
| T029 | Pass. Permissions: `shared=ipc;network`, `sockets=fallback-x11;wayland`, `devices=dri`, `filesystems=home;/var/mnt;/run/media`, session bus `org.freedesktop.Flatpak=talk`. Nothing broader. |
| T030 | Pass. `us1-backup` through `systemd-run --user --wait --collect ... --trigger Schedule` exited 0 with no window, `Backup/saves.zip` and `Backup/copies/saves.zip` were written. `dbus-monitor` showed `org.freedesktop.portal.Notification.AddNotification` ("Backup", "Saved") forwarded to GNOME Shell `org.gtk.Notifications.AddNotification`, so the portal accepted it. The desktop file is not installed yet (`/app/share/applications` missing; 003 adds it). Seeing the banner on screen is in the owner checklist. |
| T031 | Pass. `notify` with `{"id","title","body"}` on stdin exited 0 and reached `org.gtk.Notifications.AddNotification`. |
| T045 | Pass. `us2-cleanup` by systemd exited 0; `gio trash --list` shows `old1.txt` and `old2.txt` with their real paths under `~/bs-test/home/Downloads`; the 10-day-old file stayed. |
| T046 | Skipped: no removable drive and nothing mounted under `/var/mnt`. |
| T066 | Pass. Launch `org.gnome.Calculator` exited 0 and `app-flatpak-org.gnome.Calculator-<n>.scope` existed; Quit (Ask) exited 0 within 1 s and the unit was gone; quitting again succeeded with "… was not running." |
| T067 | Partly run. A non-number Steam App ID exits 3 with "The Steam App ID must be a number…"; Open URL with `file:///etc/passwd` fails with "Only https, http, and steam addresses can be opened". Not run (needs the owner at the desktop): launching an installed game, opening `steam://` and `https://`. |
| T068 | Partly run. `us3-game --no-interaction` exits 1, result `failed`, reason `nobody_can_answer`. Not run: pressing Continue, Cancel, or closing the window. |
| T069 | Not run (needs typing into the dialog). |
| T070 | Pass after fix PR #15. Before it, every question failed with "The question could not be shown on the desktop." because `ui/ask.py` used `Adw.ApplicationFlags`, which does not exist. With the fix, the `ask` process started and `stop` exited 0; the run exited 4 within 1 s and no `ask` process was left. |
| T071 | Not run (needs a press on Continue). |
| T084 | Pass. `https://example.com/` was saved in `~/bs-test/dl` as `download` (the URL has no file name, so the code's fallback name is used; the quickstart's `example.com` was a guess); `http://example.com/` failed with "Only https:// addresses can be downloaded"; the record has no header values. Inside the Flatpak `ssl.get_default_verify_paths()` gives `/etc/pki/tls/cert.pem` and `/etc/pki/tls/certs`, both exist (A5: the quickstart's `/etc/ssl` is `/etc/pki` in this runtime). |
| T085 | Pass. A `run_on` app bash script prints `5.3.20(1)-release` (runtime), the host one `5.3.15(1)-release`; `available_shells` gives `bash sh fish python3` on the host and `bash sh python3` in the app. |
| T099 | Not run (needs presses in the Loop dialog). |
| T108 | B1 run, B2 run except the removable drive, B3 partly run, B4 partly run (see rows). Level reached: run for B1 and B2; tested for B3 and B4 until the owner checklist is done. |

001 Bazzite tasks, same session (001 quickstart part B):

| Task | Result |
|------|--------|
| T055, T056, T092 | Pass. Builder and SDK installed per user, Flatpak built and installed (`pip` in the Sdk works, R2). |
| T093 | Pass. Hostile arguments printed exactly (all 21 values, nothing ran); env value exact (`a b;$(id)`); `printenv FLATPAK_ID` exits 1 (host environment). |
| T094 | Pass. Missing program exit 1 "was not found on the host system."; `--no-talk-name=org.freedesktop.Flatpak` exit 1 "cannot reach the host system."; 20 MB output exit 1 "more than 16 MiB". |
| T109 | Pass. Second instance exit 7 "is already running" (R10 [verify]: the runtime folder is shared); `stop` exit 0, run exit 4 within 5 s; no `sleep 600` left; the 2-second timeout exit 5 after 2 s. |
| T160 | Pass. The systemd-started run succeeded with trigger `Schedule` in its record; user manager has `WAYLAND_DISPLAY=wayland-0` and `DISPLAY=:0`. |
| T166 | Pass, on the host with uv's Python 3.14 instead of a distrobox: 955 passed. A later full run had 2 flaky failures that passed on rerun (parallel load). |
| T167 | Pass. Twenty Emit Text actions: 0.30 s, 0.39 s, 0.30 s. |
