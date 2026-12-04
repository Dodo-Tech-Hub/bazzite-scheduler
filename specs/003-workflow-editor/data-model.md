# Data Model: Workflow Editor (003)

UI state, view-models, and edits. Workflow, action, variable, issue, event, and run record shapes are defined by 001 ([../001-workflow-core/data-model.md](../001-workflow-core/data-model.md)) and are not repeated.

Rule: everything in this file except the `CardItem` wrapper lives in `src/bazzite_scheduler/ui/model/` and imports no `gi` (constitution, Testable Without a Desktop). Widgets read view-models and call their methods; view-models report changes through plain Python callbacks (`subscribe(callback)`), never through GObject signals.

```mermaid
flowchart LR
    Store[(storage: WorkflowStore, RunRecordStore)] --> Doc[WorkflowDocument]
    Registry[engine.registry] --> Canvas
    Doc --> Canvas[CanvasModel]
    Doc --> Vars[VariablesModel]
    Events[engine.events] --> Run[RunSession]
    Run --> Canvas
    Run --> Status[StatusLine]
    Canvas --> Status
    Registry --> Lib[LibraryModel]
    Doc --> Lib
    Store --> Start[StartListModel]
    Prefs[(storage.preferences)] --> Window[widgets]
```

## Enumerations

| Name | Values |
|------|--------|
| NotchState | `none` (no notch), `match`, `converted`, `mismatch`, `ignored`, `no_input` |
| CardStatus | `ready`, `warning`, `next`, `running`, `done`, `failed`, `skipped` |
| RunOrigin | `editor` (started in this window), `elsewhere` (another process, R8) |
| UiRunState | `idle`, `starting`, `running`, `paused`, `waiting_for_answer`, `stopping` (from 001 `RunState`, plus `idle` and `starting` before `RunStarted`) |
| LibraryMode | `actions`, `variables` |
| ControlKind | `entry`, `password_entry`, `multiline`, `script`, `command`, `number`, `switch`, `toggle_group`, `combo`, `file`, `folder`, `path_list`, `text_list`, `variable_combo`, `app_picker`, `workflow_combo` |
| StartRowResult | `succeeded`, `failed`, `stopped`, `skipped`, `never_run`, `running` |

## WorkflowDocument (`ui/model/document.py`)

The open workflow, its edit history, and save state.

| Field | Type | Rules |
|-------|------|-------|
| `workflow` | 001 `Workflow` (frozen) | Current value. Replaced on every edit; never mutated. |
| `past`, `future` | list of `Workflow` | Undo and redo stacks (research R9). Cleared on reload from disk. |
| `merge_key` | tuple or None | Key of the last edit; equal keys merge into one undo step. Reset by `end_merge()` (focus change, 1 s idle). |
| `dirty` | bool | True from an edit until a successful save. |
| `saved_modified` | str | `modified` value written by the editor's last save; used to tell own writes from changes on disk (R10). |
| `saved` | 001 `Workflow` | The workflow as last saved or loaded; used to merge `trust` and `trigger.enabled` written elsewhere (R10, 001 research R21). |
| `save_error` | str or None | Plain-language reason of the last failed save. |
| `read_only` | bool | True while a run started in this editor is active (spec edge case: canvas read-only during a run). |

Methods: `apply(edit)`, `undo()`, `redo()`, `can_undo`, `can_redo`, `end_merge()`, `mark_saved(modified)`, `mark_save_failed(reason)`, `reload(workflow)`.

`apply` refuses edits when `read_only` is true. An empty or blank name is stored as "Untitled Workflow" (spec edge case). Any edit clears the last editor run's card states (FR-055).

### Edits

Each edit is a frozen dataclass with `apply(workflow, registry) -> Workflow` and `merge_key`. All are pure and unit tested.

