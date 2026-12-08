# Implementation Plan: Action Library

**Branch**: `002-action-library` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-action-library/spec.md`

## Summary

Add the 23 built-in actions of the MVP as `ActionDefinition` values in `src/bazzite_scheduler/actions/`, using 001's contract, registry, runner, and host bridge unchanged in shape. File, text, archive, and download actions run inside the app sandbox with the standard library (trash by the freedesktop trash spec, zip by `zipfile`, HTTPS by `http.client` with verified TLS). App actions run on the host through the bridge (`gtk-launch`, `systemctl --user`). Portal actions and the question dialog run small runtime programs inside the app through one new bridge flag (`gio open`, the hidden `bazzite-scheduler notify` and `bazzite-scheduler ask` commands), so no module outside `ui` imports `gi`. Loop and Run Workflow need three small runner additions in 001. Decisions and Bazzite probes: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.14 on `org.gnome.Platform//51` (001 R1).

**Primary Dependencies**: standard library only (`os`, `shutil`, `zipfile`, `http.client`, `ssl`, `mimetypes`, `json`, `threading`). PyGObject, GTK 4, and libadwaita from the runtime only in `ui/ask.py` and 001's shared `ui/notifications.py` (001 research R22). Runtime programs used inside the app: `gio`, `bash`, `sh`, `python3` (probed), and the app's own hidden commands. Host programs used through the bridge: `gtk-launch`, `systemctl`, `sh`, and the user's chosen shell (probed on Bazzite GNOME). No new third-party package.

**Storage**: none of its own. Writes user files where the workflow says, the home or top-folder trash (research A2), and hidden partial outputs that never outlive the action (research A3).

**Testing**: pytest unit tests per action and per edge case with temporary folders and a fake `RunContext`; the bridge, `http.client`, and the dialog process are mocked at the boundary (constitution, Relevant Tests); CLI integration tests run the US1, US2, US4, and US5 fixtures without a display. Host, portal, dialog, and sandbox behavior are checked on Bazzite ([quickstart.md](quickstart.md) part B).

**Target Platform**: Bazzite desktop mode, KDE Plasma and GNOME images, x86_64, as the 001 Flatpak.

**Project Type**: desktop app; this feature adds action definitions and one small dialog program.

**Performance Goals**: stop during copy, download, archive, script, or pause ends within 2 s with no partial output (SC-007); Pause reacts to Stop within 1 s; file copies within about 20 % of `cp` speed (1 MiB chunks).

**Constraints**: no `${name}` in script text; every host or in-app value is one `argv` entry or environment value; downloads `https://` only with verified TLS and https-only redirects; Read Text File at most 10 MB; Run Workflow depth at most 5; one Loop per workflow; no permanent deletion except Move to Trash with its switch on.

**Scale/Scope**: 23 definitions, 8 categories; inputs of up to tens of thousands of files per action; downloads of several GB.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Result before research: pass, with the open question of portal access without `gi`. Result after design: pass, with the deviations in Complexity Tracking.

