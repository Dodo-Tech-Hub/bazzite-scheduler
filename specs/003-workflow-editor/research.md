# Research: Workflow Editor (003)

Phase 0 output of `speckit-plan`. Each decision lists what was chosen, why, and what was rejected. Runtime, layout, and tooling come from 001 ([../001-workflow-core/research.md](../001-workflow-core/research.md)) and are not repeated: GNOME 51 runtime, Python 3.14, GTK 4.24, libadwaita 1.10, PyGObject 3.58, setuptools build, uv, pytest, Ruff, mypy `--strict`.

Facts marked **[probed]** were checked on 2026-12-04: on the Bazzite test machine over `ssh dodolab@dodolab` (read-only), or in Homebrew metadata on the Mac (`brew info`, nothing installed). Facts marked **[verify]** must be checked during implementation.

## Probe results

| Probe | Result |
|-------|--------|
| Bazzite image | Bazzite 45.20261125, Silverblue (GNOME) variant **[probed]** |
| Desktop session on seat0 | `Type=wayland`, active, GNOME Shell 51.1 running **[probed]**; the SSH session itself is `tty` with no `XDG_CURRENT_DESKTOP` |
| Installed runtimes | `org.gnome.Platform` 49, 50, 51 **[probed]**; `org.gnome.Sdk//51` and `org.flatpak.Builder` are not installed yet (001 quickstart installs them) |
| `org.gnome.Platform//51` `/usr/bin` | has `python3.14`, `gtk4-broadwayd`, `broadwayd`, and `blueprint-compiler` **[probed]** |
| `org.gnome.Platform//51` site-packages | `gi` (PyGObject 3.58.1), `cairo`, `blueprintcompiler`, `setuptools` 83; no `pytest` **[probed]** |
| Typelibs in the Platform | `Gtk-4.0.typelib`, `Adw-1.typelib` under `lib/x86_64-linux-gnu/girepository-1.0` **[probed]** |
| Orca on the host | `/usr/bin/orca` present **[probed]** |
| Homebrew (macOS) | `gtk4` 4.24.2, `libadwaita` 1.10.0, `pygobject3` 3.58.1, `blueprint-compiler` 0.22.2 available, none installed **[probed]** |
| KDE Plasma image | not available on the test machine (it runs the GNOME image) **[probed]** |

## R1. How the UI is built: Python code, no `.ui` files, no Blueprint

- **Decision**: every widget is built in Python code in the `ui` package. No GtkBuilder `.ui` files, no Blueprint, no GResource.
- **Rationale**: most of the editor is generated from data at run time (setting rows from the settings schema, cards from the workflow, library rows from the registry, log rows from events), so it is code in any case; only the window frame is static. One language keeps one way per job (constitution, Clear Structure), mypy checks every widget property and signal handler, and the 001 build stays a plain setuptools package (001 R2) with nothing to compile.
- **Alternatives considered**: GtkBuilder XML: verbose, signal handlers named by strings that mypy cannot check, and the dynamic parts still need code, so there would be two ways to build widgets. Blueprint: nicer syntax, and `blueprint-compiler` ships in `org.gnome.Platform//51` **[probed]** and Homebrew **[probed]**, but it still needs a compile step: either at build time (meson, which 001 R2 names as a planned restructure) or at app start (a subprocess, which only `host/bridge.py` may start). Neither pays off for a frame of a few hundred lines.
- **Revisit when**: a designer edits layouts, or the static frame grows past about 1000 lines. Then switch to Blueprint with meson as one restructure (001 R2).

## R2. Widgets per region

- **Decision**: standard libadwaita 1.10 widgets only; no custom drawing. The full widget tree is in [contracts/ui-map.md](contracts/ui-map.md).

