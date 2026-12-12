# Data Model: Event Triggers and Run Conditions (007)

Entities from the spec (Key Entities) with fields, rules, and states. Base entities are in `specs/001-workflow-core/data-model.md` and `specs/004-scheduled-workflows/data-model.md`; this file only adds to them. Decisions: [research.md](research.md).

```mermaid
erDiagram
    WORKFLOW ||--o| TRIGGER_SETTINGS : "trigger (001 schema v1)"
    TRIGGER_SETTINGS ||--o| EVENT_SETTINGS : "type event"
    TRIGGER_SETTINGS ||--o| SCHEDULE : "type scheduled (004)"
    TRIGGER_SETTINGS ||--o| FOLDER : "type folder_action (005)"
    TRIGGER_SETTINGS ||--o{ CONDITION : "scheduled, event, folder_action"
    EVENT_SETTINGS ||--|{ EVENT : "1 to 10, joined by or"
    WORKFLOW ||--o{ RUN_RECORD : "001, trigger Event"
    WORKFLOW ||--o| EVENT_RUN_STATE : "runner bookkeeping"
    WATCHER_STATE ||--o{ EVENT : "arm flags per workflow and event"
```

## Workflow file (001 schema version 1)

Owner decision (2026-12-04): nothing is released, so these fields are part of 001's workflow schema version 1 and need no migration (001 research R8). The single source of truth is `specs/001-workflow-core/contracts/workflow.schema.json` (`$defs/trigger`, `$defs/event_settings`, `$defs/event`, `$defs/condition`); [contracts/trigger.schema.json](contracts/trigger.schema.json) only points there.

### Workflow type

`type` gains `event` (FR-001). The new-workflow picker shows Manual, Scheduled, Event in the MVP (`specs/README.md`).

### Trigger settings (`trigger`), fields added by 007

| Field | Type | Types | Rules |
|-------|------|-------|-------|
| `enabled` | bool | scheduled, event, folder_action | 004's switch, unchanged. Forced to `false` on import. |
| `notify_on_failure` | bool | scheduled, event, folder_action | 004's, unchanged; default `true`. |
| `conditions` | list of Condition | scheduled, event, folder_action | 0 to 10 entries, joined by "and" (FR-016). Empty means always run. Absent for other types. |
| `ask_before_running` | bool | scheduled, event, folder_action | Default `false` (FR-023). |
| `notify_when_run` | bool | scheduled, event, folder_action | Default `false` (FR-023). |
| `event` | EventSettings | event | Present only for type `event`. |

`conditions`, `ask_before_running`, and `notify_when_run` sit at the trigger level so Convert To keeps them (FR-029, research E19). The engine check adds issue `missing_event` when an `event` workflow has no `event`, `enabled`, `notify_on_failure`, `conditions`, `ask_before_running`, or `notify_when_run`; `bad_event` or `bad_conditions` for rule breaks below; `no_working_event` when every event needs a missing capability (research E17).

### 004 change: `schedule.only_on_ac_power` is removed

FR-021 and analysis A16: the field is gone from `$defs/schedule`; a user who wants it adds the condition `plugged_in`. 004's default schedule loses the field. The run-record reason `on_battery` is replaced by `conditions_not_met` with message "Conditions not met: Plugged in".

### EventSettings (`trigger.event`)

| Field | Type | Rules |
|-------|------|-------|
| `events` | list of Event | 1 to 10 entries, joined by "or" (FR-002). |
| `if_running` | enum | `skip` (default) or `queue`; same words as 004 (edge case "already running"). |
| `cooldown_minutes` | int | 0 (Off, default), 1, 5, 10, 30, 60 (FR-023). |

Default of a new Event workflow: `{"events": [{"kind": "battery_below", "percent": 20}], "if_running": "skip", "cooldown_minutes": 0}` with `enabled: true`, `notify_on_failure: true`, `conditions: []`, `ask_before_running: false`, `notify_when_run: false`. On a computer with no battery the default event is `{"kind": "network_connected"}`, because power events cannot work there (FR-008).

### Event (`trigger.event.events[]`)

Fields used by a kind are required for it; other fields must be absent (engine check `bad_event`).

