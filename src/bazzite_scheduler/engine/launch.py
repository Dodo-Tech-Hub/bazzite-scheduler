"""Start a run: load, check, record, run, finish (contracts/runner-events.md)."""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from bazzite_scheduler.engine import events
from bazzite_scheduler.engine.checks import check, first_problem
from bazzite_scheduler.engine.contract import ActionError
from bazzite_scheduler.engine.events import Event, EventSink
from bazzite_scheduler.engine.hooks import (
    RUN,
    Fail,
    Go,
    Quiet,
    RunWith,
    Skip,
    StartDecision,
    TriggerHooks,
    TypeRules,
)
from bazzite_scheduler.engine.model import (
    NO_ITEMS,
    ActionLog,
    ActionOutcome,
    ItemList,
    LogEntry,
    LogLevel,
    Reason,
    RunRecord,
    RunResult,
    Trigger,
    Trust,
    Workflow,
    WorkflowType,
    format_time,
    is_uuid,
)
from bazzite_scheduler.engine.questions import Answerer
from bazzite_scheduler.engine.redact import Redactor
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.review import ReviewSummary, review_summary
from bazzite_scheduler.engine.runner import RunControl, Runner, now
from bazzite_scheduler.engine.variables import BUILTINS, EVENT_VARIABLES
from bazzite_scheduler.storage import active
from bazzite_scheduler.storage.active import RunLock
from bazzite_scheduler.storage.paths import host_config_home
from bazzite_scheduler.storage.runs import RunRecordStore
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)

REVIEW_MESSAGE = (
    "This workflow must be reviewed before it runs. "
    "Open it in Bazzite Scheduler or run it in a terminal."
)
LOCK_RETRY = 0.5  # seconds a start retries the lock, so a short probe never refuses it

EXIT_CODES: dict[tuple[RunResult, Reason | None], int] = {
    (RunResult.SUCCEEDED, None): 0,
    (RunResult.FAILED, Reason.ACTION_FAILED): 1,
    (RunResult.FAILED, Reason.NOBODY_CAN_ANSWER): 1,
    (RunResult.FAILED, Reason.NOTHING_SELECTED): 1,
    (RunResult.FAILED, Reason.INPUT_NOT_ACCEPTED): 1,
    (RunResult.FAILED, Reason.INTERRUPTED): 1,
    (RunResult.FAILED, Reason.NOT_VALID): 3,
    (RunResult.FAILED, Reason.CANNOT_LOAD): 3,
    (RunResult.STOPPED, None): 4,
    (RunResult.FAILED, Reason.TIMED_OUT): 5,
    (RunResult.FAILED, Reason.NEEDS_REVIEW): 6,
    (RunResult.SKIPPED, Reason.ALREADY_RUNNING): 7,
    (RunResult.SKIPPED, Reason.CONDITIONS_NOT_MET): 0,
    (RunResult.SKIPPED, Reason.SKIPPED_BY_YOU): 0,
    (RunResult.SKIPPED, Reason.NO_ANSWER): 0,
    (RunResult.SKIPPED, Reason.LOOP_GUARD): 0,
}


class StopResult(StrEnum):
    NOT_RUNNING = "not_running"
    STOPPED = "stopped"
    STILL_RUNNING = "still_running"


def active_run(workflow_id: str) -> str | None:
    """The run id of the active run of this workflow, in any process, or None."""
    return active.active_run(workflow_id)


def stop_run(workflow_id: str, *, wait: float = 15.0) -> StopResult:
    """Ask the active run to stop (any process) and wait for it to end."""
    run_id = active_run(workflow_id)
    if run_id is None:
        return StopResult.NOT_RUNNING
    active.request_stop(workflow_id, run_id)
    ended = active.wait_until_free(workflow_id, wait)
    return StopResult.STOPPED if ended else StopResult.STILL_RUNNING


@dataclass(frozen=True)
class RunOutcome:
    record: RunRecord | None
    output: ItemList | None
    exit_code: int
    again: bool = False
    quiet_message: str | None = None


def _not_found(ref: str | Path) -> WorkflowNotFound:
    return WorkflowNotFound(f'No workflow or readable file named "{ref}".')


