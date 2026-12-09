# Tasks: Workflow Core

**Input**: Design documents from `/specs/001-workflow-core/`

**Prerequisites**: plan.md, spec.md, research.md (R1 to R26), data-model.md, contracts/ (workflow.schema.json, run-record.schema.json, cli.md, action-definition.md, runner-events.md, host-bridge.md, storage.md), quickstart.md

**Tests**: Required by the constitution (Relevant Tests): business logic has unit tests, written and seen failing before the implementation in each story; CLI and host bridge have integration tests with real processes; no test calls an external service.

**Organization**: Tasks are grouped by user story. 001 is foundational, so Phase 1 creates the repository skeleton for the whole app and Phase 2 holds the plumbing that every story needs.

## Format: `[ID] [P?] [Story] [Bazzite?] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: User story of the task (US1 to US8); Setup, Foundational, and Polish tasks have none
- **[Bazzite]**: Must run on the Bazzite test machine with `ssh dodolab@dodolab` (inside the distrobox, host commands through `distrobox-host-exec`); every other task runs on macOS with no display
- Every task names its file path; a citation such as `data-model.md` `Workflow.name` points at the canonical field rule instead of repeating it

## Path Conventions

- Source: `src/bazzite_scheduler/{engine,actions,host,storage,triggers,cli}/` (research R6)
- Tests: `tests/unit/`, `tests/integration/`, `tests/fixtures/workflows/{v1,invalid}/`
- Local gate commands (AGENTS.md, no CI): `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`
- Use `uv run` (inexact sync) and never plain `uv sync`, so Spec Kit stays in `.venv`
- Never hard-wrap text in code comments or docs (AGENTS.md); mark every deliberate shortcut with `ponytail: <limit>, <when and how to upgrade>`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Repository skeleton for the whole app: packaging, tool configuration, package layout, architecture test, Flatpak manifest

- [x] T001 Set the `**Status**:` line of `specs/001-workflow-core/spec.md` to `In progress` (AGENTS.md "Spec status")
- [x] T002 Create `pyproject.toml` with the setuptools backend, package `bazzite_scheduler` under `src/`, `requires-python = ">=3.14"`, no runtime dependencies, console script `bazzite-scheduler = "bazzite_scheduler.__main__:main"`, package data for `storage/schemas/*.json`, and a dev dependency group of `pytest`, `ruff`, `mypy` (research R2, R3, R4)
- [x] T003 Add the pytest configuration to `pyproject.toml` (`testpaths = ["tests"]`, strict markers)
- [x] T004 Add the Ruff configuration to `pyproject.toml` (`target-version = "py314"`, line length 88, select `E F W I N UP B SIM S RUF`, ignore `S101` under `tests/`; research R5)
- [x] T005 Add the mypy configuration to `pyproject.toml` (`strict = true`, `files = ["src", "tests"]`, `python_version = "3.14"`; research R4)
- [x] T006 [P] Create `.python-version` containing `3.14`
- [x] T007 [P] Append the missing entries `build-dir/`, `.flatpak-builder/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/` to `.gitignore` without touching existing lines
- [x] T008 Generate `uv.lock` for the dev tools with `UV_CACHE_DIR=.uv-cache uv lock` and confirm `uv run python -c "import bazzite_scheduler"` works after the package skeleton exists (lockfile is committed; Security Baseline "Dependencies")
- [x] T009 [P] Create the Flatpak manifest `io.github.dodotechhub.bazzitescheduler.yml` from the research R2 outline (runtime `org.gnome.Platform` `51`, one `simple` module running `pip3 install --no-deps --no-build-isolation --prefix=/app .`, `skip` list for `.venv .uv-cache .tools .git build-dir .flatpak-builder`, `finish-args` holding only `--talk-name=org.freedesktop.Flatpak`)
- [x] T010 [P] Create `src/bazzite_scheduler/__init__.py` exposing `__version__`
- [x] T011 [P] Create empty `__init__.py` files for the six sub-packages `engine`, `actions`, `host`, `storage`, `triggers`, `cli` under `src/bazzite_scheduler/` (no `ui` package in this feature)
- [x] T012 Create `src/bazzite_scheduler/cli/main.py` with `main(argv: Sequence[str]) -> int` that prints usage to stderr and returns 2 when no command is given (contracts/cli.md: a build without `ui` and no command exits 2)
- [x] T013 Create `src/bazzite_scheduler/__main__.py` with `main()` that calls `cli.main.main(sys.argv[1:])` and exits with its code, runnable as `python -m bazzite_scheduler` (no command opens an editor in this feature; `ui` is imported lazily only by 003)
- [x] T014 [P] Create `tests/conftest.py` with fixtures that point `XDG_DATA_HOME`, `XDG_STATE_HOME`, `XDG_RUNTIME_DIR`, and `HOME` at per-test temporary folders and set `BAZZITE_SCHEDULER_TEST_ACTIONS=1` (research R17)
- [x] T015 Create `tests/unit/test_architecture.py` enforcing the research R23 import rules by parsing source with `ast`: `gi` only under `ui/` and never under `ui/model/`, `ui` imported only lazily (inside a function) by `__main__` and by `cli/main.py` handlers, only `host/bridge.py` imports `subprocess` or calls `os.system`, `os.exec*`, `os.spawn*`, `os.posix_spawn`, and `engine` imports nothing from `actions`, `storage`, `cli`, `triggers`, `ui` except `engine/launch.py` (which may import `storage` and `actions`)
- [x] T016 Extend `tests/unit/test_architecture.py` to fail on catch-all module names (`utils`, `helpers`, `misc`) anywhere under `src/` (constitution, Clear Structure)
- [x] T017 Run the four local gate commands on the empty skeleton and fix configuration until all pass (`uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`)

**Checkpoint**: skeleton installs, gates are green, architecture rules are enforced from the first commit

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Paths, atomic writes, schema validator, immutable model, action contract types, registry, run-record and workflow storage basics, event types.

**Purpose (cont.)**: No user story can start before this phase is done.

**CRITICAL**: write each test file first and see it fail, then implement

### Tests for Foundational

- [x] T018 [P] Unit tests in `tests/unit/test_paths.py` for `data_home`, `state_home`, `runtime_dir` (Flatpak `$XDG_RUNTIME_DIR/app/$FLATPAK_ID`, plain `$XDG_RUNTIME_DIR/bazzite-scheduler`, tempdir `bazzite-scheduler-<uid>` fallback), `host_config_home` (`$HOST_XDG_CONFIG_HOME`, else `~/.config` under the real home, never the sandbox `$XDG_CONFIG_HOME`), `host_data_home`, `systemd_user_unit_dir` (research R10, R15; contracts/storage.md)
- [x] T019 [P] Unit tests in `tests/unit/test_atomic.py` for `write_atomic` (file mode 0600 from creation, `mode=` override, replaces completely, a failure before `os.replace` leaves the old file intact and no temp file behind) and `make_dir` (mode 0700) (FR-008, research R9)
- [x] T020 [P] Unit tests in `tests/unit/test_schema_validator.py` for the JSON Schema subset validator: each supported keyword (`type`, `properties`, `required`, `additionalProperties` as false or schema, `items`, `enum`, `const`, `pattern`, `minLength`, `maxLength`, `minimum`, `maximum`, `$ref` to local `$defs`, `oneOf`), annotation keywords ignored, `bool` rejected where `number` or `integer` is required, the first problem is returned with a JSON path such as `actions[2].settings`, and a test that fails when `contracts/*.schema.json` uses an unsupported keyword (research R7)
- [x] T021 [P] Unit tests in `tests/unit/test_model.py` for `ItemList` (`of`, `empty`, one kind per list, `any` kind for an empty list), tuples in `Workflow.actions` and `Workflow.variables`, read-only `Action.settings`, and enum spellings from `data-model.md` (Kind, WorkflowType, Trust, Trigger, RunResult, Reason, ActionOutcome, LogLevel)
- [x] T022 [P] Unit tests in `tests/unit/test_registry.py` for registry load rules: duplicate id fails naming the definition, missing `name`, `category`, or `description.summary` fails, id pattern `^[a-z][a-z0-9]*(\.[a-z][a-z0-9-]*)+$`, `version` at least 1, duplicate setting keys, `options` only on CHOICE and non-empty there, `secret` only on TEXT, defaults match their field type, `get`, `all` (sorted by name), `by_category`, and the added CHOICE setting `if_nobody_can_answer` (`fail` default, `use_default`) on every definition with `needs_person` or `can_show_when_run` (FR-017, FR-019, FR-074)
- [x] T023 [P] Unit tests in `tests/unit/test_run_store.py` for `RunRecordStore`: `create` writes a 0600 file named `<started-utc>-<run-id>.json` under `runs/<workflow-id>/` with `ended` and `result` null, `finish` completes the same file, `list` returns newest first, `latest`, retention keeps the 100 newest after `finish`, `delete_all(workflow_id)` removes the folder, round trip validates against `run-record-v1.schema.json` (FR-042 to FR-045, FR-011; `data-model.md` `RunRecord.reason` required when result is failed or skipped)
- [x] T024 [P] Unit tests in `tests/unit/test_workflow_store_basic.py` for `WorkflowStore`: `save` then `load` round trip of a valid workflow (file 0600, folder 0700, `modified` updated on save), `list` returns every file as `StoredWorkflow` (an unloadable file gives `workflow=None` and an `error`), `path`, `delete` removes the workflow file and its run records folder, `WorkflowNotFound` for a missing id (FR-003, FR-008, FR-011; `data-model.md` `Workflow.id`, `Workflow.name`, `Workflow.timeout_seconds`)