| `kind` | Fields | Label (`event_name`, record) | Items (FR-006) | Variables set (FR-005) |
|--------|--------|------------------------------|----------------|------------------------|
| `battery_below` | `percent` 5–95 step 5 | `Battery falls below <N>%` | none | `event_battery_level` |
| `battery_above` | `percent` 5–95 step 5 | `Battery rises above <N>%` | none | `event_battery_level` |
| `charger_connected` | — | `Charger connected` | none | `event_battery_level` |
| `charger_disconnected` | — | `Charger disconnected` | none | `event_battery_level` |
| `idle` | `minutes` 1, 2, 5, 10, 15, 30, 60; `ignore_inhibitors` bool (default false) | `Idle for <N> minutes` | none | — |
| `back_from_idle` | `minutes` (same set, default 5) | `Back from idle` | none | — |
| `wake` | — | `Wake from sleep` | none | — |
| `session_started` | `session` `desktop` or `gaming` | `Session started: Desktop Mode` / `Gaming Mode` | none | — |
| `app_opened` | `app_id` (desktop ID), `app_name` | `App opened: <name>` | one text item: app name | `event_app_name` |
| `app_closed` | `app_id`, `app_name` | `App closed: <name>` | none | `event_app_name` |
| `game_started` | `game_id` (Steam App ID as string, or absent for Any), `game_name` (absent for Any) | `Game started: <name>` / `Game started: Any game` | one text item: game name | `event_game_name`, `event_game_id` |
| `game_closed` | same | `Game closed: <name>` / `Any game` | none | `event_game_name`, `event_game_id` |
| `network_connected` | — | `Network connected` | none | `event_network_name` |
| `network_disconnected` | — | `Network disconnected` | none | — |
| `wifi_joined` | `network` (connection name, or absent for Any) | `Wi-Fi joined: <name>` / `Any Wi-Fi` | none | `event_network_name` |
| `wifi_left` | same | `Wi-Fi left: <name>` / `Any Wi-Fi` | none | `event_network_name` |
| `storage_connected` | `drive` `{uuid, label}` or absent for Any | `Storage connected: <label>` / `Any drive` | one file item: mount folder | `event_drive_name` |
| `storage_removed` | same | `Storage removed: <label>` / `Any drive` | none | `event_drive_name` |
| `bluetooth_connected` | `device` `{address, name}` or absent for Any | `Bluetooth device connected: <name>` / `Any device` | none | `event_device_name` |
| `bluetooth_disconnected` | same | `Bluetooth device disconnected: <name>` / `Any device` | none | `event_device_name` |

Field rules: `app_id` matches 002's desktop ID pattern; `game_id` `^[0-9]{1,20}$`; `network` 1–64 characters, no control characters; `drive.uuid` 1–64 characters `^[A-Za-z0-9-]+$`, `drive.label` 0–64 characters, no control characters; `device.address` `^([0-9A-F]{2}:){5}[0-9A-F]{2}$`, `device.name` 0–64 characters; names are display text only and are never part of a command. Labels in the table are also the summaries used in the editor and the list ("When battery falls below 20%": "When " + label with the first letter lowered, FR-027).

### Condition (`trigger.conditions[]`)

| `kind` | Fields | Summary (also the name in "Conditions not met: …") |
|--------|--------|-----------------------------------------------------|
| `plugged_in` | — | `Plugged in` |
| `on_battery` | — | `On battery` |
| `battery_at_least` | `percent` 5–95 step 5 | `Battery at least <N>%` |
| `battery_below` | `percent` 5–95 step 5 | `Battery below <N>%` |
| `time_between` | `start`, `end` `HH:MM`, `start ≠ end` | `Between <start> and <end>` (12 or 24 hour, 004 S16) |
| `weekdays` | `days`: non-empty unique list `mon`…`sun`, Monday first | `On <days>` (004 summary rules for day lists) |
| `network_connected` | — | `Connected to a network` |
| `on_wifi` | `network` or absent for Any | `On Wi-Fi: <name>` / `On Wi-Fi` |
| `not_metered` | — | `Not on a metered connection` |
| `user_idle` | `minutes` (idle set) | `Idle for at least <N> minutes` |
| `user_active` | — | `User is active` (idle under 1 minute) |
| `app_running` | `app_id`, `app_name` | `<name> is running` |
| `app_not_running` | `app_id`, `app_name` | `<name> is not running` |
| `game_running` | `game_id`, `game_name`, or both absent for Any | `<name> is running` / `A game is running` |
| `no_game_running` | — | `No game is running` |
| `desktop_mode` | — | `In Desktop Mode` |
| `gaming_mode` | — | `In Gaming Mode` |

