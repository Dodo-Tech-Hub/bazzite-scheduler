# Contract: UI map

The windows, regions, widget hierarchy, commands with shortcuts, accessible names, and setting controls of the editor. Implementation and widget tests follow this file; a change to it is a change to the contract. Widget choices and reasons: [../research.md](../research.md) R2 to R6, R13.

## Windows and dialogs

| Window or dialog | Widget | Opened from | Closes with |
|------------------|--------|-------------|-------------|
| Main window | `Adw.ApplicationWindow` (min 600x480, default 1280x800 or remembered) | app start, second launch (raised) | close button, Ctrl+Q |
| Type picker | `Adw.Dialog` `type-picker` | New (Ctrl+N), empty state, main menu Change Type | Create or Change, Cancel, Escape |
| Review imported workflow | `Adw.Dialog` `review` | Run or Step on untrusted, banner Review | Trust and Run or Trust, Cancel, Escape |
| Show when run | `Adw.Dialog` `show-when-run` (cannot be closed without an answer: Escape is Cancel) | `ShowWhenRun` event of an editor run | Continue, Cancel, run end |
| Question (002 dialog actions) | `Adw.AlertDialog` | `GtkAnswerer.ask` | its buttons, run end |
| Delete workflow | `Adw.AlertDialog` | row menu Delete | Delete (destructive), Cancel |
| Stop run and close | `Adw.AlertDialog` | close or quit during an editor run | Stop and Close (destructive), Cancel |
| Save failed | `Adw.AlertDialog` | leave or close while a save fails | Try Again, Export, Cancel |
| File chooser | `Gtk.FileDialog` (portal) | Import, Export, file and folder settings | system |
| Keyboard shortcuts | `Adw.ShortcutsDialog` | main menu, Ctrl+? | Escape |
| About | `Adw.AboutDialog` | main menu | Escape |
| Schedule editor | defined in 004 | type header (004) | 004 |

## Widget hierarchy

Names in `code` are widget names (`set_name`), used by widget tests to find widgets.

