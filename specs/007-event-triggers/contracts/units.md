# Contract: event watcher unit and event runs

Additions to [004 contracts/units.md](../../004-scheduled-workflows/contracts/units.md). Its folder, file mode, atomic write, host-command rules, and sync order apply unchanged. Decisions: research E1, E8, E11.

## Names and ownership

| Item | Rule |
|------|------|
| Watcher service | `bazzite-scheduler-events.service`, one per user, in 004's unit folder. |
| Marker (line 1) | `# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file.` (an app-level variant of 001's marker, R24; see `plan.md`, "Changes needed in 001"). |
| Owned | the exact name above **and** the exact marker on line 1, regular file (001 `owner_of` rule). Owned symlink: that name in `graphical-session.target.wants/`. |
| Event runs | transient units `bazzite-scheduler-run-<token>.service` (`token` 32 hex characters) created by `systemd-run --collect`; no file, removed by systemd when the run ends. The app never lists or removes them. |

## Watcher service

```ini
# Managed by Bazzite Scheduler for the event watcher. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: event watcher
DefaultDependencies=no
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=exec
ExecStart=/usr/bin/flatpak run --die-with-parent --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler watch-events
Restart=on-failure
RestartSec=4
TimeoutStopSec=10

[Install]
WantedBy=graphical-session.target
```

`DefaultDependencies=no` lets the watcher start after `graphical-session.target` without the target automatically ordering itself after the service it wants. The explicit `PartOf` ties the watcher to session shutdown.

No user text in the file. Fallback if `graphical-session.target` is not reached in Gaming Mode (research E8 [verify]): `WantedBy=default.target`, no `PartOf`, and the watcher detects session changes itself.

## Host commands (through `host.bridge.run`, timeout 10 s)

| Purpose | Command |
|---------|---------|
| Turn on | `systemctl --user enable --now bazzite-scheduler-events.service` |
| Turn off | `systemctl --user disable --now bazzite-scheduler-events.service` |
| Pick up a changed file | `systemctl --user daemon-reload`, then `systemctl --user try-restart bazzite-scheduler-events.service` |
| Diagnostics (FR-014) | `systemctl --user show bazzite-scheduler-events.service --timestamp=unix -p ActiveState,SubState,UnitFileState,NRestarts,ExecMainStartTimestamp,CPUUsageNSec,MemoryCurrent` |
| Start an event run | `systemd-run --user --collect --quiet --unit=bazzite-scheduler-run-<token> -- /usr/bin/flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <workflow-id> --trigger Event --event <token>` |

`<workflow-id>` must match the UUID v4 pattern and `<token>` `^[0-9a-f]{32}$`, else the call raises before any host process starts. Every argument is a separate `argv` entry.

## Manual removal (README addition)

004's manual removal loop already covers `bazzite-scheduler-*.service`, which includes the watcher. The README adds: `systemctl --user disable --now bazzite-scheduler-events.service` before `flatpak uninstall`, or `bazzite-scheduler schedules remove-all --yes`.
