# Data Model: Scheduled Workflows (004)

Entities from the spec (Key Entities) with fields, rules, and states. Base entities (Workflow, Run record, active-run registry) are in `specs/001-workflow-core/data-model.md`; this file only adds to them. Decisions: [research.md](research.md).

```mermaid
erDiagram
    WORKFLOW ||--o| TRIGGER_SETTINGS : "trigger (001 schema v1)"
    TRIGGER_SETTINGS ||--o| SCHEDULE : "type scheduled"
    WORKFLOW ||--o{ RUN_RECORD : "001, trigger Schedule"
    WORKFLOW ||--o| SCHEDULE_UNITS : "derived, trusted only"
    WORKFLOW ||--o| SCHEDULE_STATE : "runner bookkeeping"
```

## Workflow file (001 schema version 1)

Owner decision (2026-12-04): nothing is released, so the trigger fields are part of 001's workflow schema version 1 and need no migration (001 research R8). The single source of truth is `specs/001-workflow-core/contracts/workflow.schema.json` (`$defs/trigger`, `$defs/schedule`); [contracts/trigger.schema.json](contracts/trigger.schema.json) only points there.

### Trigger settings (`trigger`)

Shared by every workflow type that has a trigger; 005's `folder` and 006's `desktop` objects sit next to `schedule` in the same schema version.

