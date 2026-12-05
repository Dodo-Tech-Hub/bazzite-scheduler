# Cross-feature analysis (speckit-analyze, 2026-12-04)

Result of checking the six `tasks.md` files against each other, their plans, and the constitution. Each finding has one decision. **These decisions override older text in any spec, plan, contract, or task file.** Implementers read this file before starting a feature.

## Implementation order and releases

| Order | Feature | Tasks | Release after merge |
|-------|---------|-------|---------------------|
| 1 | 001 workflow-core | 170 | none |
| 2 | 002 action-library | 108 | none |
| 3 | 003 workflow-editor | 207 | none |
| 4 | 004 scheduled-workflows | 167 | none |
| 5 | 007 event-triggers | 175 | `v0.1.0` (MVP) |
| 6 | 005 folder-actions | 131 | `v0.2.0` |
| 7 | 006 desktop-integration | 141 | `v0.3.0` |

Each feature is one branch (`feature/<NNN-name>`) and is merged before the next starts. Tasks that say "skip if an earlier feature already built it" are checked off with a note when skipped.

## Ownership of shared files

| File or piece | Owner | Others |
|---------------|-------|--------|
| `ui/__init__.py`, `engine/notifications.py`, hidden `notify` command, `ui/notifications.py` (sending through `Gio.Application.send_notification`) | 001 | 003 adds the `app.show-run` and `app.stop-run` buttons; 002, 004, 005, 006 only call it. |
| `ui/ask.py`, hidden `ask` command, `DialogAnswerer` | 002 | The editor (003) uses `DialogAnswerer` too. There is no `GtkAnswerer`; the mentions in the 003 plan and `ui-map.md` are void. |
| Editor files (`ui/start_page.py`, `ui/editor_page.py`, `ui/app.py`) | 003 | 004, 005, 006 add their row items, tabs, and menu items there. |
| Preferences window | 006 (first need: "Remove all desktop entries") | Later features add rows. |
| Flatpak manifest | 001 | Each feature adds only its own `finish-args`, as listed in `specs/README.md`. |

## Decisions on findings

| # | Finding (source) | Decision |
|---|------------------|----------|
| A1 | Run Workflow calling itself directly: spec says run-time failure, plan says blocking check at load (002) | Plan wins: a direct self-call is a blocking check (exit 3, `not_valid`); deeper cycles fail at run time with "calls itself". |
| A2 | Repair banner (004 FR-038, US5.5) vs silent sync at start (001 R26) | R26 wins. The banner shows only problems left after the silent sync. |
| A3 | Name clash with a file the app does not own (006 spec vs research D10) | Research wins: leave the file alone and report the problem; do not pick another name. |
| A4 | Input check before or after the run lock (006 D7 vs 001 R20) | R20 wins: before the lock. A refused Quick Action during another run records `failed`, not `skipped`. |
| A5 | `SyncProblem` field name (`place` vs `target`) | `target`. |
| A6 | `export_bytes` needs the action registry to blank secret settings (001 tasks) | Accepted: `export_bytes(id, registry)`. Update `contracts/storage.md` in the same task. |
| A7 | Desktop trigger in a build without `ui` (001 tasks) | Exit 3 with a one-line reason. |
| A8 | `file_rules` setting has no editor control (003 tasks) | 003 builds a rule list control: one row per rule (property drop-down, qualifier drop-down, value entry, remove button), an Add button, and an "All / Any" choice. No text-list fallback. |
| A9 | `RunArgs`, `EditorContext` undefined (006, 003 tasks) | The first task that needs each defines it as a small frozen dataclass next to its first user; no separate contract. |
| A10 | 003 spec still defers type change, lists the Scheduled tile, and opens newer files read-only | Plan wins: Convert To is in the MVP (FR-014), the Scheduled tile ships with 004, and a newer-schema file shows "Cannot open". |
| A11 | Throwaway `bs-spike-*` units on the Bazzite test machine (004, 005 spikes) | Allowed as testing; the spike task removes them. No other unmanaged files on that machine. |
| A12 | Test harness `tests/bazzite/` with markers `bazzite`, `removable_drive` (004, 005 tasks) | Accepted for all features. Marker list lives in `pyproject.toml` (001 Setup). |
| A13 | New pure view-model modules not listed in plans (004, 005, 006 tasks) | Accepted: constitution requires logic without `gi`. Keep one module per header or form. |
| A14 | Header widgets duplicated between 004 and 005 (switch row, "More options") | Duplicate in 005 at first; extract a shared helper only when 006 needs the same piece (third use). |
| A16 | Conditions and automatic-run options (007) apply to Folder Actions; 004's "Only run when plugged in" becomes the "Plugged in" condition (007 FR-021) | 004 tasks for the plugged-in option are skipped and done by 007; 005 adds the Conditions section to its header by reusing 007's pieces. |
| A17 | 007 plan and analysis (2026-12-05): 004's plugged-in option and `on_battery` reason, and 007's additions to 001 | 007's additions are applied to 001's schemas and contracts (type `event`, trigger `conditions`, `ask_before_running`, `notify_when_run`, `event`; run-record `trigger` `Event`, field `event`, reasons `conditions_not_met`, `skipped_by_you`, `no_answer`; `event_*` built-ins; `RunWith(items, variables, wait)`; CLI `--event`, `--check-conditions`, hidden `watch-events`; app-level owned-file marker). 001's tasks do not build them; 007's Foundational tasks do, each with "skip if already present". `schedule.only_on_ac_power` and `on_battery` are removed from 001 and 004's documents. Void 004 tasks (check off with a note "done by 007"): T015, T140, T147, T152, the `on_battery` parts of T034, T141, T142, T148, and the plugged-in parts of T144, T150, T151. "Battery falls below N%" fires when the level reaches N (007 US1.1 wins over the edge-case wording; 007 research E10). |
| A15 | User help: no help file exists | Limits and known behaviors (daylight saving, Gaming Mode, KDE untested) go in `README.md` under "Known limits". |

## Checks that cannot run on the current test machine

The test machine (`dodolab`) runs the Bazzite GNOME image. Tasks tagged `[KDE]` (17), `[GamingMode]` (5), and some `[RemovableDrive]` steps stay unchecked until such a machine or device is available. A feature report MUST list them as "not run" (constitution, quality gates).

## Constitution deviations

Status (2026-12-04): item 1 approved by the owner. Items 2 to 4 are internal engineering choices with no user-visible effect, decided by the implementing agent under the owner's delegation, except the Quit Application limit in item 2, which is user-visible and was accepted by the owner as a known limit (listed in `README.md` "Known limits").

1. 001: test actions shipped but hidden unless `BAZZITE_SCHEDULER_TEST_ACTIONS=1`.
2. 002: runtime programs inside the sandbox (`in_app`) for Open URL, notifications, and dialogs; Run Shell Script declares `runs_on_host` even in app mode; Quit Application finds apps only through `app-*` systemd units; `ui/` created before 003 (now owned by 001, see above).
3. 003: two library layouts (`Adw.MultiLayoutView`); a Save failed dialog not in the spec's dialog table; widget tests only on Bazzite.
4. 006: `cli.main` imports `ui.desktop_run` lazily.

Coverage: every functional requirement in the six specs maps to at least one task (checked by each tasks agent); no task maps to a requirement outside its spec except the shared pieces listed above.