| Region | Widget | Why |
|--------|--------|-----|
| App and window | `Adw.Application` (single instance through its application id), `Adw.ApplicationWindow` | GApplication uniqueness gives FR-010 for free; the window hosts breakpoints. |
| Start view and editor view | `Adw.NavigationView` with two `Adw.NavigationPage`s (`workflows`, `editor`) | In-place navigation with a back button and Alt+Left built in (Clarifications, FR-005). |
| Page frames | `Adw.ToolbarView` with `Adw.HeaderBar` on top and the status line as bottom bar | Standard header bar as toolbar (FR-015, Layout). |
| Start view list | `Gtk.ListBox` with `boxed-list` style, custom rows, `Gtk.SearchEntry` in a `Gtk.SearchBar`, `Adw.StatusPage` for the empty state | Tens of rows; ListBox filter function is enough. |
| Library sidebar, wide window | `Gtk.Paned` (library, editor content) inside `Adw.MultiLayoutView` | Paned gives the drag-to-resize edge and keyboard resizing (F8) for FR-024. |
| Library sidebar, narrow window | `Adw.OverlaySplitView` in the other layout of the same `Adw.MultiLayoutView` | Overlay sidebar for FR-071; the same library widget moves between layouts through `Adw.LayoutSlot`, no reparenting code. |
| Actions or Variables, Log or Variables | `Adw.ViewStack` with `Adw.InlineViewSwitcher` | Two-option inline switch (constitution: 2 to 5 options inline). |
| Library columns | two `Gtk.ListBox` (`navigation-sidebar` style): categories, items; description in a `Gtk.Expander` | Collapsible description (FR-021); at most about 100 actions. |
| Canvas | `Gtk.ScrolledWindow` > `Adw.Clamp` > box with type header slot, `Gtk.ListBox` of cards, empty hint `Adw.StatusPage` | See R4. |
| Untrusted banner, save error | `Adw.Banner` added as a top bar of the editor `Adw.ToolbarView` | Stays visible above the canvas (FR-056, FR-062). |
| Card settings | `Adw.PreferencesGroup` with Adw rows from the settings schema (R5) | No per-action screens (FR-031). |
| Card footer | `Adw.InlineViewSwitcher` over `Adw.ViewStack` (Results, Options) | Same widget as the other two-option switches. |
| Bottom pane | `Gtk.Paned` (vertical) between canvas and bottom pane; log as `Gtk.ListView` over `Gtk.TreeListModel` with `Gtk.TreeExpander` | Log can be long and nested (FR-044); ListView is virtualized and TreeExpander gives tree semantics to screen readers. |
| Run selector | `Gtk.DropDown` | Grows with run history, so a dropdown (constitution). |
| Undo toast, other toasts | `Adw.ToastOverlay` with `Adw.Toast` (button "Undo") | FR-039, Clarifications. |
| Confirmations | `Adw.AlertDialog` (delete workflow, stop run and close, save failed) | Destructive confirmations only (constitution). |
| Type picker, review, Show when run | `Adw.Dialog` with its own `Adw.ToolbarView` | Adaptive dialog (bottom sheet when narrow). Justified in the spec's dialog table. |
| Keyboard shortcuts, About | `Adw.ShortcutsDialog`, `Adw.AboutDialog` | Standard; `Gtk.ShortcutsWindow` is deprecated. |
| Running indicator | `Adw.Spinner` | Indeterminate progress (spec Assumptions). |
| Editable names | `Gtk.EditableLabel` (workflow title in the header, card title, start-view row) | In-place rename (FR-006, US4.3), keyboard and screen reader ready. |
| File pickers | `Gtk.FileDialog` | Uses the file chooser portal inside Flatpak (FR-073). |
| Run-end notification | `Gio.Notification` via `Gio.Application.send_notification`, through the shared `ui/notifications.py` (001 research R22) | Notification portal inside Flatpak (FR-054). |

## R3. Window sizes and breakpoints

