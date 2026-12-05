# Contract: `bazzite-scheduler` command line

The headless entry point used by people in a terminal, by 004 and 005's systemd units, and by 006's desktop entries. Follows [clig.dev](https://clig.dev). Covers FR-046 to FR-053, FR-071, and the review flow of FR-056 and FR-057.

How to call it:

| Where | Command |
|-------|---------|
| Installed Flatpak (terminal, units, entries) | `flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler <command> ...` |
| From source (development) | `uv run bazzite-scheduler <command> ...` or `python -m bazzite_scheduler <command> ...` |

The console script points at `bazzite_scheduler.__main__:main` (003). With no command it opens the editor window (`ui.app.main()`, lazy import); with a command it calls `cli.main.main(argv)`. In a build without `ui` (001 alone) no command prints usage and exits 2. `cli` itself never imports `gi`; it imports `ui` lazily only in the handlers named in research R23.

## Global options

| Option | Effect |
|--------|--------|
| `-h`, `--help` | Usage with examples, to stdout, exit 0. Available on every command. |
| `--version` | `bazzite-scheduler <version>` to stdout, exit 0. |

## `run`

```text
bazzite-scheduler run <workflow-id|path> [-i TEXT | -i -]... [-D NAME=VALUE]... [-v] [--no-interaction] [--json] [--trigger NAME [--event TOKEN]] [--check-conditions] [-- PATH...]
```

| Argument or option | Meaning |
|--------------------|---------|
| `<workflow-id\|path>` | A UUID of a stored workflow; otherwise a path to a workflow file. A UUID with no stored file is then tried as a path. A path that resolves to a file inside the store is the stored workflow. |
| `-i TEXT` | Add one `text` item. Repeatable, in order. |
| `-i -` | Read stdin; each line is one `text` item; a final line ending adds no empty item; empty stdin gives an empty list. At most once. |
| `-D NAME=VALUE` | Set a declared workflow variable for this run only. Split at the first `=`. Repeatable; the last one wins. Undeclared or built-in name: usage error. Values may be visible in the process list: do not pass secrets this way (stated in `--help`). |
| `-v`, `--verbose` | Progress on stderr (format below). Stdout unchanged. |
| `--no-interaction` | Nobody can answer (FR-039). Never prompts. |
| `--json` | Stdout holds exactly one JSON document (shape below). |
| `--trigger NAME` | Recorded trigger, one of `Editor`, `Command line`, `Schedule`, `Event`, `Folder change`, `Quick Action (Dolphin)`, `Quick Action (Files)`, `Application`. Default `Command line`. `Event` requires `--event TOKEN` (007). |
| `--event TOKEN` | 007: the pending event token (`^[0-9a-f]{32}$`) the event watcher wrote; only with `--trigger Event`. Rules: [007 contracts/cli.md](../../007-event-triggers/contracts/cli.md). |
| `--check-conditions` | 007: check the workflow's conditions before a manual run (FR-020 of 007); refused with `Schedule`, `Event`, `Folder change`, which always check. |
| `-- PATH...` | Every argument after the first `--` becomes one `file` item, unchanged and in order (relative paths resolved against the current folder). The command line is split at the first `--` before parsing, so options after it are paths. |

Rules:

- `-i` and `-- PATH...` together are a usage error (one kind per list, FR-022).
- Input items are the items of the first action (kind matching applies, FR-023 edge cases).
- An untrusted workflow (imported, or any file outside the store) needs review: when stdin and stderr are both a terminal and `--no-interaction` is not given, the review summary is printed to stderr followed by `Run this workflow? [y/N] `; `y` or `yes` (any case) marks a stored workflow trusted and runs it; a file outside the store runs once and is not stored. Any other answer, no terminal, or `--no-interaction` exits 6 with `bazzite-scheduler: This workflow must be reviewed before it runs. Open it in Bazzite Scheduler or run it in a terminal.`
- Signals: `SIGINT` (Ctrl-C), `SIGTERM`, and `SIGHUP` stop the run (exit 4).
- Answers: the run passes 002's `DialogAnswerer`, so a person-needing action can ask in a dialog when a desktop session is reachable and `--no-interaction` is not given (research R14).
- Trigger hooks (research R20): with `--trigger Quick Action (Dolphin)`, `Quick Action (Files)`, or `Application`, the run is handed to `ui.desktop_run.run_from_desktop` (006, lazy import), which adds notifications and the input check and returns the same exit codes. With any other trigger, `cli` passes `triggers.TRIGGER_HOOKS.get(trigger)` (called to get a fresh object; the `Event` factory takes the `--event` token; a manual run with `--check-conditions` gets 007's `ConditionCheckHooks`) and `triggers.TYPE_RULES` to `start_run`. While `RunOutcome.again` is true it calls `start_run` again with the same hooks object (005 follow-up rounds); the exit code is the last round's.
- A hook `Quiet` prints `bazzite-scheduler: <message>` to stderr, writes no record, and exits 0. A hook `Skip` exits 0, except `already_running` (7). A hook `Fail` exits 1.

### Output without `--json`

- Stdout: the final items, one value per line, nothing else. Values are not redacted (FR-032).
- Stderr: one line per failure, `bazzite-scheduler: <reason>.`, for example `bazzite-scheduler: Action 2 "Run Test Command" failed: The program exited with status 1.`

With `-v`, stderr also gets, as they happen (secret values shown as `[hidden]`):

```text
Run 3f2b… of "Say hello" started (trigger: Command line)
[1] Emit Text started (0 items in)
[1] Emit Text: <log entry>
[1] Emit Text finished in 12 ms (2 items out)
[2] Copy Files: converted text to file
[2] Copy Files skipped (disabled)
[3] Run Test Command failed after 40 ms: <message>
Paused before action 2
Run succeeded in 0.1 s
```

Color: only when stderr is a terminal and `NO_COLOR` is not set; only the result word is colored.

### Output with `--json`

One JSON object on stdout, ending with a newline: the run record ([run-record.schema.json](run-record.schema.json)) as it was finally written, plus one key:

| Key | Type | Content |
|-----|------|---------|
| `output` | ItemList `{"kind": ..., "values": [...]}` or null | Final items of a succeeded run (not redacted); null for any other result. |

Errors that happen before a run record exists (usage error, workflow not found) print nothing on stdout; the one-line reason goes to stderr. With `-v --json`, progress lines still go to stderr.

## `stop`

```text
bazzite-scheduler stop <workflow-id> [--json]
```

Sends a stop request to the active run of that workflow in any process of the app (research R10) and waits up to 15 s for it to end.

| Case | Stdout (plain) | Exit |
|------|----------------|------|
| A run was active and ended | `Stopped the run of "<name>".` | 0 |
| No run was active | `"<name>" is not running.` | 0 |
| Workflow id not stored | (stderr) `bazzite-scheduler: No workflow with the id <id>.` | 3 |
| The run did not end within 15 s | (stderr) `bazzite-scheduler: The run did not stop in time.` | 1 |

With `--json`: `{"workflow_id": "...", "was_running": true, "stopped": true}`.

## `list`

```text
bazzite-scheduler list [--json]
```

All stored workflows sorted by name (case-insensitive), then id.

Plain output, one line per workflow, tab-separated: `<id>\t<name>\t<type>[\tuntrusted]`. A file that cannot be loaded: `<id from file name>\t(cannot be loaded: <first problem>)`.

JSON output, an array:

```json
[
  {"id": "6f1c2a8e-3b4d-4c5e-9f00-112233445566", "name": "Say hello", "type": "manual", "trust": "trusted", "error": null},
  {"id": "0b7e…", "name": null, "type": null, "trust": null, "error": "Line 3: expected a string for \"name\""}
]
```

## Hidden commands (not in `--help`)

Internal programs that code without `gi` runs in the app through the bridge (`in_app=True`, research R19). Each imports its `ui` module lazily. Both are built with 002, their first user (Ask actions, Display Notification); 001 fixes the contract.

| Command | Contract | Exit codes |
|---------|----------|------------|
| `bazzite-scheduler ask` | 002 `contracts/actions.md`: one Question JSON object on stdin, one Answer JSON object on stdout | 0 answered, 2 bad JSON, 3 no display |
| `bazzite-scheduler notify` | one Notification JSON object on stdin (`id`, `title`, `body`, optional `default_action`, optional `buttons`: list of `{"label", "action", "target"}`, action one of `app.show-run`, `app.stop-run`, `app.answer-run` (007)); sends it with `ui.notifications` and exits (research R22) | 0 sent, 2 bad JSON, 3 not sent (no session or portal) |
| `bazzite-scheduler watch-events` | 007 event watcher loop, started only by the app's `bazzite-scheduler-events.service`; standard library only, imports no `ui` ([007 contracts/cli.md](../../007-event-triggers/contracts/cli.md)) | 0 after `SIGTERM`, 1 workflows folder unreadable |

## Other command groups

- `schedules status | sync | remove-all`: added by 004 ([004 contracts/cli.md](../../004-scheduled-workflows/contracts/cli.md)); covers schedules, folder watches (005), and the event watcher unit (007). Exit codes there.

## Exit codes (FR-053)

| Code | Meaning | Run record |
|------|---------|------------|
| 0 | Run succeeded; `list` or `stop` worked; a trigger hook ended quietly or skipped for a reason other than `already_running` | succeeded; none (`Quiet`); skipped (`on_battery`, `loop_guard`) |
| 1 | Run failed: an action failed, nobody could answer, or a trigger hook refused the input; `stop` timed out | failed (`action_failed`, `nobody_can_answer`, `nothing_selected`, `input_not_accepted`) |
| 2 | Usage error: unknown option, bad `-D`, `-i` with `--`, bad `--trigger`, missing argument | none |
| 3 | Workflow not found, cannot be loaded, or not valid | none when not found; failed (`cannot_load`, `not_valid`) when the workflow id is known |
| 4 | Run stopped by the user or a signal | stopped |
| 5 | Run timed out | failed (`timed_out`) |
| 6 | Workflow needs review and was not confirmed | failed (`needs_review`) |
| 7 | Already running: start refused (the lock, or a trigger hook's overlap check) | skipped (`already_running`) |

A record is written for every run that gets past argument parsing and has a known workflow id (SC-001).

## Messages (plain language, one line)

| Situation | Stderr text |
|-----------|-------------|
| Not found | `No workflow or readable file named "<arg>".` |
| Newer format | `This workflow was made by a newer version of Bazzite Scheduler.` |
| Invalid file | `This workflow file is not valid: <path in file>: <problem>.` |
| Not valid (issues) | `This workflow has problems: <first issue>` plus `(and N more)` |
| Bad `-D` | `"<name>" is not a variable of this workflow.` / `"<name>" is a built-in variable and cannot be set.` |
| Already running | `"<name>" is already running.` |
| Timed out | `The run took longer than <timeout> and was stopped.` |
| Stopped | `The run was stopped.` |
| Nobody can answer | `Action <n> "<name>" needs someone to answer, but nobody can.` |
| Host unreachable | `Action <n> "<name>" failed: Bazzite Scheduler cannot reach the host system.` |