| Principle | How this plan complies |
|-----------|------------------------|
| Governance, quality gates | Same gates as 001 (`pytest`, `ruff check`, `ruff format --check`, `mypy`). Host, portal, and dialog behavior reach "run" only through quickstart part B; reports say which sections passed. |
| Keep It Simple | Standard library first: trash, zip, HTTPS, MIME guess, copies. No new dependency. No plugin or strategy layer: one definition per action, grouped by category module. Shortcuts carry `ponytail:` comments (research A2, A3, A5, A11). |
| Clear Structure | Definitions in `actions/<category>.py`; shared file rules have one home each (`trash.py`, `clash.py`, `file_rules.py`); `Question`/`Answer` in `engine/questions.py`; the only GTK code in `ui/ask.py`; processes only through `host/bridge.py`. New behavior enters 001 through added contract fields, one exception pair, and context methods, not per-action branches in the runner (Changes needed in 001). |
| Low-Effort UX | One new window: the question dialog of Ask for Confirmation, Ask for Text, and Loop in Ask mode. Justified: these actions exist to ask a person, and scheduled runs have no editor window. Choices of 2 to 5 options are inline (`choice` fields); descriptions are plain language; the only confirmation is the person's own question. |
| Readable Code | Ruff and PEP 8; lookup tables for shell argv shapes, filter tests, and clash rules. |
| Relevant Tests | One test per normal case and per spec edge case for each action (SC-004); one library-completeness test (SC-005); restorable-trash test per deleting path (SC-002); hostile-value argv test for every host and in-app command (SC-003). No real network or accounts in tests. |
| Security Baseline | No secrets in the repo. Network: `https://` only, `ssl.create_default_context()`, redirects re-checked, hosts only from the user's workflow, generic `User-Agent`. Untrusted input validated: server file names reduced to a base name, URL schemes checked, Read Text File size capped, rules parsed strictly. Hidden answers marked secret before logging. Least privilege: only the spec's permissions. |
| Immutable System and Flatpak | Adds exactly the spec's `finish-args` (`--filesystem=home`, `--filesystem=/run/media`, `--filesystem=/var/mnt`, `--share=network`); no `--filesystem=host`, no `--device=all`. Host processes only through the bridge; in-app processes through the same bridge (research A1). |
| Runs When Closed | Every action works in headless runs; person-needing actions follow "If nobody can answer"; the dialog works from systemd-started runs when a desktop is reachable (probed `WAYLAND_DISPLAY` in the user manager). |
| Native and Familiar UI | Dialog uses libadwaita; Automator-style categories and descriptions; every definition renders from its schema (001 FR-015). |
| Safe Automation | Delete goes to the trash by default; Replace trashes first; no fallback to permanent deletion; scripts get values as arguments, stdin, or `BS_VAR_` only; every host call has the run deadline and stop; the review lists every touch of FR-024. |
| Open Local Data | No new stored format; the `file_rules` value is a readable string array inside the existing settings object, so the workflow `schema_version` does not change. |
| Testable Without a Desktop | `engine` and `actions` import no `gi`; all actions are unit tested without a display; `ui/ask.py` is the only display code and is checked on Bazzite. |
| Design Reference, Not Copy | Action names, descriptions, and texts are our own (spec), no Apple text or icons. |

## Project Structure

### Documentation (this feature)

```text
specs/002-action-library/
├── plan.md              # this file
├── research.md          # per-action technical decisions and Bazzite probes
├── data-model.md        # settings per action, shared value types
├── quickstart.md        # validation in the Bazzite distrobox and on the desktop
├── contracts/
│   └── actions.md       # every definition: id, category, kinds, flags, settings, touches, commands, errors
└── tasks.md             # made by speckit-tasks
```

### Source Code (repository root)

```text
src/bazzite_scheduler/
├── actions/
│   ├── __init__.py          # DEFINITIONS: 001's list plus the 23 below, in contract order
│   ├── files.py             # 1-8: get specified, folder contents, filter, copy, move, rename, trash, archive
│   ├── file_rules.py        # filter rule parsing and matching (pure)
│   ├── clash.py             # "If the name exists" rule and partial-output writes
│   ├── trash.py             # freedesktop trash spec (home and top-folder trash)
│   ├── text.py              # 9-10: new text file, read text file
│   ├── internet.py          # 11-12: open URL, download URLs
│   ├── apps.py              # 13-14: launch application, quit application
│   ├── shell.py             # 15: run shell script, available_shells(), sample_script()
│   ├── dialogs.py           # 16-18: display notification, ask for confirmation, ask for text
│   ├── flow.py              # 19-21: pause, loop, run workflow
│   └── variables.py         # 22-23: set and get value of variable
├── engine/
│   └── questions.py         # Question, Answer, DialogAnswerer (runs "ask" through the bridge, in app)
├── ui/
│   └── ask.py               # the question dialog program (only gi import of this feature)
└── cli/
    └── main.py              # + hidden "ask" subcommand (lazy import of ui.ask); run passes DialogAnswerer

io.github.dodotechhub.bazzitescheduler.yml   # + finish-args of research A15

tests/
├── unit/actions/            # one test module per action module; trash, clash, file_rules
├── integration/             # CLI runs of the 002 fixtures (US1, US2, US4, US5, stop)
└── fixtures/workflows/002/  # fixture workflows named in quickstart.md
```

**Structure Decision**: 001's layout unchanged. Actions are grouped one module per library category (one job per file: the actions of one category), with three shared modules for logic used by several actions. `ui/` is created here with one file because the dialog is part of the Ask actions' behavior; 003 adds the editor beside it. `engine/questions.py` holds the question types because 001's `Answerer` hook lives in the engine.

