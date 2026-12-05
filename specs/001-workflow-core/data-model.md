# Data Model: Workflow Core (001)

Entities from the spec (Key Entities) with their fields, rules, and states. File shapes are fixed by [contracts/workflow.schema.json](contracts/workflow.schema.json) and [contracts/run-record.schema.json](contracts/run-record.schema.json); Python shapes by the contracts in [contracts/](contracts/). Python types are frozen `dataclasses` unless noted.

```mermaid
erDiagram
    WORKFLOW ||--o{ ACTION : "ordered list"
    WORKFLOW ||--o{ VARIABLE : declares
    WORKFLOW ||--o{ RUN_RECORD : "100 newest kept"
    ACTION }o--|| ACTION_DEFINITION : "definition id + version"
    ACTION_DEFINITION ||--o{ SETTING_FIELD : settings
    SETTING_FIELD |o--o| TOUCH : declares
    RUN_RECORD ||--o{ ACTION_LOG : "one per action"
    RUN_RECORD ||--o{ LOG_ENTRY : contains
    RUN_RECORD ||--|| ITEM_LIST : "input items"
```

## Enumerations

| Name | Values (file and JSON spelling) |
|------|----------------------------------|
| Kind | `text`, `file`, `url`, `any` |
| WorkflowType | `manual`, `scheduled`, `event` (007), `folder_action`, `quick_action`, `application` |
| Trust | `trusted`, `untrusted` |
| Trigger | `Editor`, `Command line`, `Schedule`, `Event` (007; the record's `event` field holds the label, shown as "Event: <label>"), `Folder change`, `Quick Action (Dolphin)`, `Quick Action (Files)`, `Application` (FR-073; stored as these exact strings) |
| RunResult | `succeeded`, `failed`, `stopped`, `skipped` |
| Reason | failed: `action_failed`, `timed_out`, `not_valid`, `nobody_can_answer`, `needs_review`, `cannot_load`, `interrupted`, `nothing_selected` and `input_not_accepted` (006 Quick Action input check); skipped: `already_running`, `conditions_not_met`, `skipped_by_you`, `no_answer` (007; `conditions_not_met` replaces 004's `on_battery`), `loop_guard` (005); stopped and succeeded: none. All in run-record schema version 1 (research R8). |
| ActionOutcome | `succeeded`, `failed`, `skipped` (disabled), `not_run` |
| LogLevel | `info`, `warning`, `error` |
| FieldType | `text`, `multiline_text`, `text_list`, `script`, `command`, `number`, `switch`, `choice`, `file`, `folder`, `path_list`, `variable`, `app`, `workflow` (FR-016), `file_rules` (002 Filter Files) |
| StartDecision | `RUN`, `WAIT_AND_RUN`, `RunWith(items)`, `Skip(reason, message)`, `Fail(reason, message)`, `Quiet(message)` (trigger hooks, research R20) |
| TouchKind | `command`, `path`, `app`, `address`, `workflow` |
| PathOperation | `read`, `write`, `move`, `move_to_trash`, `delete_permanently` |

## Workflow

Stored as one file `$XDG_DATA_HOME/bazzite-scheduler/workflows/<id>.json`, mode 0600.

| Field | Type | Rules |
|-------|------|-------|
| `schema_version` | int | 1 in this feature. Higher than known: refused (FR-007). Lower: migrated in memory (FR-005). |
| `id` | string | UUID v4, lowercase, equals the file name stem for stored workflows. |
| `name` | string | 1 to 100 characters after trimming. |
| `type` | WorkflowType | 001 runs every type the same; triggers come from 004 to 006. |
| `timeout_seconds` | int | 1 to 86400, default 3600 (FR-010). |
| `trust` | Trust | `untrusted` after import (FR-054); `trusted` when created in the app (FR-059) or after a confirmed review (FR-056). |
| `variables` | list of Variable | Names unique (FR-028). |
| `actions` | list of Action | Run order. May be empty (run succeeds with trigger items). |
| `trigger` | Trigger settings | See below. `{}` for Manual. |
| `created`, `modified` | string | ISO 8601 local time with offset. `modified` updated on every save. |

Trigger settings (`trigger`, all optional in the file schema; which ones a type needs is a `TYPE_RULES` check, research R20):

| Field | Type | Owner | Rules |
|-------|------|-------|-------|
| `enabled` | bool | 004, 005 | The on/off switch. Forced to `false` on import (FR-054). Written outside the editor only through `WorkflowStore.update_fields` (research R21): by the CLI `schedules remove-all` and by 005's loop guard. |
| `notify_on_failure` | bool | 004, 005 | "Notify me when a run fails", default `true`. |
| `schedule` | object | 004 | `specs/004-scheduled-workflows/data-model.md`. |
| `folder` | object | 005 | `specs/005-folder-actions/data-model.md`. |
| `desktop` | object | 006 | `specs/006-desktop-integration/data-model.md`. Kept but ignored for other types. |

The JSON shape of all of them is in [contracts/workflow.schema.json](contracts/workflow.schema.json), the single source of truth.

In memory the model is immutable (003): `Workflow.actions` and `Workflow.variables` are tuples, and `Action.settings` is a read-only mapping that is replaced, never mutated, on every change, so undo snapshots are safe.

In memory only (never written): `loaded_from_version` (to make the backup on the first migrated save, FR-006) and `source_path` with `in_store` (a file run by path outside the store is untrusted for that run, FR-057).

## Action (instance in a workflow)

| Field | Type | Rules |
|-------|------|-------|
| `id` | string | UUID v4, unique in the workflow. |
| `definition` | string | Definition id. Unknown id: loads, issue `unknown_action` (US6.5). |
| `definition_version` | int ≥ 1 | Older than the definition: settings upgrade applied at load (FR-018). Newer: issue `action_too_new`. |
| `title` | string, optional | Custom card title, 1 to 100 characters (003 FR-029). Absent: the definition name is shown. Used in log lines and the review instead of the name when set. |
| `settings` | object | Key to value; value is a string, number, boolean, or array of strings (by field type below). Keys not in the definition: issue `unknown_setting`. |
| `ignore_input` | bool | FR-026. |
| `disabled` | bool | FR-025. |
| `show_when_run` | bool | FR-074. Only allowed `true` when the definition allows it; otherwise issue `show_when_run_not_allowed`. |

Setting value per field type:

| FieldType | JSON value | Substituted (`${name}`) |
|-----------|------------|--------------------------|
| `text`, `multiline_text`, `command`, `file`, `folder` | string | yes |
| `text_list`, `path_list` | array of strings | yes, per value |
| `script` | string | no |
| `number` | number (int or float within min and max) | no |
| `switch` | boolean | no |
| `choice` | string, one of the option values | no |
| `variable` | string, a declared variable name | no |
| `app` | string, desktop app ID (for example `org.mozilla.firefox`) | no |
| `workflow` | string, workflow UUID | no |
| `file_rules` | array of strings `"<property> <test> <value>"` (grammar in 002 data-model) | no; not listed in the review |

A missing optional setting takes the field's default. A missing required setting is issue `missing_setting`. A `file`, `folder`, or `path_list` value is expanded after substitution: a leading `~/` becomes the home folder; a relative path is resolved against the run's working folder.

## Variable

| Field | Type | Rules |
|-------|------|-------|
| `name` | string | Pattern `^[A-Za-z][A-Za-z0-9_]{0,63}$`, unique, case-sensitive, not a built-in name (FR-028). |
| `value` | string | Any text. Blank in exported files when `secret`. |
| `secret` | bool | Value masked as `[hidden]` (FR-032). |

`engine.variables` exports `NAME_PATTERN` (the pattern above) and `BUILTINS` (name to a one-line description) for 003's library Variables mode.

Built-in variables (read-only, FR-030): `home`, `user`, `host_name`, `date`, `time`, `year`, `month`, `day`, `hour`, `minute`, `second`, `weekday`, `desktop_folder`, `documents_folder`, `downloads_folder`, `music_folder`, `pictures_folder`, `videos_folder`, `templates_folder`, `public_folder`, and the event variables `event_name`, `event_battery_level`, `event_app_name`, `event_game_name`, `event_game_id`, `event_drive_name`, `event_device_name`, `event_network_name` (007 FR-005: empty unless an Event run's hooks set them through `RunWith(variables=...)`). Source of each value: research R15.

Run-time value (in memory, `VariableValue`): `text: str` and `items: ItemList | None`. `${name}` gives `text`; when an action (002's Set Value of Variable) stores items, `text` is the values joined with `\n`.

Substitution rules (FR-029): scan left to right; `$${` emits `${`; `${name}` with a known name emits its text; any other `$` is literal; inserted text is never scanned again. An unknown name found by the check is issue `unknown_variable`.

Script environment (FR-070): `BS_VAR_<name>=<text>` for every workflow and built-in variable, case kept.

## ItemList

| Field | Type | Rules |
|-------|------|-------|
| `kind` | Kind | One kind per list (FR-022). An empty list keeps the kind of its producer, or `any`. |
| `values` | list of string | `file`: absolute paths; `url`: absolute URL with a scheme; `text`: any string. |

Kind matching and conversion follow FR-023 as a lookup table in `engine/kinds.py`. Converters: `text→file` (skip empty lines, resolve relative paths against the run's working folder), `text→url` (skip empty lines, a line without a scheme fails with its 1-based line number). A `file` or `url` list passed to an action that accepts `text` is relabelled `text` with the same values, and no conversion is logged.

## Action definition, setting field, touch

Defined in [contracts/action-definition.md](contracts/action-definition.md), including the 002 additions `shown_when`, `needs_person_when`, and `check` (research R25). Key rules: ids are unique and never reused; `name`, `category`, and `description.summary` are required; registry load fails naming the definition otherwise (FR-019). The registry adds the setting `if_nobody_can_answer` (Choice: `fail` default, `use_default`) to every definition that needs a person or can be shown when run (FR-017, FR-074).

## Issue (validation result, FR-009)

| Field | Type |
|-------|------|
| `code` | `unknown_action`, `action_too_new`, `missing_setting`, `unknown_setting`, `bad_setting_value`, `unknown_variable`, `bad_variable_name`, `duplicate_variable`, `kind_mismatch`, `show_when_run_not_allowed`, `action_problem` (from `ActionDefinition.check`, 002), and from `TYPE_RULES`: `missing_schedule`, `bad_schedule` (004), `missing_event`, `bad_event`, `bad_conditions`, `no_working_event` (007), `missing_folder`, `bad_folder` (005) |
| `message` | plain-language text naming the action (by position and name) and the setting or variable |
| `action_index` | int or null |
| `setting` | string or null |
| `variable` | string or null (the variable the issue is about, for 003's Variables tab) |
| `blocks_run` | bool (true for every code except a non-blocking `action_problem`) |

A workflow with any blocking issue loads but does not run (run fails with reason `not_valid`, exit 3). `kind_mismatch` is derived from `engine.checks.junctions(workflow, registry)`, which 003 also uses for the notches, so notches and run-blocking issues cannot disagree. A Junction has, per action: the provider index or none, a state (`match`, `converted`, `mismatch`, `ignored`, `no_input`, `none`), and the kinds; a disabled action is skipped (the junction below it compares the nearest enabled action above).

## Review summary (FR-055)

Ordered list, one entry per action in run order, each with: action index and name, `runs_on_host`, `needs_person` (or Show when run on), and touches: for each touching setting its field type, label, current value (secret values `[hidden]`), touch kind, and operation (with `delete_permanently` flagged); the input-item operation if declared; plus a trigger summary line from `TYPE_RULES[type].review_line` (research R20; Manual: "Runs when you press Run or from the command line."). Script and Command settings are always listed with their text (FR-016 table).

## Run (in memory)

| Field | Type |
|-------|------|
| `run_id` | UUID v4 |
| `workflow` | the Workflow snapshot taken at start (saved edits apply to the next run) |
| `trigger` | Trigger |
| `input` | ItemList (the caller's items, or a trigger hook's `RunWith` items) |
| `pass_number` | int, 1 for the first pass, +1 per `RepeatRun` (002 Loop) |
| `variables` | name to VariableValue, with `-D` overrides applied |
| `can_ask` | bool (research R14) |
| `deadline` | monotonic time, moved forward while paused |
| `state` | see below |

```mermaid
stateDiagram-v2
    [*] --> Checking
    Checking --> Skipped: lock held (already_running), or hook Skip (conditions_not_met, skipped_by_you, no_answer, loop_guard, already_running)
    Checking --> Failed: cannot_load, needs_review, not_valid, or hook Fail (nothing_selected, input_not_accepted)
    Checking --> [*]: hook Quiet (no record)
    Checking --> Running
    Running --> Paused: pause or step requested, or Show when run
    Paused --> Running: resume, step, or Continue
    Paused --> Stopping: stop or Cancel
    Running --> Stopping: stop requested
    Running --> TimingOut: deadline passed
    Running --> Succeeded: last action done
    Running --> Running: RepeatRun (next pass)
    Running --> Failed: action failed, nobody_can_answer
    Running --> Stopped: StopRun (a person chose Cancel)
    Stopping --> Stopped: action returned or 10 s passed
    TimingOut --> Failed: timed_out
    Succeeded --> [*]
    Failed --> [*]
    Stopped --> [*]
    Skipped --> [*]
```

## Run record

Stored as `$XDG_STATE_HOME/bazzite-scheduler/runs/<workflow-id>/<started-utc>-<run-id>.json`, mode 0600, where `<started-utc>` is `YYYYMMDDTHHMMSSmmmZ` so file names sort by start time. Schema: [contracts/run-record.schema.json](contracts/run-record.schema.json).

| Field | Type | Rules |
|-------|------|-------|
| `schema_version` | int | 1 |
| `run_id`, `workflow_id` | UUID | |
| `workflow_name` | string | Name at run time. |
| `trigger` | Trigger | Default `Command line` for the CLI, `Editor` for 003. |
| `started` | time | Written at start. |
| `ended` | time or null | null while running or after a crash. |
| `result` | RunResult or null | null while running. Null with no active run: shown as `failed` / `interrupted`, and fixed on disk by the next run of that workflow (research R11). |
| `reason` | Reason or null | Required when `result` is `failed` or `skipped`. |
| `message` | string or null | Plain-language detail, for example the failing action's error (last 2000 characters of host stderr at most). Redacted. |
| `timeout_seconds` | int | The timeout used. |
| `input` | ItemList | Items the run started with (FR-042), redacted like all other text in the record. |
| `actions` | list of ActionLog | One entry per action in the workflow, including `not_run` ones. |
| `log` | list of LogEntry | Every log entry of the run in order, redacted. |

ActionLog: `index`, `action_id`, `definition`, `name`, `outcome` (ActionOutcome), `started` and `ended` (null when not run), `duration_ms`, `input_count`, `output_count` (each null when not run or skipped), `conversion` (`{"from": Kind, "to": Kind}` or null), `message` (null or the error text). Item values between actions and output items are never stored (FR-041).

LogEntry: `time`, `action_index` (null for run-level entries), `depth` (0, plus 1 inside each `RunContext.log_group`, for Loop passes and Run Workflow sub-runs), `level`, `message`.

Retention (FR-044): after a run ends, delete the oldest files in `runs/<workflow-id>/` beyond 100. Deleting a workflow deletes its folder (FR-011).

## Active-run registry (runtime folder)

| File | Content | Meaning |
|------|---------|---------|
| `<workflow-id>.lock` | `{"run_id": "...", "started": "..."}`, held with `flock` for the run | A run of that workflow is active while the lock is held. `active_run` tests it with a short shared lock; `start_run` retries for 0.5 s (research R10). |
| `<workflow-id>.stop` | the run id to stop | Stop request; removed by the runner when it starts and when it ends. |

Folder: research R10. Mode 0700, files 0600.
