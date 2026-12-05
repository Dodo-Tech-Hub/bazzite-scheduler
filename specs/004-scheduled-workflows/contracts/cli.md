# Contract: command-line additions

Additions to `specs/001-workflow-core/contracts/cli.md`. Global options, output style, and exit codes there still apply. Calls from the Flatpak use `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler <command> ...`.

## `run … --trigger Schedule` (used only by the app's own units)

No new options. With `--trigger Schedule` the CLI passes a fresh `ScheduleRunHooks` (from `TRIGGER_HOOKS`, 001 research R20) of [schedules-api.md](schedules-api.md) to `start_run`. Behavior added on top of 001:

| Case | Run record | Exit | Stderr (system log) |
|------|-----------|------|---------------------|
| Workflow not Scheduled or switch off | none | 0 | `bazzite-scheduler: "<name>" has no active schedule; nothing to do. Use "Repair schedules" in the app.` |
| After the computer starts, already ran this boot | none | 0 | `bazzite-scheduler: "<name>" already ran since the computer started.` |
| Late start, catch-up off | none | 0 | `bazzite-scheduler: "<name>" missed its time and "Catch up missed runs" is off.` |
| Late start after an overlapped elapse, "Skip the new run" | skipped `already_running` | 7 | `bazzite-scheduler: "<name>" is already running.` |
| Conditions not met (007, for example "Plugged in") | skipped `conditions_not_met` | 0 | `bazzite-scheduler: "<name>" was skipped: Conditions not met: <names>.` |
| "Run after the current one" and another run holds the lock | as 001 after the wait | as 001 | none while waiting |

No new exit code. A quiet end and an "On battery" skip exit 0, because nothing went wrong and the service should not show as failed; "Already running" keeps 001's exit 7.

## `schedules`

```text
bazzite-scheduler schedules status [--json]
bazzite-scheduler schedules sync [--json]
bazzite-scheduler schedules remove-all [--yes] [--json]
```

### `schedules status`

Compares the workflow files with the owned unit files and their systemd state (research S12). Covers schedules and 005's folder watches; the `--help` text says "schedules and folder watches". Changes nothing.

Plain output, one line per Scheduled workflow, tab-separated: `<id>\t<name>\t<state>\t<next run or ->`, where `<state>` is `active`, `paused`, `finished`, `needs-review`, `running`, or `needs-repair: <problem>` (Folder Actions: `watching`, `paused`, `needs-folder`, `not-available`, `needs-review`, `running`, `needs-repair: <problem>`); then one line per owned unit with no workflow: `<unit>\tno workflow`.

`--json`:

```json
{
  "in_sync": false,
  "workflows": [
    {"id": "6f1c2a8e-3b4d-4c5e-9f00-112233445566", "name": "Back up saves", "state": "active", "next": "2026-12-05T08:00:00.000+07:00", "last": "2026-12-04T08:00:03.120+07:00", "problems": []},
    {"id": "0b7e…", "name": "Clean downloads", "state": "needs_repair", "next": null, "last": null, "problems": ["timer_missing"]}
  ],
  "orphans": ["bazzite-scheduler-1a2b….timer"]
}
```

Problem codes: `service_missing`, `timer_missing`, `path_missing` (005), `unit_out_of_date`, `enabled_mismatch`, `timer_not_active`, `path_not_active` (005), `not_owned` (owned name without the 001 marker; reported, never changed). An unavailable watched folder is never a problem.

Exit 0 when in sync, 1 when anything needs repair, 3 when the unit folder or host cannot be reached.

### `schedules sync` (Repair)

Brings units in line with the workflow files (FR-039). Plain output: one line per change, for example `Updated "Back up saves".`, `Removed a schedule with no workflow (bazzite-scheduler-1a2b….timer).`, then `Schedules are in order.` or `Nothing to repair.` `--json`: `{"changes": [{"workflow_id": "...", "unit": "...", "action": "written" | "removed" | "enabled" | "disabled" | "reset"}], "errors": [...]}`. Exit 0 when everything applied, 1 when any host call failed.

### `schedules remove-all`

Removes every owned unit and symlink and sets every Scheduled and Folder Action workflow's switch off with `WorkflowStore.update_fields` (001 research R21), keeping the workflow files (FR-040). On a terminal without `--yes` it asks `Remove all schedules? Workflows are kept. [y/N] `; without a terminal it needs `--yes`, else exit 2. Plain output: `Removed <n> schedules. Workflows are kept.` The README tells users to run this before `flatpak uninstall`.

## `stop`

Unchanged from 001. The app uses it for every stop of a run in another process (FR-048).
