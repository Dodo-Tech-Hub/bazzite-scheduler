# Contract: Dolphin service menu entry

One file per trusted Quick Action with Dolphin selected. Decisions: [research.md](../research.md) D1, D4, D5.

- Path: `<host data>/kio/servicemenus/bazzite-scheduler-<workflow-id>.desktop`
- Mode: `0700` (KIO refuses to run user service menus that are not executable)
- Encoding: UTF-8, `\n` line ends, final newline

## Template

```ini
# Managed by Bazzite Scheduler for workflow {workflow_id}. Do not edit: the app rewrites this file.
[Desktop Entry]
Type=Service
Name={name}
X-KDE-ServiceTypes=KonqPopupMenu/Plugin
MimeType={mime_dolphin}
X-KDE-Protocols=file
Actions=run

[Desktop Action run]
Name={name}
Icon={icon}
Exec=flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run --trigger "Quick Action (Dolphin)" {workflow_id} -- %F
```

## Placeholders

| Placeholder | Value |
|-------------|-------|
| `{workflow_id}` | Workflow UUID v4; rendering fails (programming error) if it does not match the 001 pattern. |
| `{mime_dolphin}` | Dolphin column of the kind table (research D5), for example `image/*;`. Kind `nothing` is never rendered. |
| `{name}` | Workflow name: control characters removed, trimmed, cut to 100 characters, `\` → `\\`, leading space → `\s`; `&` stays as it is, because Dolphin shows it as typed (research D12). |
| `{icon}` | `io.github.dodotechhub.bazzitescheduler` when `icon` is `""`; the themed name; or the absolute path of the copied icon file, with `\` → `\\`. |

## Example (kind `images`, name `Resize "Photos"`)

```ini
# Managed by Bazzite Scheduler for workflow 6f1c2a8e-3b4d-4c5e-9f00-112233445566. Do not edit: the app rewrites this file.
[Desktop Entry]
Type=Service
Name=Resize "Photos"
X-KDE-ServiceTypes=KonqPopupMenu/Plugin
MimeType=image/*;
X-KDE-Protocols=file
Actions=run

[Desktop Action run]
Name=Resize "Photos"
Icon=io.github.dodotechhub.bazzitescheduler
Exec=flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run --trigger "Quick Action (Dolphin)" 6f1c2a8e-3b4d-4c5e-9f00-112233445566 -- %F
```

## Guarantees

- Parsing `Exec` by the Desktop Entry Specification gives exactly: `flatpak`, `run`, `--command=bazzite-scheduler`, `io.github.dodotechhub.bazzitescheduler`, `run`, `--trigger`, `Quick Action (Dolphin)`, `<id>`, `--`, then one argument per selected file (unit test).
- No line other than `Name` and `Icon` contains text derived from the user, and neither can add a line or a key.
- Line 1 is the shared owned-file marker (001 research R24, `storage/owned_files.py`); the app changes or removes the file only when `owner_of` returns this workflow id (FR-017).
- The file passes `desktop-file-validate` except for KDE-specific keys (quickstart).
