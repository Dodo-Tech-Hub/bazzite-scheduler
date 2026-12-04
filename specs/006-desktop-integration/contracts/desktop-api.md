# Contract: desktop integration API

What 003 (editor) and `cli` call, and what 006 needs from 001 and 003. Decisions: [research.md](../research.md) D7, D8, D10.

## `bazzite_scheduler.triggers.desktop_entries` (pure, no `gi`, no I/O)

```python
class Place(StrEnum): DOLPHIN = "dolphin"; FILES = "files"; LAUNCHER = "launcher"

@dataclass(frozen=True)
class Entry:
    place: Place
    workflow_id: str
    path: Path            # absolute, inside one of the three folders
    mode: int             # 0o700 or 0o600
    content: str
    menu_name: str        # shown by 003 in the type header

def desired_entries(workflows: Sequence[Workflow], folders: EntryFolders, icons_dir: Path) -> tuple[list[Entry], list[SyncProblem]]
def clean_script_name(name: str) -> str     # research D2
def desktop_string(value: str) -> str       # research D4 escaping for Name, Comment, Icon
```

`EntryFolders` holds the three folder paths from `storage.paths.host_data_home()`. Workflows that are untrusted, of another type, or a Quick Action with kind `nothing` produce no entry (the last also a `SyncProblem`).

## `bazzite_scheduler.triggers.desktop_sync` (file I/O, host bridge)

```python
def sync(workflows: Sequence[Workflow], only: str | None = None) -> SyncReport   # 001 triggers.SyncReport; `only` is ignored (full reconcile)
```

Makes the three folders match `desired_entries(workflows)` (research D10). Never raises for a file problem; every problem is returned. `sync([])` is "Remove all desktop entries" (FR-026). Registered in 001's `triggers.sync_all` (001 research R20); owned files are found with `storage.owned_files.owner_of` (research R24 there). Callers (003): after save, delete, type change, and trust review, with the full list from `WorkflowStore.list()`; once at app start; from Preferences after confirmation. Runs in a worker thread (it may call the host bridge).

## `bazzite_scheduler.triggers.desktop_input` (pure)

```python
DESKTOP_TRIGGERS: frozenset[Trigger]   # Quick Action (Dolphin), Quick Action (Files), Application
QUICK_ACTION_TRIGGERS: frozenset[Trigger]

def check_input(workflow: Workflow, items: ItemList, content_type: Callable[[str], str]) -> InputRefusal | None

class DesktopInputHooks:              # implements 001 TriggerHooks
    def __init__(self, content_type: Callable[[str], str]) -> None   # ui.desktop_run passes a Gio content-type function
    def before_start(self, workflow, items, now) -> StartDecision    # Fail(refusal.reason, refusal.message) or RUN
    def on_event(self, event) -> None                                # no-op
    def after_run(self, workflow, outcome) -> bool                   # False

@dataclass(frozen=True)
class InputRefusal:
    reason: str     # "nothing_selected" or "input_not_accepted"
    message: str    # plain language, one sentence
```

## `bazzite_scheduler.ui.desktop_run` (imports `gi`)

```python
def run_from_desktop(args: RunArgs) -> int   # returns the 001 exit code
```

Called by `cli.main` when `--trigger` is one of `DESKTOP_TRIGGERS` (lazy import). Starts `engine.launch.start_run` in a worker thread with `hooks=DesktopInputHooks(...)` for `QUICK_ACTION_TRIGGERS` (no hooks for `Application`), sends and withdraws the notifications of [data-model.md](../data-model.md) (Notifications), and shows `ui.progress_window.ProgressWindow` when `show_progress_window` is on. Registers `Gio.Application(application_id=APP_ID, flags=NON_UNIQUE)` with one action `stop-run(s)` that calls `control.stop()` when the target is this run's workflow.

## Needed from 001 (applied in 001, see plan "Changes needed in 001")

```python
# engine.launch: start_run(..., hooks=DesktopInputHooks(...)); a Fail decision writes a failed record
# with that reason and message, emits only RunFinished, exit code 1 (001 runner-events.md "Trigger hooks")

# storage.atomic
def write_atomic(path: Path, data: bytes, *, mode: int = 0o600) -> None

# storage.paths
def host_data_home() -> Path   # research D11
```

## Needed from 003

| Item | Use |
|------|-----|
| App actions `app.stop-run(s)` (target workflow id) and `app.show-run(s)` (target `<workflow-id>/<run-id>`) on the editor's `Adw.Application` | Notification buttons (FR-035, FR-036). `stop-run` calls `engine.launch.stop_run`. Started only for an action, the app opens no window and quits when done. |
| `DBusActivatable=true` in the app's own desktop file and the D-Bus service file in the Flatpak build | Lets the notification portal start the editor app for a button press. |
| Type header slot, Preferences window, worker thread for `sync` | Quick Action and Application headers (FR-002, FR-003, FR-008, FR-027), "Remove all desktop entries" (FR-026). |
| Calls to `sync` after save, delete, type change, review, and at start | FR-020 to FR-025. |