### Implementation for Foundational

- [x] T025 Implement `src/bazzite_scheduler/storage/paths.py` (`data_home`, `state_home`, `runtime_dir`, `host_config_home`, `host_data_home`, `systemd_user_unit_dir`; research R10, R15; `host_data_home` and `systemd_user_unit_dir` are used later by 004 to 006)
- [x] T026 [P] Implement `src/bazzite_scheduler/storage/atomic.py` (`write_atomic(path, data, *, mode=0o600)` via `os.open(O_CREAT|O_EXCL|O_WRONLY)`, `fsync`, `os.replace`, folder `fsync`; `make_dir` with 0700; add the research R9 `ponytail:` comment about the missing store lock)
- [x] T027 [P] Implement `src/bazzite_scheduler/storage/schema.py`, the JSON Schema subset validator returning the first problem with a JSON path (research R7)
- [x] T028 [P] Copy `specs/001-workflow-core/contracts/workflow.schema.json` to `src/bazzite_scheduler/storage/schemas/workflow-v1.schema.json` and `run-record.schema.json` to `src/bazzite_scheduler/storage/schemas/run-record-v1.schema.json` (canonical shipped copies; byte-identical check is in the US6 phase)
- [x] T029 Implement the enums in `src/bazzite_scheduler/engine/model.py`: Kind, WorkflowType, Trust, Trigger (FR-073 exact strings), RunResult, Reason (all codes of `data-model.md`), ActionOutcome, LogLevel
- [x] T030 Add `ItemList` (`kind`, `values`, `of`, `empty`) and `Variable` to `src/bazzite_scheduler/engine/model.py` with `Variable` fields per `data-model.md` `Variable.name`, `Variable.value`, `Variable.secret` (the name rule is enforced by checks, not by the dataclass)
- [x] T031 Add frozen `Action` and `Workflow` to `src/bazzite_scheduler/engine/model.py`: `Action.id`, `Action.definition`, `Action.definition_version`, `Action.title`, `Action.settings` (read-only mapping), `Action.ignore_input`, `Action.disabled`, `Action.show_when_run`; `Workflow.schema_version`, `id`, `name`, `type`, `timeout_seconds`, `trust`, `variables` and `actions` as tuples, `trigger` (all five trigger objects `enabled`, `notify_on_failure`, `schedule`, `folder`, `desktop`), `created`, `modified`, plus in-memory only `loaded_from_version`, `source_path`, `in_store` (FR-001, FR-002, FR-074; `data-model.md` `Workflow.name`, `Workflow.timeout_seconds`, `Action.definition_version`, `Action.title`)
- [x] T032 Add frozen `RunRecord`, `ActionLog` (with `conversion`), and `LogEntry` (with `depth`) to `src/bazzite_scheduler/engine/model.py` (data-model "Run record"; the plan does not name the module that holds these types, so they live next to the other model types)
- [x] T033 Implement `src/bazzite_scheduler/engine/contract.py` with every type of contracts/action-definition.md: `FieldType` (including `file_rules`), `Option`, `SettingField` (including `shown_when`), `TouchKind`, `PathOperation`, `Touch`, `Description`, `CheckInput`, `Problem`, `ActionDefinition` (including `needs_person_when`, `can_show_when_run` default true, `input_touch`, `upgrades`, `check`), `RunContext` Protocol (all members including `workflow_name`, `pass_number`, `run_input`, `desktop_available`, `log_group`, `mark_secret`, `run_workflow`, `ask`), and the exceptions `ActionError`, `StopRun`, `RepeatRun` (research R25; import `HostResult` and `Question`/`Answer` only under `TYPE_CHECKING`)
- [x] T034 Implement `src/bazzite_scheduler/engine/registry.py` (build from a list of definitions, all load-time rules of contracts/action-definition.md naming the definition id, `get`, `all`, `by_category`, adds `if_nobody_can_answer` to definitions with `needs_person`, `needs_person_when`, or `can_show_when_run`; FR-017, FR-019)
- [x] T035 [P] Implement `src/bazzite_scheduler/engine/events.py` with the frozen event dataclasses of FR-040 and contracts/runner-events.md (`RunStarted`, `ActionStarted`, `ConversionApplied`, `LogEntry`, `ActionFinished`, `ActionSkipped`, `ActionFailed`, `Paused`, `Resumed`, `ShowWhenRun`, `RunFinished`), each with `run_id` and `time`
- [x] T036 [P] Create `tests/unit/fake_actions.py` with throwaway `ActionDefinition` factories used by later tests (accepts and provides any kind, needs a person, raises `ActionError`, sleeps until stopped, ignores stop, logs a setting) and a `make_registry(*definitions)` helper
- [x] T037 Create `src/bazzite_scheduler/actions/__init__.py` with the `DEFINITIONS` list (empty here), `TEST_DEFINITIONS`, and `load_registry()` that adds `TEST_DEFINITIONS` only when `BAZZITE_SCHEDULER_TEST_ACTIONS=1` (research R17; contracts/action-definition.md "Add an action")
- [x] T038 Implement `src/bazzite_scheduler/storage/runs.py` (`RunRecordStore.create`, `finish`, `list`, `latest`, `delete_all`, file name `YYYYMMDDTHHMMSSmmmZ-<run-id>.json`, retention of the 100 newest after `finish`, validation against `run-record-v1.schema.json`; FR-042 to FR-045)
- [x] T039 Implement `src/bazzite_scheduler/storage/workflows.py` basics: `WorkflowNotFound`, `WorkflowLoadError`, dict conversion of `Workflow`, `StoredWorkflow`, `WorkflowStore.list`, `load` (validate against `workflow-v1.schema.json`), `save` (atomic 0600, updates `modified`), `path`, `delete` (workflow file plus run records through `RunRecordStore.delete_all`); migrations, backups, import, export, and `update_fields` come in later phases (FR-003, FR-004, FR-008, FR-011)

**Checkpoint**: foundation ready, all Phase 2 tests pass, gates green; user story phases can start

---

## Phase 3: User Story 1 - Run a saved workflow from the command line and see what happened (Priority: P1) MVP

**Goal**: `bazzite-scheduler run <workflow-id>` runs a stored workflow headless, prints the final items, returns an exit code, and leaves a run record; `list` shows stored workflows.

**Independent Test**: Place an Emit Text workflow in the store, run it with the command line, check stdout, exit code, and run record (spec US1).

### Tests for User Story 1

- [x] T040 [P] [US1] Unit tests in `tests/unit/test_checks.py` for setting-level issues of `check()`: `unknown_action`, `action_too_new`, `missing_setting` (empty string or empty list counts as missing), `unknown_setting`, `bad_setting_value` per field type (number minimum, maximum, integer, choice option, variable name), `show_when_run_not_allowed`; each issue names the action by position and name and has `blocks_run` true (FR-009; `data-model.md` Issue table)
- [x] T041 [P] [US1] Unit tests in `tests/unit/test_runner.py` for the sequential runner: runs enabled actions in order, stops at the first `ActionError` and marks later actions `not_run`, an unexpected exception becomes "The action stopped because of an internal error." with the type only logged, per-action log fields (index, id, name, start, end, `duration_ms`, input and output counts, outcome, message), event order (`RunStarted` first, per action `ActionStarted` then `ActionFinished` or `ActionFailed`, `RunFinished` last), a workflow with no actions succeeds with the trigger items, an observer that raises is logged once and removed (FR-034, FR-035, FR-040, FR-041, FR-021)
- [x] T042 [P] [US1] Unit tests in `tests/unit/test_launch.py` for `start_run`: success writes a record that exists from the start with `ended` null and ends `succeeded`, unknown reference raises `WorkflowNotFound` with no record, a workflow with blocking issues ends `failed` reason `not_valid` with exit code 3 and no action run, a stored file that cannot be loaded ends `failed` reason `cannot_load` with exit code 3 and a record, an action failure gives exit code 1 and the action's message in the record, 100 existing records plus one new run leave exactly 100 (FR-033, FR-035, FR-042, FR-044, SC-001)
- [x] T043 [P] [US1] Unit tests in `tests/unit/test_cli_output.py` for the three printers: plain (final items one per line on stdout, one-line errors `bazzite-scheduler: <reason>.` on stderr), verbose (the progress lines of contracts/cli.md on stderr only, color only when stderr is a terminal and `NO_COLOR` is unset), and JSON (exactly one document: the run record plus `output`, nothing else on stdout) (FR-048, FR-049, FR-052)
- [x] T044 [P] [US1] Integration tests in `tests/integration/test_cli_run_list.py` (subprocess, temporary XDG folders) for spec US1 scenarios 1, 2, 3, 5, 6 and 7: stdout `a` and `b`, exit 0 and one record; `-v` adds stderr progress and leaves stdout unchanged; `--json` prints one document with `run_id`, `workflow_id`, `result`, `actions[0].duration_ms`, `output.values`; `list` and `list --json` for three workflows; unknown id gives the "No workflow or readable file named" message and exit 3; `--help` and `--version` exit 0
- [x] T045 [P] [US1] Create the fixture `tests/fixtures/workflows/v1/emit-a-b.json` (trusted manual workflow, one `test.emit-text` action with `a` and `b` on two lines, fixed UUID v4 ids, every field of schema version 1)

