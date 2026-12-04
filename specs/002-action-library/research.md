# Research: Action Library (002)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. Runtime, layout, tooling, the host bridge, and the action contract are fixed by [001 research](../001-workflow-core/research.md) and are not changed here; where an action needs something 001 does not offer yet, the decision names the change and [plan.md](plan.md) lists it under "Changes needed in 001".

Facts marked **[probed]** were checked on 2026-12-04 on the Bazzite test machine (`ssh dodolab@dodolab`, image `bazzite-gnome-45.20261125`, glib2 2.90.1, xdg-desktop-portal 1.22.1, xdg-utils 1.2.1, gtk3 3.24.52, libnotify 0.8.9) and in the installed `org.gnome.Platform//51` runtime files; facts marked **[verify]** are checked by [quickstart.md](quickstart.md) part B.

## Probe results

| Probe | Host (Bazzite GNOME) | Runtime `org.gnome.Platform//51` (inside the sandbox) |
|-------|----------------------|--------------------------------------------------------|
| `bash`, `sh`, `python3` | present | present |
| `fish` | present | missing |
| `zsh` | missing | missing |
| `gio`, `gdbus`, `notify-send`, `xdg-open` | present | present (`xdg-open` is the portal-backed one) |
| `gtk-launch`, `gtk4-launch` | present | `gtk4-launch` only |
| `zenity` / `kdialog` | present / missing | missing / missing |
| `trash-put`, `kioclient` | missing | missing |
| `steam`, `steam.desktop` | present (`/usr/bin/steam`, `/usr/share/applications/steam.desktop`) | not applicable |
| `systemctl --user show-environment` | has `WAYLAND_DISPLAY=wayland-0`, `DISPLAY=:0`, `DBUS_SESSION_BUS_ADDRESS`, `XDG_CURRENT_DESKTOP=GNOME`, so systemd-started runs can reach the desktop (answers 001 R14 for this image) | not applicable |
| App unit names (`systemctl --user list-units 'app-*'`) | `app-gnome-<escaped desktop id>-<pid>.scope`, `app-flatpak-<app id>-<n>.scope`, `app-<desktop id>-<pid>.scope`; `-` is escaped as `\x2d`; `-o json` works | not applicable |
| Portals on the session bus | `org.freedesktop.portal.Notification` and `org.freedesktop.portal.OpenURI` present | not applicable |
| Python modules | not applicable | `_ssl`, `zlib` present; CA files in `/etc/ssl/certs` |

## A1. One extra bridge mode: run a program inside the app

