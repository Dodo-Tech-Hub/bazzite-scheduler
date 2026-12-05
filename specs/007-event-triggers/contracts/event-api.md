# Contract: events and conditions API (engine side)

Python API of the `bazzite_scheduler.triggers` package added by 007, for 003's UI, the CLI, 004, and 005. Runner hooks follow 001's one `TriggerHooks` contract ([001 runner-events.md](../../001-workflow-core/contracts/runner-events.md) "Trigger hooks"). No module here imports `gi` (001 R23). Host access only through `host.bridge.run`; files only through `storage`. Decisions: [../research.md](../research.md).

## Models (`triggers/event_model.py`, pure)

```python
class EventKind(StrEnum): ...        # the 20 kinds of data-model "Event"
class ConditionKind(StrEnum): ...    # the 17 kinds of data-model "Condition"

@dataclass(frozen=True)
class EventSpec:                     # one entry of trigger.event.events
    kind: EventKind
    percent: int | None = None
    minutes: int | None = None
    ignore_inhibitors: bool = False
    session: Literal["desktop", "gaming"] | None = None
    app_id: str | None = None
    app_name: str | None = None
    game_id: str | None = None       # None = Any game
    game_name: str | None = None
    network: str | None = None       # None = Any
    drive: DriveRef | None = None    # None = Any; DriveRef(uuid, label)
    device: DeviceRef | None = None  # None = Any; DeviceRef(address, name)

@dataclass(frozen=True)
class EventSettings:
    events: tuple[EventSpec, ...]
    if_running: Literal["skip", "queue"]
    cooldown_minutes: int

@dataclass(frozen=True)
class ConditionSpec:                 # same optional fields as EventSpec where they apply, plus:
    kind: ConditionKind
    start: time | None = None
    end: time | None = None
    days: tuple[Weekday, ...] = ()   # 004 Weekday

@dataclass(frozen=True)
class AutomaticOptions:              # trigger-level, shared by scheduled, event, folder_action
    conditions: tuple[ConditionSpec, ...]
    ask_before_running: bool
    notify_when_run: bool

def default_event_settings(caps: Capabilities) -> EventSettings
def parse_event_settings(raw: Mapping[str, object]) -> EventSettings    # from the validated file
def parse_options(trigger: Mapping[str, object]) -> AutomaticOptions
def check(workflow: Workflow, caps: Capabilities) -> list[Issue]        # missing_event, bad_event, bad_conditions, no_working_event
def event_label(event: EventSpec) -> str                                # data-model "Label"
def condition_summary(cond: ConditionSpec, clock_24h: bool) -> str     # data-model "Summary"
def list_summary(settings: EventSettings) -> str                         # "When battery falls below 20% or 1 more"
def review_lines(workflow: Workflow) -> list[str]                        # "Runs when: …", "Only if: …"
```

`TYPE_RULES[WorkflowType.EVENT] = TypeRules(check=..., review_line=...)`. 004's and 005's `review_line` append `conditions_review_line(options)` when there are conditions.

## Probes (`triggers/probes.py`)

One function per fact. Sandbox reads take an optional root folder so tests pass fake trees; host calls go through `host.bridge.run` (timeout 5 s) and raise 001's `HostError` subclasses, which callers turn into "cannot be checked".

```python
@dataclass(frozen=True)
class Capabilities:
    has_battery: bool
    has_wifi: bool
    has_bluetooth: bool
    has_steam: bool
    idle_source: Literal["gnome", "kde", "none"]
    session: Literal["desktop", "gaming"]

def capabilities(env: Mapping[str, str] = os.environ, root: Path = Path("/")) -> Capabilities  # research E17
def power_state(root: Path = Path("/sys/class/power_supply")) -> PowerState                  # power.py, research E3
def default_route_interface(proc: Path = Path("/proc/net")) -> str | None                     # research E6
def active_wifi_name() -> str | None                                                          # nmcli, research E6
def is_metered(device: str) -> bool | None                                                    # nmcli
def known_wifi_networks() -> list[str]                                                        # picker
def idle_ms(source: str) -> int | None                                                        # gdbus, research E4
def idle_inhibited(source: str) -> bool | None
def running_apps() -> frozenset[str]                                                          # desktop IDs, research E7; also used by 002 Quit Application
def mounted_drives(user: str, media: Path = Path("/run/media")) -> frozenset[Path]           # research E9
def drive_ids() -> dict[Path, DriveRef]                                                       # lsblk, research E9
def bluetooth_devices() -> list[BluetoothDevice]                                              # busctl; address, name, paired, connected
def session_kind(env: Mapping[str, str] = os.environ) -> Literal["desktop", "gaming"]       # research E8
def sleep_gap(prev: ClockPair, now: ClockPair) -> float                                      # seconds slept, research E5
```

## Steam (`triggers/steam.py`, pure parsing plus file reads)

```python
def parse_vdf(text: str) -> dict[str, object]                     # nested text VDF
def running_app_id(home: Path) -> str | None                      # registry.vdf RunningAppID, "0" gives None
def installed_games(home: Path, media: Path) -> list[SteamGame]   # libraryfolders.vdf + appmanifest_*.acf; tools left out
def game_name(app_id: str, games: Sequence[SteamGame]) -> str      # "Non-Steam game" when unknown
```

