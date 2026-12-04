# Contract: Application launcher entry

One file per trusted Application. Decisions: [research.md](../research.md) D3, D4, D5, D6.

- Path: `<host data>/applications/bazzite-scheduler-<workflow-id>.desktop` (desktop file ID `bazzite-scheduler-<workflow-id>.desktop`, stable across renames, FR-016)
- Mode: `0600`
- Encoding: UTF-8, `\n` line ends, final newline
- After any change in this folder: `update-desktop-database -q <host data>/applications` on the host, best effort

## Template (kind other than `nothing`)

```ini
# Managed by Bazzite Scheduler for workflow {workflow_id}. Do not edit: the app rewrites this file.
[Desktop Entry]
Type=Application
Name={name}
Comment=Workflow made with Bazzite Scheduler
Icon={icon}
Exec=flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run --trigger Application {workflow_id} -- %F
MimeType={mime_launcher}
Categories=Utility;
Terminal=false
StartupNotify=false
```

## Template (kind `nothing`)

Same, without the `MimeType` line, and with this `Exec` (no `--`, no `%F`, so the entry is not in "Open With" and dropped files are not passed):

```ini
Exec=flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run --trigger Application {workflow_id}
```

## Placeholders

| Placeholder | Value |
|-------------|-------|
| `{workflow_id}` | Workflow UUID v4, validated before rendering. |
| `{name}` | Workflow name: control characters removed, trimmed, cut to 100 characters, `\` → `\\`, leading space → `\s`. |
| `{icon}` | As in [dolphin-service-menu.md](dolphin-service-menu.md). |
| `{mime_launcher}` | Launcher column of the kind table (research D5), for example `application/pdf;`. |

## Guarantees

- `desktop-file-validate` reports no error for every kind (unit test when the tool is present; always in quickstart part B).
- Parsing `Exec` gives `flatpak`, `run`, `--command=bazzite-scheduler`, `io.github.Dodo_Tech_Hub.BazziteScheduler`, `run`, `--trigger`, `Application`, `<id>`, and, unless the kind is `nothing`, `--` followed by one argument per opened or dropped file.
- A launcher pinned to a dock keeps working after a rename, because the file name and `Exec` do not contain the name.
- Line 1 is the shared owned-file marker (001 research R24); the app changes or removes the file only when `owner_of` returns this workflow id (FR-017).
