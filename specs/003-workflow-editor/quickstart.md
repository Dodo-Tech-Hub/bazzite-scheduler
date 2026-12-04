# Quickstart: validate the Workflow Editor (003)

How to prove the editor works, from fast checks on the Mac to manual checks on the Bazzite test machine. Expected behavior is defined in [spec.md](spec.md); widget names and shortcuts in [contracts/ui-map.md](contracts/ui-map.md); view-model rules in [data-model.md](data-model.md). Setup of the engine, Flatpak build, and Sdk is in [../001-workflow-core/quickstart.md](../001-workflow-core/quickstart.md).

Levels reached (constitution): part A gives "builds" and "tested" for view-models; part B gives "tested" for widgets and "run" for headless UI flows; part C gives "run" in a real desktop session.

## Part A: macOS (every change)

Prerequisites: the repository with `uv`, as in 001.

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected:

- All view-model tests in `tests/unit/ui_model/` and `tests/unit/test_preferences.py` pass with no display; widget tests in `tests/ui/` are reported as skipped (no `gi` with Adw 1 in the venv).
- The architecture test passes: nothing under `ui/model` imports `gi`; nothing outside `ui` imports Gtk or Adw.
- mypy strict passes over `ui/` using `pygobject-stubs`.

Optional quick look at the window (not a gate, research R14): with Homebrew `gtk4`, `libadwaita`, and `pygobject3` installed by the developer, run `PYTHONPATH=src "$(brew --prefix)/bin/python3" -m bazzite_scheduler` with `XDG_DATA_HOME`, `XDG_STATE_HOME`, and `XDG_CONFIG_HOME` pointing at a temporary folder. Homebrew's Python must be 3.14 for this to work.

## Part B: Bazzite, headless (before a UI task is marked "run")

Prerequisites: the repository cloned in the home folder on the Bazzite machine, the distrobox with `uv` (001 quickstart), and the app Flatpak built and installed (001 quickstart, Build). Run in the distrobox; host commands go through `distrobox-host-exec`.

### B1. View-model tests and checks in the distrobox

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Expected: same as part A.

### B2. Widget tests inside the GNOME 51 runtime with broadway

The runtime has Python 3.14, GTK, libadwaita, and `gtk4-broadwayd`, but no pytest (research R14). Pytest comes from the distrobox venv.

```bash
distrobox-host-exec flatpak run --filesystem="$PWD" \
  --env=PYTHONPATH="$PWD/src:$PWD/.venv/lib/python3.14/site-packages" \
  --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 \
  --command=sh org.gnome.Platform//51 -c \
  'gtk4-broadwayd :5 & sleep 1; GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 -m pytest -m ui tests/ui; kill %1'
```

**[verify]** on first run that a runtime can be started with `flatpak run` like this; if not, run the same inside `flatpak run org.flatpak.Builder --run build-dir io.github.Dodo_Tech_Hub.BazziteScheduler.yml sh -c '...'`.

Expected: all `ui` tests pass. They use temporary XDG folders and fixture workflows (`tests/fixtures/workflows/ui/`), never the user's data, and cover at least:

| Spec | Widget test checks |
|------|--------------------|
| US2 | Start view lists fixtures newest first, search filters, empty state shows New and Import, a "Cannot open" row offers only Export and Delete, Delete asks and removes file and records, Import adds a "Needs review" workflow and opens it with the banner |
| US1 | New, Manual tile, Create opens an empty editor with the hint and the name field focused; Enter in the library adds after the selected card; Run with Emit Text and Run Test Command marks cards done with durations, status "Workflow completed in …", Log rows present; a failing command marks the card failed, scrolls to it, status "Workflow failed: <action>" |
| US3 | Notch texts and warning icons for match, Text to Files, mismatch, ignored, no input; disabled card dims and the notch below compares across it; Run blocked on a mismatch |
| US4 | Move Up and Down, Duplicate, Disable, Remove with toast and Undo; Undo and Redo through `win.undo` and `win.redo` restore every step; typing a word in a setting is one undo step |
| US5 | Run on an untrusted workflow opens the review dialog listing the script text and paths with "Deletes permanently" called out; Cancel leaves it untrusted and nothing runs; Trust and Run starts the run |
| US6 | Add a variable, Insert Variable puts `${name}` at the cursor, unknown `${name}` warns on the card, secret value masked |
| US7 | Step runs one action per press with status "Workflow paused" and the next card marked; Show when run dialog shows the card's settings and Continue uses the edited value for this run only; Cancel ends the run as stopped |
| US8 | Card accessible label and description strings; at 600 px wide the library is an overlay that closes after adding; F9, Ctrl+J, Ctrl+F toggle and focus the right regions |
| Edge cases | Kill-safe autosave (file updated within 1.5 s of an edit); file changed on disk reloads with the toast and empty undo; an external run (a CLI run started by the test) appears in the run selector and enables Stop; closing during a run asks "Stop the run and close?" |
| SC-006 | The 100-card fixture opens in under 2 s; add, move, remove each finish in under 200 ms (measured until the main loop is idle) |

### B3. Screenshots

```bash
distrobox-host-exec flatpak run --filesystem="$PWD" \
  --env=PYTHONPATH="$PWD/src" --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 \
  --command=sh org.gnome.Platform//51 -c \
  'gtk4-broadwayd :5 & sleep 1; GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 python3 tests/ui/screenshots.py build/screenshots; kill %1'
```

Then on the Mac: `scp -r dodolab@dodolab:<repo path>/build/screenshots ./build/`.

Expected PNGs, each in light and dark: start view, empty editor, editor at 1280x800 with a two-card workflow and the bottom pane, a mismatch warning, a failed run, the review dialog, the Show when run dialog, the narrow layout at 600x700 with the library open. Review them for SC-004 (library, type header, two cards, bottom pane, status line visible, no horizontal scroll) and for states shown with icon and text.

## Part C: Bazzite GNOME session (before release)

Prerequisites: the installed app Flatpak; a person at the Bazzite machine in the GNOME session on seat0 (the test machine runs the GNOME image, research Probe results).

1. Start the app from the app grid. Start it again: the same window comes to the front (FR-010).
2. Walk through the Independent Test of every user story in the spec with the mouse, including real drags from the library, card reordering by drag with edge scrolling on the 100-card fixture, and dropping a variable into a text setting.
3. Repeat stories 1 to 4 with the keyboard only, then with Orca on (Super+Alt+S): every control is announced by name, cards announce position, title, state, input kind, and warnings, run results and toasts are announced once (SC-002, FR-067, FR-068).
4. Switch Settings, Appearance between light and dark while the editor is open: all regions follow, states stay readable by icon and text (FR-069). Turn on Large Text in Accessibility: the layout switches to narrow earlier rather than clipping.
5. Resize the window to about 1280x800 and to 600 px wide; check FR-070 to FR-072. Take screenshots with Print Screen for the record.
6. Run a workflow, switch to another app before it ends: a desktop notification shows the result (FR-054).
7. Start a run of the open workflow from a terminal with `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <id>`: the editor shows "Running from Command line", the run selector lists it, and Stop ends it as stopped.
8. Close the window during an editor run: "Stop the run and close?" appears; Stop and Close leaves a run record with result stopped.

KDE Plasma (needs a KDE machine; the test machine runs the GNOME image): repeat steps 1 to 5 on a Bazzite KDE machine or VM when one is available (plan.md Risks).