### Implementation for User Story 1

- [x] T046 [US1] Implement the Emit Text definition `test.emit-text` in `src/bazzite_scheduler/actions/testing.py` (accepts nothing, provides `text`, `input_optional` true, setting `text` as multi-line text, outputs one text item per line) and add it to `TEST_DEFINITIONS` in `src/bazzite_scheduler/actions/__init__.py`
- [x] T047 [US1] Implement `src/bazzite_scheduler/engine/checks.py` with `Issue` (all fields of `data-model.md` Issue: `code`, `message`, `action_index`, `setting`, `variable`, `blocks_run`) and `check(workflow, registry, types={})` for the setting-level issues of T040; later phases add variable, kind, definition-check, and type-rule issues in the same function
- [x] T048 [US1] Implement `Runner.run` in `src/bazzite_scheduler/engine/runner.py`: sequential execution in list order, stop at the first failure, `not_run` marking, `ActionError` and unexpected-exception handling per contracts/action-definition.md "Result rules", per-action log (FR-041), events to observers in order with removal of a raising observer, `time.monotonic()` durations in integer milliseconds (research R16)
- [x] T049 [US1] Implement the `RunContext` object in `src/bazzite_scheduler/engine/runner.py` with the members that need no later feature: `run_id`, `workflow_id`, `workflow_name`, `action_index`, `pass_number`, `run_input`, `working_dir`, `log` (emits `LogEntry` events and run-log entries), `log_group` (depth plus one), `stop_requested`; later phases add variables, host, ask, run_workflow, mark_secret
- [x] T050 [US1] Implement `src/bazzite_scheduler/engine/launch.py` with `open_workflow(ref, registry)`, `start_run` for the path load, check, create record, run, finish record, retention, `RunOutcome` (`record`, `output`, `exit_code`, `again`, `quiet_message`), the exit-code table of contracts/cli.md as a dict, and failed records for `cannot_load` and `not_valid` (FR-033, FR-035, FR-053); the trust, lock, hook, and override steps are added by later phases
- [x] T051 [P] [US1] Implement `src/bazzite_scheduler/cli/output.py` with the plain, verbose, and JSON printers as event observers (contracts/cli.md "Output")
- [x] T052 [US1] Add the `run` subcommand to `src/bazzite_scheduler/cli/main.py`: `<workflow-id|path>` resolution (UUID of a stored file, else a path, a path inside the store is the stored workflow), `-v`, `--json`, trigger recorded as "Command line", plain-language one-line errors of contracts/cli.md "Messages", exit codes 0, 1, 3 (FR-046, FR-048, FR-049)
- [x] T053 [US1] Add the `list` subcommand to `src/bazzite_scheduler/cli/main.py` (sorted by name case-insensitive then id, tab-separated plain lines, `list --json` array with `error` for unloadable files; FR-051)
- [x] T054 [US1] Add `-h`, `--help` with usage and examples, `--version`, and the global one-line failure rule to `src/bazzite_scheduler/cli/main.py` (FR-052, clig.dev)
- [x] T055 [US1] [Bazzite] One-time setup on Bazzite per quickstart B0: `flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51` (downloads; the owner runs or approves it) and clone the repository below `~/src/dodotechhub-bazzite-scheduler` (done 2026-12-08; repository at ~/Projects/dodotechhub-bazzite-scheduler)
- [x] T056 [US1] [Bazzite] Build and install the Flatpak with `flatpak run org.flatpak.Builder --user --install --force-clean --install-deps-from=flathub build-dir io.github.dodotechhub.bazzitescheduler.yml`, check `flatpak info --show-permissions` lists only `org.freedesktop.Flatpak=talk`, and confirm `pip` exists in the Sdk (research R2 **[verify]**; if not, switch the manifest build command to the R2 fallback)

**Checkpoint**: User Story 1 works alone on macOS and in the Flatpak: `uv run bazzite-scheduler run <id>` and `list` behave as specified

---

## Phase 4: User Story 2 - Pass typed items from action to action (Priority: P1)

**Goal**: items flow down the stack with kind matching, converters, Ignore input, and Disable; mismatches are reported before the run.

**Independent Test**: Build workflows from the Emit Text action and throwaway definitions with different kinds, run them, check the items each action received in the log and events (spec US2).

### Tests for User Story 2

