# Contract: action definitions (for action authors)

How 002 (and any later feature) adds an action: write one `ActionDefinition` in a module under `src/bazzite_scheduler/actions/` and append it to `DEFINITIONS` in `actions/__init__.py`. Nothing else changes: not the runner, the file format, the command line, or the editor (FR-020, SC-009). Covers FR-012 to FR-021 and FR-072.

Types live in `bazzite_scheduler.engine.contract`; `ItemList` and `Kind` in `bazzite_scheduler.engine.model`.

## ActionDefinition

```python
@dataclass(frozen=True)
class ActionDefinition:
    id: str                          # "files.copy"; lowercase, dot-separated, never reused
    version: int                     # starts at 1; bump when settings change shape
    name: str                        # "Copy Files"; shown in library and cards
    category: str                    # one of 002's categories
    keywords: tuple[str, ...]        # extra search words
    description: Description         # summary required
    accepts: frozenset[Kind]         # empty = takes no input
    input_optional: bool             # useful with an empty list; editor does not warn
    provides: Kind | None            # None = provides nothing (passes an empty list)
    needs_person: bool               # asks a question while it runs
    needs_person_when: tuple[str, SettingValue] | None   # 002: needs a person only when that setting has that value
    runs_on_host: bool               # uses ctx.run_host
    can_show_when_run: bool          # default True; False to opt out (FR-014)
    settings: tuple[SettingField, ...]
    input_touch: Touch | None        # what it does to its input items, for the review (FR-072)
    upgrades: Mapping[int, Callable[[dict[str, SettingValue]], dict[str, SettingValue]]]
                                     # upgrades[n] turns version n settings into version n+1
    run: Callable[[ItemList, Settings, RunContext], ItemList]
    check: Callable[[CheckInput], Sequence[Problem]] | None = None
                                     # 002: extra settings checks; each Problem becomes issue
                                     # `action_problem` (blocking unless Problem.blocks_run is False)

@dataclass(frozen=True)
class CheckInput:
    settings: Mapping[str, SettingValue]   # raw values from the file, defaults filled in, not substituted
    workflow: Workflow
    index: int

@dataclass(frozen=True)
class Problem:
    message: str                     # plain language, shown on the card
    blocks_run: bool = True

@dataclass(frozen=True)
class Description:
    summary: str                     # required, one sentence
    input: str = ""
    result: str = ""
    options: str = ""
    requires: str = ""
    note: str = ""
```

Id rule: `^[a-z][a-z0-9]*(\.[a-z][a-z0-9-]*)+$`, prefixed by the category or area (`files.`, `text.`, `test.`). Ids starting with `test.` are reserved for the hidden test actions.

## SettingField

```python
@dataclass(frozen=True)
class SettingField:
    key: str                         # "destination"; ^[a-z][a-z0-9_]*$, unique in the definition
    label: str                       # "To folder"
    type: FieldType                  # see table
    default: SettingValue            # value used when the workflow file has no entry
    required: bool = False           # empty string or empty list counts as missing
    help: str = ""
    secret: bool = False             # only for FieldType.TEXT
    options: tuple[Option, ...] = () # only for FieldType.CHOICE; Option(value, label)
    minimum: float | None = None     # only for FieldType.NUMBER
    maximum: float | None = None
    unit: str = ""                   # "seconds"
    integer: bool = False            # NUMBER accepts only whole numbers
    touch: Touch | None = None       # FR-072
    shown_when: tuple[str, SettingValue] | None = None
                                     # 002: shown, required, and checked only when that setting has that value;
                                     # the editor hides it otherwise

SettingValue = str | int | float | bool | list[str]
```

| FieldType | Value | `${name}` substituted | Listed in review |
|-----------|-------|------------------------|------------------|
| `TEXT` | str | yes | if `touch` |
| `MULTILINE_TEXT` | str | yes | if `touch` |
| `TEXT_LIST` | list[str] | yes, per value | if `touch` |
| `SCRIPT` | str | **no**; the script gets `BS_VAR_<name>` (`ctx.script_env()`) | always, with text |
| `COMMAND` | str | yes | always |
| `NUMBER` | int or float | no | if `touch` |
| `SWITCH` | bool | no | if `touch` |
| `CHOICE` | str (option value) | no | if `touch` |
| `FILE`, `FOLDER` | str path | yes, then `~/` and relative paths resolved | always |
| `PATH_LIST` | list[str] paths | yes, per value, then resolved | always |
| `VARIABLE` | str variable name | no | if `touch` |
| `APP` | str desktop app ID | no | always |
| `WORKFLOW` | str workflow UUID | no | always |
| `FILE_RULES` | list[str] `"<property> <test> <value>"` (002 data-model grammar) | no | no |

The editor (003) builds every settings form from this schema alone (FR-015); there are no per-action screens.

## Touch (review summary, FR-072)

```python
@dataclass(frozen=True)
class Touch:
    kind: TouchKind                          # COMMAND, PATH, APP, ADDRESS, WORKFLOW
    operation: PathOperation | None = None   # PATH only: READ, WRITE, MOVE, MOVE_TO_TRASH, DELETE_PERMANENTLY
    when: tuple[str, SettingValue, PathOperation] | None = None
                                             # (setting key, value, operation): operation used instead
                                             # when that setting has that value, e.g. ("permanently", True, DELETE_PERMANENTLY)
```

Use `touch` on a setting field, and `input_touch` for what the action does to its input items (for example Move to Trash: `Touch(PATH, MOVE_TO_TRASH, when=("permanently", True, DELETE_PERMANENTLY))`). Items that only arrive at run time are not listed.

## Registry rules (checked at load; a failure is a developer error caught by tests)