```mermaid
flowchart LR
    files[actions.files] --> clash[actions.clash] --> trash[actions.trash]
    files --> rules[actions.file_rules]
    text[actions.text] --> clash
    internet[actions.internet] --> clash
    internet -->|gio open, in app| bridge[host.bridge]
    apps[actions.apps] -->|gtk-launch, systemctl, host| bridge
    shell[actions.shell] -->|host or in app| bridge
    dialogs[actions.dialogs] -->|bazzite-scheduler notify, in app| bridge
    dialogs -->|ctx.ask| answerer[engine.questions.DialogAnswerer]
    flow[actions.flow] -->|ctx.ask, RepeatRun, ctx.run_workflow| runner[engine.runner]
    answerer -->|python -m bazzite_scheduler ask, in app| bridge
    bridge -.-> ask[ui.ask dialog process]
```

### Ask flow (headless or editor run)

```mermaid
sequenceDiagram
    participant A as Ask for Confirmation
    participant R as Runner
    participant D as DialogAnswerer
    participant B as host.bridge (in app)
    participant P as bazzite-scheduler ask
    A->>R: ctx.ask(Question)
    alt nobody can answer (R14)
        R-->>A: not called: "If nobody can answer" applied before run
    else
        R->>D: ask(question, stop, deadline)
        D->>B: run [python, -m, bazzite_scheduler, ask], stdin = Question JSON
        B->>P: start inside the sandbox
        P-->>B: Answer JSON, exit 0
        B-->>D: HostResult
        D-->>A: Answer
        alt proceed
            A-->>R: input items
        else cancel
            A-->>R: raise StopRun (result stopped)
        end
    end
```

## Changes needed in 001

002 does not edit 001's files. These additions are needed in 001's contracts and code before or with 002's implementation; none removes or redefines anything, and none changes the workflow file schema. Status after reconciliation (2026-12-04): every item is applied in 001; see the last column and 001 research R19 to R25.

