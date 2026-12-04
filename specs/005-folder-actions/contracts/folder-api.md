# Contract: folder trigger API (engine side)

Python API of the folder parts of `bazzite_scheduler.triggers`, for 003's UI, the CLI, and `sync`. Same rules as 004's [schedules-api.md](../../004-scheduled-workflows/contracts/schedules-api.md), and the hooks follow 001's one `TriggerHooks` contract (001 runner-events.md "Trigger hooks"): no `gi` import at import time, host access only through `host.bridge.run`, files only through `storage`. Decisions: [../research.md](../research.md).

## Folder rules (`triggers/folder.py`, pure)

```python
IGNORED_SUFFIXES = (".part", ".partial", ".crdownload", ".download", ".tmp", ".!qB", "~")

@dataclass(frozen=True)
class FolderSettings:                  # one-to-one with trigger.folder in the file
    path: str
    settle_seconds: int
    include_hidden: bool

def check_folder(path: str, home: Path) -> list[str]           # plain messages, empty = valid (data-model rules, FR-004)
def real_folder(chosen: str) -> str                            # os.path.realpath; research F11
def is_ignored(name: str, include_hidden: bool) -> bool        # FR-010
def nearest_mount(path: str) -> str                            # walk up with os.path.ismount
def is_available(path: str, mount_point: str | None) -> bool   # research F7
def new_names(now: Iterable[str], remembered: AbstractSet[str], include_hidden: bool) -> set[str]   # research F3
def signature(path: str) -> tuple[int, int, int]               # research F4, lstat, no link following
def review_line(settings: FolderSettings) -> str               # "Runs when files are added to <path>"
```

## Remembered list (`storage/folder_state.py`)

```python
@dataclass(frozen=True)
class FolderState:                     # contracts/folder-state.schema.json
    folder: str
    include_hidden: bool
    mount_point: str | None
    names: frozenset[str] | None
    recent_runs: tuple[datetime, ...]

def load(workflow_id: str) -> FolderState | None   # None when missing or unreadable
def save(workflow_id: str, state: FolderState) -> None
def delete(workflow_id: str) -> None
def reset(workflow: Workflow) -> FolderState      # list the folder now (or names None if unavailable), save, return
```

## Runner hooks (`triggers/folder_run.py`)

Registered as `TRIGGER_HOOKS[Trigger.FOLDER_CHANGE]` (a factory: each runner process gets a new hooks object, because it holds the batch and given-up names in memory). Uses 001's `StartDecision` (`RunWith`, `Skip`, `Quiet`).

```python
class FolderRunHooks:                   # implements 001's TriggerHooks
    def before_start(self, workflow: Workflow, items: ItemList, now: datetime) -> StartDecision   # items unused
        # research F4 loop; returns RunWith(items), Quiet(message), or Skip("loop_guard", ...) after pausing (F8)
    def on_event(self, event: Event) -> None
        # collects ActionFinished.output values of kind file located directly in the folder (FR-015)
    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool
        # called for every outcome after before_start, including Skip outcomes;
        # remember inputs and outputs (FR-014, FR-015); failure notification for a failed run
        # (004 triggers.failure_notice.send_run_failed, S15)
        # and for the skipped loop_guard record (F8, F13);
        # returns True to ask the CLI for another round, False after any skipped outcome
```

Quiet messages on stderr (system log), each `bazzite-scheduler: "<name>" ...`:

| Case | Message ending |
|------|----------------|
| Not a Folder Action, switch off, or workflow changed or deleted while waiting | `has no active folder watch; nothing to do.` |
| Folder not available | `cannot see its folder (<path>); nothing to do.` |
| Baseline taken | `remembered the current contents of its folder.` |
| Nothing new or ready | `found nothing new in its folder.` |
| Items given up | `left out <n> items that kept changing for 10 minutes.` (followed by the end of the round) |

## Who calls what (additions to 004's table)

| Event | Caller | Call |
|-------|--------|------|
| Folder chosen in the header | 003 editor | `real_folder`, `check_folder`, then autosave and `triggers.sync_all(all, only=id)` |
| Switch on, folder or option changed, rename, type change, delete | 003 after the file write | `triggers.sync_all(all, only=id)` (004's `unit_sync.sync` resets or deletes the folder state, research F9) |
| Workflow list and header state | 003 | 004's `status(...)` plus `is_available` and the newest run record (data-model states) |
| Loop guard | runner hook | `before_start`: `store.update_fields(id, enabled=False)` (001 research R21), `unit_sync.sync(all, only=id)`, return `Skip("loop_guard", ...)`; `after_run`: `send_run_failed` for that record |