## Conditions (`triggers/conditions.py`)

```python
class Probe:                          # lazy: each fact is read at most once per check
    def __init__(self, now: datetime, caps: Capabilities) -> None

def evaluate(conditions: Sequence[ConditionSpec], probe: Probe) -> list[str]   # names of failed conditions, workflow order
```

## Automatic-run checks (`triggers/automatic.py`)

Shared by 004's `ScheduleRunHooks`, 005's `FolderRunHooks`, and 007's `EventRunHooks` (research E14).

```python
def pre_run(workflow: Workflow, now: datetime, *, can_ask: bool, trigger_line: str,
            ask: Callable[[Workflow, str], AskResult] = ask_by_notification) -> StartDecision | None
    # conditions -> Skip("conditions_not_met", ...); ask -> Skip("skipped_by_you" | "no_answer", ...);
    # notify when run; None = go on

def ask_by_notification(workflow: Workflow, trigger_line: str, *, wait_s: float = 120.0) -> AskResult   # research E16
```

`AskResult` is `RUN`, `SKIP`, or `NO_ANSWER`. Tests pass a fake `ask`.

## Edge detection (`triggers/event_detect.py`, pure)

```python
@dataclass(frozen=True)
class Readings:                       # one tick; None = not read this tick (probe not needed)
    power: PowerState | None
    idle_ms: int | None
    inhibited: bool | None
    route_up: bool
    wifi_name: str | None
    apps: frozenset[str] | None
    game_id: str | None
    drives: Mapping[Path, DriveRef]
    bt_connected: Mapping[str, str] | None   # address -> name
    slept: bool                              # research E5, after the network wait
    session_start: Literal["desktop", "gaming"] | None

@dataclass(frozen=True)
class Occurrence:
    workflow_id: str
    event_index: int
    label: str
    variables: Mapping[str, str]
    items: ItemList

def step(prev: Readings | None, cur: Readings, watched: Sequence[Workflow], armed: ArmState) -> tuple[list[Occurrence], ArmState]
    # research E10 table; at most one occurrence per workflow per tick (first event in order)
def needed_probes(watched: Sequence[Workflow]) -> frozenset[str]   # which host-call probes this tick needs (research E13)
```

## Watcher (`triggers/event_watch.py`)

```python
def watch(store: WorkflowStore, *, clock: Clock = SystemClock(), launch: Callable[[Occurrence], None] = launch_run,
          stop: threading.Event | None = None) -> int   # the loop; returns the exit code
def launch_run(occurrence: Occurrence) -> None         # pending file + systemd-run, research E11
def cooldown_blocks(workflow: Workflow, now: datetime) -> bool   # research E12
```

The hidden CLI command `watch-events` calls `watch(WorkflowStore())`. Tests drive `watch` with a fake clock, fake probes, and a fake `launch`.

## Event hooks for the runner (`triggers/event_run.py`)

```python
class EventRunHooks:                  # implements 001 TriggerHooks; TRIGGER_HOOKS[Trigger.EVENT]
    def __init__(self, token: str) -> None
    def before_start(self, workflow: Workflow, items: ItemList, now: datetime) -> StartDecision
        # pending file -> Quiet | pre_run -> Skip | RunWith(items, variables, wait=if_running == "queue")
    def on_event(self, event: Event) -> None                               # no-op
    def after_run(self, workflow: Workflow, outcome: RunOutcome) -> bool   # failure notification (004 S15); False

class ConditionCheckHooks:            # run --check-conditions on a manual run (FR-020)
    def before_start(self, workflow: Workflow, items: ItemList, now: datetime) -> StartDecision   # conditions only
```

`TRIGGER_HOOKS[Trigger.EVENT]` is a factory that takes the `--event` token; the CLI passes it (001 cli change in `plan.md`).

## Sync (`triggers/unit_sync.py`, 004's module)

004's `sync(workflows, only=None)` also manages the watcher unit ([units.md](units.md)): it is desired when any workflow is trusted, enabled, of type `event`, and has no `no_working_event` issue. `only=<id>` still recomputes this one app-wide unit (one `is-enabled` call). `status` adds problem codes `watcher_missing`, `watcher_out_of_date`, `watcher_not_active`, reported on the workflow line of every Event workflow that is on, and the watcher restart count and last start (FR-014). `remove_all` removes the watcher unit and switches Event workflows off too. Deleting a workflow deletes `events/<id>.json`.

## Who calls what (additions to 004's table)

| Event | Caller | Call |
|-------|--------|------|
| Autosave of an Event workflow, switch toggled | 003 editor after the write | `triggers.sync_all(all, only=id)` (watcher unit on or off); the running watcher sees the file change within 5 s (research E2) |
| Event header opened | 003 | `capabilities()`; pickers call `known_wifi_networks()`, `installed_games()`, `drive_ids()`, `bluetooth_devices()`, 002's installed apps, each in a worker thread |
| Event fires | watcher | `cooldown_blocks`, then `launch_run` |
| Event run starts | runner (`run --trigger Event --event <token>`) | `EventRunHooks.before_start` → `pre_run` |
| Scheduled or Folder run starts | 004 or 005 hooks | their own checks, then `pre_run` |
| Ask notification button | 003 app action `app.answer-run` | writes `asks/<token>` |