| # | Change | 001 file(s) | Needed by | Status |
|---|--------|-------------|-----------|--------|
| C1 | `HostCommand.in_app: bool = False` and `ctx.run_host(..., in_app=False)`: run inside the app sandbox with the bridge's existing non-Flatpak path (same guarantees, errors, and logging; the log line says `Running in app:`). | `contracts/host-bridge.md`, `contracts/action-definition.md`, research R13 | Run Shell Script (Inside the app), Open URL, Display Notification, dialogs (research A1) | Applied in 001 (see contracts/host-bridge.md "In the app", research R13, R19) |
| C2 | `SettingField.shown_when: tuple[str, SettingValue] \| None = None`: the field is shown, required, and checked only when that setting has that value; the editor hides it otherwise. | `contracts/action-definition.md`, data-model, spec FR-015 | Rename, Create Archive, Launch, Loop, Ask for Confirmation | Applied in 001 (see contracts/action-definition.md SettingField) |
| C3 | New field type `file_rules`: value array of strings `"<property> <test> <value>"` (grammar in 002 data-model), not substituted, not listed in the review; 003 shows rows of three controls. | spec FR-016 table, `contracts/action-definition.md`, data-model FieldType | Filter Files | Applied in 001 (see contracts/action-definition.md field table, data-model FieldType) |
| C4 | `ActionDefinition.check: Callable[[CheckInput], Sequence[Problem]] \| None = None` with `CheckInput(settings, workflow, index)` and `Problem(message, blocks_run=True)`; the engine check turns each into issue code `action_problem` (blocking or not); the editor shows the message on the card. | `contracts/action-definition.md`, `contracts/runner-events.md` (Check API), data-model Issue | Loop count, Pause vs timeout, self Run Workflow, Steam App ID, script size, permanent-delete warning, own app in Quit, Ask for Text default | Applied in 001 (see contracts/action-definition.md `check`, data-model Issue `action_problem`, `blocks_run`) |
| C5 | `ActionDefinition.needs_person_when: tuple[str, SettingValue] \| None = None`: needs a person only when that setting has that value; the runner's "If nobody can answer" pre-check and the review summary use it. | `contracts/action-definition.md` | Loop in Ask mode | Applied in 001 (see contracts/action-definition.md `needs_person_when`) |
| C6 | Contract exceptions `StopRun(message)` (run result `stopped`) and `RepeatRun(items)` (runner restarts at the first action with these items, logs `Pass <n>`, keeps the last pass in `actions` of the record), plus `RunContext.pass_number: int` and `RunContext.run_input: ItemList`. | `contracts/action-definition.md`, `contracts/runner-events.md`, data-model Run | Ask Cancel (FR-014), Loop | Applied in 001 (see contracts/action-definition.md Result rules, runner-events.md order guarantees) |
| C7 | `RunContext.run_workflow(workflow_id, items) -> ItemList`: nested run in the same runner with the same control, stop, and deadline; checks the reachable workflows for cycles and depth over 5 before starting; refuses untrusted or missing targets; logs child lines under the parent index with `[<name> <n>] `; no child record or lock. | `contracts/action-definition.md`, `contracts/runner-events.md` | Run Workflow (research A13) | Applied in 001 (see contracts/action-definition.md "Nested runs") |
| C8 | `RunContext.workflow_name: str`, `RunContext.desktop_available: bool` (R14's session check alone), and `RunContext.mark_secret(value: str)` (adds a run-time value to the redactor). | `contracts/action-definition.md`, research R14 | Notification title, Open URL headless rule, Ask for Text Hide typing | Applied in 001 (see contracts/action-definition.md RunContext) |
| C9 | `Answerer.ask(question, *, stop: threading.Event, deadline: float \| None) -> Answer`, called on the action's thread (not the runner thread); `Question` and `Answer` live in `engine/questions.py` (002). The CLI `run` passes 002's `DialogAnswerer` instead of None, so `can_ask` can be true in headless runs with a desktop (R14 unchanged otherwise). Show when run in a run without the editor keeps following "If nobody can answer" even when `can_ask` is true (003 FR-053). | `contracts/runner-events.md`, `contracts/cli.md`, research R14 | Dialog actions (research A9) | Applied in 001 (see contracts/runner-events.md Answerer, cli.md run rules, research R14) |
| C10 | Hidden internal subcommand `bazzite-scheduler ask` (not in `--help`), contract in 002 `contracts/actions.md`. | `contracts/cli.md` | Dialog actions | Applied in 001 (see contracts/cli.md "Hidden commands"); 001 also adds the sibling `notify` command (research R22) |
| C11 | Wording: 001 research R3 says actions that use portals import PyGObject; with C1 no action imports `gi`, and the architecture rule "no `gi` outside `ui`" stands as written. | research R3 | none (consistency) | Applied in 001 (see research R3, R23) |

The hidden test actions of 001 (Complexity Tracking there) can be removed once Run Shell Script passes quickstart part B; that is the owner's choice, not part of this plan.

## Phase 0: Research

Done: [research.md](research.md). No open NEEDS CLARIFICATION. Items marked **[verify]** (CA paths inside the app, notifications without the desktop file, `gtk-launch` and app unit names on the KDE image, dialog focus) are checked by quickstart part B; KDE items need a KDE machine (the test machine runs the GNOME image).

## Phase 1: Design

- [data-model.md](data-model.md): settings of every action, name clash rule, filter rule grammar, Question and Answer, trash entry, partial output.
- [contracts/actions.md](contracts/actions.md): every definition, settings schema, touches, host and in-app commands, the `ask` command, error messages.
- [quickstart.md](quickstart.md): part A in the Bazzite distrobox, part B on the Bazzite desktop.

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|------------|--------------------------------------|
| `ui/` is created by 002 (one file) before the editor feature 003. Pending owner approval. | The Ask actions are part of this spec and need a window; scheduled runs have no editor. | A host `zenity`/`kdialog` is on only one image each (probed) and reads markup; GTK inside the CLI needs a main loop on the runner's thread. |
| Open URL, Display Notification, and the dialog start a runtime program inside the app instead of calling the portal over D-Bus directly. Pending owner approval. | Keeps `gi` out of `actions` and `engine` (constitution, Testable Without a Desktop) and reuses the bridge's stop, timeout, and output limits. | PyGObject `call_sync` adds `gi` to the action layer and needs mocks of `gi` without a display; `gdbus call` needs GVariant text encoding of user values. |
| Run Shell Script declares `runs_on_host = True` even in "Inside the app" mode. Pending owner approval. | 001's flag is static; listing it as a host action in the review is the safe side. | A `runs_on_host_when` field would add a contract field for a review line that only over-reports. |
| Quit Application finds apps only through their systemd `app-*` units. Pending owner approval. | It is the only per-app grouping of processes shared by GNOME, Plasma, GLib launches, and Flatpak. | Process names do not map to desktop IDs (Flatpak apps run as `flatpak`); the action's note states the limit. |