- [x] T057 [P] [US2] Unit tests in `tests/unit/test_kinds.py` for the FR-023 decision table as a table-driven test (every row and the "any other pair" mismatch), `text` to `file` (skips empty lines, resolves a relative path against the run's working folder), `text` to `url` (a line without a scheme fails naming its 1-based line number), `file` and `url` passed to `text` relabelled with no converter noted, empty list passed with no check (FR-022, FR-023, FR-024; `data-model.md` `ItemList.kind`, `ItemList.values`)
- [x] T058 [P] [US2] Unit tests in `tests/unit/test_checks_junctions.py` for `junctions()` states `match`, `converted`, `mismatch`, `ignored`, `no_input`, `none`, a disabled action skipped so the nearest enabled provider is compared (FR-025), an `any` provider shows no warning, `input_optional` suppresses the no-input warning, and `check()` derives `kind_mismatch` from `junctions` so they cannot disagree
- [x] T059 [P] [US2] Unit tests in `tests/unit/test_runner_items.py` for run-time item rules: a disabled action is logged `skipped` and the next action receives the last enabled provider's items, Ignore input gives an empty list and skips the kind check, an action that accepts nothing receives an empty list, an action that provides nothing passes an empty list on, a wrong or mixed kind returned by an action fails at that action, an `any` provider is checked when the next action starts, all actions disabled outputs the trigger items, a converter emits `ConversionApplied` and a log note, a failing converter fails the run (FR-025 to FR-027, edge cases)
- [x] T060 [P] [US2] Integration tests in `tests/integration/test_cli_items.py` for `-i TEXT` repeated, `-i -` from stdin (final line ending adds no empty item, empty stdin gives an empty list), arguments after `--` become `file` items in order, and `-i` together with `--` exits 2 (FR-047, edge cases)

### Implementation for User Story 2

- [x] T061 [US2] Implement `src/bazzite_scheduler/engine/kinds.py`: the FR-023 table as a lookup, the converters `text` to `file` and `text` to `url`, and the relabelling of `file` and `url` to `text`
- [x] T062 [US2] Add `Junction` and `junctions(workflow, registry)` to `src/bazzite_scheduler/engine/checks.py` and make `check()` emit `kind_mismatch` from it, naming both actions (spec US2 scenario 4; used again by 003)
- [x] T063 [US2] Add kind matching and conversion to `Runner.run` in `src/bazzite_scheduler/engine/runner.py` using `kinds.py`: receiving-side check of passed items, converter events and log note, run-time mismatch and wrong-kind result failures (FR-022 to FR-024, edge cases 1 and 2)
- [x] T064 [US2] Add Disable and Ignore input handling and the "accepts nothing" and "provides nothing" rules to `Runner.run` in `src/bazzite_scheduler/engine/runner.py` (`ActionSkipped` event, nearest enabled provider; FR-025 to FR-027)
- [x] T065 [US2] Add `-i TEXT`, `-i -`, and the `--` file items to the `run` subcommand in `src/bazzite_scheduler/cli/main.py` (split the command line at the first `--` before parsing; `-i` with `--` is a usage error exit 2; the items go to `start_run(items=...)`; FR-047)

**Checkpoint**: User Stories 1 and 2 work; a kind mismatch fails before the first action with exit code 3

---

## Phase 5: User Story 3 - Use variables in settings (Priority: P2)

**Goal**: `${name}` substitution, built-in variables, `-D` overrides, script environment variables, and secret masking everywhere.

**Independent Test**: Run an Emit Text workflow whose text uses declared and built-in variables, with and without `-D`, and compare the output (spec US3). Scenarios 7 and 8 need the host bridge and are tested in Phase 6.

### Tests for User Story 3

- [x] T066 [P] [US3] Unit tests in `tests/unit/test_variables.py` for substitution (FR-029: `${name}`, `$${` gives a literal `${`, other `$` kept, inserted text never re-expanded), substituted versus unsubstituted field types (Script and Number, Switch, Choice, Variable, App, Workflow never substituted), built-ins (FR-030: zero-padded month, day, hour, minute, second, `weekday` 1 to 7, `date`, `time`, read once at run start, `home`, `user`, `host_name`), user folders parsed from `<host config>/user-dirs.dirs` with a missing entry falling back to `home` (research R15), `NAME_PATTERN`, `BUILTINS`, `BS_VAR_<name>` environment with case kept (FR-070), path expansion (`~/` and relative paths for File, Folder, Path list after substitution)
- [x] T067 [P] [US3] Unit tests in `tests/unit/test_checks_variables.py` for `unknown_variable` (names the action and variable), `bad_variable_name` and `duplicate_variable` and a name equal to a built-in, including the `Issue.variable` field (FR-009, FR-028; `data-model.md` `Variable.name`)
- [x] T068 [P] [US3] Unit tests in `tests/unit/test_redact.py` for secret masking: values of secret variables and secret Text settings become `[hidden]` in log entries, events (except `RunFinished.output`), verbose and JSON output, run records, `ActionLog.message`, and an empty secret is never masked (FR-032, SC-005)
- [x] T069 [P] [US3] Unit tests in `tests/unit/test_runner_vars.py` for run-time variables: settings substituted just before each action, `ctx.get_variable`, `ctx.set_variable` (declared only, `KeyError` otherwise, stores text or `ItemList` and `${name}` gives items joined by line breaks), `ctx.script_env()`, `-D` overrides apply to one run and leave the workflow file unchanged, secret value never reaches events or the record with a throwaway action that logs its setting (spec US3 scenarios 1 to 5)
- [x] T070 [P] [US3] Unit tests in `tests/unit/test_check_overrides.py` for `check_overrides` (undeclared name, built-in name, only the first `=` splits, last repeated value wins) with the exact messages of contracts/cli.md (FR-031)
- [x] T071 [P] [US3] Integration tests in `tests/integration/test_cli_variables.py` for `-D name=Deck` output, `-D missing=1` and `-D home=/x` exit 2 with no run and no new record, `$${name}` prints `${name}`, an unknown `${missing}` exits 3 before any action, and `--help` names the process-list warning for `-D` (FR-031, FR-052; spec US3 scenarios 2, 4, 5, 6)

### Implementation for User Story 3

- [x] T072 [US3] Implement `src/bazzite_scheduler/engine/variables.py`: `NAME_PATTERN`, `BUILTINS`, `VariableValue`, left-to-right `${name}` substitution (FR-029), built-in resolution with `home`, `user`, `host_name` and `datetime.now().astimezone()` read once, user folders from `host_config_home()/user-dirs.dirs` with fallback to `home` (research R15), `script_env` for `BS_VAR_<name>` (FR-070), and the path expansion of File, Folder, and Path list settings (`data-model.md` Action settings; the plan names no module for path expansion, so it lives here)
- [x] T073 [US3] Add variable issues to `check()` in `src/bazzite_scheduler/engine/checks.py`: `unknown_variable` for `${...}` in substituted settings, `bad_variable_name`, `duplicate_variable`, name equal to a built-in (`data-model.md` `Variable.name`, FR-009, FR-028)
- [x] T074 [US3] Implement `src/bazzite_scheduler/engine/redact.py` (collect secret values from secret variables and secret Text settings, mask to `[hidden]`, longest value first; FR-032)
- [x] T075 [US3] Apply substitution and redaction in `Runner.run` and the run context in `src/bazzite_scheduler/engine/runner.py`: settings substituted per field type just before each action, redaction of log entries, events, action log messages, and record text, `ctx.get_variable`, `ctx.set_variable`, `ctx.script_env` (FR-029, FR-032, FR-070)
- [x] T076 [US3] Implement `check_overrides(workflow, overrides)` in `src/bazzite_scheduler/engine/launch.py` and the `overrides` parameter of `start_run` (declared names only, applied to the run's variables, never saved; FR-031)
- [x] T077 [US3] Add `-D NAME=VALUE` to the `run` subcommand in `src/bazzite_scheduler/cli/main.py` (split at the first `=`, repeatable, validation errors exit 2 before any run or record, warning text in `--help`; FR-031)

**Checkpoint**: Variables work end to end for text settings; secrets are masked in everything the engine writes

---

## Phase 6: User Story 5 - Run host commands safely through one bridge (Priority: P2)

**Goal**: one host bridge that runs programs on the host with argument arrays and environment variables only, with limits, and ends them on stop.

**Order**: placed before User Story 4 because the control tests need a real long-running program.

**Independent Test**: Use Run Test Command with hostile argument values, a long-running program, a large output, and a missing program, inside and outside the sandbox (spec US5).

### Tests for User Story 5

- [x] T078 [P] [US5] Integration tests in `tests/integration/test_host_bridge.py` for the direct path with real processes: 20 or more hostile values (quotes, `;`, `$(...)`, backticks, newlines, leading dashes, globs) each arrive as exactly one argument (SC-004), env values arrive exactly, invalid env name or NUL raises `ValueError`, stdin text, `cwd`, missing program gives `ProgramNotFound`, output over 16 MiB gives `OutputTooLarge` and ends the program, `timeout` and `deadline` give `HostTimeout`, `stop` gives `HostStopped` and the whole process group including a child ends within 6 s, pipes drained for at most 1 s after exit, a signal-ended program gives 128 plus the signal (FR-061 to FR-066, FR-063)
- [x] T079 [P] [US5] Unit tests in `tests/unit/test_host_bridge_flatpak.py` for the Flatpak path without Flatpak: `in_flatpak()` and `can_reach_host()` against a fake `/.flatpak-info` (talk permission under `[Session Bus Policy]`), the exact `flatpak-spawn --host --watch-bus --forward-fd=<N> --directory=<cwd> --env=K=V sh -c '<PROLOGUE>' bazzite-scheduler-host <program> <args>` argument list with user values only as positional arguments and `--env` values and never inside the script text, result rules (PID line means ran, no PID line and exit 127 means `ProgramNotFound`, no PID line and another exit means `HostUnreachable`), the kill command shape `flatpak-spawn --host kill -TERM -- -<pid>`, and no fallback to the sandbox without the permission (research R13; FR-065)
- [x] T080 [P] [US5] Unit tests in `tests/unit/test_runner_host.py` for `ctx.run_host`: logs `Running on host: <program> <args>` (display-quoted, secrets `[hidden]`) and `Finished with status <n> in <ms> ms`, `in_app=True` logs `Running in app:`, passes the run's stop event and remaining time, maps `HostTimeout` from the run deadline to run reason `timed_out`, `HostStopped` to `stopped`, `HostUnreachable` to the failure message "Bazzite Scheduler cannot reach the host system." (FR-067, contracts/host-bridge.md)
- [x] T081 [P] [US5] Integration tests in `tests/integration/test_cli_host.py` for spec US1 scenario 4 (Run Test Command exiting 1 fails the run at that action, later actions `not_run`, exit 1, record `failed` with the action's message), US5 scenarios 1, 2, 3 and 5 (hostile arguments, passed environment, missing program message, direct path outside Flatpak), the SC-004 value set through a workflow, and the 2,000-character tail of a failing program's error output
- [x] T082 [P] [US3] Integration tests in `tests/integration/test_cli_secrets.py` for spec US3 scenarios 7 and 8 and SC-005: secret `s3cr3t` used in a Run Test Command argument appears in no stderr, stdout (`-v --json`), or file under the state folder (`[hidden]` instead), and the value `; rm -rf ~` arrives as exactly one argument with no other command run
- [x] T083 [P] [US5] Create fixtures in `tests/fixtures/workflows/v1/`: `hostile-arg.json`, `secret-arg.json`, `exit-1.json`, `missing-program.json`, `env-passthrough.json`, `printenv-flatpak-id.json`, `big-output.json`, `twenty-emit.json` (all use `test.*` actions with fixed UUID v4 ids)

### Implementation for User Story 5

- [x] T084 [US5] Create `src/bazzite_scheduler/host/bridge.py` with `HostCommand` (including `in_app`), `HostResult`, `HostError` and its five subclasses with the plain messages of contracts/host-bridge.md, `in_flatpak()`, `can_reach_host()`, and env name and value validation (FR-060, FR-061, FR-065)
- [x] T085 [US5] Implement the direct path in `src/bazzite_scheduler/host/bridge.py`: `Popen` with `start_new_session=True`, `env=os.environ | env`, pipes read with `selectors`, 16 MiB cap per stream, stdin written from a helper thread, pipes drained for at most 1 s, `FileNotFoundError` and `PermissionError` as `ProgramNotFound`, exit status mapping (FR-062, FR-066)
- [x] T086 [US5] Implement ending of processes in `src/bazzite_scheduler/host/bridge.py`: on stop, timeout, or too much output send `SIGTERM` to the process group, `SIGKILL` after 5 s, return or raise within 6 s (FR-063)
- [x] T087 [US5] Implement the Flatpak path in `src/bazzite_scheduler/host/bridge.py` exactly as research R13: constant prologue, PID pipe forwarded with `--forward-fd`, `--watch-bus`, `--directory`, `--env` values, result rules, kill through `flatpak-spawn --host kill`, permission check before the call, and the R13 `ponytail:` comment about SIGKILL of the app (FR-064, FR-065)
- [x] T088 [US5] Make `in_app=True` always take the direct path in `src/bazzite_scheduler/host/bridge.py`, also inside Flatpak (research R13, R19; used by the hidden `ask` and `notify` commands)
- [x] T089 [US5] Add `ctx.run_host` to the run context in `src/bazzite_scheduler/engine/runner.py` (pass `stop` and deadline, log lines of FR-067 with redaction, map bridge errors to action failures and run reasons as in T080)
- [x] T090 [US5] Implement the Run Test Command definition `test.run-command` in `src/bazzite_scheduler/actions/testing.py` (accepts `text`, provides `text`, settings Program (text) and Arguments (text list), `runs_on_host` true, program gets the Arguments then each input item as one argument, each output line becomes a text item, a non-zero exit fails with the last 2,000 characters of stderr) and add it to `TEST_DEFINITIONS`
- [x] T091 [US5] Add the host-unreachable and program-not-found messages of contracts/cli.md "Messages" to `src/bazzite_scheduler/cli/main.py` failure output
- [x] T092 [US5] [Bazzite] Rebuild and reinstall the Flatpak (same command as T056) and define `BS` and `STORE` as in quickstart B2
- [x] T093 [US5] [Bazzite] Run quickstart B3 rows 1 to 3 on the installed Flatpak with the fixtures of T083: hostile arguments print exactly, the passed env value is exact, `printenv FLATPAK_ID` fails with status 1 (host environment, FR-064)
- [x] T094 [US5] [Bazzite] Run quickstart B3 rows 4 to 6: missing program exit 1 with "was not found on the host system", `--no-talk-name=org.freedesktop.Flatpak` run exits 1 with "cannot reach the host system" and nothing ran in the sandbox, `big-output.json` exits 1 with "more than 16 MiB"

**Checkpoint**: host commands are proven in tests outside Flatpak and, after the Bazzite tasks, inside the real sandbox

---

## Phase 7: User Story 4 - Control a run: stop, timeout, step, and pause (Priority: P2)

**Goal**: every run can be stopped, times out by itself, and can pause and step between actions; one run per workflow at a time; stop works across processes.

**Independent Test**: Use Run Test Command running `sleep 600`, stop the run from the command line and through the runner's control functions, and check the result, timing, and that no host process is left (spec US4).

### Tests for User Story 4

- [x] T095 [P] [US4] Unit tests in `tests/unit/test_active.py` for the active-run registry: `flock` on `<workflow-id>.lock` held for a run with `{"run_id", "started"}` written into it, a second take fails, the kernel releases the lock when the holder process dies (subprocess test), `<workflow-id>.stop` holds a run id and a stop for another run id is ignored, `active_run` tests with a short shared lock and releases it, folder 0700 and files 0600 (FR-069, research R10; `data-model.md` Active-run registry)
- [x] T096 [P] [US4] Unit tests in `tests/unit/test_runner_control.py` using throwaway actions: stop ends the run `stopped` within 10 s and sets the action's stop event, an action that ignores the stop is abandoned and the run is still `stopped` after 10 s, timeout ends `failed` reason `timed_out` and the stop event is set, pause takes effect only between actions, step runs exactly one action and emits `Resumed`, `ActionStarted`, `ActionFinished`, `Paused` in that order, resume runs the rest, paused time does not count toward the timeout, stop while paused marks the remaining actions `not_run`, `start_paused` pauses before the first action (FR-036 to FR-038, SC-002)
- [x] T097 [P] [US4] Unit tests in `tests/unit/test_run_interrupted.py` for crash recovery: an unfinished record whose run id does not hold the lock reads as `failed` reason `interrupted` from `RunRecordStore.list`, and the next run of that workflow finalizes it on disk after taking the lock (FR-043, research R11)
- [x] T098 [P] [US4] Unit tests in `tests/unit/test_launch_lock.py` for `start_run` with the lock: a second start while a run is active ends `skipped` reason `already_running` with exit code 7 and runs nothing, the 0.5 s retry loop (50 ms steps) so a short `active_run` probe never causes a refusal, `stop_run` returns `STOPPED`, `NOT_RUNNING`, or `STILL_RUNNING` and `active_run` returns the run id (FR-069, FR-071, research R10)
- [x] T099 [P] [US4] Integration tests in `tests/integration/test_cli_control.py` with `sleep 600` through Run Test Command: Ctrl-C and `SIGTERM` end the run with exit code 4 within 10 s and no leftover process, a 2-second timeout exits 5 with record `failed` `timed_out`, a second `run` while one is active exits 7 with a `skipped` record, `stop <id>` prints `Stopped the run of "<name>".` or `"<name>" is not running.` and exits 0, unknown id exits 3, `stop --json` shape (FR-071; contracts/cli.md `stop`)
- [x] T100 [P] [US4] Create fixtures `tests/fixtures/workflows/v1/sleep-600.json`, `sleep-tree.json` (program `sh -c 'trap "" TERM; sleep 600 & sleep 600'`), and `timeout-2s.json` (`timeout_seconds` 2)

### Implementation for User Story 4

- [x] T101 [US4] Implement `src/bazzite_scheduler/storage/active.py`: lock file with `fcntl.flock(LOCK_EX | LOCK_NB)` for the whole run, `active_run` shared-lock probe, stop request file with the run id, blocking wait for the lock up to 15 s, and the research R10 `ponytail:` comment about 250 ms polling
- [x] T102 [US4] Add supervision to `Runner.run` in `src/bazzite_scheduler/engine/runner.py`: each action in its own daemon thread, the runner thread wakes every 100 ms to check the stop event, the stop file (every 250 ms, run id must match), and the deadline, sets the stop event on stop or timeout, waits up to 10 s then abandons the action, records `stopped` or `failed` `timed_out`, plus the research R12 `ponytail:` comment about abandoned threads (FR-036, FR-037)
- [x] T103 [US4] Implement `RunControl` in `src/bazzite_scheduler/engine/runner.py` (`pause`, `step`, `resume`, `stop`, `state` property with `checking`, `running`, `paused`, `waiting_for_answer`, `stopping`, `finished`; thread-safe; `answer_show_when_run` is added in Phase 10)
- [x] T104 [US4] Add pause, step, resume, and `start_paused` handling between actions to `Runner.run` in `src/bazzite_scheduler/engine/runner.py` with the `Paused` and `Resumed` events and a deadline moved forward by every paused interval (FR-037, FR-038)
- [x] T105 [US4] Add the lock to `start_run` in `src/bazzite_scheduler/engine/launch.py`: take the lock after creating the record with a 0.5 s retry, finish the record `skipped` reason `already_running` with exit code 7 when held, finalize earlier unfinished records of the workflow as `failed` `interrupted` after the lock is held, release the lock at the end; add `stop_run`, `active_run`, and `StopResult` (FR-043, FR-069, FR-071)
- [x] T106 [US4] Make `RunRecordStore.list` in `src/bazzite_scheduler/storage/runs.py` show an unfinished record as `failed` reason `interrupted` when its run id is not the one in the held lock (research R11)
- [x] T107 [US4] Install `SIGINT`, `SIGTERM`, and `SIGHUP` handlers in the `run` subcommand of `src/bazzite_scheduler/cli/main.py` that call `control.stop()`, and map results to exit codes 4 (stopped), 5 (timed out), 7 (already running) with the one-line messages of contracts/cli.md (FR-053, research R12)
- [x] T108 [US4] Add the `stop <workflow-id> [--json]` subcommand to `src/bazzite_scheduler/cli/main.py` using `stop_run` (exit 0 for stopped or not running, 3 not found, 1 not stopped in 15 s; FR-071)
- [x] T109 [US4] [Bazzite] Run quickstart B4 on the installed Flatpak: second sandbox instance exits 7 (confirms `$XDG_RUNTIME_DIR/app/<app-id>` is shared, research R10 **[verify]**), `stop` exits 0 and the run exits 4 within 10 s, `pgrep -af "sleep 600"` finds nothing, the 2-second timeout exits 5 within about 7 s (SC-002)

**Checkpoint**: runs end predictably and nothing is left behind; stop works across sandbox instances on Bazzite

---

## Phase 8: User Story 6 - Keep workflows safe across app updates (Priority: P2)

**Goal**: workflow files are strictly validated, migrated step by step in memory, backed up before the first migrated save, and never overwritten when broken or newer.

**Independent Test**: Load fixture files for every schema version, a broken file, and a file from a newer version, and check results and files on disk (spec US6).

### Tests for User Story 6

- [x] T110 [P] [US6] Unit tests in `tests/unit/test_workflow_store_load.py` for refusal rules: not valid JSON (message with line and column), unknown field, wrong type, bad `Workflow.id`, `Workflow.name` length, `Workflow.timeout_seconds` range, newer `schema_version` ("made by a newer version", `Workflow.schema_version`), every refused file is byte-identical afterwards, and an unknown action id loads and reports `unknown_action` (FR-004, FR-007, FR-009; `data-model.md` `Workflow.id`, `Workflow.name`, `Workflow.timeout_seconds`, `Workflow.schema_version`)
- [x] T111 [P] [US6] Unit tests in `tests/unit/test_migrations.py` with a test-only step registered by the test (version 1 to a fake version 2 under a temporary schema folder): older file migrates in memory with no lost actions, settings, or variables and the file on disk is unchanged, the first save keeps `<id>.json.v<n>.bak` once and writes the current version, steps run in order, the shipped `CURRENT_VERSION` is 1 and `STEPS` is empty (FR-005, FR-006, research R8)
- [x] T112 [P] [US6] Unit tests in `tests/unit/test_workflow_store_atomic_save.py` that inject a failure at each stage of `save` (before write, after write, before replace) and check the file is always the complete old or the complete new version (FR-008, spec US6 scenario 6)
- [x] T113 [P] [US6] Unit test in `tests/unit/test_schema_files.py` that `src/bazzite_scheduler/storage/schemas/*.schema.json` are byte-identical to `specs/001-workflow-core/contracts/*.schema.json` and that every fixture under `tests/fixtures/workflows/v1/` validates (SC-003)
- [x] T114 [P] [US6] Integration tests in `tests/integration/test_cli_files.py` for quickstart A5: invalid fixtures run by path exit 3 with the message of contracts/cli.md and the file unchanged (hash before and after), `unknown-action.json` appears in `list` and `run` exits 3 with `unknown_action`, a stored but unloadable file run by id exits 3 and still writes a `failed` `cannot_load` record (spec edge case 12)
- [x] T115 [P] [US6] Create fixtures `tests/fixtures/workflows/invalid/{not-json,unknown-field,newer-version,bad-id}.json` and `tests/fixtures/workflows/v1/unknown-action.json`

### Implementation for User Story 6

- [x] T116 [US6] Implement `src/bazzite_scheduler/storage/migrations.py` with `CURRENT_VERSION = 1`, `STEPS: dict[int, Callable[[dict], dict]] = {}`, and a schema folder lookup that tests can override (research R8)
- [x] T117 [US6] Extend `WorkflowStore.load` in `src/bazzite_scheduler/storage/workflows.py`: validate against the schema of the file's own version, apply `STEPS` in order, validate against the current schema, refuse a newer version, produce the one-line messages of contracts/cli.md (`This workflow file is not valid: <path>: <problem>.`, newer version), never write a refused file, record `loaded_from_version` (FR-004, FR-005, FR-007)
- [x] T118 [US6] Make the first `WorkflowStore.save` after a migration copy the old file to `<id>.json.v<n>.bak` if absent before replacing it, in `src/bazzite_scheduler/storage/workflows.py` (FR-006)

**Checkpoint**: file handling is safe; every fixture validates and every refusal leaves files untouched

---

## Phase 9: User Story 7 - Import a workflow without running it (Priority: P3)

**Goal**: import stores an untrusted copy, nothing runs, a review summary lists what the workflow touches, and a confirmed review is needed before the first run.

**Independent Test**: Import a fixture with a host action, run it with and without a terminal, and check that nothing ran before confirmation (spec US7).

### Tests for User Story 7

- [x] T119 [P] [US7] Unit tests in `tests/unit/test_workflow_import_export.py`: `import_bytes` validates, stores untrusted with `trigger.enabled` false, gives a new id when the id exists, runs nothing and creates no trigger (SC-006); `export_bytes` leaves secret variable values and secret Text setting values empty; `raw_bytes` returns the file as is (FR-054, FR-058; `data-model.md` `Workflow.trust`, `Variable.value`, `Variable.secret`)
- [x] T120 [P] [US7] Unit tests in `tests/unit/test_workflow_update_fields.py`: `update_fields` re-reads the file, changes only `trust`, `trigger.enabled`, and `modified`, writes atomically, returns the new `modified`, and `set_trust` equals `update_fields(trust=TRUSTED)` (research R21)
- [x] T121 [P] [US7] Unit tests in `tests/unit/test_review.py` for `review_summary`: entries in run order, host actions, Script and Command text, File, Folder, Path list, App, Workflow values, declared touches with operation (`delete_permanently` flagged, the `when` rule switching the operation), `input_touch`, needs-person or Show-when-run marking, secret values `[hidden]`, `file_rules` not listed, the trigger line from `types[type].review_line` and the Manual line "Runs when you press Run or from the command line." (FR-055, FR-072, `data-model.md` "Review summary")
- [x] T122 [P] [US7] Unit tests in `tests/unit/test_launch_trust.py`: untrusted workflow with no `confirm_review` ends `failed` reason `needs_review` exit 6 and nothing runs, a confirming callback marks a stored workflow trusted through `update_fields` and runs, a declining callback exits 6, a workflow file outside the store is untrusted for that run and confirming does not store it, trusted workflows skip the review (FR-056, FR-057, FR-059)
- [x] T123 [P] [US7] Integration tests in `tests/integration/test_cli_review.py` (using `pty` for the terminal cases): `--no-interaction` exits 6 with the review message and a `needs_review` record, stdin that is not a terminal exits 6, terminal answer `n` prints the summary with the host action and exits 6, answer `y` runs and the stored file then holds `"trust": "trusted"`, `list` marks untrusted workflows (quickstart A6)
- [x] T124 [P] [US7] Create fixture `tests/fixtures/workflows/v1/untrusted-host.json` (trust `untrusted`, one `test.run-command` action)

### Implementation for User Story 7

- [x] T125 [US7] Add `WorkflowStore.update_fields` and `set_trust` to `src/bazzite_scheduler/storage/workflows.py` (research R21)
- [x] T126 [US7] Add `WorkflowStore.import_bytes` and `raw_bytes` to `src/bazzite_scheduler/storage/workflows.py` (FR-054)
- [x] T127 [US7] Add `WorkflowStore.export_bytes` to `src/bazzite_scheduler/storage/workflows.py`, blanking secret variables and secret Text settings; the contract signature `export_bytes(id)` has no registry, but secret Text settings are known only from definitions, so add a `registry` parameter and record the signature change in `contracts/storage.md` once the owner agrees (gap, FR-058)
- [x] T128 [US7] Implement `src/bazzite_scheduler/engine/review.py` with `ReviewSummary` and `review_summary(workflow, registry, types={})` (FR-055, FR-072)
- [x] T129 [US7] Add the trust step to `start_run` in `src/bazzite_scheduler/engine/launch.py` after the check and before the lock (`confirm_review` parameter, `needs_review` record, `set_trust` only for stored workflows; FR-056, FR-057)
- [x] T130 [US7] Add `--no-interaction` and the terminal review prompt to the `run` subcommand in `src/bazzite_scheduler/cli/main.py` (summary on stderr then `Run this workflow? [y/N] `, only when stdin and stderr are terminals, otherwise exit 6 with the message of contracts/cli.md; FR-050, FR-056)

**Checkpoint**: nothing runs before a confirmed review; import creates no trigger

---

## Phase 10: User Story 8 - Add an action by writing only its definition, plus plug-in points for 002 to 006 (Priority: P3)

**Goal**: a new action needs only its definition; the contract additions of research R19 to R26 exist so 002 to 006 plug in without changing this feature.

**Scope note**: the spec has no user story for the trigger hooks, `sync_all`, owned files, and hidden commands, so they are tracked here as the integration point of US8 (see Notes, gap 3).

**Independent Test**: Register a throwaway definition in a test, check its registry entry, run a workflow with it, and check its settings are validated from the schema (spec US8, SC-009).

### Tests for User Story 8

- [x] T131 [P] [US8] Unit tests in `tests/unit/test_settings_upgrades.py`: registry load fails when `upgrades` lacks a step for a version from 1 to `version - 1`, `open_workflow` applies the steps in order and sets `Action.definition_version` in memory only (the file changes at the next save), nothing the user set is lost, `definition_version` above the definition gives `action_too_new` (FR-018; `data-model.md` `Action.definition_version`)
- [x] T132 [P] [US8] Unit tests in `tests/unit/test_contract_extras.py` for the 002 additions: `shown_when` fields are neither required nor checked while hidden, `needs_person_when` and `needs_person` are exclusive and both add `if_nobody_can_answer`, `ActionDefinition.check` problems become `action_problem` issues (blocking unless `blocks_run` is false), `Touch.when` and `input_touch` reach the review (research R25)
- [x] T133 [P] [US8] Unit tests in `tests/unit/test_runner_person.py`: `can_ask` is false with `no_interaction`, with no answerer, or with no desktop session and true otherwise (`desktop_available` from `WAYLAND_DISPLAY` plus an existing socket, or `DISPLAY`; research R14), `fail` with nobody to answer fails the run reason `nobody_can_answer` without calling `run` (exit 1, message "Action <n> \"<name>\" needs someone to answer, but nobody can."), `use_default` calls `run` with `ctx.can_ask` false, `ctx.ask` goes through the answerer, Show when run pauses before the action and emits `ShowWhenRun`, `ShowAnswer.continue_with(settings)` applies to this run only, Cancel ends the run `stopped`, with nobody to answer `use_default` runs with saved settings and `fail` fails, time waiting for the answer does not count toward the timeout (FR-017, FR-039, FR-074, spec US8 scenarios 3 and 4)
- [x] T134 [P] [US8] Unit tests in `tests/unit/test_runner_repeat_stop.py`: `RepeatRun(items)` logs `Pass <n>`, restarts at the first action with `pass_number + 1`, keeps only the last pass in the record's `actions`, keeps every pass in the log inside `log_group`, does not repeat `RunStarted`, the timeout covers all passes; `StopRun("<message>")` ends the run `stopped` with that message (contracts/action-definition.md "Result rules")
- [x] T135 [P] [US8] Unit tests in `tests/unit/test_runner_nested.py` for `ctx.run_workflow`: runs another stored workflow in the same runner with the same control, stop, and deadline, a cycle, a depth over 5, a missing target, or an untrusted target raises `ActionError`, child log lines sit inside `log_group("<child name>")` under the parent action, the child gets no record and no lock; `ctx.mark_secret` redacts a run-time value from then on
- [x] T136 [P] [US8] Unit tests in `tests/unit/test_launch_hooks.py` for each `StartDecision` (`RUN`, `WAIT_AND_RUN` with a blocking lock bounded by timeout plus 15 s, `RunWith(items)`, `Skip` exit 7 for `already_running` else 0, `Fail` exit 1 with its reason, `Quiet` no record and `quiet_message`), the order load, check with `types`, trust, `before_start`, record, lock, interrupted cleanup, run, `on_event` called after the caller's observers, `after_run` called for every outcome except `Quiet` and its result in `RunOutcome.again`, a raising hook treated as `RUN` or `False` and logged as a run-level error (research R20)
- [x] T137 [P] [US8] Unit tests in `tests/unit/test_triggers_registry.py`: `TRIGGER_HOOKS` and `TYPE_RULES` start empty, `sync_all(workflows, only=None)` calls nothing and returns an empty list, a registered family `sync` is called with `only` and its `SyncProblem` entries are joined, `SyncReport(changes, problems)` and `SyncProblem(workflow_id, target, message)` shapes, `check()` adds the issues of `TYPE_RULES[type].check` and `review_line` reaches the review summary (research R20)
- [x] T138 [P] [US8] Unit tests in `tests/unit/test_owned_files.py`: `marker_line(id)` is exactly `# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file.`, `owner_of` returns the id for a regular file with the marker on line 1 or on line 2 after a `#!` line, returns `None` for a symbolic link (checked with `os.lstat`), a file with no marker, a bad UUID, a name whose id differs from the marker id, and reads at most 64 KiB (research R24)
- [x] T139 [P] [US8] Unit tests in `tests/unit/test_notifications.py` for the `Notification` type (`id`, `title`, `body`, optional `default_action`, optional `buttons` of `label`, `action` in `app.show-run` or `app.stop-run`, `target`) and `command(notification)` returning a `HostCommand` with `in_app=True`, program `sys.executable`, args `-m bazzite_scheduler notify`, and the JSON on stdin (research R19, R22)
- [x] T140 [P] [US8] Integration tests in `tests/integration/test_cli_hidden.py` for the hidden commands and trigger wiring: `ask` and `notify` are absent from `--help`, bad JSON on stdin exits 2, a build without `ui` exits 3 with a one-line reason, `--trigger` accepts only the seven names of FR-073 (exit 2 otherwise) and the name is recorded, a hook `Quiet` prints `bazzite-scheduler: <message>` to stderr with no record and exit 0, `again` repeats `start_run` with the same hooks object and exits with the last round's code, and trust confirmation from the command line calls `sync_all` for that workflow (R26)
- [x] T141 [P] [US8] Unit test in `tests/unit/test_new_action_only_definition.py` that a throwaway definition registered by the test alone is listed with name, category, description sections, kinds, and settings schema, validated from its schema, and used in a workflow run with no change to the runner, file format, or CLI (spec US8 scenario 1, SC-009)

### Implementation for User Story 8

- [x] T142 [US8] Apply settings upgrades in `open_workflow` in `src/bazzite_scheduler/engine/launch.py`, add the registry check that `upgrades` covers every version below `version` in `src/bazzite_scheduler/engine/registry.py`, and emit `action_too_new` in `check()` (FR-018)
- [x] T143 [US8] Add `shown_when` handling and the `ActionDefinition.check` call (`action_problem`, blocking unless `Problem.blocks_run` is false) to `check()` in `src/bazzite_scheduler/engine/checks.py` (research R25)
- [x] T144 [US8] Create `src/bazzite_scheduler/engine/questions.py` with the `Answerer` Protocol (`ask(question, *, stop, deadline) -> Answer`) and minimal placeholder `Question` and `Answer` dataclasses that 002 completes (gap: the shape of `Question` and `Answer` is defined by 002, but the contract and `ctx.ask` need the names now) (done early in Phase 2: the contract names the types)
- [x] T145 [US8] Implement the `can_ask` decision and `desktop_available` in `src/bazzite_scheduler/engine/runner.py` (research R14, FR-039) and `ctx.ask` and `ctx.desktop_available` on the run context
- [x] T146 [US8] Add the "If nobody can answer" pre-check to `Runner.run` in `src/bazzite_scheduler/engine/runner.py` for `needs_person` and `needs_person_when` actions (fail with `nobody_can_answer` or run with `can_ask` false; FR-017)
- [x] T147 [US8] Implement Show when run in `Runner.run` and `RunControl.answer_show_when_run` in `src/bazzite_scheduler/engine/runner.py` (`ShowWhenRun` event with settings and field schema, `ShowAnswer.continue_with` and `cancel`, values for this run only, waiting time excluded from the timeout, `waiting_for_answer` state; FR-074)
- [x] T148 [US8] Implement `RepeatRun` and `StopRun` handling in `Runner.run` in `src/bazzite_scheduler/engine/runner.py` (contracts/action-definition.md "Result rules")
- [x] T149 [US8] Implement `ctx.run_workflow` and `ctx.mark_secret` in `src/bazzite_scheduler/engine/runner.py` (cycle and depth over 5 checks before starting, untrusted or missing target is an `ActionError`, shared control and deadline, no record and no lock for the child)
- [x] T150 [US8] Create `src/bazzite_scheduler/engine/hooks.py` with the `TriggerHooks` Protocol, `StartDecision` variants `RUN`, `WAIT_AND_RUN`, `RunWith`, `Skip`, `Fail`, `Quiet`, and `TypeRules` (research R20)
- [x] T151 [US8] Add the `hooks` and `types` parameters to `start_run` in `src/bazzite_scheduler/engine/launch.py`: pass `types` to `check()`, call `before_start` after the trust step, act on each `StartDecision` as in the table of contracts/runner-events.md, `WAIT_AND_RUN` blocking lock, `on_event` after other observers, `after_run` to `RunOutcome.again` (research R20)
- [x] T152 [US8] Create `src/bazzite_scheduler/triggers/__init__.py` with empty `TRIGGER_HOOKS` and `TYPE_RULES`, `SyncReport`, `SyncProblem`, and `sync_all(workflows, only=None)` that calls each registered family sync in turn and joins problems (research R20; 004 to 006 fill it)
- [x] T153 [US8] Make `check()` in `src/bazzite_scheduler/engine/checks.py` and `review_summary()` in `src/bazzite_scheduler/engine/review.py` use `types[type].check` and `types[type].review_line`, with the Manual trigger line "Runs when you press Run or from the command line." supplied by this feature
- [x] T154 [P] [US8] Implement `src/bazzite_scheduler/storage/owned_files.py` with `marker_line(workflow_id)` and `owner_of(path)` per research R24 and contracts/storage.md
- [x] T155 [P] [US8] Implement `src/bazzite_scheduler/engine/notifications.py` with the `Notification` type and `command(notification) -> HostCommand` (research R22; the sender `ui/notifications.py` belongs to 003)
- [x] T156 [US8] Add `--trigger NAME` to the `run` subcommand in `src/bazzite_scheduler/cli/main.py`: validate against FR-073, look up `triggers.TRIGGER_HOOKS.get(trigger)` (a factory called once per process) and pass `triggers.TYPE_RULES`, print a `Quiet` message, repeat `start_run` while `RunOutcome.again`, hand the three desktop trigger names to a lazy `ui.desktop_run.run_from_desktop` import (the module is 006's; when it is missing exit 3 with a one-line reason, see Notes gap 5), exit with the last round's code (FR-047, research R20)
- [x] T157 [US8] Add the hidden `ask` stub to `src/bazzite_scheduler/cli/main.py`: not listed in `--help`, reads one JSON object from stdin (exit 2 when bad), lazily imports `bazzite_scheduler.ui.ask` (002) and exits 3 with a one-line reason when the module is missing; 002 completes it (research R19, contracts/cli.md "Hidden commands")
- [x] T158 [US8] Add the hidden `notify` stub to `src/bazzite_scheduler/cli/main.py` with the same shape, validating the Notification JSON of T139, lazily importing `bazzite_scheduler.ui.notifications` (003) and exiting 3 with a one-line reason when missing (research R22)
- [x] T159 [US8] Call `triggers.sync_all(workflows, only=<id>)` after a command-line trust confirmation in `src/bazzite_scheduler/cli/main.py` so entries appear at once (research R26)
- [x] T160 [US8] [Bazzite] Run quickstart B5: `systemd-run --user --wait --collect flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run <emit-id> --trigger Schedule`, check the record has trigger `Schedule`, and record whether `WAYLAND_DISPLAY` and `DISPLAY` exist in `systemctl --user show-environment` in `specs/001-workflow-core/research.md` R14 (the KDE image check stays open until a KDE machine is available)

**Checkpoint**: every contract addition of R19 to R26 exists and is tested; a definition alone adds an action

---

## Phase 11: Polish & Cross-Cutting Concerns

**Purpose**: Whole-feature validation, the Bazzite "run" level, and reporting

- [x] T161 Run the four local gate commands over the whole repository and fix every error (`uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`; constitution quality gates)
- [x] T162 Walk quickstart Part A (A1 to A6) on macOS with a temporary `XDG_DATA_HOME` and `XDG_STATE_HOME` and fix every deviation from the expected output
- [x] T163 Confirm the whole suite passes on a machine with no display and no `gi` installed (SC-007), by running `uv run pytest` with `DISPLAY` and `WAYLAND_DISPLAY` unset
- [x] T164 Search the source with `grep -rn "ponytail:" src/` and confirm the shortcuts of research R9, R10, R12, and R13 each carry the comment in the required form
- [x] T165 Review `src/bazzite_scheduler/host/bridge.py`, `storage/atomic.py`, `storage/active.py`, `engine/redact.py`, and `storage/owned_files.py` with the vendored `.agents/skills/security-audit/` skill in guidance mode (AGENTS.md "Security review"), and summarize confirmed findings for the pull request
- [x] T166 [Bazzite] Run `uv run pytest` inside the Bazzite distrobox (quickstart B1) and confirm all tests pass, including the host bridge tests on the direct path (run on the Bazzite host with uv Python 3.14, not in a distrobox: 955 passed)
- [x] T167 [Bazzite] Run quickstart B6 `time $BS run <twenty-emit-id> >/dev/null` and confirm wall time under 2 seconds (SC-008)
- [x] T168 Ask the owner to confirm or reject the provisional approval of the shipped, hidden test actions (plan Complexity Tracking, research R17) and, if rejected, remove the gate in `src/bazzite_scheduler/actions/__init__.py` and the module `src/bazzite_scheduler/actions/testing.py` once 002's Run Shell Script covers the same checks (owner approved, specs/analysis.md "Constitution deviations" item 1)
- [x] T169 Report the highest level reached per constitution: builds and tested after Part A and the gates, run only after every Bazzite task passes, naming every research **[verify]** item that failed (`pip` in the Sdk, shared runtime folder, `WAYLAND_DISPLAY` in systemd runs) (level reached: run. Every Bazzite task passed on 2026-12-08; R10 [verify] confirmed (runtime folder shared); KDE and Gaming Mode parts of R14 stay [verify]; results in specs/002-action-library/manual-checks.md)
- [x] T170 After the merge, set the `**Status**:` line of `specs/001-workflow-core/spec.md` to `Implemented` (AGENTS.md "Spec status") (set after the 2026-12-08 Bazzite checks; the code was merged in PR #10)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: depends on Setup and blocks every user story
- **US1 (Phase 3)** depends on Foundational; it is the MVP
- **US2 (Phase 4)** and **US3 (Phase 5)** depend on US1 (they extend `runner.py`, `checks.py`, `launch.py`, and `cli/main.py`, so their implementation tasks are sequential after US1; their test tasks run in parallel)
- **US5 (Phase 6)** depends on US1 and US3 (redaction and secrets); it runs before US4 because the stop and timeout tests need a real long-running program
- **US4 (Phase 7)** depends on US1 and US5
- **US6 (Phase 8)** depends on Foundational and US1 (store and launch); it is otherwise independent of US2 to US5
- **US7 (Phase 9)** depends on US1 and US6 (import validates through the store)
- **US8 (Phase 10)** depends on US1 to US7 for its runner, launch, and CLI edits; T154, T155, and their tests only depend on Foundational
- **Polish (Phase 11)** depends on every story

### Within Each Story

- Test tasks first and seen failing, then models, then runner and engine, then CLI wiring, then Bazzite checks
- Tasks that edit the same file (`runner.py`, `checks.py`, `launch.py`, `workflows.py`, `cli/main.py`, `bridge.py`) are never marked [P] against each other
- The [Bazzite] tasks need the earlier code built into the Flatpak; run them at the story checkpoint, in the listed order

### Parallel Opportunities

- Setup: T006, T007, T009, T010, T011, T014 touch different files
- Foundational: all `f_t_*` test files, then T026, T027, T028, T035, T036
- Every test task of one story touches its own file and runs in parallel
- Phase 8 (US6) can run beside Phase 5 to Phase 7 when two people work, because it edits only `storage/`

### Parallel Example: User Story 1 tests

```text
Task: "Unit tests for setting-level issues in tests/unit/test_checks.py"
Task: "Unit tests for the sequential runner in tests/unit/test_runner.py"
Task: "Unit tests for start_run in tests/unit/test_launch.py"
Task: "Unit tests for the printers in tests/unit/test_cli_output.py"
Task: "Integration tests for run and list in tests/integration/test_cli_run_list.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Complete Phase 1 and Phase 2
2. Complete Phase 3 (User Story 1)
3. Stop and validate: quickstart A2 on macOS and the Flatpak build on Bazzite (T056)
4. Level reached: builds and tested; run only for the packaging

### Incremental Delivery

1. Add US2 then US3: typed items and variables (the engine is useful for text workflows)
2. Add US5 then US4: host commands and run control (the engine is safe to run unattended)
3. Add US6 and US7: file safety and untrusted import
4. Add US8: contract additions that unblock 002 to 006
5. Polish, then the Bazzite "run" level checks

---

## Notes

- Tests before implementation in every story; a test that passes before its implementation exists is a wrong test
- A task that changes a format or a contract also changes the file in `specs/001-workflow-core/contracts/` and the shipped schema copy in the same change
- The hidden `ask` and `notify` commands and the `ui` package are completed by 002 and 003; this feature ships only the stubs and contracts named above
- No `ui` package, GTK import, or systemd unit generation is created by this feature

### Gaps found in spec and plan (for the owner)

1. `export_bytes(id)` in contracts/storage.md has no registry, but FR-058 needs the secret Text settings of the definitions (T127).
2. The plan does not say where `RunRecord`, `ActionLog`, `LogEntry`, the path expansion of File and Folder settings, and the run-context implementation live; tasks place them in `engine/model.py`, `engine/variables.py`, and `engine/runner.py`, which makes `runner.py` large (one job per file may call for a split, which needs the plan to name the new module).
3. The spec has no user story for the trigger hooks, `TYPE_RULES`, `sync_all`, owned files, notifications, and the hidden commands (research R19 to R26); they are tracked under US8.
4. `Question` and `Answer` are defined by 002 but the 001 contract and `ctx.ask` already use them; tasks add placeholders (T144).
5. contracts/cli.md hands desktop triggers to `ui.desktop_run` but does not say what a build without `ui` does; tasks choose exit 3 with a one-line reason.
6. The plan lists `engine/questions.py` and `engine/notifications.py` as "(002)" files, but R22 and R25 make their types part of the 001 contract.
7. Spec US1 scenario 4 and US3 scenarios 7 and 8 need the host bridge (US5), so their tests sit in Phase 6, and US5 is ordered before US4.
8. The two test actions ship in the package (spec says "not part of the shipped action library"); the deviation is approved only provisionally (T168).

## Phase 12: Convergence

- [x] T171 Reject a NUL byte in the program, an argument, or the working folder in `HostCommand.__post_init__` (`src/bazzite_scheduler/host/bridge.py`) and make `ctx.run_host` turn the `ValueError` into an `ActionError` with a plain message, with a test in `tests/unit/test_host_bridge.py` and `tests/unit/test_runner_host.py`, per FR-061 (partial)