| Edit | Fields | Merge key | Spec |
|------|--------|-----------|------|
| `AddAction` | `definition_id`, `index` | None | FR-023 |
| `RemoveAction` | `action_id` | None | FR-039 |
| `MoveAction` | `action_id`, `to_index` | None | FR-035, FR-037 |
| `DuplicateAction` | `action_id` | None | FR-036 (new UUID, same settings and switches, inserted below) |
| `RenameAction` | `action_id`, `title` | `("title", action_id)` | US4.3 |
| `SetSetting` | `action_id`, `key`, `value` | `("setting", action_id, key)` for text-like fields, else None | FR-031 |
| `SetSwitch` | `action_id`, `switch` (`disabled`, `ignore_input`, `show_when_run`), `value` | None | FR-034, FR-035 |
| `AddVariable` | `name`, `value`, `secret` | None | FR-047 |
| `RenameVariable` | `old`, `new` | `("var-name", old)` | FR-047 |
| `SetVariableValue` | `name`, `value` | `("var-value", name)` | FR-047 |
| `SetVariableSecret` | `name`, `secret` | None | FR-047 |
| `RemoveVariable` | `name` | None | FR-047 |
| `RenameWorkflow` | `name` | `("name",)` | FR-015 |
| `ChangeType` | `type` | None | FR-014 |

`AddAction` fills defaults from the definition (registry auto settings included) and sets `definition_version` to the definition's version.

Card titles: a custom card title needs a place in the workflow file. 001's schema v1 has none (`additionalProperties: false`), so `RenameAction` depends on the 001 change "optional `title` on an action" (plan.md, Changes needed in 001), which must land before 003's rename task.

## CanvasModel and CardView (`ui/model/canvas.py`)

Built from the document, the registry, 001 `check()` issues, 001 `junctions()`, and the run session. Rebuilt after every edit and every run event; the widget layer compares old and new `CardView`s by `action_id` and updates only changed cards (research R4).

| CardView field | Type | Source |
|----------------|------|--------|
| `action_id` | str | Action |
| `position`, `total` | int | 1-based index, action count |
| `title` | str | custom title, else definition name, else "Unknown action: <id>" |
| `subtitle` | str or None | definition name when renamed |
| `icon_name` | str | the category icon (002); `dialog-question-symbolic` for unknown actions |
| `unknown` | bool | definition not in registry: settings shown read-only, Run blocked (spec edge case) |
| `disabled`, `ignore_input`, `show_when_run` | bool | Action switches |
| `can_show_when_run`, `accepts_input`, `provides_items` | bool | Definition (FR-026, FR-034) |
| `notch` | NotchState + text | 001 `junctions()`, texts per FR-027 table |
| `warnings` | list of str | `check()` issues with this `action_index`, plus notch `mismatch` and `no_input` |
| `setting_problems` | key -> str | `check()` issues with a `setting` (FR-033) |
| `status` | CardStatus | Decision table below |
| `duration_ms` | int or None | from `ActionFinished` / `ActionFailed` |
| `error` | str or None | `ActionFailed.message` |
| `results` | `ResultsView` or None | last editor run (FR-034) |
| `collapsed` | bool | session only (FR-038) |
| `accessible_label` | str | "Step <position> of <total>: <title>" |
| `accessible_description` | str | "<action name>. <status text>. Input: <kind or none>. <notch text>. <warnings joined>" (FR-067) |

Notch texts (FR-027): `match` "<Kind plural>" (Files, Text, URLs, Items); `converted` "Text to Files" or "Text to URLs"; `mismatch` "Expects <kind>, gets <kind>"; `ignored` "Input ignored"; `no_input` "Expects <kind>, gets nothing". A disabled card is skipped: the junction below it compares the nearest enabled card above with the card below (FR-028, computed by 001).

Card status decision (first matching row wins):

| Condition | CardStatus |
|-----------|------------|
| editor run active or last, and this action failed | `failed` |
| editor run active, and this action is running | `running` |
| editor run paused, and this is the next action | `next` |
| editor run active or last, and this action finished | `done` |
| editor run active or last, and this action was skipped or not reached | `skipped` |
| card disabled (no run state) | `skipped` with label "Disabled" |
| `warnings` not empty | `warning` |
| otherwise | `ready` |

`ResultsView`: `kind`, `count`, `first_values` (at most 200, from the redacted `ActionFinished.output`), `more` (count beyond 200).

Pure helpers in the same module: `insert_index(pointer_y, row_bounds) -> int` (drop position, R6) and `first_problem_index(cards) -> int | None` (FR-048, FR-050).