```text
Adw.ApplicationWindow `main-window`
├── Adw.Breakpoint (max-width: 860sp)  -> multi-layout.layout-name = "narrow"
├── Adw.Breakpoint (max-height: 560sp) -> bottom pane hidden
└── Adw.ToastOverlay `toasts`
    └── Adw.NavigationView `navigation`
        ├── Adw.NavigationPage `workflows` "Workflows"
        │   └── Adw.ToolbarView
        │       ├── top: Adw.HeaderBar [New] [Import] | title "Workflows" | [Search] [Main menu]
        │       ├── top: Gtk.SearchBar > Gtk.SearchEntry `workflow-search`
        │       └── content: Gtk.Stack
        │           ├── Adw.StatusPage `workflows-empty` (text, [New Workflow], [Import])
        │           └── Gtk.ScrolledWindow > Adw.Clamp > Gtk.ListBox `workflow-list` (boxed-list)
        │               └── WorkflowRow: icon | Gtk.EditableLabel name | type | type status | last result | "Needs review" or "Cannot open" | Gtk.MenuButton row menu
        └── Adw.NavigationPage `editor` "<workflow name>"
            └── Adw.MultiLayoutView `multi-layout`
                ├── layout "wide":   Gtk.Paned (horizontal) [slot library | slot content]
                ├── layout "narrow": Adw.OverlaySplitView (sidebar: slot library, content: slot content)
                ├── child "library": LibraryPane
                │   └── Adw.ToolbarView
                │       ├── top: Adw.InlineViewSwitcher (Actions | Variables) over Adw.ViewStack `library-stack`
                │       ├── top: Gtk.SearchEntry `library-search`
                │       └── content: Gtk.Box
                │           ├── Gtk.Box (horizontal)
                │           │   ├── Gtk.ScrolledWindow > Gtk.ListBox `library-categories` (navigation-sidebar)
                │           │   └── Gtk.ScrolledWindow > Gtk.ListBox `library-items` (navigation-sidebar) | Adw.StatusPage no results
                │           └── Gtk.Expander `library-description` "Description"
                └── child "content": Adw.ToolbarView
                    ├── top: Adw.HeaderBar
                    │   ├── start: [Back] [Library toggle]
                    │   ├── title: Gtk.Box > Gtk.EditableLabel `workflow-name` + Gtk.Label type (dim)
                    │   └── end: [Main menu] [Stop] [Step] [Run (suggested-action)]
                    ├── top: Adw.Banner `untrusted-banner` [Review]
                    ├── top: Adw.Banner `save-error-banner` [Try Again]
                    ├── content: Gtk.Paned (vertical) `canvas-paned`
                    │   ├── Gtk.ScrolledWindow `canvas`
                    │   │   └── Adw.Clamp > Gtk.Box
                    │   │       ├── type header slot (TypeSupport.header, absent for Manual)
                    │   │       ├── Adw.StatusPage `canvas-empty` (hint, FR-025)
                    │   │       └── Gtk.ListBox `cards` (single selection, bound to Gio.ListStore of CardItem)
                    │   │           └── CardRow (Gtk.ListBoxRow, CSS class "card")
                    │   │               ├── Notch: icon + Gtk.Label (absent when NotchState none)
                    │   │               ├── Header: [collapse toggle] icon | Gtk.EditableLabel title + subtitle | status (icon or Adw.Spinner, duration) | [card menu] [remove]
                    │   │               ├── Body (Gtk.Revealer): Adw.Banner-style error label | Adw.PreferencesGroup of setting rows
                    │   │               └── Footer (Gtk.Revealer): Adw.InlineViewSwitcher (Results | Options) over Adw.ViewStack
                    │   │                   ├── Results: kind, count, Gtk.ListBox of first 200 values, "and <n> more" | "No results yet"
                    │   │                   └── Options: Adw.SwitchRow Show when run, Adw.SwitchRow Ignore input
                    │   └── BottomPane
                    │       ├── Adw.InlineViewSwitcher (Log | Variables) over Adw.ViewStack `bottom-stack`
                    │       ├── Log: Gtk.DropDown `run-selector` | [Copy Log] ; Gtk.ListView `log` (Gtk.TreeListModel, Gtk.TreeExpander rows)
                    │       └── Variables: Gtk.ListBox `variables` (boxed-list) rows: name | value | Secret switch | reveal | [remove] ; [Add Variable]
                    └── bottom: StatusLine `status-line` (role STATUS): [Log toggle] | Adw.Spinner | status text | Gtk.LevelBar progress | [<n> warnings]
```

Notes:

- The Library toggle is bound to the `Gtk.Paned` start child visibility in the wide layout and to `show-sidebar` in the narrow layout. In the narrow layout adding an action hides the sidebar (FR-071).
- Run, Step, Stop are `Gtk.Button`s with `Adw.ButtonContent` (icon and label, FR-015). Back and Main menu are icon only with accessible names.
- The canvas `Gtk.ListBox` has one `Gtk.DropTarget` (GTypes `LibraryActionDrag`, `CardDrag`) and one `Gtk.ShortcutController` (bubble phase) for card commands. Each card header has a `Gtk.DragSource`. Library item rows have a `Gtk.DragSource`.

## Commands and shortcuts

Window and app commands are `Gio.SimpleAction`s with accelerators set through `Gtk.Application.set_accels_for_action`. Card commands are actions in the `card` group on the canvas, with the shortcuts in the canvas shortcut controller, acting on the selected card. Every command is enabled only when the table's condition holds; widget tests check enablement through the action, not the button.

