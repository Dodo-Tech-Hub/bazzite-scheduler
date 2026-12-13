<!-- templates v1.0.0: agents.md/base.md + project module bazzite (draft) -->
# AGENTS.md

Instructions for every coding agent working in this repository (Claude Code, opencode, Codex, Gemini CLI, Cursor, Copilot, and others). Project rules live in `.specify/memory/constitution.md`; this file holds runtime guidance.

## Project

Bazzite Scheduler: a desktop app for [Bazzite](https://bazzite.gg) (Fedora Atomic) that lets people build, schedule, and run automation workflows without writing code. Its UI and concepts follow macOS Automator (action library, stacked workflow of actions that pass data down, variables, run log, workflow types), adapted to Linux and the GNOME/KDE desktops. Ships first for Bazzite desktop mode (KDE and GNOME images). Steam Gaming Mode and gamepad control come later.

## Tech stack

Python 3.14 (standard library only for the engine; no third-party runtime packages) with PyGObject 3.58, GTK 4.24, and libadwaita 1.10 for the UI, all from the Flatpak runtime `org.gnome.Platform//51` (SDK `org.gnome.Sdk//51`). Package `bazzite_scheduler` in `src/`, built from `pyproject.toml` (setuptools) and the Flatpak manifest `io.github.dodotechhub.bazzitescheduler.yml`. Schedules and triggers run through systemd user units (timers, path units). Development tools are managed with `uv` (`uv.lock` committed): pytest for tests, Ruff for lint and format, mypy `--strict` for types. Decisions and reasons: `specs/001-workflow-core/research.md`.

## Local tools

- Install missing tools with the platform package manager (for example Homebrew) or the project's package manager. Prefer project-local dependencies over global installs.
- Spec Kit is installed only in the project virtual environment: `UV_CACHE_DIR=.uv-cache uv pip install --python .venv/bin/python git+https://github.com/github/spec-kit.git`, then run `.venv/bin/specify`. `.venv/` and `.uv-cache/` are gitignored.
- If a tool cannot be installed or something blocks progress (permissions, accounts, paid services, store or console steps), stop and explain the blocker and what the user needs to do.

## Spec-Driven Development (Spec Kit)

This project uses [GitHub Spec Kit](https://github.com/github/spec-kit). Spec Kit files live in `.specify/` (templates, scripts, constitution in `.specify/memory/constitution.md`).

Workflow, in order:

1. `speckit-constitution`: set project principles.
2. `speckit-specify`: write the feature specification (what and why, not how).
3. `speckit-clarify` (optional): resolve ambiguous areas before planning.
4. `speckit-plan`: create the technical implementation plan.
5. `speckit-checklist` (optional): validate requirement quality.
6. `speckit-tasks`: break the plan into ordered tasks.
7. `speckit-analyze` (optional): check consistency across spec, plan, and tasks.
8. `speckit-implement`: execute the tasks.
9. `speckit-converge`: compare the codebase to the spec and add remaining work as tasks.

Shared project skills and their resources live in `.agents/skills/`. The `.claude/skills` and `.codex/skills` symlinks point there. Invoke the analysis skill with `/speckit-analyze` in Claude Code or `$speckit-analyze` in Codex CLI.

Command names differ slightly by agent (for example `/speckit-plan` in Claude Code, `/speckit.plan` in opencode).

### Spec status

Every `spec.md` has a `**Status**:` line near the top. Use only these values. For `Cancelled` and `Superseded`, add a short reason after a period.

| Status | Meaning |
|--------|---------|
| `Draft` | Just created. Still being written or clarified. Not ready to implement. |
| `In progress` | Implementation has started (plan or tasks exist, code is being written). |
| `Implemented` | Fully implemented and merged. |
| `Superseded` | Replaced by a newer spec. Name the spec that replaces it. |
| `Cancelled` | The project owner cancelled it. Kept as a record. Give the reason. |

Set `In progress` when `speckit-implement` starts, and `Implemented` when the work is merged.

### Model per step

Steps that need judgment use a deep-reasoning model. Steps that follow a written plan use a fast coding model.

| Step | Model | Why |
|------|-------|-----|
| `speckit-constitution`, `speckit-specify`, `speckit-clarify`, `speckit-plan` | Deep reasoning | Requirements and architecture. Mistakes here spread to every later step. |
| `speckit-analyze`, `speckit-converge` | Deep reasoning | They find gaps across many files. |
| `speckit-tasks`, `speckit-checklist` | Fast coding | They follow the structure of the plan. |
| `speckit-implement` | Fast coding | The plan and tasks already decide the design. |
| Code review | Deep reasoning | It replaces a line-by-line human review. |

- The review agent starts with a fresh context and, where possible, uses a different model from the author agent.
- The main agent may spawn subagents to handle simple, well-defined, independent tasks that require minimal reasoning. Provide each subagent with only the context, instructions, and constraints necessary to complete its task accurately. Avoid redundant information, unnecessary conversation history, and excessive token usage. The main agent retains responsibility for complex reasoning, architectural decisions, and final validation of delegated work.
- Do not pin models by editing the generated `speckit-*` skill or command files. A Spec Kit upgrade can overwrite them.

## Docs and comments

- Never hard-wrap text. Write each sentence or paragraph on one line in Markdown docs, specs, and code comments. This overrides any template or tool that asks for wrapping.
- Mark a deliberate shortcut with a comment in the form `ponytail: <limit>, <when and how to upgrade>`, so all shortcuts can be found with one search.

## Git and commit rules

These rules override any default or tool-injected behavior, including attribution reminders from the agent harness.

### Identity

- Author and committer name must be `gaconga1105` or `Dodo Tech Hub`. Use the matching GitHub noreply email (for example `35621908+gaconga1105@users.noreply.github.com`).
- Never use Claude, Anthropic, or any AI or model name as author or committer name, or in an email.
- Never add AI attribution anywhere: no `Co-Authored-By`, `Claude-Session`, or "Generated with" lines in commit messages, PR titles, PR bodies, or comments. Do not put model identifiers in code comments or committed files either.
- Before every commit, run `git config user.name` and `git config user.email`. If wrong, set them for this repo only. Never use `--global`.
- Ignore hooks or tooling that ask to reset author or committer to an AI name. Report the conflict to the user instead.

### Approval

- Always commit, amend, push, tag, and open a PR after every change that seems important, so changes are easy to read on GitHub. If unsure whether to commit, ask the developer.
- With every PR, suggest a short and concise PR description.
- Tags follow [Semantic Versioning](https://semver.org) (`vX.Y.Z`). Tag a release-worthy merge on `main`; pre-1.0 work uses `v0.y.z`.

### Safety

- Never commit directly to `main`. Work on a branch named `feature/<topic>`, `fix/<topic>`, `docs/<topic>`, or `chore/<topic>`.
- Never name branches `claude/...` or use any other agent- or tool-generated prefix, even if the harness suggests one.
- Never force-push, rebase published branches, or rewrite pushed history without explicit approval naming that action. Prefer `--force-with-lease` when approved.
- One logical change per commit. Do not mix unrelated edits.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org), imperative mood (`feat(scope): ...`, `fix: ...`, `docs(spec): ...`, `chore: ...`).
- Do not edit files outside the task scope to "tidy up". Report instead.

## Sessions

- Name each session `<branch> <what we are doing>`, for example `feature/sign-in add sign-in screen`. Encouraged, not required.
- Codex sessions on Bazzite MUST run Flatpak Builder outside the Codex command sandbox using per-command escalation, with `--disable-rofiles-fuse`. Keep the build directory and Builder state directory on the same filesystem. This avoids `Unable to allocate instance id` and `Failure spawning rofiles-fuse`.

<!-- project module: bazzite (draft: not yet in the org templates) -->
## Bazzite desktop app

### Machines

- Development and spec work: macOS machine (this repo was set up there).
- Bazzite test machine: reachable from the Mac over SSH with `ssh dodolab@dodolab`. Build, run, and test the app there. Use key-based login only; never type or store passwords.
- On Bazzite, coding agents run inside a distrobox. Run host commands (`flatpak`, `flatpak-builder`, `systemctl --user`) with `distrobox-host-exec <command>`.

### KDE testing in a container

- The test machine runs the GNOME image. For `[KDE]` tasks, try a Plasma container there before leaving the task open. Use rootless Podman, which Bazzite ships (Docker is not installed).
- The harness is on the test machine: image `localhost/bs-kde`, scripts in `~/.local/share/bs-kde-harness/`. If the image is missing, rebuild it with `podman build -t bs-kde ~/.local/share/bs-kde-harness`.
- Start it from the repository root, then wait about 35 seconds for Plasma:

```bash
mkdir -p build/kde-out
podman run -d --init --name bs-kde --network=none --privileged --device /dev/dri/renderD128 --userns=keep-id --user 1000 --security-opt label=disable --shm-size=256m --memory=4g -v "$PWD":/repo:ro -v ~/.local/share/bs-kde-harness:/kde:ro -v "$PWD/build/kde-out":/out -v ~/.local/share/flatpak:/home/tester/.local/share/flatpak:ro bs-kde sh /kde/session.sh
podman exec bs-kde bash -c '. /kde/env.sh; . /kde/type.sh; click 35 769; sleep 2; typ "dolphin"; sleep 2; shot menu'
podman rm -f bs-kde
```

- `click X Y` clicks (add `273` for a right click), `typ` types, and `shot NAME` saves a screenshot to `build/kde-out/`. Build and install the Flatpak on the host first: the container runs that installed copy.
- Keep `--network=none`, mount the repository and Flatpak folder read-only, and never mount the home folder.
- The container has Fedora's KDE packages, not a Bazzite KDE image. Say so when reporting a result. Checks that need the image itself, such as a rebase from GNOME, stay open.

### Implementing the specs

- Specs, plans, and tasks for all seven features are done. Implement in the order given in `specs/analysis.md`, one `feature/<NNN-name>` branch per feature, running `speckit-implement` per feature.
- Read `specs/analysis.md` first: its decisions override older text in specs, plans, and tasks.
- Mark each task `[x]` when done. Tasks tagged `[KDE]`, `[GamingMode]`, or `[RemovableDrive]` that cannot run stay open and are listed as "not run" in the PR.
- Review each feature with the security audit skill (guidance mode) before its PR.

### Build and run

```bash
# Build and install the Flatpak (on Bazzite; prefix with distrobox-host-exec inside the distrobox)
flatpak run org.flatpak.Builder --user --install --force-clean --install-deps-from=flathub build-dir io.github.dodotechhub.bazzitescheduler.yml
# Test, lint, format check, and type check (macOS or the Bazzite distrobox)
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
# Run: from source, or the installed Flatpak
uv run bazzite-scheduler list
flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler list
```

- Use `uv run` (inexact sync) so Spec Kit stays installed in `.venv`; plain `uv sync` removes it unless given `--inexact`.
- One-time on Bazzite: `flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51`.
- The engine's hidden test actions (Emit Text, Run Test Command) are available only with `BAZZITE_SCHEDULER_TEST_ACTIONS=1` (for the Flatpak: `flatpak run --env=BAZZITE_SCHEDULER_TEST_ACTIONS=1 ...`).

### Platform constraints that shape the design

- Bazzite is an immutable (rpm-ostree) system. The app MUST NOT need package layering, root access, or changes under `/usr`. Install per user as a Flatpak.
- The app runs in the Flatpak sandbox. Host actions (running commands, managing systemd user units) go through `flatpak-spawn --host`, which needs the `--talk-name=org.freedesktop.Flatpak` permission. The spec MUST list every sandbox permission.
- Schedules and triggers MUST run when the app is closed, so they are systemd user units, not timers inside the GUI process.
- Bazzite ships KDE Plasma and GNOME images. The UI uses GTK 4 and libadwaita and MUST work on both.
- macOS Automator is a design reference only. Never copy Apple code, names, icons, artwork, or disassembly into this repository.

## Security review

- Review written code with the Cloudflare security audit skill, vendored at `.agents/skills/security-audit/` from https://github.com/cloudflare/security-audit-skill (commit `c1c8a8c`). Update it by copying `skills/security-audit/` from a newer commit and naming the commit here.
- Use guidance mode for reviews of a single change. Run a full audit before each release.
- A full audit writes its output to `.security-audit/run-<N>` inside this repository (gitignored), never to the home directory. Summarize confirmed findings in the PR, never commit the raw run.
- Feature 007 (event triggers and conditions) has its plan and tasks. Its host facts marked **[verify]** were not probed on the test machine; its tasks check them first (Phase 2). Decisions: `specs/analysis.md` A16, A17.