`CardItem` (`ui/canvas.py`) is a `GObject.Object` that holds one `CardView`; it is the only GObject wrapper and exists because `Gio.ListStore` needs GObjects.

## RunSession and StatusLine (`ui/model/run_session.py`)

One per workflow id while a run is shown; kept by `run_bridge` so going back and reopening the workflow shows the same run.

| Field | Type | Rules |
|-------|------|-------|
| `run_id` | str or None | from `RunStarted` |
| `origin` | RunOrigin | `editor` or `elsewhere` |
| `trigger` | 001 Trigger | from `RunStarted` or the record |
| `state` | UiRunState | transitions below |
| `total` | int | `RunStarted.action_count` |
| `current` | int or None | index of the running action |
| `next_index` | int or None | from `Paused` |
| `per_action` | index -> (outcome, duration_ms, error, results) | from action events |
| `log` | list of `LogRow` | from `LogEntry` events, then replaced by the finished record |
| `pending_question` | Show when run event or 002 question, or None | shown as a dialog |
| `result`, `reason`, `elapsed_ms` | from `RunFinished` | |

`apply(event)` is pure: unit tests feed 001 event sequences and check card states, status texts, and log rows.

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> starting: Run or Step pressed (checks passed)
    starting --> running: RunStarted
    starting --> idle: RunFinished (refused: skipped, needs_review, not_valid)
    running --> paused: Paused
    paused --> running: Resumed
    running --> waiting_for_answer: ShowWhenRun or question
    waiting_for_answer --> running: answered
    running --> stopping: Stop pressed
    paused --> stopping: Stop pressed
    waiting_for_answer --> stopping: Stop or Cancel
    running --> idle: RunFinished
    stopping --> idle: RunFinished
    paused --> idle: RunFinished (timeout cannot happen while paused; stop from elsewhere can)