- **Decision**: two `Adw.Breakpoint`s on the window. `max-width: 860sp` switches `Adw.MultiLayoutView` to the `narrow` layout (library as overlay, hidden, closes after an action is added). `max-height: 560sp` hides the bottom pane, leaving the status line and its pane toggle (FR-072). Minimum window size 600x480 px (FR-071). Default size 1280x800, then the remembered size.
- **Rationale**: the wide layout needs a library of 300 px plus a canvas of at least 560 px. Units in `sp` make the breakpoints follow the system text scale, so large text switches to the narrow layout earlier instead of clipping. At 1280x800 the height budget is: header bar 47, status line 36, bottom pane 180 (default), leaving about 500 px of canvas inside a maximized window for the type header (about 70) and two typical cards (about 180 each) (FR-070, SC-004). **[verify]** with screenshots (R15) on the GNOME image, whose top bar takes 32 px.
- **Alternatives considered**: `Adw.OverlaySplitView` alone: it has no user resize handle, so FR-024 would need a custom drag handle. `Gtk.Paned` alone: no overlay mode for narrow windows.

## R4. Cards: `Gtk.ListBox` bound to a list model

- **Decision**: the cards are a `Gtk.ListBox` (single selection) bound with `bind_model` to a `Gio.ListStore` of small `CardItem` GObjects that wrap the pure card view-model (see [data-model.md](data-model.md)). An edit changes the store with `splice` only at the changed positions, so unchanged cards keep their widgets, focus, and cursor. The top notch is drawn at the top of each card row, so it is part of the lower card for screen readers (FR-067).
- **Rationale**: cards hold editable forms. A recycling `Gtk.ListView` rebinds rows while scrolling, which loses focus, cursor, and half-typed text and makes drag targets move. ListBox gives row selection, keyboard row navigation, and the list role for free. 100 cards of about 30 widgets each is about 3000 widgets, which GTK builds well inside the 2 s of SC-006 **[verify]** with the 100-card fixture.
- **Ponytail**: all cards are real widgets; if SC-006 fails on Bazzite, build collapsed cards' bodies lazily on first expand before considering ListView.

## R5. Setting controls from the settings schema

