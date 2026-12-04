# Contract: folder unit files

Additions to `specs/004-scheduled-workflows/contracts/units.md` for Folder Actions. Folder, marker (001's shared owned-file marker with the workflow id, 001 research R24), file mode, ownership rule, rendering of `<ID>` and `<NAME>`, host-command rules, and the sync order there still apply. The additions below are folded into 004's `units.md` and `triggers/unit_sync.py`. Decisions: research F1, F2, F10, F11.

## Names and ownership (additions)

| Item | Rule |
|------|------|
| Path unit | `bazzite-scheduler-<workflow-id>.path` |
| Service | `bazzite-scheduler-<workflow-id>.service` (same name pattern as 004; a workflow has one type, so names never clash) |
| Owned file | 004's pattern with the suffix group extended to `(service\|timer\|path)` |
| Owned symlink | 004's rule, plus `paths.target.wants/` |

## Rendering inputs (additions)

| Placeholder | Source | Made safe by |
|-------------|--------|--------------|
| `<FOLDER>` | `trigger.folder.path` | must pass the path rules of data-model (absolute, allowed root, no control character, no `\`, no trailing whitespace), else rendering raises `ValueError`; `%` → `%%` |

## Path unit

```ini
# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: <NAME>

[Path]
PathChanged=<FOLDER>

[Install]
WantedBy=paths.target
```

`Unit=` is not written: systemd activates the service with the same name. `MakeDirectory=` is never written (research F11). Trigger limits keep systemd's defaults.

## Service (Folder Action)

```ini
# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: <NAME>
StartLimitIntervalSec=60
StartLimitBurst=30

[Service]
Type=exec
ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <ID> --trigger "Folder change"
TimeoutStopSec=30

[Install]
WantedBy=default.target
```

The double quotes are a constant: systemd splits `ExecStart=` at whitespace outside quotes, so the runner gets `--trigger` and `Folder change` as two arguments. `WantedBy=default.target` gives the check at each start of the user manager (FR-019, research F2).

## Host commands (additions, through `host.bridge.run`, timeout 10 s each)

| Purpose | Command |
|---------|---------|
| Turn on | `systemctl --user enable --now <path>` and `systemctl --user enable <service>` |
| Pause | `systemctl --user disable --now <path>` and `systemctl --user disable <service>` (a run in progress continues; a runner still waiting ends quietly when it re-reads the workflow, research F4) |
| Repair a failed path unit (research F10) | `systemctl --user reset-failed <path> <service>`, then `systemctl --user enable --now <path>` |
| Remove | 004's remove with `<path>` in place of `<timer>` |
| Status | 004's `is-enabled`, plus `systemctl --user show <path> -p Id,ActiveState,SubState,Result` |

## Sync additions for one Folder Action

Inside 004's sync order:

1. Desired files: the path unit and service above, or none when the workflow is missing, untrusted, not `folder_action`, or has no valid `folder`.
2. Before `enable --now <path>` when the path unit is not enabled yet, and whenever the folder state's `folder` or `include_hidden` differ from the workflow: `folder_state.reset(workflow)` (research F9).
3. When the desired set is empty because the workflow is gone or is no longer a Folder Action: delete `folders/<id>.json` after the units are removed.

Status problem codes added to 004's list: `path_missing`, `path_not_active` (switch on, folder available, and the path unit's `ActiveState` is not `active`). An unavailable folder is never a Repair problem (research F7).

## Manual removal (README text)

004's loop with `bazzite-scheduler-*.path` added to the file globs.
