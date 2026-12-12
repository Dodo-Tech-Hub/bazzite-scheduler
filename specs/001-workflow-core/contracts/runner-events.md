# Contract: starting runs, controlling them, and runner events

What the editor (003) and the command line use to start, observe, and control runs. Covers FR-033 to FR-041, FR-069, FR-071, FR-074. All names are in `bazzite_scheduler.engine.launch`, `engine.runner`, and `engine.events`.

## Starting a run

```python
def start_run(
    ref: str | Path,                       # workflow id or file path
    *,
    registry: Registry,
    trigger: Trigger,                      # Trigger.EDITOR from 003
    items: ItemList = ItemList.empty(),
    overrides: Mapping[str, str] = {},     # -D values; validated by the caller with check_overrides()
    no_interaction: bool = False,
    answerer: Answerer | None = None,      # the CLI and the editor pass 002's DialogAnswerer (None in 001 alone)
    confirm_review: Callable[[ReviewSummary], bool] | None = None,  # None = untrusted workflows are refused
    control: RunControl | None = None,     # pass one to pause, step, or stop from another thread
    observers: Sequence[Callable[[Event], None]] = (),
    working_dir: Path | None = None,       # default: home
    start_paused: bool = False,            # pause before the first action (Step from a stopped editor)
    hooks: TriggerHooks | None = None,     # trigger hooks (004, 005, 006), see below; None for Editor and Command line
    types: Mapping[WorkflowType, TypeRules] = {},  # triggers.TYPE_RULES: per-type checks (research R20)
) -> RunOutcome: ...

@dataclass(frozen=True)
class RunOutcome:
    record: RunRecord | None                # as finally written; None only after a hook's Quiet
    output: ItemList | None                 # final items when succeeded, unredacted
    exit_code: int                          # the CLI exit code for this outcome (cli.md)
    again: bool                             # hooks.after_run asked for another round (005); False without hooks
    quiet_message: str | None               # the hook's Quiet message, else None
```

A `Quiet` decision of a hook ends `start_run` with no record: `RunOutcome.record` is then `None`, `exit_code` 0, and the hook's message is returned in `RunOutcome.quiet_message` (the CLI prints it to stderr).

`start_run` is blocking: it loads and checks the workflow (with `types`), checks trust, asks `hooks.before_start`, writes the run record, takes the workflow lock (retrying for 0.5 s, research R10), runs, completes the record, applies retention, and releases the lock. 003 calls it in a worker thread. Raises `WorkflowNotFound` only when nothing matches `ref`; every other problem ends in a `RunOutcome` with a record.

```python
def stop_run(workflow_id: str, *, wait: float = 15.0) -> StopResult  # NOT_RUNNING, STOPPED, STILL_RUNNING
def active_run(workflow_id: str) -> str | None                       # run id of the active run, any process
```

`stop_run` works for runs in this or another process (research R10). For a run started in the same process, `control.stop()` is quicker.

## Trigger hooks (004, 005, 006; research R20)

One protocol for every trigger. Hooks live in `triggers` and are passed in, so `engine` never imports `triggers`. The CLI gets them from `triggers.TRIGGER_HOOKS[trigger]()` (a factory: a fresh object per process); 006's `ui.desktop_run` builds its own.

```python
class TriggerHooks(Protocol):
    def before_start(self, workflow: Workflow, items: ItemList, now: datetime) -> StartDecision: ...
    def on_event(self, event: Event) -> None: ...                     # default no-op
    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool: ...   # True = another round

StartDecision = RUN | WAIT_AND_RUN | RunWith(items: ItemList, variables: Mapping[str, str] = {}, wait: bool = False, event: str | None = None) | Skip(reason: str, message: str, event: str | None = None) \
              | Fail(reason: str, message: str, event: str | None = None) | Quiet(message: str)

@dataclass(frozen=True)
class TypeRules:
    check: Callable[[Workflow, datetime], list[Issue]]   # type issues, e.g. missing_schedule, bad_folder
    review_line: Callable[[Workflow], str]               # trigger line of the review summary (FR-055)
```

| Decision | Effect | Record | Exit |
|----------|--------|--------|------|
| `RUN` | take the lock without waiting (0.5 s retry) | as 001 | as 001 |
| `WAIT_AND_RUN` | take the lock with a blocking wait, bounded by the workflow timeout plus 15 s (004 "Run after the current one") | as 001 | as 001 |
| `RunWith(items, variables, wait)` | like `RUN` (or `WAIT_AND_RUN` when `wait`), with these input items instead of the caller's (005 batch, 007 event items); `variables` may set only the `event_*` built-ins (007), anything else is a run-level error | as 001 | as 001 |
| `Skip(reason, message)` | no lock, no action runs | skipped, `reason` | 7 for `already_running`, else 0 |
| `Fail(reason, message)` | no lock, no action runs | failed, `reason` (006 `nothing_selected`, `input_not_accepted`) | 1 |
| `Quiet(message)` | nothing | none | 0 |

Order in `start_run`: load and validate; check (registry and `types`); trust (`needs_review`); `hooks.before_start`; record; lock; interrupted cleanup; run. `hooks.on_event` is called for every event after the caller's observers. `hooks.after_run` is called once for every outcome after `before_start`, except `Quiet`, including `Skip` and `Fail`; its result is `RunOutcome.again`. A hook that raises is logged as a run-level error and treated as `RUN` (before_start) or `False` (after_run); it never changes a finished result. An Event before-start hook failure records `cannot_load` and starts no actions. Event decisions can supply the event label for the run record, including a skipped run.