- **Decision**: 001's host bridge gets one flag, `HostCommand.in_app: bool = False`. When true, the bridge always takes its existing non-Flatpak path (`subprocess.Popen` with `start_new_session=True`, process-group stop, output caps, deadline), which inside Flatpak means the program runs inside the app's own sandbox with the runtime's tools. Actions reach it through `ctx.run_host(..., in_app=True)`. This is the only process-starting change and it stays in `host/bridge.py` (constitution, Immutable System and Flatpak).
- **Rationale**: four actions need a runtime program inside the sandbox: Run Shell Script "Inside the app" (spec), Display Notification (the hidden `bazzite-scheduler notify` command, A10), Open URL (`gio open`), and the question dialog (A9). With the flag, none of them imports `gi`, so `engine` and `actions` stay free of GLib and GTK and are tested on macOS like the rest; stop, timeout, and output limits come from the bridge for free.
- **Alternatives considered**: a second process-starting module (breaks "one host bridge module"); calling portals with PyGObject `Gio.DBusConnection.call_sync` from an action (works headless, but brings `gi` into `actions`, which 001's architecture test forbids, and cannot be tested on macOS without mocking `gi`); `flatpak-spawn` without `--host` (starts a second sandbox through the Flatpak portal; same result with more moving parts).

## A2. Move to Trash and every Replace: freedesktop trash spec in the standard library

- **Decision**: `actions/trash.py` implements the [FreeDesktop.org Trash specification](https://specifications.freedesktop.org/trash-spec/latest/) with the standard library, inside the sandbox (runs on: app, as the spec's catalog says). Home trash: `$HOST_XDG_DATA_HOME/Trash` inside Flatpak (Flatpak sets it only when the host has `XDG_DATA_HOME`), `$XDG_DATA_HOME/Trash` outside Flatpak, else `~/.local/share/Trash`; never the sandbox's own `XDG_DATA_HOME`, which points into `~/.var/app/`. An item uses the home trash when it is on the same device (`st_dev`) as the home trash folder. Otherwise it uses the trash of its mount point (found by walking up with `os.path.ismount`): `$topdir/.Trash/$uid` if `$topdir/.Trash` is a real folder with the sticky bit, else `$topdir/.Trash-$uid` (created with mode 0700, must be a real folder owned by the user). Each item: reserve a unique name by creating `info/<name>.trashinfo` with `O_CREAT | O_EXCL` (adding `.2`, `.3`, … on clash), write `Path=` (absolute and percent-encoded for the home trash, relative to the top folder for a top-folder trash) and `DeletionDate=` (local time, `YYYY-MM-DDThh:mm:ss`), then `os.rename` the item into `files/<name>`. If the rename fails, the info file is removed and the action fails; it never falls back to deletion (FR-010).
- **Rationale**: works for files and folders, gives real host paths (home access, spec A1), so Files and Dolphin list and restore the items; testable on macOS with a temporary home; no host tool, no `gi`. A drive the user cannot write a trash folder on (read-only, root of `/`) fails as FR-010 requires.
- **Alternatives considered**: `gio trash` on the host through the bridge (correct and short, but it makes a sandbox action a host action, cannot be tested on macOS, and moves the logic out of reach of unit tests for SC-002); GIO `g_file_trash` in the sandbox (uses the Trash portal, needs `gi`); `trash-put` (not installed, probed).
- **Ponytail**: the optional `directorysizes` cache of the trash spec is not written; file managers compute folder sizes themselves. Add it only if a file manager shows wrong sizes.

## A3. Name clashes, partial outputs, and long copies

- **Decision**: `actions/clash.py` holds the one "If the name exists" rule for every writing action: `keep_both` picks the first free name `stem (2).ext`, `stem (3).ext`, … (folders get `name (2)`); `replace` moves the existing item to the trash with A2 first; `skip` leaves the item out of the output with a log line; `fail` raises `ActionError` naming the path; New Text File adds `append`. Every writing action writes to a hidden temporary name in the destination folder (`.<final name>.bs-part-<8 hex>`), then renames it to the final name; on failure or stop the temporary item is removed (it is the action's own partial output, not a user file, so FR-009 is kept). File contents are copied in 1 MiB chunks with a stop check per chunk; `shutil.copystat` keeps modified dates; symbolic links inside copied folders are copied as links, never followed. Move Files uses `os.rename` on the same device and copy-then-remove-source across devices; the source is removed only after the copy is complete.
- **Rationale**: one shared module is the DRY home for the rule in FR-007 and the partial-file rule in the edge cases and SC-007; chunked copies meet the 2 s stop limit, which `shutil.copy2` (one `sendfile` call per file) cannot.
- **Ponytail**: the check-then-rename for Keep both has a small race if another program creates the same name at the same moment; acceptable on a single-user desktop, upgrade to `os.link` plus `unlink` if it is ever seen. The chunked copy does not use `copy_file_range` reflinks on btrfs; add them if large copies are too slow.

## A4. Create Archive: `zipfile` from the standard library

- **Decision**: `zipfile.ZipFile(..., compression=ZIP_DEFLATED)` (zlib is in the runtime, probed), written to a partial name (A3) and renamed at the end. Arc names: a file item is stored under its name; a folder item is stored with its folder name and relative paths (`os.walk(followlinks=False)`, so linked folders are not entered; a linked file is stored as the content of its target). Two items with the same arc name are stored under their parent folder name (`x/save.dat`, `y/save.dat`), then with ` (2)` if still equal. A stop check runs between files and every 1 MiB inside a file (`ZipFile.open(name, "w")` and chunked writes).
- **Rationale**: spec A5 (zip only); standard library, nothing to bundle.
- **Alternatives considered**: `shutil.make_archive` (one folder root only, no stop checks); host `zip` or `7z` (not guaranteed on the host, and makes a sandbox action a host action).

## A5. Download URLs: `http.client` with verified TLS

- **Decision**: `http.client.HTTPSConnection(host, port, context=ssl.create_default_context(), timeout=30)`, method GET, header `User-Agent: BazziteScheduler/<version>` and nothing else about the user. Redirects (301, 302, 303, 307, 308) are followed by the action itself, at most 10, each `Location` resolved with `urljoin` and accepted only if its scheme is `https` (FR-021). The body is read in 64 KiB chunks into a partial file (A3). For stop, a small watcher thread per download polls `ctx.stop_requested()` every 250 ms and calls `conn.sock.shutdown(SHUT_RDWR)`, which ends a blocked read at once; the action then removes the partial file. File name: `resp.headers.get_filename()` (Content-Disposition) or the last path segment of the final address (percent-decoded), reduced to its base name; an empty name, `.`, or `..` becomes `download`. Progress lines every 10 MB for files over 10 MB. Status other than 200 fails with the address and status. `ssl.create_default_context()` verifies the certificate chain and host name against the runtime's CA files (`/etc/ssl/certs`, probed; `ssl.get_default_verify_paths()` inside the app is **[verify]**).
- **Rationale**: standard library only; TLS verification on by default; one place decides redirects, so a redirect to `http://` or `file://` can never be followed. Network hosts are only the ones in the user's workflow (constitution, Transport).
- **Alternatives considered**: `urllib.request` with a custom redirect handler (also works, but a blocked read cannot be ended from another thread without private attributes, so SC-007 could not be met); host `curl` (not needed, and makes it a host action).
- **Ponytail**: no proxy support (`https_proxy` is ignored). Add `HTTPSConnection.set_tunnel` from the environment if a user needs a proxy.

## A6. Open URL: `gio open` inside the app (OpenURI portal)

- **Decision**: for each address, `ctx.run_host("gio", ["open", url], in_app=True)` (A1). Inside Flatpak, GLib detects the sandbox and calls the OpenURI portal, so the desktop's handler opens it on the host, `steam://` included; `gio open` waits for the portal's answer and exits non-zero if the request fails or the user cancels the app chooser, which fails the action. Schemes are checked first (`https`, `http`, `steam` only, FR-022). Before any call, the action fails with "No desktop session is open, so the address cannot be opened." when `ctx.desktop_available` is false (spec edge case).
- **Rationale**: the spec requires the OpenURI portal; `gio` is in the runtime (probed); no extra permission.
- **Alternatives considered**: `xdg-open` in the runtime (the same portal, with less clear exit statuses); `Gio.AppInfo.launch_default_for_uri` with PyGObject (needs `gi`, see A1).

## A7. Launch Application: `gtk-launch` on the host

- **Decision**: through the host bridge, one constant wrapper script with the values as arguments: `ctx.run_host("sh", ["-c", 'exec "$@" >/dev/null 2>&1', "sh", "gtk-launch", <app id>, *<file paths>])`. A Steam game uses the same call with the app id `steam` and the one argument `steam://rungameid/<App ID>`, so Steam handles login, updates, and Proton (spec A7). Exit status 127 means `gtk-launch` is missing on the host (FR-018 message names it); any other non-zero status means "The app "<name>" could not be started. It may no longer be installed." (for a game: "Steam could not be started. Is Steam installed?"). The output goes to `/dev/null` so the launched app, which inherits the streams, can never get `SIGPIPE` when the bridge closes its pipes, and the bridge returns at once. File paths are passed only when the input kind is `file` and "Open input files with the app" is on.
- **Rationale**: `gtk-launch` starts an app by its desktop ID the same way the app menu does, works for Flatpak and system apps (the host session's `XDG_DATA_DIRS` includes Flatpak exports), returns after the launch, and GLib puts the new app in its own `app-*` scope that Quit Application can find (A8). The wrapper script is constant text, so no user value is ever part of shell code (constitution, Safe Automation).
- **Alternatives considered**: `gio launch` (needs the desktop file path, which the sandbox cannot see); `xdg-open steam://…` (needs a separate path for apps, and the same output problem); `steam steam://rungameid/…` (blocks for the lifetime of Steam when Steam is not running yet); the OpenURI portal for games (may show an app chooser in unattended runs).
- **[verify]** `gtk-launch` (package gtk3) is on the Bazzite KDE image; if not, the fallback is `kioclient exec <desktop file>` on KDE only, decided at implementation from a host check.

## A8. Quit Application: the app's systemd user scopes

- **Decision**: through the host bridge: `systemctl --user list-units --type=scope,service --state=active --plain --no-legend -o json 'app-*'`, then keep the units whose name matches `^app-(?:(?:gnome|flatpak|glib|kde)-)?<id>(?:-[0-9]+\.scope|@[^.]+\.service)$`, where `<id>` is the desktop app ID escaped the way systemd escapes unit names (`-` becomes `\x2d`, probed) and regex-quoted. No match: success with "<name> was not running." Ask mode: `systemctl --user kill --signal=SIGTERM -- <units…>`; Force mode: `--signal=SIGKILL`. Then poll `systemctl --user is-active -- <units…>` every 0.5 s until none is active or "Wait up to" passes; still active after the wait in Ask mode fails with "The app did not quit." The app's own ID is refused at run time and left out of the picker.
- **Rationale**: GNOME Shell, GLib launches (A7), Flatpak, and Plasma all put each app instance in its own transient unit in the user's systemd manager (probed on GNOME), which holds all of that app's processes, so one signal reaches every process of the app and nothing else; it only touches the user's own manager and only `app-*` units, never system services (spec A8).
- **Alternatives considered**: `pkill -x <name>` (the process name is not the desktop ID; for Flatpak apps the launcher binary is `flatpak`); `flatpak kill` (Flatpak apps only, and it always force-kills); asking windows to close (Wayland offers no generic way for another program to close an app's windows).
- **Limit (documented in the action's note)**: an app started from a terminal or by another program that does not create an `app-*` unit is not found and is reported as "not running". On Linux, "Ask the app to quit" is `SIGTERM`: most apps close cleanly, but some close without asking to save changes; the note says so.
- **[verify]** the Plasma unit naming (`app-<id>@<random>.service`) on the Bazzite KDE image.

## A9. Ask for Confirmation, Ask for Text, Loop in Ask mode: a small dialog process

- **Decision**: one way to ask, used by editor runs and headless runs alike. 002 adds `engine/questions.py` with the `Question` and `Answer` types (001 left them to 002) and `DialogAnswerer`, which implements 001's `Answerer` by running the app's hidden command `bazzite-scheduler ask` as `[sys.executable, "-m", "bazzite_scheduler", "ask"]` through the bridge with `in_app=True` (A1), the question as JSON on stdin, and the answer as JSON on stdout. The dialog program lives in `ui/ask.py` (the only file of this feature that imports `gi`): a `Gtk.Application` with the `NON_UNIQUE` flag (so it never collides with an open editor), one small libadwaita window with the workflow name as title, the message, an entry for Ask for Text (hidden characters when Hide typing is on; OK disabled while empty when Require an answer is on), and the two buttons. Closing the window or pressing Escape is Cancel. The run's stop event and deadline go to the bridge, so Stop and the run timeout close the dialog (waiting counts toward the timeout, spec 17). The CLI `run` command and the editor (003) both pass `DialogAnswerer()` to `start_run`; whether a person can answer stays 001's rule (R14: no `--no-interaction`, a desktop session reachable, an answerer installed).
- **Rationale**: the answer comes from a person at the desktop, not from the editor, because scheduled runs have no editor; runner events are one-way and observers must return at once (001 runner-events), so they cannot carry answers. A separate process keeps GTK out of the CLI and engine (constitution, Testable Without a Desktop), is stopped and timed out by the bridge like any program, and cannot take the run down if it crashes. Systemd-started runs have `WAYLAND_DISPLAY` on the GNOME image (probed), and the window permissions come from 003's `finish-args`.
- **Alternatives considered**: answers from the editor through events (no editor in scheduled runs); `zenity` or `kdialog` on the host (each is on only one image: `zenity` on GNOME, `kdialog` missing there, probed; `zenity` reads Pango markup from the text, which would need escaping); GTK inside the CLI process (needs a GLib main loop on the runner's supervising thread); the GTK answerer of 003 in-process for editor runs only (two ways to do one job).
- **Risk**: on Wayland a window opened by a background process may not get focus (focus-stealing prevention); GNOME then shows "… is ready". The dialog still appears; **[verify]** on GNOME and KDE.

## A10. Display Notification: the app's `notify` command inside the app (notification portal)

- **Decision** (changed at reconciliation, 001 research R22: one notification path for the whole app): `ctx.run_host(sys.executable, ["-m", "bazzite_scheduler", "notify"], stdin=<Notification JSON>, in_app=True)` (A1). The command sends through `ui/notifications.py` with `Gio.Application.send_notification`, which uses the notification portal inside Flatpak (shared decisions: "Desktop notifications go through the notification portal"); the notification belongs to the app. The first proposal, `notify-send`, is replaced because it cannot carry the `app.show-run` button that 004 and 006 need, and two ways to notify would break "one way per job". An empty title becomes the workflow name (`ctx.workflow_name`). Any failure (program missing outside Flatpak, non-zero status, no session) is a warning line and the action passes its input on (FR-015).
- **Rationale**: values travel as JSON on stdin, no D-Bus code and no `gi` in `actions`; works from a systemd-started process because the user manager has `DBUS_SESSION_BUS_ADDRESS` (probed).
- **Alternatives considered**: PyGObject `call_sync` on `org.freedesktop.portal.Notification` (needs `gi`, A1); `gdbus call` (arguments are parsed as GVariant text, so user text would need encoding); host `notify-send` (bypasses the portal the spec names and attributes the notification to no app).
- **[verify]** GNOME Shell may drop portal notifications from an app that has no installed desktop file; the app's desktop file comes with 003. Until then a warning in the log is the accepted result (FR-015).

## A11. Run Shell Script: interpreter with `-c`, values as arguments

- **Decision**: the script text is passed as one argument after `-c`; input items go to stdin (joined with `\n`, final line break) or as separate arguments; workflow and built-in variables as `ctx.script_env()` (`BS_VAR_<name>`, FR-020); working folder home; `in_app=True` when "Run on" is "Inside the app". Argument shapes:

| Shell | argv |
|-------|------|
| `bash`, `sh`, `zsh` | `<shell> -c <script> <shell> <item>…` (`$0` is the shell name, items are `$1`…) |
| `fish` | `fish -c <script> <item>…` (items are `$argv`) |
| `python3` | `python3 -c <script> <item>…` (items are `sys.argv[1:]`) |

  Stdout lines become text items, empty lines dropped. Stderr: the last 20 lines are logged (warnings when the exit status is non-zero, which fails the action with the status). A missing shell is the bridge's `ProgramNotFound`, so the message names it (FR-018). `actions/shell.py` also exports `available_shells(in_app: bool) -> list[str]` (one bridge call: `sh -c 'for s do command -v -- "$s" >/dev/null && echo "$s"; done' sh bash sh zsh fish python3`) for 003's shell picker and card warning, and `sample_script(shell, pass_input) -> str` for the default text.
- **Rationale**: the user's code is the script by design; their data never becomes code (FR-017, FR-020). Probed shells: host has bash, sh, fish, python3 (no zsh); the runtime has bash, sh, python3.
- **Limit**: a script longer than 100 000 bytes is refused by the definition check (the kernel limits one argument to 128 KiB). **Ponytail**: raise the limit by writing the script to a file in the shared runtime folder only if users hit it.

## A12. Files and Folders details

- **Decision**: Get Folder Contents uses `os.scandir`, sorted by `str.casefold` of the name, and `os.walk(followlinks=False)` for subfolders (FR-012); hidden means a name starting with `.`, and hidden folders are not entered. Filter Files reads `os.stat` once per item; Kind uses `mimetypes.guess_type` (`image/`, `video/`, `audio/`, `text/`), an extension list for Archive (`zip 7z rar tar gz tgz bz2 xz zst`), and `is_dir` for Folder; sizes use decimal units (1 KB = 1000 bytes, like GNOME Files); "modified more than N days ago" compares with the run start time. Rename Files changes the stem only, except Replace text when the find text is not in the stem but is in the full name. Read Text File refuses files over 10 MB (10 000 000 bytes) before reading and decodes with `errors="strict"`.
- **Rationale**: standard library only; rules are pure functions in `actions/file_rules.py`, unit tested without files where possible.

## A13. Loop and Run Workflow need the runner

- **Decision**: both are definitions like any other, but they need three things from the runner that 001 does not offer yet (plan.md, Changes needed in 001): Loop raises the contract exception `RepeatRun(items)` and reads `ctx.pass_number` and `ctx.run_input`; the runner then starts again at the first action with those items and logs a run-level line "Pass <n>". Run Workflow calls `ctx.run_workflow(workflow_id, items) -> ItemList`, which the runner implements with the same control, stop, and deadline: before starting it loads the target and every workflow reachable through Run Workflow settings, and fails on a cycle ("This workflow calls itself.") or a depth over 5; an untrusted target fails with "Review this workflow before running it"; child log lines are logged under the parent action's index with the prefix `[<child name> <n>] `. No child run record and no child lock are written.
- **Rationale**: the runner is the only place that can repeat actions or nest a run under the same stop and timeout; a contract exception and one context method keep the runner free of per-action branches (001 Clear Structure).
- **Alternatives considered**: Loop and Run Workflow as runner special cases keyed by definition id (per-action branches in the runner); Run Workflow as a nested `bazzite-scheduler run` process (second lock and record, and stop and timeout across processes).
- **Run record**: with Loop, each action's log entry in `actions` holds its last pass; every pass is in `log`. No schema change.

## A14. Dialog and stop outcomes

- **Decision**: a person's Cancel in Ask for Confirmation or Ask for Text (and the default answer Stop when nobody can answer) raises the new contract exception `StopRun("<reason>")`, which the runner records as result `stopped` (FR-014). Loop's Stop answer is not a cancel: it ends the loop and the run goes on below the Loop (spec 20). An Ask for Text answer with Hide typing on is passed to `ctx.mark_secret(value)` before it is returned, so the redactor masks it in every later log line, event, and record (spec 18).
- **Rationale**: 001 can only end a run as stopped from the outside; an action needs one explicit way to do it.

## A15. Permissions

- **Decision**: exactly the spec's list: `--filesystem=home`, `--filesystem=/run/media`, `--filesystem=/var/mnt`, `--share=network`; portals need no entry. The dialog process needs 003's window permissions (`--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, `--device=dri`); if 002 is merged before 003, 002 adds those four lines (already listed for 003 in `specs/README.md`), so no new permission appears. No new runtime dependency.