```

### Button states

| UiRunState | Run | Step | Stop | Canvas editable |
|------------|-----|------|------|-----------------|
| `idle` (no run anywhere) | on | on | off | yes |
| `idle`, run active elsewhere (R8) | on (start is refused and says so) | on (same) | on (`stop_run`) | yes |
| `starting` | off | off | off | no |
| `running` | off | on (pause after current) | on | no |
| `paused` | on (resume) | on (one action) | on | no |
| `waiting_for_answer` | off | off | on | no |
| `stopping` | off | off | off | no |

For an untrusted workflow Run and Step stay on and open the review dialog instead of running (FR-057).

### StatusLine

| State | Text (FR-048) |
|-------|---------------|
| idle, no last run | "Ready" |
| running | "Running: <action> (<n> of <total>)" |
| running elsewhere | "Running from <trigger>" |
| paused | "Workflow paused" |
| succeeded | "Workflow completed in <time>" |
| failed, action failed | "Workflow failed: <action>" |
| failed, timed out | "Workflow failed: Timed out" |
| stopped | "Workflow stopped" |
| skipped, already running | "This workflow is already running" |

Plus `warning_count` ("<n> warnings", activatable) and `spinner` (true while running). Time format: "0.4 s", "12 s", "3 min 5 s".

### LogRow

`time`, `depth` (nesting, from 001 LogEntry `depth`, see plan.md Changes needed in 001), `level`, `icon_name`, `message`, `duration_ms` (action rows). The widget builds the tree from `depth`: a row is a child of the nearest earlier row with `depth - 1` (FR-044). `log_text()` gives the Copy Log text: one line per row, indented two spaces per depth, already redacted by 001 (FR-046).

## LibraryModel (`ui/model/library.py`)

| Field | Type | Rules |
|-------|------|-------|
| `mode` | LibraryMode | FR-018 |
| `category` | str | "All Actions" or a 002 category; remembered in preferences |
| `category_before_search` | str or None | restored when search is cleared (FR-020) |
| `query` | str | case-insensitive match on name, keywords, and description texts (FR-020) |
| `items` | list | actions of the category or search, sorted by name; or variables in two groups, "Workflow" and "Built-in" (FR-022) |
| `selected` | id or None | drives the description |
| `description` | list of (heading, text) | summary, Input, Result, Options, Requires, Notes; empty sections left out (FR-021); for variables: explanation and `${name}`, secret values masked |
| `empty_text` | str or None | "No actions match "<query>"." when search finds nothing |

## VariablesModel (`ui/model/variables.py`)

Rows of the bottom-pane Variables tab: `name`, `value` (masked unless `revealed`), `secret`, `revealed` (session only, per row), `problem` (from `check()` variable issues). Edits go through `WorkflowDocument`. Removing a used variable is allowed; the cards then show `unknown_variable` warnings (FR-047).

## StartListModel and StartRow (`ui/model/start_list.py`)

| StartRow field | Source |
|----------------|--------|
| `workflow_id` | store |
| `name`, `type_title` | workflow; type title from `TypeSupport` |
| `modified` | workflow `modified`; sort key, newest first (FR-003) |
| `last_result` | StartRowResult: `running` if `active_run` is set, else newest record result, else `never_run` (FR-002) |
| `type_status` | `TypeSupport.row_status(workflow)`, for example "Next run: tomorrow 08:00" (004) |
| `needs_review` | `trust == untrusted` |
| `error` | load problem; row shows "Cannot open" with the reason, menu offers Export and Delete only (spec edge case) |

Filter: name contains query, ignoring case (FR-003). Empty list without a query shows the empty state (FR-004).

## TypeSupport (`ui/types.py`)

| Field | Type | Manual (003) |
|-------|------|--------------|
| `type` | 001 WorkflowType | `manual` |
| `title` | str | "Manual" |
| `icon_name` | str | own symbolic icon |
| `tile_summary` | str | "Runs when you press Run or from the command line." |
| `tile_description` | str | longer text shown next to the tiles (FR-012) |
| `header` | `Callable[[EditorContext], Gtk.Widget] \| None` | None (FR-041) |
| `row_status` | `Callable[[Workflow], str \| None]` | returns None |

`TYPES: list[TypeSupport]`; 004 appends Scheduled. The type picker and Change Type show `TYPES` in order.

## ReviewView (`ui/model/review.py`)

Built from 001 `review_summary()`, which includes the trigger line from `triggers.TYPE_RULES` (001 research R20). One group per action in run order with: title, "Runs on the host" flag, "Asks a person" flag, and touch lines (label, value, operation text). `delete_permanently` and host commands carry a `callout` flag that the dialog shows with an icon and text (FR-058). Script and command values are shown in full in a monospace block. Secret values arrive as `[hidden]` from 001.

## SettingsForm (`ui/model/settings_form.py`)

`control_for(field) -> ControlKind`: by 001 FieldType, with CHOICE split into `toggle_group` (2 to 5 options) and `combo` (6 or more), and TEXT with `secret` into `password_entry`. `visible_fields(definition, action)` hides `if_nobody_can_answer` unless the action needs a person or Show when run is on (001 contracts/action-definition.md). `has_insert_variable(field)` is true for TEXT, MULTILINE_TEXT, TEXT_LIST, COMMAND, FILE, FOLDER, PATH_LIST (substituted types; never SCRIPT).

## EditorPreferences (`storage/preferences.py`)

File `$XDG_CONFIG_HOME/bazzite-scheduler/editor.json`, mode 0600, written atomically (001 R9). Not part of any workflow (FR-064).

| Field | Type | Default |
|-------|------|---------|
| `version` | int | 1 |
| `window_width`, `window_height` | int | 1280, 800 |
| `window_maximized` | bool | false |
| `library_shown` | bool | true |
| `library_width` | int | 300 |
| `library_category` | str | "All Actions" |
| `description_expanded` | bool | true |
| `bottom_pane_shown` | bool | true |
| `bottom_pane_height` | int | 180 |

Unknown keys are ignored, bad values fall back to defaults, a broken file is replaced on the next write. No personal data.

## Editor session (in memory)

Per open workflow in this app session (spec Key Entities): the `WorkflowDocument`, selected card id, collapsed card ids, the `RunSession`, and the last focused text field (target of a library variable double-click, US6.3). Not stored.