A condition that cannot be checked on this computer counts as not met and its name gets " (cannot be checked on this computer)" (FR-022, research E15).

## Built-in variables (FR-005)

001's `BUILTINS` gains `event_name`, `event_battery_level`, `event_app_name`, `event_game_name`, `event_game_id`, `event_drive_name`, `event_device_name`, `event_network_name`. They are read-only, empty in every run that was not started by an event, and filled from the pending event file in an Event run (research E14). `event_battery_level` is the integer level as text, empty on a computer with no battery.

## Run records

| Field or value | Change | Rule |
|----------------|--------|------|
| `trigger` | enum gains `Event` | Event runs. |
| `event` | new string field, null for other triggers | The event label; the app shows the trigger as "Event: <label>" (FR-007). |
| reason `conditions_not_met` | new, skipped | Message `Conditions not met: <names>` (FR-019). Replaces `on_battery`. |
| reason `skipped_by_you` | new, skipped | Message `Skipped by you.` (FR-024). |
| reason `no_answer` | new, skipped | Message `No answer.` (FR-024, US7.2). |

Skipped records follow 004's shape (every action `not_run`, input empty, `started` = `ended`). They never send a notification (FR-019). A cooldown hit writes no record (FR-025).

## Event run state (runner bookkeeping)

File `$XDG_STATE_HOME/bazzite-scheduler/events/<workflow-id>.json`, mode 0600, atomic write, written only by the Event hooks. Deleted with the workflow (by `sync`, like 004's schedule state).

| Field | Type | Used for |
|-------|------|----------|
| `last_start` | time or null | Cooldown (research E12). |

## Pending event (one per launched run)

File `events/pending/<token>.json`, mode 0600, written by the watcher, read and deleted by the Event hooks (research E11). Files older than one hour are deleted by the watcher at start.

| Field | Type |
|-------|------|
| `workflow_id` | UUID |
| `event_index` | int (index in `events`) |
| `label` | string |
| `variables` | object, `event_*` name to text |
| `items` | 001 item list (`{"kind": "file" or "text", "values": [...]}`) or empty |
| `fired` | time |

## Watcher state

File `events/watcher.json`, mode 0600, written only by the watcher. Not user data; deleting it is safe (thresholds re-arm after their first reading, research E10).

| Field | Type | Used for |
|-------|------|----------|
| `armed` | object `<workflow-id>/<event-index>/<settings hash>` to bool | Threshold and idle re-arm (FR-004). The key includes a hash of the event's settings so an edited event starts fresh. |
| `cooldown_hits` | object workflow ID to int | Diagnostics (US7.4). |
| `started` | time | Diagnostics: last watcher start (FR-014, alongside systemd's restart count). |
| `session_id` | string or null | Last graphical session target invocation handled by the watcher. Older files omit this field. |

## Answer file (Ask before running)

File `$XDG_STATE_HOME/bazzite-scheduler/asks/<token>`, mode 0600, content `run` or `skip`, written by the editor app's `app.answer-run` action, read and deleted by `pre_run` (research E16).

## Event workflow state shown to the user (computed, not stored)

| State | Rule (first match wins) | Shown in list |
|-------|-------------------------|---------------|
| Needs review | `trust` is `untrusted` | "Needs review" |
| Cannot work | issue `no_working_event` | the capability reason |
| Needs repair | `sync` status lists the watcher unit | "Needs repair" |
| Running | 001 `active_run(id)` | "Running" |
| Paused | `enabled` is false | "Paused" |
| Watching | otherwise | summary plus last run result (FR-027) |

```mermaid
stateDiagram-v2
    [*] --> NeedsReview: imported
    [*] --> Watching: created and switched on
    NeedsReview --> Paused: reviewed (switch stays off)
    Paused --> Watching: switch on (some event can work)
    Watching --> Paused: switch off
    Watching --> Running: event matched, conditions met
    Running --> Watching: run ended
    Watching --> NeedsRepair: watcher unit missing or not active
    NeedsRepair --> Watching: Repair
```
