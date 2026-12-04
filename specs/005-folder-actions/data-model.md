# Data Model: Folder Actions (005)

Entities from the spec (Key Entities) with fields, rules, and states. Base entities are in `specs/001-workflow-core/data-model.md` and `specs/004-scheduled-workflows/data-model.md`; this file only adds to them. Decisions: [research.md](research.md).

```mermaid
erDiagram
    WORKFLOW ||--o| TRIGGER_SETTINGS : "trigger (001 schema v1)"
    TRIGGER_SETTINGS ||--o| FOLDER : "type folder_action"
    WORKFLOW ||--o{ RUN_RECORD : "001, trigger Folder change"
    WORKFLOW ||--o| FOLDER_UNITS : "derived, trusted only"
    WORKFLOW ||--o| FOLDER_STATE : "remembered list"
```

## Workflow file (001 schema version 1)

Owner decision (2026-12-04): nothing is released, so `trigger.folder` is part of 001's workflow schema version 1 and needs no migration (001 research R8). The single source of truth is `specs/001-workflow-core/contracts/workflow.schema.json` (`$defs/trigger`, `$defs/folder`); [contracts/trigger.schema.json](contracts/trigger.schema.json) only points there.

### Trigger settings for a Folder Action

| Field | Type | Rules |
|-------|------|-------|
| `enabled` | bool | 004's switch, shared. Forced to `false` on import (001 FR-054). Set to `false` by the loop guard with `WorkflowStore.update_fields` (research F8, 001 research R21). |
| `notify_on_failure` | bool | 004's "Notify me when a run fails", shared, default `true`. |
| `folder` | Folder | Present for type `folder_action` once a folder is chosen. Absent means "Needs folder". |

### Folder (`trigger.folder`)

| Field | Type | Rules |
|-------|------|-------|
| `path` | string | Real host path (research F11): absolute, 1 to 4096 characters, no control character or `\`, no trailing whitespace; under home, `/run/media`, or `/var/mnt`; not the app's own folders or the systemd user unit folder (FR-004). Shown by name in the header, full path in tooltip and accessible name (FR-002). |
| `settle_seconds` | int | 1 to 300, default 5 (FR-008). |
| `include_hidden` | bool | "Include hidden and temporary files", default `false` (FR-010). |

Default trigger of a new Folder Action: `{"enabled": false, "notify_on_failure": true}` (no folder yet). Choosing a folder adds `{"path": ..., "settle_seconds": 5, "include_hidden": false}`; the switch can be turned on only when `folder` is present and the folder is available now (FR-003, US7.3).

Engine check issues (001 FR-009, added through `TYPE_RULES[folder_action].check`, 001 research R20): `missing_folder` when a `folder_action` workflow has no `folder`, `enabled`, or `notify_on_failure`; `bad_folder` when `path` breaks a rule above. Whether the folder exists is not an engine check (a drive may be out); it is a UI state.

### No migration

There is no migration step (001 research R8). A `folder_action` workflow with `trigger: {}` loads with issue `missing_folder` and shows "Choose a folder". Fixtures: Folder Action files in `tests/fixtures/workflows/v1/`.

## Run record reasons

`loop_guard` is part of 001's run-record schema version 1 (owner decision, 001 research R8).

| Reason | Result | Written when | Message |
|--------|--------|--------------|---------|
| `loop_guard` | skipped | The 11th folder-triggered run within 60 s was about to start (FR-016) | `Paused: it kept triggering itself.` |
| `already_running` | skipped | 001 lock refused at a Folder change start | 001 text |

Folder-triggered runs otherwise use 001's records with trigger `Folder change` and `input` = the batch (`file` items, absolute paths, sorted by name; FR-011, FR-021).

## Folder units (derived)

Templates: [contracts/units.md](contracts/units.md).

| Unit | Exists when | Enabled when |
|------|-------------|--------------|
| `bazzite-scheduler-<id>.path` | workflow trusted, type `folder_action`, `folder` valid | `enabled` |
| `bazzite-scheduler-<id>.service` | same | `enabled` (`WantedBy=default.target`, the login check) |

## Folder state (remembered list)

File `$XDG_STATE_HOME/bazzite-scheduler/folders/<workflow-id>.json`, mode 0600, 001's atomic write. Schema: [contracts/folder-state.schema.json](contracts/folder-state.schema.json). Not in the workflow file, so exports do not carry it. Deleting it is safe: the next check takes a new baseline with no run.

| Field | Type | Rules |
|-------|------|-------|
| `schema_version` | int | 1 |
| `folder` | string | The `trigger.folder.path` this list belongs to. |
| `include_hidden` | bool | The option this list belongs to. |
| `mount_point` | string or null | Nearest mount point of the folder when the baseline was taken (research F7); null while the baseline is pending. |
| `names` | sorted list of string, or null | Remembered top-level names; null = baseline pending (folder was not available at reset). Unique. |
| `recent_runs` | list of time | Start times of folder-triggered runs within the last 60 s, at most 10 kept (research F8). |

Rules:

| Event | Effect on the state | Who |
|-------|---------------------|-----|
| First enable, resume (path unit goes from not enabled to enabled) | reset: names = current contents, or null if not available | `sync` (research F9) |
| `folder.path` or `include_hidden` differs from the state | reset | `sync`; the runner does the same quietly as a safety net |
| Check with folder available | names ∩= current names (FR-007); if names null: baseline, no run | runner `before_start` |
| Check with folder not available | nothing | runner |
| Run started | append start time to `recent_runs` | runner `before_start` |
| Run ended (any result except skipped `already_running`) | names ∪= input items ∪ output items directly in the folder (FR-014, FR-015) | runner `after_run` |
| Pause | nothing (list kept, FR-020) | `sync` |
| Delete workflow, type changed away | file deleted | `sync(only=id)` |
| Manual run | nothing (FR-017) | |

## Folder Action state shown to the user (computed, not stored)

Follows 004's state table, first match wins, with folder rows added.

| State | Rule | Text |
|-------|------|------|
| Needs review | `trust` is `untrusted` | 004 |
| Needs folder | no `folder`, or folder not found and switch off | "Choose a folder" / "Folder not found" (US7.3) |
| Needs repair | `sync` status lists this workflow (not for an unavailable folder, research F7) | 004 |
| Running | 001 `active_run(id)` is set | 004 |
| Paused: it kept triggering itself | `enabled` false and the newest run record has reason `loop_guard` | FR-016 |
| Paused | `enabled` false | 004 |
| Folder not available | `enabled` true and the folder check of research F7 fails | "Folder not available" and the path (FR-022) |
| Watching | otherwise | "Watching <folder name>" |

The spec's state diagram ("Folder Action states") maps one to one onto these rows.