def _stored_id(ref: str | Path, store: WorkflowStore) -> str | None:
    """The id of a stored workflow file that `ref` names, even if it cannot be loaded."""
    text = str(ref)
    if is_uuid(text) and store.path(text).is_file():
        return text
    path = Path(text).expanduser()
    if path.is_file() and path.resolve().parent == store.root.resolve():
        return path.stem if is_uuid(path.stem) else None
    return None


def open_workflow(
    ref: str | Path, registry: Registry, store: WorkflowStore | None = None
) -> Workflow:
    """Load a workflow by stored id or by file path. Raises WorkflowNotFound or WorkflowLoadError."""
    store = store or WorkflowStore()
    text = str(ref)
    if is_uuid(text) and store.path(text).is_file():
        return _upgraded(store.load(text), registry)
    path = Path(text).expanduser()
    if not path.is_file():
        raise _not_found(ref)
    stored = _stored_id(ref, store)
    if stored:
        return _upgraded(store.load(stored), registry)
    return _upgraded(store.load_path(path), registry)


def _upgraded(workflow: Workflow, registry: Registry) -> Workflow:
    """Bring each action's settings up to its definition's version, in memory only (FR-018)."""
    actions = []
    for action in workflow.actions:
        definition = registry.get(action.definition)
        if definition is None or action.definition_version >= definition.version:
            actions.append(action)
            continue
        settings = dict(action.settings)
        for version in range(action.definition_version, definition.version):
            settings = definition.upgrades[version](settings)
        actions.append(
            replace(action, settings=settings, definition_version=definition.version)
        )
    return replace(workflow, actions=tuple(actions))


def parse_overrides(entries: Sequence[str]) -> dict[str, str]:
    """`NAME=VALUE` entries to a mapping: split at the first `=`, the last repeat wins."""
    result: dict[str, str] = {}
    for entry in entries:
        name, separator, value = entry.partition("=")
        if not separator or not name:
            raise ValueError(f'"{entry}" is not in the form NAME=VALUE.')
        result[name] = value
    return result


def check_overrides(workflow: Workflow, overrides: Mapping[str, str]) -> list[str]:
    """Problems with `-D` names: each must be a declared variable and not a built-in."""
    declared = {v.name for v in workflow.variables}
    problems: list[str] = []
    for name in overrides:
        if name in BUILTINS:
            problems.append(f'"{name}" is a built-in variable and cannot be set.')
        elif name not in declared:
            problems.append(f'"{name}" is not a variable of this workflow.')
    return problems


def _loader(
    registry: Registry,
    store: WorkflowStore,
    types: Mapping[WorkflowType, TypeRules] | None,
) -> Callable[[str], Workflow]:
    """Loads the target of `ctx.run_workflow`: a stored, trusted, valid workflow."""

    def load(workflow_id: str) -> Workflow:
        try:
            workflow = open_workflow(workflow_id, registry, store)
        except (WorkflowNotFound, WorkflowLoadError) as error:
            raise ActionError(
                f'The workflow "{workflow_id}" cannot be run: {error}'
            ) from error
        if workflow.trust is Trust.UNTRUSTED or not workflow.in_store:
            raise ActionError(
                f'"{workflow.name}" has not been reviewed. Run it once on its own first.'
            )
        issues = check(workflow, registry, types)
        if any(i.blocks_run for i in issues):
            raise ActionError(
                f'"{workflow.name}" has problems: {first_problem(issues)}'
            )
        return workflow

    return load