- Unique `id`; non-empty `name`, `category`, `description.summary`; `version ≥ 1`; setting keys unique; `options` only on CHOICE and non-empty there; `secret` only on TEXT; defaults match their field type; `upgrades` keys are all lower than `version`. The error names the definition id.
- Added by the registry, not written by authors: the CHOICE setting `if_nobody_can_answer` (label "If nobody can answer", options `fail` "Fail the run" (default) and `use_default` "Use the default answer") on every definition with `needs_person` or `can_show_when_run` (FR-017, FR-074). The editor shows it only when the action needs a person or its Show when run switch is on.
- `needs_person_when` and `needs_person` are exclusive; the runner's "If nobody can answer" pre-check and the review summary use whichever is set. The registry adds `if_nobody_can_answer` to definitions with either.
- `shown_when` names another setting key of the same definition; a hidden field is not required and not checked.
- Lookup API: `registry.get(id) -> ActionDefinition | None`, `registry.all() -> list[ActionDefinition]` (sorted by name), `registry.by_category(category) -> list[ActionDefinition]`.
- Settings upgrade: `upgrades` must hold a step for every version from 1 to `version - 1`, or the registry load fails. When a workflow is opened, an action with `definition_version < version` gets each step applied in order and its `definition_version` set to `version` in memory; the file changes at the next save. An action with `definition_version > version` is issue `action_too_new` (FR-018).

## RunContext (what `run` receives)

```python
class RunContext(Protocol):
    run_id: str
    workflow_id: str
    workflow_name: str                    # 002: for notification titles
    action_index: int
    pass_number: int                      # 002: 1, then +1 per RepeatRun
    run_input: ItemList                   # 002: the items the run started with
    working_dir: Path                     # current folder for the CLI, home otherwise
    can_ask: bool                         # FR-039; False means apply "If nobody can answer"
    desktop_available: bool               # 002: research R14's session check alone
    def stop_requested(self) -> bool: ...  # check between items; return or raise soon after True
    def log(self, message: str, level: LogLevel = LogLevel.INFO) -> None: ...   # redacted automatically
    def log_group(self, title: str) -> ContextManager[None]: ...                # 003: entries inside get depth + 1
    def mark_secret(self, value: str) -> None: ...                              # 002: redact a run-time value from now on
    def get_variable(self, name: str) -> VariableValue: ...                     # declared or built-in
    def set_variable(self, name: str, value: str | ItemList) -> None: ...       # declared only; KeyError otherwise
    def script_env(self) -> dict[str, str]: ...                                 # BS_VAR_<name> for all variables
    def run_host(self, program: str, args: Sequence[str] = (), *, env: Mapping[str, str] | None = None,
                 cwd: Path | None = None, stdin: str | None = None,
                 timeout: float | None = None, in_app: bool = False) -> HostResult: ...
                                                                                # see host-bridge.md; in_app: 002
    def ask(self, question: Question) -> Answer: ...                            # only when can_ask; Question, Answer in engine/questions.py (002)
    def run_workflow(self, workflow_id: str, items: ItemList) -> ItemList: ...  # 002 Run Workflow, see below
```

`settings` passed to `run` is a read-only mapping of key to value with variables already substituted (FR-029), defaults filled in, and paths resolved. Secret TEXT values are real (not masked) inside `run`.

## Result rules

- Return an `ItemList` whose `kind` equals `provides` (or any concrete kind when `provides` is `any`), or `ItemList.empty()` when `provides` is None. A wrong or mixed kind fails the run at this action as an action bug (edge case 1).
- Stop the run on purpose with `raise StopRun("<message>")` (002, a person chose Cancel): the run ends `stopped` with that message.
- Repeat the run with `raise RepeatRun(items)` (002 Loop): the runner logs `Pass <n>`, restarts at the first action with these items and `pass_number + 1`, and keeps only the last pass in the record's `actions` (the log keeps every pass, each inside a `log_group`). The timeout covers all passes.
- Fail with `raise ActionError("<plain-language message>")`. The runner records it as the action's message and the run reason `action_failed`. Any other exception is caught, logged with its type only (no traceback in the record), and treated as an action failure with the message "The action stopped because of an internal error."
- When `ctx.stop_requested()` becomes true, return or raise as soon as possible. The runner waits at most 10 s, then abandons the action (research R12).
- Needs a person: the runner handles "If nobody can answer" before calling `run`. When `ctx.can_ask` is false and the setting is `fail`, `run` is not called and the run fails with reason `nobody_can_answer`. With `use_default`, `run` is called with `ctx.can_ask` false, and the action must use its default answer without calling `ask`.
- Show when run: the runner pauses before the action and asks the observer (see [runner-events.md](runner-events.md)); setting values the person changes apply to this run only and arrive in `settings` like any other value. Authors do nothing for it.

## Nested runs (`ctx.run_workflow`, 002)

Runs another stored workflow in the same runner, with the same control, stop, and deadline, and returns its final items. Before starting it checks the reachable workflows: a cycle or a depth over 5 fails with `ActionError`, as does a missing or untrusted target. Child log lines are written under the parent action inside `log_group("<child name>")`. The child gets no run record and no lock of its own.

## Minimal example (Emit Text, a hidden test action)

```python
EMIT_TEXT = ActionDefinition(
    id="test.emit-text", version=1, name="Emit Text", category="Utilities", keywords=(),
    description=Description(summary="Outputs one text item per line."),
    accepts=frozenset(), input_optional=True, provides=Kind.TEXT,
    needs_person=False, needs_person_when=None, runs_on_host=False, can_show_when_run=True,
    settings=(SettingField(key="text", label="Text", type=FieldType.MULTILINE_TEXT, default=""),),
    input_touch=None, upgrades={},
    run=lambda items, settings, ctx: ItemList.of(Kind.TEXT, settings["text"].splitlines()),
)
```
