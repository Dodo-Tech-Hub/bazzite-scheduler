# Contract: command-line additions (007)

Additions to `specs/001-workflow-core/contracts/cli.md` and `specs/004-scheduled-workflows/contracts/cli.md`. Global options, output style, and exit codes there still apply.

## `run`

```text
bazzite-scheduler run <workflow-id|path> ... [--trigger Event --event TOKEN] [--check-conditions]
```

| Option | Meaning |
|--------|---------|
| `--trigger Event` | Recorded trigger `Event`. Requires `--event`. Used only by the event watcher's transient units. |
| `--event TOKEN` | The pending event file token, `^[0-9a-f]{32}$`; anything else is a usage error (exit 2). Only with `--trigger Event`. |
| `--check-conditions` | Check the workflow's conditions before a manual run (FR-020). Not met: skipped record `conditions_not_met`, message on stderr, exit 0. Not allowed with `--trigger Schedule`, `Folder change`, or `Event`, which always check (exit 2). A workflow with no conditions runs as usual. |

With `--trigger Event` the CLI passes `TRIGGER_HOOKS[Trigger.EVENT](token)` to `start_run`. Behavior added on top of 001:

| Case | Run record | Exit | Stderr (system log) |
|------|-----------|------|---------------------|
| Pending file missing, unreadable, or for another workflow | none | 0 | `bazzite-scheduler: event <token> was not found; nothing to do.` |
| Workflow not an Event workflow, or switch off | none | 0 | `bazzite-scheduler: "<name>" has no active event trigger; nothing to do.` |
| Conditions not met (also Schedule and Folder change) | skipped `conditions_not_met` | 0 | `bazzite-scheduler: "<name>" was skipped: Conditions not met: <names>.` |
| Ask: Skip pressed | skipped `skipped_by_you` | 0 | `bazzite-scheduler: "<name>" was skipped by you.` |
| Ask: no answer in 2 minutes, or nobody can answer | skipped `no_answer` | 0 | `bazzite-scheduler: "<name>" was skipped: no answer.` |
| Already running, "Skip the new run" | skipped `already_running` (001) | 7 | as 001 |

No new exit code.

## Hidden command `watch-events`

Not listed in `--help`. Runs the event watcher loop (research E1) until it gets `SIGTERM`, then exits 0. Exit 1 when the workflows folder cannot be read at start. Logs one line to stderr per start, per workflow set change ("watching <n> workflows"), and per launched run (workflow ID and event label only; no event variables).

## `schedules status` additions

Event workflows get one line each with `<state>` `watching`, `paused`, `cannot-work: <reason>`, `needs-review`, `running`, or `needs-repair: <problem>`; the `<next run>` column is `-`. Problem codes added: `watcher_missing`, `watcher_out_of_date`, `watcher_not_active`. A last line `event watcher\t<active|inactive>\trestarts <n>\tstarted <time>` appears when any Event workflow exists. `--json` adds `"watcher": {"active": bool, "restarts": int, "started": time | null}`.

`schedules sync` and `schedules remove-all` cover the watcher unit; `remove-all` also switches Event workflows off. Their help text says "schedules, folder watches, and event triggers".