def start_run(
    ref: str | Path,
    *,
    registry: Registry,
    trigger: Trigger,
    items: ItemList = NO_ITEMS,
    observers: Sequence[Callable[[Event], None]] = (),
    working_dir: Path | None = None,
    overrides: Mapping[str, str] | None = None,
    store: WorkflowStore | None = None,
    runs: RunRecordStore | None = None,
    control: RunControl | None = None,
    start_paused: bool = False,
    confirm_review: Callable[[ReviewSummary], bool] | None = None,
    hooks: TriggerHooks | None = None,
    types: Mapping[WorkflowType, TypeRules] | None = None,
    no_interaction: bool = False,
    answerer: Answerer | None = None,
) -> RunOutcome:
    store = store or WorkflowStore()
    runs = runs or RunRecordStore()
    sink = EventSink([*observers, *([hooks.on_event] if hooks else [])])
    run_id = str(uuid.uuid4())
    try:
        workflow = open_workflow(ref, registry, store)
    except WorkflowLoadError as error:
        known = _stored_id(ref, store)
        if known is None:
            raise
        return _refuse(
            runs,
            sink,
            run_id,
            trigger,
            items,
            known,
            known,
            3600,
            (),
            Reason.CANNOT_LOAD,
            str(error),
        )
    not_run = tuple(
        ActionLog(i, a.id, a.definition, a.title or a.definition, ActionOutcome.NOT_RUN)
        for i, a in enumerate(workflow.actions)
    )
    issues = [i for i in check(workflow, registry, types) if i.blocks_run]
    if issues:
        return _refuse(
            runs,
            sink,
            run_id,
            trigger,
            items,
            workflow.id,
            workflow.name,
            workflow.timeout_seconds,
            not_run,
            Reason.NOT_VALID,
            f"This workflow has problems: {first_problem(issues)}",
        )
    if workflow.trust is Trust.UNTRUSTED or not workflow.in_store:  # FR-056, FR-057
        confirmed = confirm_review is not None and confirm_review(
            review_summary(workflow, registry, types)
        )
        if not confirmed:
            return _refuse(
                runs,
                sink,
                run_id,
                trigger,
                items,
                workflow.id,
                workflow.name,
                workflow.timeout_seconds,
                not_run,
                Reason.NEEDS_REVIEW,
                REVIEW_MESSAGE,
            )
        if workflow.in_store:
            store.set_trust(workflow.id)
    hook_log: list[LogEntry] = []
    event_variables: dict[str, str] = {}
    event_label: str | None = None
    wait = False
    if hooks is not None:
        decision = _decide(hooks, workflow, items, hook_log, trigger)
        match decision:
            case Quiet(message=message):
                return RunOutcome(None, None, 0, False, message)
            case Skip(reason=reason, message=message, event=label):
                return _after(
                    hooks,
                    workflow,
                    _refuse(
                        runs, sink, run_id, trigger, items, workflow.id, workflow.name,
                        workflow.timeout_seconds, not_run, Reason(reason), message,
                        result=RunResult.SKIPPED, log=tuple(hook_log),
                        event=label if trigger is Trigger.EVENT else None,
                    ),
                )  # fmt: skip
            case Fail(reason=reason, message=message, event=label):
                return _after(
                    hooks,
                    workflow,
                    _refuse(
                        runs, sink, run_id, trigger, items, workflow.id, workflow.name,
                        workflow.timeout_seconds, not_run, Reason(reason), message,
                        log=tuple(hook_log),
                        event=label if trigger is Trigger.EVENT else None,
                    ),
                )  # fmt: skip
            case RunWith():
                items, wait = decision.items, decision.wait
                event_variables = dict(decision.variables)
                if trigger is Trigger.EVENT:
                    event_label = decision.event
            case Go.WAIT_AND_RUN:
                wait = True
    overrides = overrides or {}
    redactor = Redactor(
        overrides.get(v.name, v.value) for v in workflow.variables if v.secret
    )
    started = now()
    record = RunRecord(
        run_id=run_id,
        workflow_id=workflow.id,
        workflow_name=workflow.name,
        trigger=trigger,
        event=event_label,
        started=started,
        ended=None,
        result=None,
        reason=None,
        message=None,
        timeout_seconds=workflow.timeout_seconds,
        input=redactor.apply_items(items),
    )
    runs.create(record)
    lock = RunLock(workflow.id)
    patience = workflow.timeout_seconds + 15 if wait else LOCK_RETRY
    if not lock.acquire(run_id, format_time(started), wait=patience):
        return _after(
            hooks,
            workflow,
            _refuse(
                runs,
                sink,
                run_id,
                trigger,
                items,
                workflow.id,
                workflow.name,
                workflow.timeout_seconds,
                (),
                Reason.ALREADY_RUNNING,
                f'"{workflow.name}" is already running.',
                result=RunResult.SKIPPED,
                started=started,
                log=tuple(hook_log),
                event=event_label,
            ),
        )
    try:
        runs.finalize_interrupted(workflow.id, keep=run_id)
        summary = Runner(registry).run(
            workflow,
            run_id=run_id,
            trigger=trigger,
            items=items,
            working_dir=working_dir or Path.home(),
            sink=sink,
            overrides=overrides,
            event_variables=event_variables,
            config_home=host_config_home(),
            redactor=redactor,
            control=control,
            start_paused=start_paused,
            external_stop=lambda: lock.stop_requested(run_id),
            no_interaction=no_interaction,
            answerer=answerer,
            load_workflow=_loader(registry, store, types),
        )
    finally:
        lock.release()
    record = replace(
        record,
        ended=summary.ended,
        result=summary.result,
        reason=summary.reason,
        message=summary.message,
        actions=summary.actions,
        log=(*hook_log, *summary.log),
    )
    runs.finish(record)
    output = summary.output if summary.result is RunResult.SUCCEEDED else None
    sink.emit(
        events.RunFinished(
            run_id,
            now(),
            summary.result,
            summary.reason,
            summary.message,
            summary.ended,
            output,
        )
    )
    outcome = RunOutcome(record, output, EXIT_CODES[(summary.result, summary.reason)])
    return _after(hooks, workflow, outcome)


