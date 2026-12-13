# Research: Desktop Integration (006)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. Facts marked **[probed]** were checked on 2026-12-04 on the Bazzite test machine (`ssh dodolab@dodolab`, image `bazzite-gnome-45.20261125`, GNOME Shell 51.1, Nautilus 51.1, Flatpak 1.18.4, xdg-desktop-portal 1.22.1 with the `gnome` and `gtk` backends, desktop-file-utils 0.28, libnotify 0.8.9) or read from the upstream source named; facts marked **[verify]** must be checked during implementation (quickstart part B). Architecture, layout, and tooling come from `specs/001-workflow-core/research.md` and are not changed here.

The test machine runs the **GNOME image** **[probed]**: Plasma, Dolphin, and KIO are not installed, so every KDE fact below is from KDE documentation and the format used by other apps, and is **[verify]** on a KDE image. The results from a Plasma 6.8 container are at the end of D12.

## D1. Dolphin service menu: format and location

- **Decision**: one file per Quick Action at `~/.local/share/kio/servicemenus/bazzite-scheduler-<workflow-id>.desktop`, mode `0700` (owner read, write, execute). Content: a `[Desktop Entry]` group with `Type=Service`, `Name`, `X-KDE-ServiceTypes=KonqPopupMenu/Plugin`, `MimeType=<from the kind table>`, `X-KDE-Protocols=file`, `Actions=run`, preceded by the shared marker line (001 research R24); and one `[Desktop Action run]` group with `Name`, `Icon`, and `Exec`. Template: [contracts/dolphin-service-menu.md](contracts/dolphin-service-menu.md).
- **Executable bit**: required. KIO on KF 6.33 still shows a service menu from a user folder when the file is not executable, but refuses to run it with “You are not authorized to execute this file.” Another app on the test machine writes its service menus as `-rwx------` **[probed]**. Mode `0700` meets the rule and keeps the owner-only rule of 001 (research R9).
- **Location**: `~/.local/share/kio/servicemenus/` is the KF6 user folder for service menus (KF5 also read `~/.local/share/kservices5/ServiceMenus/`, which Plasma 6 no longer reads). The folder exists on the test machine even on GNOME, created by another app **[probed]**. KIO reads the folder when the menu opens, so no cache rebuild is needed (SC-001) **[verify]**.
- **Filtering**: `MimeType` filters by kind (Dolphin shows the action only when every selected item matches) and `X-KDE-Protocols=file` hides it for non-local items (FR-010, edge case "Remote and virtual locations") **[verify]** that the match is checked for every item of a mixed selection.
- **`X-KDE-ServiceTypes`**: KF6 no longer needs it, but older and current examples keep it and KF6 ignores it; keeping it costs one line and avoids a dependency on the exact KF6 minor version **[verify]**.
- **Alternatives considered**: one shared file with one action per workflow (one bad workflow name or write error would break every entry, and rename means rewriting all); `X-KDE-Submenu` grouping (spec: placement follows Dolphin's default); file names from the workflow name (rename would leave stale files; the ID keeps the name stable, FR-016).

## D2. GNOME Files (Nautilus) scripts

- **Version**: Nautilus **51.1** on the GNOME image **[probed]**. Behavior below is read from `src/nautilus-files-view.c`, `src/nautilus-scripts-monitor.c`, and `src/nautilus-program-choosing.c` on the Nautilus `main` branch (2026-12).
- **Decision**: one executable POSIX `sh` script per Quick Action at `~/.local/share/nautilus/scripts/<menu name>`, mode `0700`. The file name is the menu name, because Nautilus shows the display name of each script. Template: [contracts/files-script.md](contracts/files-script.md).
- **What Nautilus does** (source):
  - The Scripts menu lists files in the scripts folder that are launchable (executable bit) and not hidden; hidden means a leading `.` or a trailing `~` (backup file). Folders become submenus. Items are sorted by display name.
  - Arguments: for each selected file, the path relative to the shown folder, or the absolute path when no relative path exists (search results, Recent, Starred). GVFS can supply local-looking paths even for remote items. The script checks every supplied URI for a local file prefix before using any path.
  - Working folder: the shown folder when it is local; otherwise unchanged.
  - Nautilus quotes arguments, but on GNOME 51 the launch step expands desktop field codes. A selected `%F` became an empty argument and `%%` became `%`. The encoded URIs retained `%25F` and `%25%25`.
  - Environment: `NAUTILUS_SCRIPT_SELECTED_FILE_PATHS` and `NAUTILUS_SCRIPT_SELECTED_URIS` (newline-separated), `NAUTILUS_SCRIPT_CURRENT_URI`.
  - Scripts show for every selection. GNOME Files 51 did not offer Scripts on the folder background.
- **Script logic**: ordinary relative arguments get a `$PWD/` prefix. When `NAUTILUS_SCRIPT_SELECTED_URIS` contains `%25`, the script recovers the whole selection in order from local file URIs. It disables globbing, splits only at literal newlines, checks the count against the original arguments, and passes the encoded URIs separately after `--`. The CLI decodes each URI exactly once. This preserves encoded newlines and literal strings like `%20` without evaluating file names. With no arguments, nonempty URIs trigger the local-only notification through the hidden `notify` command. With no URIs either, the run fails with "Nothing was selected" (FR-033).
- **Name cleaning** (FR-053, edge cases): remove control characters (C0, C1, DEL), replace `/` with `-`, remove leading `.` characters and trailing `~` characters (both would hide the script), trim spaces, cut to 100 characters and to 200 UTF-8 bytes (file names are limited to 255 bytes, room is left for a ` (99)` suffix); an empty result becomes `Workflow`. Duplicate menu names get ` (2)`, ` (3)`, … in order of workflow creation time, then ID, so the suffix is stable across app starts.
- **Kind check**: Files cannot filter, so the runner checks kind and locality before the first action (FR-032, D7).
- **Alternatives considered**: `NAUTILUS_SCRIPT_SELECTED_FILE_PATHS` (newline-separated: a file name with a newline splits into two items; FR-050 forbids it); decoding URIs in shell code (the runner already has a strict UTF-8 decoder); a Nautilus Python extension (`nautilus-python` is not installed on Bazzite and cannot be layered); a `.desktop`-style action file (Nautilus has no such mechanism).

## D3. Launcher entries (Application type)

- **Decision**: one file per Application at `~/.local/share/applications/bazzite-scheduler-<workflow-id>.desktop`, mode `0600`, with `Type=Application`, `Name`, `Comment`, `Icon`, `Exec`, `MimeType` (left out for kind "nothing"), `Categories=Utility;`, `Terminal=false`, `StartupNotify=false`, and the shared marker line on line 1 (001 research R24). Template: [contracts/launcher-entry.md](contracts/launcher-entry.md).
- **File name from the ID**: the desktop file ID is what docks and panels pin, so it must not change on rename (FR-016). Launcher files need no executable bit (only "untrusted" launchers on the KDE or GNOME *desktop folder* do).
- **Kind "nothing"**: no `MimeType` and no `%F` in `Exec`, so the entry is not in "Open With" (US3.4) and files dropped on it are not passed.
- **No `--file-forwarding`**: Flatpak's own exported entries use `@@ %F @@` to pass files through the document portal, which rewrites paths to `/run/user/<uid>/doc/…`. The spec requires real paths, and the app already has the shared file access (`--filesystem=home`, `/run/media`, `/var/mnt`), so `%F` is passed directly.
- **Alternatives considered**: `DBusActivatable=true` per workflow entry (needs one D-Bus service file per workflow, outside the permitted folders); exporting entries through the Flatpak manifest (static, cannot follow user workflows).

## D4. `Exec` line and desktop-entry quoting

- **Decision**: every entry runs exactly
  `flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run --trigger <trigger> <workflow-id> -- %F`
  where `<trigger>` is `"Quick Action (Dolphin)"` (quoted) or `Application`, and the Files script uses `"$@"` in place of `%F` with `"Quick Action (Files)"`. The order of `run` arguments follows 001 [contracts/cli.md](../001-workflow-core/contracts/cli.md) (options may precede the workflow reference; everything after the first `--` is a path).
- **Why it is safe** (FR-050, FR-051):
  - The only variable part is the workflow ID, checked against the UUID v4 pattern before rendering; the trigger name is one of three constants; the app ID is a constant.
  - Desktop Entry Specification, "The Exec key": arguments with reserved characters (space, `"`, `'`, `\`, `>`, `<`, `~`, `|`, `&`, `;`, `$`, `*`, `?`, `#`, `(`, `)`, backtick) must be enclosed in double quotes, and inside double quotes `"`, backtick, `$`, and `\` must be backslash-escaped; on top of that the value is a desktop-entry string, where a literal `\` is written `\\`. The trigger names contain only spaces and parentheses, so plain double quotes are enough, and no backslash ever appears. A unit test renders every entry and parses `Exec` with these rules to prove the argument list is the expected one.
  - `%F` is a field code: the launcher (GLib `GDesktopAppInfo`, KIO `DesktopExecParser`) expands it to one argument per file and starts the program without a shell, so names with spaces, quotes, newlines, `$( )`, `;`, `%`, `\`, or a leading `-` arrive as one argument each. `--` before `%F` makes a name like `--help` a path, not an option (FR-050).
  - `flatpak run` stops parsing its own options at the app ID and passes every later argument unchanged to the command.
- **`flatpak` from `PATH`**: as the task asks, and so tests can put a fake `flatpak` first in `PATH` to record the argument list. Flatpak's own exported entries use `/usr/bin/flatpak` **[probed]**; on Bazzite `flatpak` is always `/usr/bin/flatpak`, and both desktops start launchers with a session `PATH` that contains `/usr/bin` **[probed]** (GNOME Shell).
- **No `--branch` or `--arch`**: the app is installed once per user; the entry follows whichever branch is installed.
- **Text values** (FR-052): `Name`, `Comment`, and `Icon` are desktop-entry strings: control characters are removed first, then `\` becomes `\\`, and a leading space becomes `\s`. Nothing else is written from user text. On KDE, `&` in a menu `Name` may be shown as a keyboard accelerator **[verify]**; if so, the Dolphin `Name` doubles `&` (`&&`).
- **Alternatives considered**: a wrapper script in `~/.local/bin` (one more place to write and a new permission); passing the workflow name (breaks on rename, FR-015).

## D5. Kind to MIME table

| Kind (file value) | Dolphin `MimeType` | Launcher `MimeType` | Runner check (D7) |
|-------------------|--------------------|---------------------|-------------------|
| `files_and_folders` | `all/all;` | Files list plus `inode/directory;` | exists |
| `files` | `all/allfiles;` | `application/octet-stream;`, PDF and the four media lists below | exists, not a folder |
| `folders` | `inode/directory;` | `inode/directory;` | a folder |
| `images` | `image/*;` | Common image types from `_IMAGES` | content type starts with `image/` |
| `audio` | `audio/*;` | Common audio types from `_AUDIO` | `audio/` |
| `video` | `video/*;` | Common video types from `_VIDEO` | `video/` |
| `pdf` | `application/pdf;` | `application/pdf;` | `application/pdf` |
| `text` | `text/*;` | Common text types from `_TEXT` | `text/` |
| `nothing` | not allowed | left out | none |

- `all/all` and `all/allfiles` are KDE pseudo types (all items, all non-folders).
- On Bazzite GNOME 51, GIO missed wildcard registrations and the generic `application/octet-stream` registration for common files. Launchers therefore list common types explicitly (T097). Formats outside these lists may be absent from Open With. Dolphin service menus keep their original filters.
- The table is a constant in code; the entry never contains free text from the user (FR-054).

## D6. Refreshing the desktop (FR-018)

- **Decision**: after any change in `~/.local/share/applications`, run `update-desktop-database -q <that folder>` on the host through the host bridge, best effort (a missing program or an error is ignored and logged as a warning, never shown as a failure). Nothing is run for service menus and scripts.
- **Rationale**: GNOME Shell and GLib watch the applications folders and parse `MimeType` from the files themselves, and KDE's `ksycoca` rebuilds itself when the folders change, so new launchers show without any command **[verify]** (SC-002). But other tools (`xdg-mime`, `xdg-open` fallbacks) read `mimeinfo.cache`, and the folder already holds one written by another app **[probed]**; leaving it stale would make "Open With" differ between tools. `update-desktop-database` is on the host **[probed]** (desktop-file-utils is in every Fedora Atomic image); it is not in the GNOME runtime, which is why it goes through the bridge (001 contract, host commands only through `host.bridge`). KIO and Nautilus read their folders when a menu opens or through a folder monitor, so no refresh is needed **[probed]** for Nautilus (scripts monitor in source).
- **Alternatives considered**: `kbuildsycoca6` (KDE rebuilds on its own; it would be a second host program for no gain); no refresh at all (stale `mimeinfo.cache`).

## D7. Input check of a Quick Action run (FR-032, FR-033)

- **Decision**: a pure function `check_input(workflow, items, content_type)` in `triggers/desktop_input.py` returns `None` or a refusal `(reason, message)`:
  1. no items: `nothing_selected`, "Nothing was selected.";
  2. any item that is not an absolute path: `input_not_accepted`, "“<name>” works only on files on this computer."; a path that is missing or outside the sandbox's folders: `input_not_accepted`, "“<name>” could not open a selected item. Use files in your home folder or on a connected drive."; an encoded selection from Files that cannot be decoded safely: `input_not_accepted`, "The selection could not be read safely.";
  3. any item that does not match the kind (D5): `input_not_accepted`, "“<name>” works only on <kind label>.".
  `content_type(path)` is injected: the desktop-run module passes a function that calls `Gio.File.query_info("standard::content-type")`, which uses the same shared-mime-info database and content sniffing as the file managers; unit tests pass a dictionary. The engine stays free of `gi`.
- **Where it runs**: `engine.launch.start_run` calls it after the workflow lock is taken and before `RunStarted`, through a new optional parameter (Changes needed in 001), and only for the triggers `Quick Action (Dolphin)` and `Quick Action (Files)`. A refusal writes a run record `failed` with the reason and runs no action.
- **Application runs are not checked**: the spec requires the check only for Quick Actions (FR-032); "Open With" already filters by type.
- **Rationale**: one check for both file managers (Dolphin already filters, so the check passes there); the reason codes keep the record readable; injection keeps the rule unit tested on macOS.
- **Alternatives considered**: `mimetypes` from the standard library (extension only, its table differs from shared-mime-info, so Dolphin could show an entry that the check then refuses, for example `.heic`); parsing `/usr/share/mime/globs2` (about 40 lines and still no sniffing).

## D8. Progress and errors of a headless desktop-started run (FR-035 to FR-038)

- **Reconciliation**: this path (Gio notifications sent from `ui`, buttons `app.show-run` and `app.stop-run` handled by the D-Bus activatable editor app) is the app's one notification path (001 research R22); notifications are built by the shared `ui/notifications.py`. The input check runs as `DesktopInputHooks.before_start` returning `Fail` (001 research R20).
- **Decision**: when `bazzite-scheduler run` gets one of the three desktop trigger names, `cli.main` hands the run to `ui.desktop_run` (lazy import, the same pattern 003 uses to open the editor when no command is given). That module:
  - creates a `Gio.Application` (an `Adw.Application` only when the progress window is on) with the app ID and the flag `NON_UNIQUE`, so it never becomes the editor's primary instance;
  - runs `engine.launch.start_run` in a worker thread with the input check (D7) and an observer that forwards events to the GLib main loop with `GLib.idle_add`;
  - after 3 s, if the run is still active, sends `Gio.Notification` id `running-<workflow-id>`: title "<workflow name> is running", button "Stop" with action `app.stop-run` and target `<workflow-id>`;
  - when the run ends, withdraws `running-<workflow-id>`; if the result is `failed`, sends id `failed-<workflow-id>`: title "<workflow name> failed", body "<failed action name>: <one-sentence reason>" (or the refusal message of D7), button and default action "Show Details" with action `app.show-run` and target `"<workflow-id>/<run-id>"`; if the result is `skipped` with `already_running`, sends id `skipped-<workflow-id>` "<workflow name> is already running."; on success, nothing (FR-037);
  - with "Show progress window" on, shows `ui.progress_window` (D9) as well;
  - exits with the 001 exit code once the run has ended and the window (if any) is closed.
- **How the buttons work** (Assumption: buttons work while the app is not open): inside Flatpak, `Gio.Application.send_notification` goes through the notification portal (version 1 on the test machine **[probed]**, which supports buttons with an action and a target). When a button is pressed, the portal backend activates the action on the app by D-Bus: GNOME (`xdg-desktop-portal-gnome`) calls `org.freedesktop.Application.ActivateAction` on the app ID, which D-Bus-starts the editor app if it is not running, provided the app's desktop file has `DBusActivatable=true` and Flatpak exports its D-Bus service file (it does for other apps on the test machine **[probed]**). The editor app (003) implements `app.stop-run(s)` by calling `engine.launch.stop_run(workflow_id)` (the same code as `bazzite-scheduler stop`, FR-035) and `app.show-run(s)` by opening the run record; when started only for an action it opens no window and quits after it. The desktop-run process also implements `app.stop-run` (it calls `control.stop()`), so Stop works too where a backend sends `ActionInvoked` back to the sending process instead of activating the app (xdg-desktop-portal-kde on Plasma 6 **[verify]**).
- **Rationale**: `Gio` comes from the runtime (no new dependency), picks the portal automatically, and handles both the GNOME and KDE backends; the engine and CLI stay `gi`-free because only `ui` imports it.
- **Alternatives considered**: host `notify-send --wait --action` through the bridge (the notification would belong to "notify-send" on the host, not to the app, and the button only works while the process waits); raw D-Bus calls to `org.freedesktop.portal.Notification` from the CLI (needs `Gio` anyway, or a D-Bus client in the standard library, which does not exist); making the editor app run desktop-started runs (contradicts FR-039, the entry calls the runner directly).
- **Risk**: if the KDE portal neither activates the app nor sends `ActionInvoked` after the desktop-run process has exited, "Show Details" on a failure notification does nothing on KDE **[verify]**. Fallback if needed: keep the desktop-run process alive for 60 s after a failure to handle the button itself (`ponytail:` comment).

## D9. Progress window (FR-038)

- **Decision**: `ui/progress_window.py`, one small `Adw.Window` (360 px wide) with the workflow name as title, a label for the current action, "<finished> of <total> actions", a `Gtk.ProgressBar`, and a Stop button (icon and label) that calls `control.stop()`. It closes itself on success; on failure it shows the error and a "Show Details" button and stays until closed. It is off by default and is the only new window of this feature (constitution Low-Effort UX: justified by FR-038, opt-in).

## D10. Resync (FR-020 to FR-027)

- **Decision**: one reconcile function `sync(workflows)` that makes the three folders match the full list of stored workflows, used for every case: after a save, after a delete, after a type change, after a trust review, on app start, and with an empty list for "Remove all desktop entries". It:
  1. renders the desired entries from every trusted workflow of type `quick_action` or `application` (pure, `triggers/desktop_entries.py`);
  2. scans the three folders for owned files with 001's `storage.owned_files.owner_of` (research R24 there: `bazzite-scheduler-<uuid>.desktop` files with the marker on line 1, and regular files in the scripts folder with the marker on line 2 after `#!/bin/sh`); only regular files are read (`os.lstat`, never through a link), at most 64 KiB;
  3. removes marked files that are not desired; writes desired files whose content or mode differs (atomic write of 001 with the entry's mode); never writes over or removes a path that is a symbolic link or an unmarked file, and reports it instead (FR-055, edge cases);
  4. deletes copied icon files whose workflow no longer exists;
  5. runs D6 if the applications folder changed;
  6. returns the problems per workflow and place, which 003's header shows with "Try Again" (FR-027).
- **Rationale**: tens of workflows make a full reconcile cost a few milliseconds, and one code path covers rename, kind change, type change, delete, stray entries, and hand edits (SC-004). The workflow store stays the only source of truth.
- **Who calls it**: the editor app (003) after each save, delete, type change, and review, and once at start; never the headless runner. A trust confirmation made in a terminal (001 `run` review) creates entries at the next app start or save; this is accepted and documented.
- **Alternatives considered**: per-workflow incremental updates (needs a second code path for start-up and duplicate-name suffixes); a manifest file listing what was written (one more file to keep consistent; the marker already identifies our files).

## D11. Paths inside the sandbox

- **Decision**: the host data folder is `$HOST_XDG_DATA_HOME` when Flatpak sets it, else `$HOME/.local/share` inside Flatpak; outside Flatpak `$XDG_DATA_HOME` or `$HOME/.local/share`. The three entry folders are `<host data>/kio/servicemenus`, `<host data>/nautilus/scripts`, and `<host data>/applications`. `XDG_DATA_HOME` is not set in the host session **[probed]**, so on Bazzite this is `~/.local/share`, which the three `xdg-data/…:create` permissions expose at the same path. Inside the sandbox `XDG_DATA_HOME` points to `~/.var/app/<app-id>/data`, which is why it cannot be used.
- **Copied icons**: `$XDG_DATA_HOME/bazzite-scheduler/icons/<workflow-id>.png|.svg` (inside `~/.var/app/<app-id>/data`). The host desktop reads it at the same absolute path, because `~/.var/app` is in the real home.
- **App default icon**: the themed name `io.github.dodotechhub.bazzitescheduler`, which Flatpak exports to the host icon theme.

## D12. Probe log (2026-12-04, read-only)

| Probe | Result |
|-------|--------|
| `/etc/os-release` | `VARIANT_ID=bazzite-gnome`, Fedora 45 base |
| `rpm -q plasma-workspace dolphin kf6-kio` | not installed (GNOME image) |
| `rpm -q nautilus` | `nautilus-51.1-2.fc45` |
| `gnome-shell --version` | GNOME Shell 51.1 |
| `XDG_CURRENT_DESKTOP` (gnome-shell environment) | `GNOME` (empty in an SSH session) |
| `XDG_DATA_HOME` in the session | not set |
| `ls -la ~/.local/share/kio/servicemenus` | exists, holds another app's entries as `-rwx------` |
| `ls -la ~/.local/share/nautilus/scripts` | exists (`drwx------`), holds another app's scripts as `-rwx------` |
| `~/.local/share/applications/mimeinfo.cache` | present (written by another tool) |
| `command -v update-desktop-database notify-send gdbus desktop-file-validate` | all in `/usr/bin` |
| `command -v kbuildsycoca6` | not found (GNOME image) |
| Notification portal `version` | 1; backends `gnome` (preferred) and `gtk` |
| Flatpak exported apps | `DBusActivatable=true` entries with matching `share/dbus-1/services/*.service` files |
| `flatpak run --help` | has `--cwd`, `--file-forwarding` (not used) |

### Cloud cross-check (2026-12-11)

Debian 13's `desktop-file-validate` 0.28 accepted the Application template with and without the ownership marker. The Dolphin template produced identical diagnostics both ways. The generic validator reported the missing top-level `Name` and rejected `MimeType` and `Actions` on the KDE `Service` type. This checks the effect of the marker in Cloud. T010 and the Dolphin behavior check on KDE remain open.

### Bazzite GNOME verification (2026-12-13)

- D1 and R24 (T010, T059, T094). Fedora 45 `desktop-file-utils-0.28-8.fc45` produced identical results with and without the leading marker on both templates. All nine launcher kinds passed. Adding the top-level `Name` removed the missing-key error. The generic validator still rejects KDE's `all/all` pseudo type and the `MimeType` and `Actions` keys on `Type=Service`. KIO menu visibility still needs KDE.
- D5 (T095–T097). In an isolated applications directory, `Gio.AppInfo.get_all_for_type` missed PNG, MP3, MP4 and plain text with wildcard entries. With explicit types, both the GIO query and `gio mime` found the matching Application and both general file kinds for those four formats and PDF. Neither the PDF launcher for PNG nor the launch-only workflow appeared. The Files dialog and launch results are below.
- The installed user Flatpak listed all three new permissions. In a temporary profile, terminal review of an imported Quick Action installed both entries. Direct runs with the Files trigger preserved 22 unusual paths and 1,000 numbered paths in order. These checks bypassed the Nautilus menu.
- GNOME 51 Broadway tests used temporary home and XDG directories. They covered creation and mode 0700, conversion, import review, duplicate menu names, foreign files, links, retry, startup repair, Preferences cleanup and the optional progress window. Launcher pinning, drag and drop, and KDE checks remain open.

### Nautilus menu checks (2026-12-13)

The checks ran Nautilus in a private Mutter session on the Bazzite GNOME host. The generated entries used a temporary home. A test wrapper passed the generated command arguments to the source runner instead of launching the installed Flatpak. This kept test data and notifications separate from the active desktop.

A separate check inside the installed Flatpak passed the generated script arguments to the packaged runner. All eight paths arrived unchanged, including `%F`, a newline, and `%%` when a distinct `%` file existed alongside it.

- T056, T057, T111, T112. After URI recovery, a single selection of 22 unusual names, including percent codes and a newline, produced one successful record with every path in Nautilus order. Scripts listed both “Resize Photos” and “Resize Photos (2)”. List Input recorded one Quick Action (Files) run with all 1,000 paths in selection order. A rename held unsaved in the editor left the old script and run name intact until save.
- T095, T096. Open With offered the PDF launcher for a PDF and the image launcher for a PNG. Neither appeared for the other type. The launch-only workflow appeared in neither list. Each launch produced exactly one successful Application record with the selected path.
- T077, T080. An isolated D-Bus notification receiver observed no notice for a successful selection. Starting a 30-second shell action twice produced an already-running notification and a skipped record with reason `already_running`.

### GNOME Shell 51.1 and installed Flatpak (2026-12-13)

These checks used a private GNOME Shell session, temporary profiles and a private session bus. Launch commands targeted the installed Flatpak with network and host command access disabled. Files accessed the loopback WebDAV share on the host.

- T058. Files supplied a GVFS path alongside a `dav://` URI. Before the fix the workflow ran. After checking every URI, the local-files-only notification appeared and the installed app's record count stayed at four.
- D8 (T075, T076). With the editor closed, the running notice appeared 3.40 seconds after the Files menu action. Clicking Stop ended the 30-second run, recorded `stopped` and cleared the notice. The failure notice appeared in 0.40 seconds. Show Details activated the editor through D-Bus and opened the matching timestamp and status 7 error in Run Log.
- T079 (partial). Files offered no Scripts submenu on the folder background. Direct invocation with no arguments reported “Nothing was selected.” A text file selected in Files produced the image-only refusal. Both source checks recorded failures without running an action.
- D6 (T093, T098). Back Up Saves appeared in the app grid 5.83 seconds after saving and passed desktop-file-validate. The pinned PDF launcher kept its ID and updated its name after rename. Clicking both launchers with the installed Flatpak recorded successful Application runs with zero inputs.
- Assumptions (T099). Dragging a PDF from Files onto the pinned PDF launcher in the GNOME 51.1 overview produced no launch. Use Open With to pass files on this desktop.

### Installed Flatpak input checks (2026-12-13)

The generated Files script ran against the rebuilt user Flatpak with temporary app data. A private session bus recorded the notification portal calls, so this checks what the app sent, not how GNOME Shell drew it.

- T079. On an image-only Quick Action, the script without arguments sent “Nothing was selected.” and recorded `failed` / `nothing_selected`. A text file, and a PNG selected together with a text file, each sent “works only on image files” and recorded `failed` / `input_not_accepted`. No action ran in these three cases. A PNG with a space in its name succeeded without a notification. The folder background cannot start a Quick Action in GNOME Files 51, because it offers no Scripts menu there.
- The rebuilt Flatpak exports the corrected app icon unchanged.

### Plasma container checks (2026-12-13)

These checks ran on the Bazzite GNOME host in a rootless Podman container without network access: Fedora 45 packages with Plasma 6.8.4, Dolphin 26.12.0 and KF 6.33. KWin used a virtual 1280×800 output and the host's render node. A fake-input client made real clicks, drags and key presses. The host's user Flatpak installation was mounted read-only, so from the notification checks on, the installed app ran behind KDE's own portal. The first menu checks (D1, D4) used the generated entries with a stand-in `flatpak` command that started the source runner. This is not a Bazzite KDE image.

- D1 (T060, T061). Entries appeared in and left the menu while Dolphin stayed open. An image-only action was shown for images, and hidden for a PDF and for an image selected together with a PDF. When more than three actions match, Dolphin moves them into an Actions submenu. With the installed app, 17 unusual names, including `%F`, `%%.png` and a newline, arrived unchanged in one run with trigger Quick Action (Dolphin).
- D1 (T062). The entries were hidden for the same files opened over SFTP.
- D1 (T131). Without the executable bit the entry was still shown, but Dolphin refused to run it. Starting the app restored mode 0700.
- D1. Dolphin also listed an entry without `X-KDE-ServiceTypes`, so the key is not needed on this version. It stays for older ones.
- R24 (T063). Dolphin listed and ran entries with the marker line before `[Desktop Entry]`.
- D4 (T064). `Save & Run` and `Save&Run` were both shown as typed. `&` is not doubled.
- D5, D6 (T100). A new Application was found in the start menu within 5.4 seconds of its entry file being written, and ran with no items. The PDF Application was offered for a PDF and not for a PNG.
- T101. Two PDF files dropped on the pinned launcher started one run with both paths.
- D8 (T081, T082). Stop ended a 30 second run and recorded `stopped`. Show Details started the editor after the run process had exited and opened the matching record, so the fallback is not needed. Plasma kept the failure notification open over the log, so the app now withdraws it (T149).
- T115. In the editor, a rename, a kind change, a change to Application and a delete each updated the entries with no leftovers.
- The Change Type dialog was taller than the 1280×800 screen, with its buttons out of reach, and a double-click on a tile did nothing. Both are fixed (T147, T148).

### Bazzite KDE image checks (2026-12-13)

These checks used a container of the published image `ghcr.io/ublue-os/bazzite:stable` (45.20261207: Plasma 6.8.4, Dolphin 26.08.3, KIO 6.32), with the installed Flatpak mounted read-only and no network. The machine was not rebased or booted into that image.

- T132. A private GNOME Shell session on the Bazzite GNOME host changed a Manual workflow to a Quick Action in the editor. The same home folder was then opened in the KDE image without starting the app. Dolphin offered the action and ran it with the selected file.
- T139. On GNOME, opening the workflow, changing its type and running it from Files took 9 steps and 28 seconds at about 3 seconds per step. This was scripted.
- T140. The Dolphin rows of B1 and the B2 rows passed: filtering for a PDF and a mixed selection, 17 unusual names, 1,000 files in one run, SFTP hiding, `Save & Run`, the executable bit and its repair, Stop, Show Details, an already-running second start, the progress window, the start menu within 6.4 seconds, and two PDFs dropped on a pinned launcher.
- Dolphin needs time to start any service menu action on a large selection. In this container our action started after 8.5 seconds for 300 files and 28 seconds for 1,000. A plain entry that only counts its arguments took 8.3 and 31 seconds, so the delay is not from this app.
- The app crashed on its first toast in the private GNOME session, which had no accessibility bus. GTK then uses a test context whose announce function is null. The app now skips the announcement there (T150).
