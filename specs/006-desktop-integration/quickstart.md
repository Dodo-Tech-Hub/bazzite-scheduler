# Quickstart: validate Desktop Integration end to end

Part A proves rendering, the Files script, sync, and the input check on macOS (level "tested"). Part B proves the entries, runs, and notifications on Bazzite, on the GNOME and the KDE image (level "run", SC-010). Templates: [contracts/](contracts/). Base setup and commands: `specs/001-workflow-core/quickstart.md`.

## Part A: macOS (no display)

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest tests/unit/triggers
```

Expected, all from unit tests:

| Check | Expected |
|-------|----------|
| Render every kind for both types | Dolphin, Files, and launcher content equals the templates; kind `nothing` gives a launcher without `MimeType` and `%F`; a Quick Action with `nothing` gives a sync problem and no entry |
| Parse each `Exec` by the Desktop Entry rules | exact argument list of the contracts; `%F` after `--` |
| Names with newline, control characters, `\`, leading space, `/`, leading `.`, trailing `~`, 300 characters, right-to-left text, emoji | `Name` is one line and escaped; script file names are cleaned, ≤ 200 bytes, not hidden; duplicates get ` (2)` in creation order |
| Run the rendered Files script with `sh`, fake `flatpak` first in `PATH`, SC-003 hostile names, from a folder with a hostile name | every name arrives once, unchanged, absolute, after `--`; no command runs |
| Same script with no arguments and `NAUTILUS_SCRIPT_SELECTED_URIS=sftp://h/x` | no run; the fake `flatpak` is called with `notify` and the constant JSON on stdin |
| `sync` on temporary folders: create, rename, kind change, type change, delete, untrusted | folders equal the desired set; 0 stale entries (SC-004, SC-005) |
| `sync` with a foreign file of the same name, a symbolic link at an entry path, an unmarked script, a hand-edited marked file | foreign file and link untouched and reported; hand edit overwritten |
| `sync([])` | every marked file removed, every other file untouched (SC-009) |
| `check_input` with no items, a relative path, a missing path, a PDF for `images`, a folder for `files` | the refusals of the data model; `None` for a valid selection |

## Part B: Bazzite

Build and install as in 001 quickstart B2. Check permissions:

```bash
flatpak info --show-permissions io.github.dodotechhub.bazzitescheduler
```

Expected: the 001 to 005 permissions plus `xdg-data/kio/servicemenus:create`, `xdg-data/nautilus/scripts:create`, `xdg-data/applications:create`.

Prepare a folder with hostile names (SC-003) and 1,000 small files:

```bash
mkdir -p ~/bs-test/many && cd ~/bs-test
touch 'a b.png' '"q".png' "it's.png" '$(id).png' '`id`.png' ';x.png' '%f.png' 'back\slash.png' -- '-rf.png' '--help.png' 'ünï.png' '日本.png' '😀.png'
touch "$(printf 'new\nline.png')"
for i in $(seq 1000); do touch "many/$i.txt"; done
```

### B1. GNOME image (Files and launcher)

| Step | Expected |
|------|----------|
| In the app, make a Quick Action "List Input" (receives files and folders, Dolphin and Files) with one action that logs its input; save | `ls -l ~/.local/share/nautilus/scripts` shows `List Input` as `-rwx------`; `~/.local/share/kio/servicemenus/bazzite-scheduler-<id>.desktop` exists as `-rwx------` (FR-013) |
| Files: select every file in `~/bs-test`, right-click, Scripts, List Input | one run; record trigger `Quick Action (Files)`, every path unchanged and in order (US1.2, SC-003) |
| Same on `~/bs-test/many` with all 1,000 selected | one run with 1,000 items (SC-007) |
| Run the generated List Input script from a terminal without arguments (GNOME Files 51 offers no Scripts menu on the folder background) | failure notification "Nothing was selected" |
| Open a network share in Files, select a file, run the script | notification about local files only; no run record |
| Change kind to image files, save; run on a `.txt` file in Files | no action runs; record `failed` / `input_not_accepted`; notification says it works only on image files (US1.4) |
| Quick Action with Run Shell Script `sleep 30`; start from Files | after 3 s "… is running" with Stop; Stop ends it, record `stopped`, notification gone (US2.1, US2.2) — test once with the editor closed |
| Quick Action whose script fails | failure notification within 2 s; Show Details opens the run record, also with the editor closed (US2.3, SC-006) |
| Start the 30 s workflow twice | second start: record `skipped` / `already_running` and a notification |
| "Show progress window" on | small window with name, current action, counts, Stop; closes on success (US2.5) |
| Application "Back Up Saves" (receives nothing) with Display Notification; save | in the app grid within 10 s, launching runs it, trigger `Application`, empty items (US3.1, SC-002); `desktop-file-validate` on the file passes |
| Application receiving PDF files | in "Open With" for a PDF, not for a PNG; runs on the PDF (US3.2, US3.4); "Open With" for an image with an Application of kind image files [verify] wildcard (research D5) |
| Pin it to the dash, rename the workflow, save | pin still launches, shows the new name (US3.5) |
| Rename, change type to Application, to Manual, delete | after each save the folders match; no leftovers (US4, SC-004) |
| Import a Quick Action file | no entry until the review is completed (US5, SC-005) |
| Delete an entry by hand, add a marked stray entry, restart the app | entry back, stray removed (US6.1, US6.2) |
| Preferences, "Remove all desktop entries" | no marked file left; the other app's entries in the same folders unchanged (US6.4, SC-009) |

### B2. KDE image (Dolphin and launcher; needs a KDE machine, the test machine runs the GNOME image)

Needs a KDE image of Bazzite (Risks in plan). Repeat the Dolphin rows of B1 with trigger `Quick Action (Dolphin)`, and also:

| Step | Expected |
|------|----------|
| Kind image files: right-click a PDF, and a mixed selection of an image and a PDF | entry hidden in both (US1.3) [verify] per-item match |
| Remove the executable bit from the service menu file by hand, reopen the menu, choose the entry | Dolphin refuses with “You are not authorized to execute this file.” (research D1); restart the app: bit restored, entry runs |
| Workflow name `Save & Run` | menu shows "Save & Run" [verify] accelerator handling |
| Notification buttons with the run process ended (Show Details) and while running (Stop) | both work [verify] research D8 |
| Drop PDF files on a panel launcher of a PDF Application | run with those files (US3.3) |
| Same entries switch: save on GNOME, rebase to KDE | Quick Action works in Dolphin without saving again (FR-013) |

## Reporting

State the level reached: "tested" after part A; "run" only after B1 and B2 pass. Record every **[verify]** result in research.md.