| Field | Type | Rules |
|-------|------|-------|
| `enabled` | bool | The on/off switch (FR-022). Shared with 005 ("Enabled or paused state is shared with 004"). Forced to `false` on import (FR-036). Written outside the editor only with `WorkflowStore.update_fields` (Remove all schedules, 005's loop guard; 001 research R21). |
| `notify_on_failure` | bool | "Notify me when a run fails", default `true` (FR-028). Shared with 005. |
| `schedule` | Schedule | Present only for type `scheduled`. |

A Manual workflow has `trigger: {}`. When the type changes, the editor replaces `trigger` with the new type's default (FR-035, 003 FR-014). The engine check (001 FR-009, through `TYPE_RULES[scheduled].check`, 001 research R20) adds issue `missing_schedule` when a `scheduled` workflow has no `schedule`, `enabled`, or `notify_on_failure`.

### Schedule (`trigger.schedule`)

Fields used by a kind are required for it; fields not used by the kind must be absent (engine check, issue `bad_schedule`). Flat fields keep the schema simple and readable.

| Field | Type | Kinds | Rules |
|-------|------|-------|-------|
| `kind` | enum | all | `once`, `every_minutes`, `every_hours`, `daily`, `weekly`, `monthly`, `at_login`, `after_boot`, `advanced` (FR-002) |
| `date` | `YYYY-MM-DD` | once | Local date. With `time`, must be in the future when saved (US2.3). |
| `time` | `HH:MM` | once, daily, weekly, monthly | Local 24-hour time; shown in 12 or 24 hour format (research S16). |
| `interval` | int | every_minutes, every_hours | Minutes: 1, 2, 5, 10, 15, 20, 30. Hours: 1, 2, 3, 4, 6, 8, 12 (FR-003). |
| `weekdays` | list of enum | weekly | Non-empty, unique, from `mon`…`sun` ("Pick at least one day.", US2.2). Stored Monday first. |
| `day_of_month` | int 1–31 or `"last"` | monthly | 29 to 31 show the skip note (FR-006). |
| `delay_minutes` | int 0–60 | after_boot | FR-005. |
| `expression` | string | advanced | 1–200 characters, `^[A-Za-z0-9 ,.:*/~+_-]+$`, valid for `systemd-analyze calendar` and runs again (FR-008, FR-010, research S4). |
| `catch_up` | bool | all | Default `true` (FR-016). Ignored by at_login and after_boot. |
| `random_delay_minutes` | int | all | 0 (None, default), 1, 5, 15, 30, 60 (FR-017). Ignored by at_login. |
| `if_running` | enum | all | `skip` (default) or `queue` (FR-018). |
| ~~`only_on_ac_power`~~ | removed | — | Replaced by 007's condition `plugged_in` (FR-020, 007 FR-021, analysis A17). |

Default schedule of a new Scheduled workflow: `{"kind": "daily", "time": "08:00", "catch_up": true, "random_delay_minutes": 0, "if_running": "skip"}`, with `enabled: true` and `notify_on_failure: true`.

### No migration

There is no migration step (001 research R8). A `scheduled` workflow with `trigger: {}` (for example written by hand) loads and shows issue `missing_schedule`; the header offers the default schedule with the switch off. Fixtures: one v1 Manual and one v1 Scheduled file in `tests/fixtures/workflows/v1/`.

## Run record reasons

`on_battery` was replaced by 007's `conditions_not_met` (analysis A17).

| Reason | Result | Written when | Message |
|--------|--------|--------------|---------|
| `already_running` | skipped | 001 lock refused, or the Schedule hook found an overlapped elapse in skip mode (research S10) | `"<name>" was still running.` |
| `conditions_not_met` | skipped | 007: a condition such as "Plugged in" is not met at start (007 FR-019, FR-021) | `Conditions not met: <names>` |
| `needs_review` | failed | 001, untrusted at a Schedule start (FR-037) | 001 text |

A skipped record has `actions` with every action `not_run`, `input` empty, and `started` = `ended` = the time of the check.

## Schedule units (derived)

Generated text, never edited by the user, always rebuildable from the workflow file. Templates and rules: [contracts/units.md](contracts/units.md).

| Unit | Exists when | Enabled when |
|------|-------------|--------------|
| `bazzite-scheduler-<id>.service` | workflow trusted, type `scheduled`, schedule valid | kind `at_login` and `enabled` |
| `bazzite-scheduler-<id>.timer` | same, and kind is not `at_login` | `enabled` |

## Schedule state (runner bookkeeping)

File `$XDG_STATE_HOME/bazzite-scheduler/schedules/<workflow-id>.json`, mode 0600, written with 001's atomic write. Not user data; deleting it is safe (the next start counts as on time). Deleted with the workflow.

| Field | Type | Written by | Used for |
|-------|------|------------|----------|
| `last_start` | time or null | Schedule hook when a run starts | Overlap check (research S10) |
| `last_end` | time or null | Schedule hook after the run | Overlap check |
| `boot_id` | string or null | Schedule hook when an after_boot run starts | Once per boot (research S7) |

## Schedule state shown to the user (computed, not stored)

| State | Rule (first match wins) |
|-------|-------------------------|
| Not valid | The editor has an invalid schedule draft that differs from the file (not saved; the header shows the error, FR-014). |
| Needs review | `trust` is `untrusted`. |
| Needs repair | `sync` status lists this workflow (research S12). |
| Running | 001 `active_run(id)` is not null. |
| Paused | `enabled` is false. |
| Finished | kind `once` and the timer has no next elapse (date passed). |
| Active | otherwise; shows the next run time from `list-timers` (research S5). |

Transitions follow the state diagram in `spec.md` ("Schedule States").

## Plain summary (FR-009, FR-011)

| Kind | Summary |
|------|---------|
| once | `Once on <date> at <time>` |
| every_minutes | `Every <N> minutes` (`Every minute` for 1) |
| every_hours | `Every <N> hours` (`Every hour` for 1) |
| daily | `Every day at <time>` |
| weekly | `Every Monday and Friday at 18:30` (days joined with commas and "and"; all 7 days gives `Every day at …`; Mon–Fri gives `Every weekday at …`) |
| monthly | `Every month on day <D> at <time>`, `Every month on the last day at <time>` |
| at_login | `When you log in` |
| after_boot | `<D> minutes after the computer starts` (`When the computer starts` for 0) |
| advanced | research S4 pattern, else none |

Suffixes in the header only: `Starts up to <n> minutes later than set.` (random delay), the monthly skip note (FR-006), the daylight-saving note (research S13).
