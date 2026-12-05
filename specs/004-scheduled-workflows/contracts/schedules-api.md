# Contract: schedules API (engine side)

Python API of the `bazzite_scheduler.triggers` package for 003's UI, the CLI, and 005. Runner hooks follow 001's one `TriggerHooks` contract ([001 runner-events.md](../../001-workflow-core/contracts/runner-events.md) "Trigger hooks"); `SyncReport` and `SyncProblem` are 001's (`triggers/__init__.py`). No module here imports `gi` at import time (001 architecture test). Host access only through `host.bridge.run`; file access only through `storage`. Decisions: [../research.md](../research.md).

## Schedule model (`triggers/schedule.py`, pure)

```python
@dataclass(frozen=True)
class Schedule:                       # one-to-one with trigger.schedule in the file
    kind: ScheduleKind
    date: date | None
    time: time | None
    interval: int | None
    weekdays: tuple[Weekday, ...]
    day_of_month: int | Literal["last"] | None
    delay_minutes: int | None
    expression: str | None
    catch_up: bool
    random_delay_minutes: int
    if_running: Literal["skip", "queue"]

def default_schedule() -> Schedule
def check(schedule: Schedule, now: datetime) -> list[str]          # plain messages, empty = valid (no host call)
def calendar_expression(schedule: Schedule) -> str | None          # research S2; None for at_login, after_boot
def summary(schedule: Schedule, clock_24h: bool) -> str | None     # data-model "Plain summary"
def dst_gap_note(schedule: Schedule, zone: ZoneInfo, today: date) -> str | None   # research S13
```

## systemd calls (`triggers/systemd.py`)

Thin wrappers over `host.bridge.run` plus pure parsers. Parsers are unit tested with the probed outputs saved as fixtures.

```python
@dataclass(frozen=True)
class CalendarResult:
    valid: bool
    reason: str | None                 # when not valid
    normalized: str | None
    next_times: tuple[datetime, ...]   # aware UTC; empty = never runs again

def analyze_calendar(expression: str, iterations: int, base: datetime | None = None) -> CalendarResult
def list_timers() -> dict[str, TimerInfo]           # unit -> next, last (aware UTC or None)
def show(units: Sequence[str]) -> dict[str, dict[str, str]]
def is_enabled(units: Sequence[str]) -> dict[str, str]
def daemon_reload() -> None
def enable(unit: str, now: bool) -> None
def disable(unit: str, now: bool) -> None
def reset_timer_state(timer: str) -> None           # stop + clean --what=state
def stop_service(unit: str) -> None                 # FR-048 fallback
```

All raise 001's `HostError` subclasses; a non-zero `systemctl` exit raises `SystemdError(command, stderr_last_line)`.

## Units and sync (`triggers/units.py`, `triggers/unit_sync.py`)

```python
def unit_names(workflow_id: str, kind: ScheduleKind) -> tuple[str, ...]
def render(workflow: Workflow, normalized_calendar: str | None) -> dict[str, str]   # name -> text; contracts/units.md
def is_owned_name(name: str) -> bool             # name pattern only; content is checked with 001 storage.owned_files.owner_of

@dataclass(frozen=True)
class WorkflowStatus:
    workflow_id: str
    state: ScheduleState                # data-model "Schedule state shown to the user"
    next: datetime | None
    last_trigger: datetime | None
    problems: tuple[str, ...]           # contracts/cli.md problem codes, including 005's path_missing, path_not_active

def status(workflows: Sequence[Workflow]) -> tuple[list[WorkflowStatus], list[str]]   # (per workflow, orphan units)
def sync(workflows: Sequence[Workflow], only: str | None = None) -> SyncReport       # 001 SyncReport; only = one workflow id (save path)
def remove_all(store: WorkflowStore) -> SyncReport
```

`sync` covers Scheduled timers and services and 005's Folder Action path units and services (desired set, `folder_state.reset` and deletion of `folders/<id>.json`, `reset-failed` before re-enabling a failed path unit; an unavailable folder is never a problem; 005 contracts/units.md). It is registered in 001's `triggers.sync_all`. `remove_all` is `sync([])` and then `store.update_fields(id, enabled=False)` for every Scheduled and Folder Action workflow (001 research R21).

```python
```

Who calls what:

| Event | Caller | Call |
|-------|--------|------|
| Autosave of a Scheduled workflow, switch toggled, rename | 003 editor (worker thread) after the file write | `triggers.sync_all(all_workflows, only=id)` |
| Type changed away from Scheduled | 003 after the file write | `triggers.sync_all(all_workflows, only=id)` (desired set empty for it, so units go) |
| Delete workflow | 003 delete flow | `engine.launch.stop_run(id)`, then `store.delete(id)`, then `triggers.sync_all(remaining, only=id)`, which also deletes the schedule state file and 005's folder state file |
| Review accepted (trust) | 003 | nothing: the switch is off after import (state Paused) |
| App start | 003 | `status(...)`; any problem or orphan shows the banner "Some schedules need repair" |
| Repair schedules | 003 banner and menu, `schedules sync` | `sync(all_workflows)` |
| Remove all schedules | 003 menu (after confirmation), `schedules remove-all` | `remove_all(store)` |

`sync(only=id)` still removes owned units of that id when its workflow is gone, so delete and type change need no separate function. The CLI `schedules sync` calls `unit_sync.sync` directly.

## Schedule hooks for the runner (`triggers/schedule_run.py`)

Plugged into 001's `start_run` through the one trigger-hook contract (001 research R20). `TRIGGER_HOOKS[Trigger.SCHEDULE] = ScheduleRunHooks` (a factory: the CLI calls it for a fresh object). `StartDecision` is 001's (`RUN`, `WAIT_AND_RUN`, `RunWith`, `Skip`, `Fail`, `Quiet`); Schedule uses `RUN`, `WAIT_AND_RUN` (if_running == "queue"), `Skip`, and `Quiet`.

```python
class ScheduleRunHooks:                 # implements 001 TriggerHooks
    def before_start(self, workflow: Workflow, items: ItemList, now: datetime) -> StartDecision   # flowchart in research S10
    def on_event(self, event: Event) -> None                                                     # no-op
    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool                         # always False
```

`before_start` runs after 001 has loaded the workflow and checked trust, and before the lock. It writes `last_start` (and `boot_id` for after_boot) to the schedule state when the decision is `RUN` or `WAIT_AND_RUN`.

`after_run` is called for every outcome after `before_start` except `Quiet`, including `Skip`. It writes `last_end` (not for skipped outcomes), then, when the result is `failed` and `notify_on_failure` is on, calls `triggers.failure_notice.send_run_failed(workflow, record)` (research S15). It never changes the outcome and returns `False`.

## Battery (`triggers/power.py`)

```python
def power_state(root: Path = Path("/sys/class/power_supply")) -> PowerState   # built by 007 (analysis A16, A17; 007 research E3), rule of research S11
```

## Failure notifications (`triggers/failure_notice.py`, shared with 005)

```python
def send_run_failed(workflow: Workflow, record: RunRecord) -> bool   # False when the notification could not be sent
```

No `gi`. Builds a 001 `Notification` and runs `bazzite-scheduler notify` in the app through `host.bridge.run` (`in_app=True`, 001 research R19, R22). Notification id `failed-<workflow-id>` (a newer failure replaces the older one). Default action `app.show-run` with target `<workflow-id>/<run-id>`. Body per research S15; for a skipped record with reason `loop_guard` (005) the body is "Paused: it kept triggering itself."; other skipped records send nothing. A failure to send is one warning line on stderr (system log).