def _decide(
    hooks: TriggerHooks,
    workflow: Workflow,
    items: ItemList,
    log: list[LogEntry],
    trigger: Trigger,
) -> StartDecision:
    """Ask the hook. Event runs require the hook to authorize the pending token."""
    try:
        decision = hooks.before_start(workflow, items, now())
        if isinstance(decision, Skip | Fail):
            Reason(decision.reason)
        if isinstance(decision, RunWith) and any(
            name not in EVENT_VARIABLES for name in decision.variables
        ):
            return Fail(
                Reason.NOT_VALID, "The trigger supplied an invalid event variable."
            )
        return decision
    except Exception as error:
        text = f"The trigger hook failed: {type(error).__name__}"
        log.append(LogEntry(now(), None, 0, LogLevel.ERROR, text))
        if trigger is Trigger.EVENT:
            return Fail(Reason.CANNOT_LOAD, "The pending event could not be processed.")
        if trigger is Trigger.FOLDER_CHANGE:
            return Fail(Reason.CANNOT_LOAD, "The folder change could not be processed.")
        if trigger in {Trigger.QUICK_ACTION_FILES, Trigger.QUICK_ACTION_DOLPHIN}:
            return Fail(
                Reason.INPUT_NOT_ACCEPTED, "Could not check the selected items."
            )
        return RUN


def _after(
    hooks: TriggerHooks | None, workflow: Workflow, outcome: RunOutcome
) -> RunOutcome:
    """Call `after_run`; its answer becomes `again`. A hook that raises never changes the result."""
    if hooks is None:
        return outcome
    try:
        again = bool(hooks.after_run(workflow, outcome))
    except Exception:  # ponytail: the record is final, so the error is dropped, log it when a hook needs debugging
        again = False
    return replace(outcome, again=again)


def _refuse(
    runs: RunRecordStore,
    sink: EventSink,
    run_id: str,
    trigger: Trigger,
    items: ItemList,
    workflow_id: str,
    workflow_name: str,
    timeout_seconds: int,
    actions: tuple[ActionLog, ...],
    reason: Reason,
    message: str,
    *,
    result: RunResult = RunResult.FAILED,
    started: datetime | None = None,
    log: tuple[LogEntry, ...] = (),
    event: str | None = None,
) -> RunOutcome:
    """End a run that never started: one record, only a RunFinished event."""
    moment = now()
    record = RunRecord(
        run_id=run_id,
        workflow_id=workflow_id,
        workflow_name=workflow_name,
        trigger=trigger,
        event=event,
        started=started or moment,
        ended=moment,
        result=result,
        reason=reason,
        message=message,
        timeout_seconds=timeout_seconds,
        input=items,
        actions=actions,
        log=log,
    )
    runs.finish(record)
    sink.emit(events.RunFinished(run_id, moment, result, reason, message, moment, None))
    return RunOutcome(
        record,
        None,
        EXIT_CODES.get((result, reason), 1 if result is RunResult.FAILED else 0),
    )
