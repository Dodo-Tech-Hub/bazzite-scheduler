# Contract: schedule unit files

The files the app writes to `~/.config/systemd/user/` for a Scheduled workflow, and the rules for touching them. Covers FR-030, FR-032, FR-033, FR-039, FR-041. Decisions: research S1 to S3, S12. 005 reuses the naming, marker, ownership, and sync rules for its path units; the additions are folded in below. The marker and ownership rule are 001's shared owned-file rule (001 research R24, `storage/owned_files.py`), also used by 006's desktop entries.

## Names and ownership

| Item | Rule |
|------|------|
| Folder | 001 `storage.paths.systemd_user_unit_dir()`: the host config folder (`$HOST_XDG_CONFIG_HOME` or `~/.config` under the real home, not the sandbox `$XDG_CONFIG_HOME`) plus `systemd/user`. Created by the Flatpak permission `--filesystem=xdg-config/systemd/user:create`. |
| Service | `bazzite-scheduler-<workflow-id>.service` |
| Timer | `bazzite-scheduler-<workflow-id>.timer` (not for kind `at_login`) |
| Path unit | `bazzite-scheduler-<workflow-id>.path` (005 Folder Action) |
| Owned file | name matches `^bazzite-scheduler-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.(service\|timer\|path)$` **and** 001 `owner_of(path)` returns the same id (regular file, marker on line 1) |
| Owned symlink | a symlink with an owned name in `timers.target.wants/`, `paths.target.wants/`, or `default.target.wants/` |
| Marker (line 1) | `# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.` (001 research R24) |
| File mode | 0600, atomic replace (001 R9) |

The app never reads, changes, or removes anything else in the folder. A file with an owned name but no marker is reported in diagnostics as "not created by Bazzite Scheduler" and left alone.

## Rendering inputs

| Placeholder | Source | Made safe by |
|-------------|--------|--------------|
| `<ID>` | workflow `id` | must match the UUID v4 pattern, else rendering raises `ValueError` |
| `<NAME>` | workflow `name` | control characters and `\` removed, `%` → `%%` |
| `<CALENDAR>` | research S2 mapping; Advanced uses the normalized form from `systemd-analyze calendar` | plain kinds are built from validated numbers; Advanced matches the expression pattern of the schema |
| `<PERSISTENT>` | `catch_up` | `true` / `false` |
| `<DELAY>` | `random_delay_minutes` | integer from the enum; line omitted when 0 |
| `<BOOT_DELAY>` | `delay_minutes` | integer; `0` written as `1s` |

Rendering is a pure function (`triggers/units.py`) with golden-file tests per kind.

## Service (every kind)

```ini
# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: <NAME>

[Service]
Type=exec
ExecStart=/usr/bin/flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run <ID> --trigger Schedule
TimeoutStopSec=30
```

Kind `at_login` adds:

```ini

[Install]
WantedBy=default.target
```

## Timer, calendar kinds (once, every_minutes, every_hours, daily, weekly, monthly, advanced)

```ini
# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: <NAME>

[Timer]
OnCalendar=<CALENDAR>
AccuracySec=1s
Persistent=<PERSISTENT>
RandomizedDelaySec=<DELAY>min

[Install]
WantedBy=timers.target
```

Examples of `<CALENDAR>`: `*-*-* 08:00:00`, `Mon,Fri *-*-* 18:30:00`, `*-*-* *:00/15:00`, `*-*-* 00/6:00:00`, `*-*-31 08:00:00`, `*-*~01 08:00:00`, `2026-12-24 08:00:00`, `Mon..Fri *-*-* 08:00:00`.

## Timer, after_boot

```ini
# Managed by Bazzite Scheduler for workflow <ID>. Do not edit: the app rewrites this file.
[Unit]
Description=Bazzite Scheduler: <NAME>

[Timer]
OnBootSec=<BOOT_DELAY>min
AccuracySec=1s
RandomizedDelaySec=<DELAY>min

[Install]
WantedBy=timers.target
```

## Host commands (through `host.bridge.run`, timeout 10 s each)

| Purpose | Command |
|---------|---------|
| Load changed files | `systemctl --user daemon-reload` |
| Turn on | `systemctl --user enable --now <timer>`; at_login: `systemctl --user enable <service>` |
| Pause | `systemctl --user disable --now <timer>`; at_login: `systemctl --user disable <service>` (a run in progress continues) |
| Reset catch-up stamp (research S8) | `systemctl --user stop <timer>` then `systemctl --user clean --what=state <timer>` |
| Remove | `systemctl --user disable --now <timer>` or `disable <service>`, delete files, `daemon-reload`, `systemctl --user reset-failed <names>` (errors ignored) |
| Enabled states | `systemctl --user is-enabled <names...>` (one line per name; non-zero exit is normal) |
| Next and last | `systemctl --user list-timers --all --output=json 'bazzite-scheduler-*.timer'` |
| Diagnostics | `systemctl --user show <timer> <service> --timestamp=unix -p Id,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,Result` |
| Validate, preview, lateness | `systemd-analyze calendar --iterations=<N> [--base-time=@<epoch>] -- <expression>` with `LC_ALL=C` |
| Stop fallback (FR-048) | `systemctl --user stop <service>` |

Every argument is a separate `argv` entry (001 host bridge guarantee 1). Unit names are built only from validated IDs.

## Sync order for one workflow

```mermaid
sequenceDiagram
    participant A as App (editor, CLI, Repair)
    participant F as storage.unit_files
    participant H as host.bridge (systemctl)
    A->>A: render desired files from the workflow file (none if untrusted, not Scheduled, or invalid)
    A->>F: list owned files and symlinks
    alt a file must go
        A->>H: disable --now (timer) or disable (service)
        A->>F: delete file, delete dangling owned symlinks
    end
    A->>F: write new or changed files (atomic, 0600)
    opt any file written or deleted
        A->>H: daemon-reload
    end
    opt timer content changed, or switch turned on
        A->>H: stop timer, clean --what=state timer
    end
    A->>H: enable --now or disable --now
    A->>H: list-timers (next run for the header)
```

A host call that fails stops the sync for that workflow and reports it; the next status check shows "Needs repair".

## Manual removal (README text for users who uninstalled first)

```bash
cd ~/.config/systemd/user
for u in bazzite-scheduler-*.timer bazzite-scheduler-*.path bazzite-scheduler-*.service; do [ -e "$u" ] && systemctl --user disable --now "$u"; done
rm -f bazzite-scheduler-*.timer bazzite-scheduler-*.service bazzite-scheduler-*.path
systemctl --user daemon-reload
```
