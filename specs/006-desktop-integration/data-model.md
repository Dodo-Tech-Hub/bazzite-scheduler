# Data Model: Desktop Integration (006)

Entities from the spec (Key Entities) with fields, rules, and states. Base entities (Workflow, Run record, ItemList, Trigger) are defined in `specs/001-workflow-core/data-model.md` and are not repeated. Decisions: [research.md](research.md).

```mermaid
erDiagram
    WORKFLOW ||--o| DESKTOP_SETTINGS : "trigger.desktop"
    WORKFLOW ||--o{ DESKTOP_ENTRY : "derived, 0 to 2"
    WORKFLOW ||--o| CUSTOM_ICON : "copied image"
    WORKFLOW ||--o{ RUN_RECORD : "trigger names of FR-030"
```

## Desktop settings (stored in the workflow file)

Stored as `trigger.desktop` in the workflow file, part of 001's workflow schema version 1 (owner decision; nothing released, so no migration; single source of truth `specs/001-workflow-core/contracts/workflow.schema.json` `$defs/desktop`). Used when `type` is `quick_action` or `application`; kept but ignored for other types, so switching the type back restores the choices. Missing for a Quick Action or Application: the defaults below apply.

| Field | Type | Default | Rules |
|-------|------|---------|-------|
| `kind` | enum | Quick Action `files_and_folders`, Application `nothing` | `files_and_folders`, `files`, `folders`, `images`, `audio`, `video`, `pdf`, `text`, `nothing` (FR-004). `nothing` with type `quick_action` is a sync problem "Choose what the Quick Action receives." and no entry is written. |
| `file_managers` | enum | `dolphin_and_files` | `dolphin_and_files`, `dolphin`, `files`. Quick Action only. |
| `icon` | string | `""` | `""` (app icon), one name of the themed icon list, `custom.png`, or `custom.svg`. |
| `show_progress_window` | bool | `false` | FR-038. |

Schema fragment (copy for reading; the source of truth is 001's schema):

```json
"desktop": {
  "type": "object",
  "additionalProperties": false,
  "required": ["kind", "file_managers", "icon", "show_progress_window"],
  "properties": {
    "kind": { "enum": ["files_and_folders", "files", "folders", "images", "audio", "video", "pdf", "text", "nothing"] },
    "file_managers": { "enum": ["dolphin_and_files", "dolphin", "files"] },
    "icon": { "enum": ["", "custom.png", "custom.svg", "applications-system", "document-save", "edit-copy", "folder", "image-x-generic", "audio-x-generic", "video-x-generic", "media-playback-start", "system-run", "view-refresh"] },
    "show_progress_window": { "type": "boolean" }
  }
}
```

UI labels of `kind` (FR-004): files and folders, files, folders, image files, audio files, video files, PDF files, text files, nothing.

## Custom icon

| Field | Rule |
|-------|------|
| Path | `$XDG_DATA_HOME/bazzite-scheduler/icons/<workflow-id>.png` or `.svg`, mode 0600, written with 001's atomic write. |
| Source | An image the person picks with the file chooser portal (003). Only PNG and SVG are accepted (icon theme formats); the file is copied, never linked (FR-007). Largest accepted size 1 MiB. |
| Lifetime | Replaced on a new pick of the same type; a PNG and an SVG are kept side by side so undo can return to the other one; removed by `sync` when the workflow no longer exists. Not included in exports; an imported workflow whose `icon` is `custom.*` and has no file uses the app icon. |

## Desktop entry (derived, never stored as truth)

Rendered by `triggers/desktop_entries.py`, written by `triggers/desktop_sync.py`. Templates: [contracts/](contracts/).

| Field | Rule |
|-------|------|
| `place` | `dolphin` (service menus), `files` (Nautilus scripts), `launcher` (applications). |
| `workflow_id` | UUID v4, validated with the 001 pattern before rendering (FR-051). |
| `path` | `dolphin`: `<host data>/kio/servicemenus/bazzite-scheduler-<id>.desktop`; `launcher`: `<host data>/applications/bazzite-scheduler-<id>.desktop`; `files`: `<host data>/nautilus/scripts/<menu name>`. |
| `mode` | `0o700` for `dolphin` and `files` (must be executable, FR-014), `0o600` for `launcher`. |
| `menu_name` | Workflow name cleaned (research D2 for `files`; control characters removed for all), cut to 100 characters, plus ` (n)` for a duplicate `files` name. 003 shows it in the header. |
| `content` | Text from the templates; the only variable parts are the escaped name, the icon value, the MIME list from the kind table, and the workflow ID. |
| marker | The shared owned-file marker of 001 research R24, `# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file.`, as line 1 (`.desktop` files) or line 2 after `#!/bin/sh` (scripts). FR-017. |

Desired entries per workflow:

| Workflow | Entries |
|----------|---------|
| untrusted, any type | none (FR-024) |
| trusted `quick_action`, `dolphin_and_files` | `dolphin` and `files` |
| trusted `quick_action`, `dolphin` or `files` | that one |
| trusted `application` | `launcher` |
| any other type, or deleted | none |

## Sync problem (returned to 003)

| Field | Type | Rule |
|-------|------|------|
| `workflow_id` | UUID or null | null for a problem not tied to one workflow (folder not writable). |
| `place` | `dolphin`, `files`, `launcher` | The header says "Not added to Dolphin / Files / the launcher". |
| `message` | string | One plain sentence, for example "A file not made by Bazzite Scheduler already uses this name.", "The disk is full.", "There is a link where the entry should go." |

## Input refusal (run record reasons)

Failed reasons in the run record (001 run-record schema version 1), returned as `Fail(reason, message)` by `DesktopInputHooks.before_start` and used only for Quick Action triggers:

| Reason | When | Message |
|--------|------|---------|
| `nothing_selected` | no items | Nothing was selected. |
| `input_not_accepted` | an item is not a local existing path, or does not match the kind | “<name>” works only on files on this computer. / “<name>” could not open a selected item. Use files in your home folder or on a connected drive. / The selection could not be read safely. / “<name>” works only on <kind label>. |

## Notifications of a desktop-started run

| Id | When | Title / body | Button (action, target) |
|----|------|--------------|-------------------------|
| `running-<workflow-id>` | run still active after 3 s; withdrawn at the end | "<name> is running" | Stop (`app.stop-run`, `<workflow-id>`) |
| `failed-<workflow-id>` | result `failed` (a newer failure replaces the older one) | "<name> failed" / "<action name>: <reason>" or the refusal message | Show Details (`app.show-run`, `<workflow-id>/<run-id>`), also the default action |
| `skipped-<workflow-id>` | result `skipped`, `already_running` | "<name> is already running." | none |

All are sent with 001's one notification module `ui/notifications.py` (001 research R22).

## Entry lifecycle

The state diagram in the spec ("Entry lifecycle") holds. Every transition is carried out by one `sync` call over all stored workflows (research D10).