- **Decision**: one function per field type in `ui/setting_rows.py` builds an Adw row bound to the document (table in [contracts/ui-map.md](contracts/ui-map.md#setting-controls)). Choice fields with 2 to 5 options use `Adw.ToggleGroup` in an `Adw.ActionRow`; more options use `Adw.ComboRow`. Every text-like row has an Insert Variable menu button (`Gtk.MenuButton` with a popover holding a `Gtk.SearchEntry` and a variable list). Which control a field gets and which validation text it shows are decided in the pure `ui/model/settings_form.py`, so they are unit tested.
- **Rationale**: FR-031 asks for no per-action screen code, and 001 contracts/action-definition.md gives every attribute a control needs.
- **App field**: the list of installed apps must come from the host, because the sandbox cannot see the host's app menu (`/usr/share/applications` of the host is not mounted). 002 owns this lookup (its Launch Application needs it too); the editor calls it in a worker thread when the row opens. Listed in plan.md, Needs from other features.

## R6. Drag and drop

- **Decision**: GTK 4 `Gtk.DragSource` and `Gtk.DropTarget` only.
  - Library action rows offer a `LibraryActionDrag` GObject (definition id). Card headers offer a `CardDrag` GObject (action id). The canvas has one `Gtk.DropTarget` that accepts these two GTypes only, so card text fields never receive them.
  - On drop motion the canvas computes the insertion index from the pointer y and the row bounds (pure function `insert_index`) and adds the CSS class `drop-before` or `drop-after` to the row as the drop marker (US1.3, FR-037).
  - Edge scrolling: while the pointer is within 48 px of the top or bottom of the canvas, a 30 ms `GLib.timeout_add` moves the scroll adjustment; it stops on leave or drop (FR-037, edge case of 100 cards).
  - Library variable rows offer plain text `${name}`. `Gtk.Text` and `Gtk.TextView` already accept text drops at the drop point, so no own code is needed for US6.3 **[verify]** inside `Adw.EntryRow`.
  - Keyboard alternatives (FR-065): Enter in the library adds, Alt+Up and Alt+Down move, the Insert Variable button inserts.
- **Alternatives considered**: plain strings for action drags (text fields would accept them as text); a drag library (none exists for GTK 4 in Python, and none is needed).

## R7. Running the engine without blocking the window

- **Decision**: `ui/run_bridge.py` owns editor runs, one per workflow id.
  - Run and Step first flush the autosave (R10), because `start_run` reads the saved file (001 runner-events.md). Then the editor runs `check()`; issues block the start (FR-050). Then `start_run(workflow_id, trigger=Trigger.EDITOR, control=control, answerer=GtkAnswerer, observers=[forward], start_paused=step)` runs in a `threading.Thread(daemon=True)`.
  - `forward(event)` calls `GLib.idle_add(session.apply, event)`. Idle callbacks of one priority run in order, so the event order of 001 is kept. The pure `RunSession` view-model turns events into card states, the status line, the log, and results; widgets observe it.
  - When the thread ends it posts the `RunOutcome` the same way. A refused start (only `RunFinished`, for example skipped "Already running") shows a toast "This workflow is already running" with a Stop button (004 FR-019).
  - Step while paused calls `control.step()`, Run while paused calls `control.resume()`, Stop calls `control.stop()`. Button states follow the `RunState` decision table in [data-model.md](data-model.md#button-states).
  - `ShowWhenRun` events open the Show when run dialog on the main thread; Continue calls `control.answer_show_when_run(ShowAnswer.continue_with(values))`, Cancel calls `ShowAnswer.cancel()` (FR-053).
  - `GtkAnswerer.ask(question)` is called on an action thread: it posts the dialog with `GLib.idle_add` and waits on a `threading.Event` for the answer. `RunFinished` closes any open run dialog, so a stopped or timed-out run never leaves a dialog behind.
  - Closing the window during an editor run asks "Stop the run and close?"; on Stop it calls `control.stop()`, hides the window, keeps the app alive with `Gio.Application.hold()`, and quits when the run thread ends (at most about 10 s, 001 R12). Going back to the start view keeps the run going.
- **Rationale**: this is the integration 001 designed (runner-events.md: blocking `start_run`, observers on the runner thread, `GLib.idle_add`). No asyncio and no second process.
- **Ponytail**: an action abandoned after a stop keeps its thread until the app exits (001 R12). Accepted; move editor runs to a child process only if leaks are seen.

## R8. Showing runs started elsewhere

- **Decision**: while the window is visible, a 2 s `GLib.timeout_add_seconds` poll reads, for the open workflow, `active_run(workflow_id)` and the newest run record name (001 R10, R11). The start view uses the same poll for its rows' Running state and last result. A new record that this editor did not start adds an entry to the Log run selector and shows a toast "A run started from <trigger>" (spec edge case). While another process runs the open workflow, the status line shows "Running from <trigger>", Stop is enabled and calls `stop_run(workflow_id)` in a worker thread (004 FR-048). Card run states are shown only for editor runs (spec edge case).
- **Rationale**: run records and locks are plain files shared by all instances of the app (001 R10), so a poll needs no new mechanism. 2 s is enough for a list that people read, and it stops when the window is hidden.
- **Alternatives considered**: `Gio.FileMonitor` on every run folder (one monitor per workflow, and it still needs `active_run` for the Running state); D-Bus signals from headless runs (needs D-Bus in the engine, rejected in 001 R10).
- **Ponytail**: polling every 2 s; switch to file monitors if the start view feels late.
- **Caveat**: a probe of `active_run` must never make a starting run see "Already running". Listed as a change needed in 001 (plan.md).

## R9. Undo and redo: snapshots of an immutable workflow

- **Decision**: the `WorkflowDocument` view-model keeps a list of past `Workflow` values and a list of future ones. Each edit is a pure function `Workflow -> Workflow` (see [data-model.md](data-model.md#edits)); before applying it, the current value is pushed to the past list and the future list is cleared. Undo swaps current and the last past value; Redo the reverse. Consecutive edits with the same merge key (the same text setting of the same card, or the same variable value, or the workflow name) replace the top entry instead of pushing, so typing a word is one undo step. Any other edit, a focus change, or 1 s without typing ends the merge.
- **Rationale**: 001's model is frozen dataclasses, so a snapshot is one reference and unchanged actions are shared between snapshots. Undo cannot get out of step with the edit, because there is no inverse code to write per command. The canvas, variables, and header compare old and new values by action id and update only what changed (R4), the same path every edit takes.
- **Alternatives considered**: a command stack with `do` and `undo` per command (one inverse per edit type, about twice the code and a class of bugs); `Gtk` built-in text undo (covers only text fields, and would fight with the app's Ctrl+Z).
- **Text fields**: `enable-undo` is turned off on every `Gtk.Text` and `Gtk.TextView` in the editor, so Ctrl+Z always means the document undo. **[verify]** that app accelerators reach Ctrl+Z while a text field has focus.
- **Not undoable**: trust (FR-060 says only the review makes a workflow trusted, so it is not an edit), delete workflow (has its own confirmation), run state.
- **Ponytail**: history is unbounded while the workflow is open; cap it if memory use is ever seen.

## R10. Autosave

- **Decision**: after the first unsaved edit, a 1 s `GLib.timeout_add` saves through `WorkflowStore.save` on the main thread; further edits within that second do not restart the timer, so a save happens at most about 1 s after any edit (FR-061, SC-005). Pending changes are saved at once before Run, Step, Export, Back, switching workflows, closing the window, and quitting (FR-062). After each save `triggers.sync_all(all workflows, only=id)` runs in the trigger worker thread (R12, 001 research R20).
- **Save failure**: an `Adw.Banner` "Changes could not be saved: <reason>" with Try Again stays until a save succeeds; the document keeps the changes. Leaving or closing while a save fails shows an `Adw.AlertDialog` with Try Again, Export, and Cancel (FR-062).
- **Changes on disk**: a `Gio.FileMonitor` watches the open file. When it changes and its `modified` differs from the value of the editor's own last save, and the document has no unsaved edits, the editor reloads, clears undo history, and shows the toast "Workflow changed on disk and was reloaded" (spec edge case).
- **Fields written elsewhere** (001 research R21): only `trust` and `trigger.enabled` are written outside the editor (CLI trust confirmation, 004 `schedules remove-all`, 005 loop guard), always through `WorkflowStore.update_fields`. Before every autosave the editor reads the file's `modified`; if it differs from its own last save, then for each of those two fields the user did not change since that save (document value equals `saved` value) it takes the value on disk, keeps the user's value otherwise, and then writes. So a loop-guard pause or a CLI trust confirmation is never undone by a pending autosave, and a switch the user flips afterwards wins. The document then counts the merged values as saved.
- **Ponytail**: the re-read and the write are not locked, so a write by another process in the few milliseconds between them is lost; upgrade to a per-workflow `flock` (001 R9) if that is ever seen.
- **Rationale**: one save path with fixed flush points, no Save command (Clarifications). An atomic save of a small JSON file takes milliseconds, so the main thread is fine.
- **Ponytail**: the save runs on the main thread including `fsync`; move it to a worker if saves show up as stutter on slow SD cards.

## R11. Editor preferences: a JSON file, not GSettings

- **Decision**: window size, library width and shown state, bottom pane height and shown state, last library category, and description pane expanded state are kept in `$XDG_CONFIG_HOME/bazzite-scheduler/editor.json`, read at start and written with 001's atomic writer when the window closes and when a pane is toggled. The new module `storage/preferences.py` owns it; unknown or broken content falls back to defaults.
- **Rationale**: FR-064 needs app-owned settings. GSettings needs a compiled schema in the Flatpak and `GSETTINGS_SCHEMA_DIR` when run from source, for six values. A JSON file follows the existing storage pattern (one way per job) and is unit tested without GTK.
- **Alternatives considered**: GSettings (above); storing layout in the workflow file (forbidden by FR-064).

## R12. Workflow types as plug-in points for 004 to 006

- **Decision**: `ui/types.py` holds a list `TYPES` of `TypeSupport` entries, one per workflow type the build offers. Each entry has the tile texts and icon, an optional type header factory, and a start-view row status function. 003 ships `MANUAL` only (no header). 004 appends `SCHEDULED`, 005 and 006 append theirs. Triggers are not per-type hooks in the UI (changed at reconciliation, 001 research R20): after each save, delete, type change, and confirmed review the editor calls `triggers.sync_all(all stored workflows, only=id)` in one background worker thread, because it calls `systemctl` through the host bridge; the review trigger line comes from 001's `review_summary` (`TYPE_RULES`).
- **Rationale**: FR-011, FR-014, FR-041, and 004 FR-011 need a place for type-specific UI without `if type == ...` branches in the editor (constitution, Open for extension). One list is the smallest plug-in point.
- **Consequence**: the type picker shows only Manual until 004 lands. 003's FR-011 says Manual and Scheduled in the MVP; the Scheduled tile ships with 004, which depends on 003.

## R13. Accessibility and keyboard

- **Decision**:
  - Accessible names: every icon-only button gets `tooltip-text` and an accessible label; buttons with icon and text use `Adw.ButtonContent`. Names are listed in [contracts/ui-map.md](contracts/ui-map.md#accessible-names).
  - Cards: each card row sets `Gtk.AccessibleProperty.LABEL` to "Step <n> of <total>: <title>" and `DESCRIPTION` to action name, state, input kind, notch state, and warnings (FR-067). The strings come from the pure card view-model, so tests check them without a screen reader.
  - Announcements: run state changes, validation messages, and toasts are announced with `Gtk.Accessible.announce` (GTK 4.14 and later) on the window (FR-054, FR-068). The status line box has the role `STATUS`. **[verify]** with Orca that toasts are not read twice.
  - Keyboard: app accelerators for window commands (table in ui-map); card commands (Delete, F2, Ctrl+D, Alt+Up, Alt+Down) are a `Gtk.ShortcutController` on the canvas in the bubble phase, so a focused text field handles Delete and F2 first. F6 moves between panes and F8 resizes them (built into `Gtk.Paned`). Ctrl+F opens and focuses library search, also from the narrow layout.
  - Color: only libadwaita named colors and the `success`, `warning`, `error`, `dim-label` style classes, which meet WCAG AA in light and dark. Every state has an icon and a text (FR-069).
  - Text scale: breakpoints in `sp` (R3); no fixed pixel heights for text rows.
- **Rationale**: native widgets give AT-SPI roles, focus, and theme support; the editor only adds names and the card summaries (constitution, Native and Familiar UI).

## R14. Testing: three levels

- **Decision**:

| Level | What | Where | Gate |
|-------|------|-------|------|
| View-model unit tests | `ui/model/*`: edits, undo merge, notch states, card states from event sequences, status texts, accessible strings, library search, start-view sort and filter, insert index, settings control choice, preferences file | macOS and Bazzite distrobox, plain `uv run pytest`, no display | Every merge |
| Widget tests | build the window with fixture workflows; drive Gio actions; check widget state (enabled buttons, rows, banners, toasts, dialogs); run a workflow with the hidden test actions and wait for card states | Bazzite, inside `org.gnome.Platform//51` (Python 3.14, GTK, libadwaita, `gtk4-broadwayd` present **[probed]**) with `GDK_BACKEND=broadway`, no real display | Before marking a task "run"; marked `@pytest.mark.ui`, skipped when `gi` with Adw 1 is missing |
| Manual checks | Orca, light and dark, 1280x800, narrow, real drag and drop, notifications | Bazzite GNOME session on seat0 **[probed]** | Before release; quickstart part C |

- **macOS**: Homebrew has GTK 4.24.2, libadwaita 1.10.0, and PyGObject 3.58.1 **[probed]**, the same versions as the runtime, but they are built for Homebrew's Python, not the uv-managed venv, and the macOS backend differs from Wayland. So macOS runs the view-model tests and mypy (with `pygobject-stubs`, 001 R3), and may run the window by hand for a quick look (quickstart part A), but is not a test gate for widgets.
- **pytest inside the runtime**: the Platform has no pytest **[probed]**. Widget tests run the Platform's `python3` with `PYTHONPATH=src:<distrobox venv site-packages>` so pure-Python pytest from the uv venv (same Python 3.14) is used. **[verify]** on first run; fallback: `pip install --target` pytest from the Sdk once it is installed.
- **Rationale**: the constitution asks for business logic tested without a display and UI flows tested headless where possible. Keeping logic in `ui/model` makes most tests fast; broadway gives a real GTK stack without a compositor.
- **Alternatives considered**: a headless compositor (`mutter --headless`, `weston`): not in the runtime, would have to be layered or containerized; widget tests on macOS: different backend and Python wiring; Dogtail or pyatspi end-to-end: not in the runtime, slow, and needs a session bus with AT-SPI.

## R15. Screenshots for verification

- **Decision**: `tests/ui/screenshots.py` (run as a script, not a test) opens the window under broadway with fixture workflows, sets sizes 1280x800 and 600x700 and styles light and dark (`Adw.StyleManager.set_color_scheme`), and saves PNGs to `build/screenshots/` by rendering `Gtk.WidgetPaintable(window)` with a `Gsk.CairoRenderer` realized for the display (`realize_for_display`, GTK 4.14 and later) and `Gdk.Texture.save_to_png`. The PNGs are copied to the Mac with `scp` for review.
- **Rationale**: needs no compositor and no screenshot portal (GNOME only lets its own tools call the Shell screenshot API, and the portal asks the user). The cairo renderer works with any backend. **[verify]** that broadway plus the cairo renderer gives correct fonts and icons.
- **Manual**: the real-session look (GL renderer, Shell top bar, scaling) is checked by hand on the seat0 GNOME session with the Print Screen key (quickstart part C).

## R16. App identity, single instance, and launching

- **Decision**: `Adw.Application(application_id="io.github.Dodo_Tech_Hub.BazziteScheduler")` with default flags; a second launch activates the first, which presents its window (FR-010). 003 adds the app's own desktop file, AppStream metainfo, and a scalable and symbolic icon (own artwork) to the Flatpak module with `install -Dm644` lines (001 R2 allows this), and the window permissions `--socket=wayland`, `--socket=fallback-x11`, `--share=ipc`, `--device=dri` to `finish-args` (FR-073). The desktop file is also what the notification portal needs to show the app name.
- **Command**: `bazzite-scheduler` with no command opens the window; with a command it is the 001 CLI. The dispatch must keep `cli` free of `gi`: listed as a change needed in 001 (plan.md).
- **Command-line runs stay separate**: CLI processes never create a `Gio.Application`, so a CLI run while the window is open does not raise or block the window.

## R17. Import and export through the file chooser portal

- **Decision**: `Gtk.FileDialog.open` (filter `*.json`) and `Gtk.FileDialog.save` (suggested name `<workflow name>.json`). The UI reads and writes the chosen file with `Gio.File.load_contents_async` and `replace_contents_async`; the store converts to and from bytes (`import_bytes`, `export_bytes`, and `raw_bytes` for the "Cannot open" rescue export).
- **Rationale**: inside Flatpak the portal may grant only the chosen file, so 001's atomic writer (temporary file next to the target) may not be allowed there; Gio's replace is the supported way. Validation, new id, untrusted mark, and secret blanking stay in the store (001 FR-054, FR-058).

## R18. Spec points resolved in the plan

- **Newer schema version** (spec edge case "opens read-only"): 001 refuses to load a file with a newer `schema_version` (001 FR-007), so the editor cannot show its actions. The start view shows it as "Cannot open" with the reason "Made by a newer version of Bazzite Scheduler", with Export and Delete (same as an invalid file). A read-only view would need a parser for an unknown format.
- **Type change**: the spec's Assumptions list "changing the workflow type" as deferred, but FR-014 and the Clarifications make it MVP. The plan follows FR-014 (Change Type in the main menu and in the type header, R12).
- **Run with problems**: FR-050 blocks Run and Step on issues from 001 `check()` and on notch mismatches, which `check()` reports as `kind_mismatch`; the editor does not add its own rules.
