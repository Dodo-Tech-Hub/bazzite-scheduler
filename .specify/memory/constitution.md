<!--
Sync Impact Report
- Version: template -> 1.0.0 (first ratification)
- Built from: Dodo Tech Hub templates v1.1.0, module base, plus a new project module "Bazzite Desktop Principles" (draft, candidate for the org templates).
- Modules left out: mobile, backend, api, web, cli (this is a local Linux desktop app with no server or public API).
- Added sections: Bazzite Desktop Principles (Immutable System and Flatpak, Runs When Closed, Native and Familiar UI, Safe Automation, Open Local Data, Testable Without a Desktop, Design Reference Not Copy).
- Templates checked: plan-template.md (Constitution Check reads this file at runtime, no edit needed), spec-template.md, tasks-template.md: no edits needed.
- Deferred: none.
-->
<!-- templates v1.0.0: speckit-constitution/base.md + project module bazzite (draft) -->
# Bazzite Scheduler Constitution

Bazzite Scheduler lets Bazzite users build, schedule, and run automation workflows without writing code, in a desktop app whose layout and concepts follow macOS Automator.

**Version**: 1.0.0 | **Ratified**: 2026-12-04 | **Last Amended**: 2026-12-04 | **Based on**: Dodo Tech Hub templates v1.1.0 (base, plus project module bazzite)

## Governance