## RunControl (thread-safe)

| Method | Effect |
|--------|--------|
| `pause()` | Pause before the next action (FR-038). Emits `Paused` when it takes effect. |
| `step()` | If paused: run exactly one more action, then pause again. If running: same as `pause()` after the current action. |
| `resume()` | Leave the paused state; emits `Resumed`. |
| `stop()` | Stop the run (FR-036); works while running, paused, or waiting for a Show when run answer. |
| `answer_show_when_run(answer: ShowAnswer)` | `ShowAnswer.continue_with(settings: Mapping[str, SettingValue])` or `ShowAnswer.cancel()`. Settings apply to this run only; Cancel ends the run `stopped`. |
| `state` (property) | `RunState`: `checking`, `running`, `paused`, `waiting_for_answer`, `stopping`, `finished`. |

Time spent `paused` or `waiting_for_answer` does not count toward the timeout (FR-037).

## Answerer (person-needing actions and Show when run)

```python
class Answerer(Protocol):
    def ask(self, question: Question, *, stop: threading.Event, deadline: float | None) -> Answer: ...
        # called on the action's thread; blocks until answered, stopped, or past the deadline
```

001 only defines the hook. 002 defines `Question` and `Answer` in `engine/questions.py` and `DialogAnswerer`, which runs `bazzite-scheduler ask` in the app through the bridge (research R19); the CLI and the editor both pass it. With no answerer, `can_ask` is false (research R14). Show when run uses the editor's own dialog through `ShowWhenRun` events, so in a run without the editor it follows "If nobody can answer" even when `can_ask` is true (003 FR-053).

## Events

Observers are called **on the runner thread**, in order, and must return quickly; the editor forwards each event to the GTK main loop with `GLib.idle_add`. An observer that raises is logged once and removed; the run continues. All text and item values in events are redacted (`[hidden]` for secrets), except `RunFinished.output` (FR-032).

All events are frozen dataclasses with `run_id: str` and `time: datetime` (local, aware), plus:

| Event | Extra fields | When |
|-------|--------------|------|
| `RunStarted` | `workflow_id`, `workflow_name`, `trigger`, `action_count` | After checks pass and the lock is held |
| `ActionStarted` | `index`, `action_id`, `name`, `input_count` | Before an action's `run` |
| `ConversionApplied` | `index`, `from_kind`, `to_kind` | After `ActionStarted`, when a converter ran (FR-024) |
| `LogEntry` | `index` (None for run-level), `depth` (0, +1 per `log_group`), `level`, `message` | Any log line, including host commands (FR-067), `Pass <n>` lines of `RepeatRun`, and child lines of `run_workflow` |
| `ActionFinished` | `index`, `duration_ms`, `output: ItemList` (redacted) | Action returned |
| `ActionSkipped` | `index`, `name` | Action is disabled |
| `ActionFailed` | `index`, `duration_ms`, `message` | Action raised, returned a wrong kind, nobody could answer, or a run-time conversion failed |
| `Paused` | `next_index` | Pause took effect |
| `Resumed` | `next_index` | Resume or step |
| `ShowWhenRun` | `index`, `settings` (current values, secrets as `[hidden]`), `fields` (the definition's settings schema) | Before an action with Show when run on, when `can_ask` |
| `RunFinished` | `result`, `reason`, `message`, `ended`, `output: ItemList \| None` (not redacted) | Always last |

Order guarantees:

- `RunStarted` is first and `RunFinished` is last; a run refused before it starts (skipped, cannot load, needs review, not valid, or a hook `Skip` or `Fail`) emits only `RunFinished`; a hook `Quiet` emits nothing.
- Per action: `ActionStarted`, then any `ConversionApplied` and `LogEntry`, then exactly one of `ActionFinished` or `ActionFailed`; or only `ActionSkipped`.
- A step from paused emits `Resumed`, `ActionStarted`, …, `ActionFinished`, `Paused` (US4.3).
- After a failure or stop, the remaining actions emit nothing; they appear as `not_run` in the record.
- A `RepeatRun` emits a `LogEntry` `Pass <n>` and then the per-action events of the next pass; `RunStarted` is not repeated.

## Check API (no run)

```python
def open_workflow(ref, registry) -> Workflow          # load, migrate, apply settings upgrades
def check(workflow, registry, types={}) -> list[Issue] # FR-009; no blocking issue = can run; includes ActionDefinition.check and TYPE_RULES
def junctions(workflow, registry) -> list[Junction]    # engine.checks; per action: provider, state, kinds (003 notches)
def review_summary(workflow, registry, types={}) -> ReviewSummary  # FR-055; trigger line from types[type].review_line
def check_overrides(workflow, overrides) -> list[str]  # -D problems as messages
```

003 uses `check` and `junctions` to show card warnings and notches before a run (`kind_mismatch` is derived from `junctions`, so they cannot disagree) and `review_summary` for its review dialog. `Issue` has `code`, `message`, `action_index`, `setting`, `variable`, and `blocks_run` (data-model).