| Action | Label | Shortcut | Enabled when | Spec |
|--------|-------|----------|--------------|------|
| `app.new` | New Workflow | Ctrl+N | always | FR-011, FR-066 |
| `app.import` | Import | Ctrl+O | always | FR-009 |
| `app.shortcuts` | Keyboard Shortcuts | Ctrl+? | always | FR-017 |
| `app.about` | About Bazzite Scheduler | none | always | FR-017 |
| `app.quit` | Quit | Ctrl+Q | always (asks if an editor run is active) | FR-062 |
| `win.back` | Back to Workflows | Alt+Left | editor shown | FR-005, FR-066 |
| `win.export` | Export | none | editor shown or row menu | FR-008 |
| `win.change-type` | Change Type | none | editor shown, idle, more than one type in `TYPES` | FR-014 |
| `win.toggle-library` | Show Library | F9 | editor shown | FR-024 |
| `win.search-library` | Search Library | Ctrl+F | editor shown (start view: focuses workflow search) | FR-066 |
| `win.toggle-bottom-pane` | Show Log Pane | Ctrl+J | editor shown | FR-043 |
| `win.run` | Run | Ctrl+R | button state table ([../data-model.md](../data-model.md#button-states)) | FR-016 |
| `win.step` | Step | Ctrl+Shift+R | button state table | FR-052 |
| `win.stop` | Stop | Ctrl+Period | button state table | FR-016 |
| `win.undo` | Undo | Ctrl+Z | `can_undo` and canvas editable | FR-063 |
| `win.redo` | Redo | Ctrl+Shift+Z | `can_redo` and canvas editable | FR-063 |
| `win.copy-log` | Copy Log | none | a run is shown in the Log | FR-046 |
| `win.review` | Review | none | workflow untrusted | FR-056 |
| `card.rename` | Rename | F2 | card selected, editable | FR-035 |
| `card.duplicate` | Duplicate | Ctrl+D | card selected, editable | FR-036 |
| `card.toggle-disabled` | Disable or Enable | none | card selected, editable | FR-035 |
| `card.toggle-ignore-input` | Ignore Input | none | card selected, editable, accepts input | FR-035 |
| `card.move-up` | Move Up | Alt+Up | card selected, editable, not first | FR-035 |
| `card.move-down` | Move Down | Alt+Down | card selected, editable, not last | FR-035 |
| `card.show-in-library` | Show in Library | none | card selected, action known | FR-040 |
| `card.remove` | Remove | Delete | card selected, editable | FR-039 |
| `row.open`, `row.rename`, `row.export`, `row.delete` | Open, Rename, Export, Delete | Enter opens | row focused; Open and Rename off for "Cannot open" rows | FR-006 |

Main menu (editor): New Workflow, Import, Export, Change Type, Show Log Pane, Keyboard Shortcuts, About (FR-017, FR-014). Main menu (start view): New Workflow, Import, Keyboard Shortcuts, About. 004 adds "Repair Schedules" through its `TypeSupport` module.

Built-in keys used without own code: Tab and Shift+Tab, arrow keys in lists, Enter to activate, Escape to close dialogs and search, F6 to move between paned regions, F8 to focus a pane handle and resize with arrow keys, Space to toggle switches.

## Accessible names

Icon-only controls and controls whose visible text is not enough. Visible labels of other controls are their names.

| Control | Accessible name | Role or extra |
|---------|-----------------|---------------|
| Back | "Back to Workflows" | button |
| Library toggle | "Show Library" | toggle button, pressed state |
| Main menu | "Main Menu" | menu button |
| Workflow search toggle | "Search Workflows" | toggle button |
| Workflow row | "<name>, <type>, <last result>[, Needs review][, Cannot open: <reason>]" | list item |
| Row menu | "Workflow Menu for <name>" | menu button |
| Workflow name field | "Workflow Name" | editable label |
| Library categories | "Categories" | list |
| Library items | "Actions" or "Variables" | list |
| Library search | "Search Actions" or "Search Variables" | search entry |
| Card row | `CardView.accessible_label`; description `CardView.accessible_description` | list item |
| Collapse toggle | "Collapse <title>" or "Expand <title>" | toggle button |
| Card menu | "Menu for <title>" | menu button |
| Remove card | "Remove <title>" | button |
| Card status icon | status text ("Done in 1.3 s", "Failed", "Running") | image with label |
| Insert Variable | "Insert Variable into <label>" | menu button |
| Choose file or folder | "Choose <label>" | button |
| Path list remove | "Remove <path>" | button |
| Run selector | "Shown Run" | dropdown |
| Log | "Run Log" | tree |
| Variable value reveal | "Show Value of <name>" | toggle button |
| Remove variable | "Remove Variable <name>" | button |
| Bottom pane toggle | "Show Log Pane" | toggle button |
| Status line | text of the status | status (polite live region through `announce`) |
| Warning count | "<n> warnings. Show first warning" | button |
| Type picker tiles | "<type>: <tile summary>" | radio-like toggle buttons in a group |
| Review groups | "Step <n>: <title>" | group; callouts read "Deletes permanently" and "Runs on the host" |

Announced with `Gtk.Accessible.announce` (FR-054, FR-068): run started, paused, finished with result; card failed with error; Run blocked with the first problem; toast texts; validation message of the field that lost focus.

## Setting controls

Built by `ui/setting_rows.py` from 001 `SettingField` (FR-031); the control choice is `SettingsForm.control_for` ([../data-model.md](../data-model.md#settingsform-uimodelsettings_formpy)).

| FieldType | Control | Insert Variable | Notes |
|-----------|---------|-----------------|-------|
| TEXT | `Adw.EntryRow` | yes | |
| TEXT, `secret` | `Adw.PasswordEntryRow` | no | masked, reveal by the user |
| MULTILINE_TEXT | `Adw.PreferencesRow` with label and framed `Gtk.TextView` | yes | |
| SCRIPT | same, `monospace` class | no (scripts get `BS_VAR_<name>`) | help text says how to use variables |
| COMMAND | `Adw.EntryRow`, `monospace` class | yes | |
| NUMBER | `Adw.SpinRow` | no | `minimum`, `maximum`, `integer` (0 digits), unit as subtitle |
| SWITCH | `Adw.SwitchRow` | no | |
| CHOICE, 2 to 5 options | `Adw.ActionRow` with `Adw.ToggleGroup` suffix | no | inline (constitution) |
| CHOICE, 6 or more | `Adw.ComboRow` | no | |
| FILE, FOLDER | `Adw.EntryRow` with suffix button "Choose…" (`Gtk.FileDialog.open` or `select_folder`) | yes | path text stays editable |
| PATH_LIST | `Adw.ExpanderRow`: one row per path with remove button, then "Add Files…" and "Add Folders…" button rows | yes, per entry | |
| TEXT_LIST | `Adw.ExpanderRow`: one `Adw.EntryRow` per value with remove button, then "Add Entry" button row | yes, per entry | |
| VARIABLE | `Adw.ComboRow` of the workflow's variable names | no | empty state "No variables yet" |
| APP | `Adw.ActionRow` showing the app name and icon, button "Choose…" opens a popover with `Gtk.SearchEntry` and app list | no | list from 002 (plan.md Needs from other features) |
| WORKFLOW | `Adw.ComboRow` of saved workflows by name (excluding this one) | no | |

Every row shows `help` as its subtitle, marks a problem with the `error` style class plus a text below the row (FR-033), and is insensitive while the canvas is read-only. Settings of an unknown action are shown as read-only `Adw.ActionRow`s of key and value.

## CSS

One small stylesheet `ui/style.css`, loaded with `Gtk.CssProvider` from the package, for: the card frame and selected highlight, the notch pill, `drop-before` and `drop-after` markers, and dimmed disabled cards. It uses only libadwaita named colors (`@accent_color`, `@warning_color`, `@error_color`, `@success_color`, `@card_bg_color`) so light, dark, and high contrast follow the system.