- This constitution overrides other project practices. Runtime guidance for agents lives in `AGENTS.md`.
- When the rules of an agent tool or plugin conflict with this constitution, the constitution wins.
- Amendments are made through a pull request that updates this file, explains the change, and bumps the version.
- Versioning follows [Semantic Versioning](https://semver.org): MAJOR for removing or redefining a principle, MINOR for adding a principle or section or materially expanding guidance, PATCH for wording fixes.
- Every plan MUST include a Constitution Check that confirms compliance with every principle in this file. Any exception MUST be written in the plan with its reason and approved by the project owner.

## Development Workflow & Quality Gates

- Features follow the Spec Kit flow: specify, clarify (optional), plan, tasks, implement, converge.
- A change is ready to merge only when: all tests pass, the type checker and linter report no errors, and every security rule in this constitution is met.
- A report of finished work MUST state the highest level reached: builds (compiles, type check and lint pass), tested (automated tests pass), run (checked in a running app or environment), released. If a level cannot be checked in the current environment, the report MUST say so.

## Core Principles

### Keep It Simple (KISS, YAGNI)

- Build only what a spec asks for. Do not add code, options, or abstractions for a future that is not specified.
- Before writing code, check in this order and stop at the first step that works: (1) is it needed at all, (2) does code in the repo already do it, (3) does the language's standard library do it, (4) does the platform or framework do it, (5) does an installed dependency do it, (6) only then write the minimum new code.
- A deliberate shortcut with a known limit MUST carry a comment that names the limit and when to upgrade.

Rationale: every line of code must be read, tested, and maintained. The simplest design that meets the spec is the cheapest to change.

### Clear Structure (Separation of Concerns, Single Responsibility, DRY)

- **One home per thing**: code is grouped by responsibility. New code goes in the module that owns that responsibility. A new top-level module is allowed only when no existing one fits, and the plan MUST say why. Catch-all files (`utils`, `helpers`, `misc`) are not allowed.
- **One job per file**: each file and function has one clear purpose. Split it when it starts doing more than one job.
- **Business logic apart**: business logic MUST stay separate from UI, network, and storage code, so it can be reused and unit tested on its own.
- **Do not repeat yourself**: when the same logic is needed in two or more places, extract it into one shared module. Do not extract for a single use.
- **One way per job**: follow the patterns already in the codebase. A second way to do the same job (another state library, HTTP client, or styling approach) MUST NOT be added without a plan that justifies it and owner approval.
- **Open for extension**: a new capability SHOULD be a new function, component, or module plugged in at a clear integration point. Existing code MUST NOT grow flags or `if (newFeature)` branches to carry a capability that is not its job. Bug fixes may edit existing code directly.
- **Restructure instead of forcing it**: if a feature cannot fit without reshaping many modules, or needs new architecture, the plan MUST stop and propose a restructure to the owner. An approved restructure is its own change, done and tested before the feature work starts.

Rationale: features are added over time, often by AI agents. Clear homes and one pattern per job keep each change small and safe to review.

### Low-Effort UX

Applies to every project with a user interface.

- A user finishes each task with as few windows, dialogs, and clicks as possible ([Nielsen heuristic 8](https://www.nngroup.com/articles/ten-usability-heuristics/), Hick's law). Show the next step in place on the same screen before adding a new screen. Every new window or dialog MUST be justified in the plan.
- Option sets of 2 to 5 items use inline choices (segmented button, chips, or radio list). Larger sets use a dropdown menu, searchable when the list can grow.
- Action and category buttons show an icon with a short text label. Leave out the label only when the icon is universally understood (for example close, back, search).
- Confirmation dialogs appear only for destructive or irreversible actions.
- User-facing text uses plain language: short sentences, one idea per sentence, everyday words, no technical terms (for example "Sign in", not "Authenticate").

Rationale: every extra window, choice, and click is a chance to stop or make a mistake.

### Readable Code

- Follow the official style guide and formatter of the language (for example Kotlin coding conventions with ktlint, Prettier and ESLint for TypeScript, PEP 8 with Ruff for Python). Formatting is enforced by tools, not by review.
- Avoid nesting `if` statements more than two levels deep. Use guard clauses (early returns) or a lookup table when it fits the case.
- Names say what a thing is or does. Comments explain why, not what.

Rationale: code is read far more often than it is written.

### Relevant Tests

- Tests follow the test pyramid: many fast unit tests, fewer integration tests, few end-to-end tests.
- Business logic MUST have unit tests. User flows changed by a feature MUST have tests that check what the user sees and does.
- Every bug fix MUST start from the root cause: read the code involved, find the cause, check every caller of the code being changed, and make the smallest change that removes the cause. A patch that only hides the reported symptom MUST NOT be merged.
- Every bug fix MUST add a regression test that fails without the fix.
- Every test MUST check behavior that matters to the user or the business logic. Tests written only to raise coverage MUST NOT be added.
- Tests MUST NOT call real external services or use real accounts. Mock them at the boundary.

Rationale: tests are the proof that a feature works and stays working. Relevance matters more than a coverage number.

### Security Baseline

The module principles below name the security standard and level for each kind of project. These rules apply to every project.

- **No secrets in the repository**: never commit secrets, tokens, keys, or `.env` files with secrets. Commit only a `.env.example` with no real values.
- **Least privilege**: request only the permissions, scopes, and access a feature needs. The spec MUST list them.
- **Untrusted input**: treat every outside input (user input, API responses, files, links, messages from other apps) as untrusted. Validate its shape before use.
- **Logging**: never log secrets, tokens, passwords, or personal data (see the OWASP Logging Cheat Sheet).
- **Transport**: HTTPS (TLS) only. Every network host MUST be listed in the spec or plan of the feature that adds it. The app itself makes no network calls unless a user-built workflow contains an action that does.
- **Dependencies**: add a third-party package only if it is maintained and widely used. Commit the lockfile. The dependency audit MUST report no high or critical issues before a release.
- **Personal data**: collect the minimum, keep it for the shortest time, and let the user delete it. Comply with the data protection law of the countries where the users live.

Rationale: one leaked secret or over-broad permission can harm users, and it is far cheaper to prevent than to fix.

## Specification Style (Encouraged)

These are SHOULD guidelines, not gates. Every requirement MUST still be written in text; diagrams and tables add to the text and do not replace it.

- Use [Mermaid](https://mermaid.js.org) for diagrams, because GitHub renders it natively: `flowchart` for flows and screen maps, `sequenceDiagram` for interactions between actors, `stateDiagram-v2` for anything with states, `erDiagram` for entities and relations.
- Use a Markdown table for a mapping (one row per input) and a decision table for a rule that depends on more than one condition.
- Place each diagram next to the text it explains. Split a diagram when it becomes hard to read.
- No real data in specs: no real emails, tokens, or account IDs.

Rationale: a flow, a state machine, or a table shows the logic faster than paragraphs and exposes gaps early.

## Bazzite Desktop Principles

### Immutable System and Flatpak

- Bazzite is an immutable (rpm-ostree) Fedora Atomic system. The app MUST install and run per user as a Flatpak, with no root access, no package layering, and no writes outside the user's home directory.
- Every Flatpak sandbox permission (`finish-args`) MUST be listed in the spec of the feature that needs it, with the reason. Broad permissions (`--filesystem=host`, `--device=all`) MUST NOT be used.
- Access to the host (running commands, managing systemd user units) MUST go through one host bridge module that calls `flatpak-spawn --host`. No other module may start host processes.

Rationale: an immutable system only stays safe and updatable if apps do not modify it, and a narrow sandbox limits what a buggy or hostile workflow can reach.

### Runs When Closed

- Scheduled and event-triggered workflows MUST run when the app window is closed and after a reboot. They run as systemd user units (timers, path units) that call the app's headless runner. The GUI process MUST NOT hold timers itself.
- The app manages only the systemd units it created. Each unit name starts with the app's prefix, and deleting a workflow removes its units.
- Every run, manual or triggered, writes a run record (start, end, result, per-action log) that the user can read in the app.

Rationale: a scheduler that stops when its window closes is not a scheduler, and users must be able to see what ran while they were away.

### Native and Familiar UI

- The UI uses GTK 4 and libadwaita and follows the [GNOME Human Interface Guidelines](https://developer.gnome.org/hig/). It MUST work on the KDE Plasma and GNOME images of Bazzite, in light and dark styles, at a window size of 1280x800 (Steam Deck) and larger.
- The window layout follows the macOS Automator model: an action library with categories and search, a workflow of stacked action cards that pass data down, variables, and a run log. Where the Automator design does not suit Linux or the HIG, the plan says what changes and why.
- Accessibility follows [WCAG 2.2](https://www.w3.org/TR/WCAG22/) level AA where it applies to desktop apps: every control works with the keyboard alone, has an accessible name for screen readers (AT-SPI), and meets the contrast ratio. The UI respects the system text scale.

Rationale: users already know Automator's model, and native widgets give keyboard, screen reader, and theme support for free.

### Safe Automation

- A workflow file is untrusted input. Opening or importing a workflow MUST NOT run it or create its triggers. Before the first run of an imported workflow, the app shows the commands and paths it will touch.
- Actions that run commands MUST pass user values as arguments or environment variables, never by joining them into a shell command string. Every run has a timeout and can be stopped by the user.
- Actions that delete files MUST move them to the trash by default. Permanent deletion is an explicit option of the action.
- Run logs MUST NOT store values that the user marks as secret.

Rationale: the app runs code on the user's behalf, often unattended. Command injection, runaway runs, and silent data loss are the main ways it can cause harm.

### Open Local Data

- Workflows and run records are stored locally in [XDG Base Directory](https://specifications.freedesktop.org/basedir-spec/latest/) locations, in a documented, human-readable format with a schema version. A format change MUST ship with a migration from the previous version.
- The app sends no telemetry and needs no account.

Rationale: users own their automations, can back them up and read them, and must not lose them on an app update.

### Testable Without a Desktop

- The workflow engine (model, type matching, execution, storage, trigger generation) MUST NOT import GTK, so it is unit tested without a display.
- UI flows are tested headless where possible. A feature that touches the host (systemd, Flatpak, desktop integration) is not "run" until it is checked on the Bazzite test machine named in `AGENTS.md`.

Rationale: most logic can be proven fast on any machine; only the real system proves the host integration.

### Design Reference, Not Copy

- macOS Automator is a design reference only. Apple code, decompiled output, names, icons, artwork, and text MUST NOT be copied into this repository. Research notes describe behavior in our own words.

Rationale: we follow a good interaction model without taking anyone's intellectual property.
