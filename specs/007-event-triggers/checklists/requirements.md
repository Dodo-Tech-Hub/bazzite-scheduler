# Requirements Quality Checklist: Event Triggers and Run Conditions

**Purpose**: Validate the quality of the requirements (completeness, clarity, consistency, measurability, coverage, non-functional, dependencies) before implementation
**Created**: 2026-12-05
**Feature**: [spec.md](../spec.md)

**Note**: This checklist tests how well the requirements are written, not whether any code works. Depth: standard. Audience: reviewer before implementation. Plan, research, and data model were read to see which questions they already settle.
**Review Ownership**: Reviewer-owned. `[x]` means the requirements-quality criterion is satisfied by the spec or by a plan decision it defers to. `[ ]` with a "Gap:" note means the spec needs a fix or an owner decision.

## Requirement Completeness

- [x] CHK001 Are all event kinds listed with their options and value ranges (threshold steps, idle minutes, session kinds)? [Completeness, Spec §FR-003]
- [x] CHK002 Are all condition kinds listed with their options? [Completeness, Spec §FR-017]
- [ ] CHK003 Are the value choices for "Battery at least N%", "Battery below N%", "User is idle for at least N minutes", and the "Back from idle" minimum N defined like the other thresholds? [Completeness, Spec §FR-003, §FR-017] Gap: only the battery events and "Idle for N" list their allowed values.
- [x] CHK004 Is the data each event passes to the run (items and variables) specified per event kind? [Completeness, Spec §FR-005, §FR-006]
- [x] CHK005 Are the options for automatic runs (Ask, Notify, Cooldown) specified with defaults and which workflow types get them? [Completeness, Spec §FR-023]
- [x] CHK006 Is the run record content for every non-start outcome (conditions not met, skipped by you, no answer, cooldown) specified, including which write no record? [Completeness, Spec §FR-019, §FR-024, §FR-025]
- [x] CHK007 Are requirements stated for how Convert To treats conditions and options? [Completeness, Spec §FR-029]
- [x] CHK008 Is the effect of unmet conditions on a Folder Action's files defined? [Completeness, Gap in spec, resolved in plan "Changes needed in 005" and "Spec notes for the owner"]
- [ ] CHK009 Is an upper limit on events and conditions per workflow stated? [Completeness, Gap] Gap: plan assumes at most 10 each; the spec says nothing.
- [ ] CHK010 Is the behavior defined when an Event workflow is switched on while a threshold is already crossed (battery already below 20%)? [Completeness, Edge Case, Spec §FR-004, §FR-015] Gap: "first reading never fires" exists only in research E10; US1 and FR-004 do not say it.
- [ ] CHK011 Are accessibility requirements (keyboard use, screen reader names, notification actions) stated for the new editor parts and the Ask notification? [Completeness, Non-Functional, Gap]

## Requirement Clarity

- [ ] CHK012 Is "Battery falls below N%" defined without contradiction at the threshold value itself? [Clarity, Conflict, Spec §US1 scenario 1, §Edge Cases] Gap: US1.1 fires when the level goes from 21% to 20% (not below 20%), while the edge case says "below the threshold".
- [ ] CHK013 Is "Network connected" defined (a link, a default route, or working internet)? [Clarity, Ambiguity, Spec §FR-003, §FR-017] Gap: no definition; "Connected to a network" condition has the same wording.
- [ ] CHK014 Is "Not on a metered connection" tied to a stated source of that fact and a rule when it is unknown? [Clarity, Ambiguity, Spec §FR-017] Gap: no source or unknown rule (FR-022 covers only "cannot be evaluated").
- [x] CHK015 Is the time-window rule quantified, including crossing midnight and start equal to end? [Clarity, Spec §US3 scenario 4, §FR-017, research E15]
- [ ] CHK016 Is it defined which day applies to a midnight-crossing window combined with "On these days" (the day it starts or the day of the trigger)? [Clarity, Ambiguity, Spec §FR-017] Gap: not defined.
- [x] CHK017 Is "once per occurrence" defined per event family (threshold, idle, app, device, network)? [Clarity, Spec §FR-004]
- [x] CHK018 Is "idle" defined, including what input counts and the inhibitor case? [Clarity, Spec §US2, §Edge Cases, plan research E4]
- [ ] CHK019 Do the idle requirements state the real input sources and the Gaming Mode limit? [Clarity, Conflict, Spec §US2 scenario 1, §Edge Cases] Gap: spec says controller input counts as activity and idle works in any session; plan says controller input is not read and idle does not work in Gaming Mode (owner notes only, spec not updated).
- [x] CHK020 Is "Game" defined (Steam games, non-Steam games that Steam reports, other launchers as apps)? [Clarity, Spec §Assumptions]
- [ ] CHK021 Is the format of `${event_battery_level}` stated (number only, with percent sign)? [Clarity, Spec §FR-005] Gap: not stated.
- [x] CHK022 Is the "Ask before running" timeout and "nobody can answer" case quantified? [Clarity, Spec §FR-024, §US7 scenario 2]
- [x] CHK023 Is the Cooldown reference point (last run start) and its effect on records clear? [Clarity, Spec §US7 scenario 4, §FR-025, plan research E12]

## Requirement Consistency

- [x] CHK024 Is the move of 004's "Only run when plugged in" to a condition stated the same way in the clarification, FR-021, 004 text, and analysis A16? [Consistency, Spec §FR-021, specs/analysis.md A16]
- [x] CHK025 Do FR-016 (Conditions on Scheduled, Event, Folder Action) and the MVP type list in `specs/README.md` agree on when Folder Action gets conditions? [Consistency, specs/README.md, analysis A16]
- [x] CHK026 Are trigger label and record fields (FR-007) consistent with the skip reasons in FR-019 and FR-024? [Consistency]
- [ ] CHK027 Is "Events work in Gaming Mode" (clarification, FR-009) consistent with the kinds that cannot work there? [Consistency, Conflict, Spec §FR-009, §FR-008] Gap: FR-008 lists capability reasons (no battery, no Bluetooth, no Wi-Fi, no Steam) but not "no idle service in Gaming Mode".
- [x] CHK028 Is the "or" for events and "and" for conditions applied consistently, and "and for events" listed as out of scope? [Consistency, Spec §FR-002, §FR-016, §Out of Scope]
- [x] CHK029 Do the sandbox permission statements agree (FR-031 asks the plan to list new permissions; the plan lists none)? [Consistency, Spec §FR-031, plan Constitution Check]
- [x] CHK030 Is the "Wake from sleep" 10-second wait consistent between US6 and FR-011? [Consistency, Spec §US6, §FR-011]

## Acceptance Criteria Quality

- [x] CHK031 Does each user story have an independent test and Given/When/Then scenarios? [Acceptance Criteria, Spec §US1-US7]
- [x] CHK032 Are the timing and resource budgets measurable (5 s start, 5 s reaction, 1% CPU, 50 MB, 5 s polling floor)? [Measurability, Spec §FR-011, §FR-012, §FR-013, §SC-005]
- [x] CHK033 Do success criteria cover persistence across reboot with the editor closed? [Measurability, Spec §SC-002]
- [x] CHK034 Is there a measurable criterion that unmet conditions always leave a skipped record naming the condition? [Measurability, Spec §SC-003]
- [x] CHK035 Is there a measurable criterion for imported workflows that never run before review? [Measurability, Spec §SC-006]
- [ ] CHK036 Is SC-004 ("under 2 minutes without help") backed by a stated method (who, how many users, start state)? [Measurability, Spec §SC-004] Gap: no method; it cannot be checked the way SC-001 can.
- [ ] CHK037 Is a latency requirement stated for evaluating conditions at trigger time? [Measurability, Non-Functional, Spec §FR-018] Gap: FR-011 covers start time of the event path only; plan limits host calls but the spec has no number.

## Scenario and Edge Case Coverage

- [x] CHK038 Are primary scenarios defined for every event family (power, idle, apps, drives, network, sleep, sessions)? [Coverage, Spec §US1-US6]
- [x] CHK039 Are overlapping triggers covered (event during a run, several events at once)? [Coverage, Spec §Edge Cases, §FR-004]
- [x] CHK040 Are missing-hardware and missing-device cases covered (no battery, not found, not installed)? [Coverage, Spec §US1 scenario 4, §FR-008, §Edge Cases]
- [x] CHK041 Are recovery cases covered (watcher crash, logged out, sleep, paused)? [Coverage, Spec §FR-014, §FR-015, §Edge Cases]
- [x] CHK042 Are clock, time zone, and dark-wake cases covered? [Coverage, Spec §Edge Cases]
- [x] CHK043 Is the unevaluable-condition case defined (warning in the editor, counts as not met)? [Coverage, Spec §FR-022]
- [ ] CHK044 Is behavior defined when a flapping event fires again while an Ask notification is still waiting? [Coverage, Edge Case, Gap, Spec §FR-024] Gap: only cooldown and "If still running" are mentioned; a pending question is neither.
- [ ] CHK045 Does the spec say that "App is running" and "App opened" share the detection limit for apps started outside the launcher, dock, or Steam? [Coverage, Spec §US4 scenario 4, §FR-017] Gap: the limit is stated for events only, not for the conditions.

## Non-Functional Requirements

- [x] CHK046 Are resource limits for the always-on watcher quantified? [Non-Functional, Spec §FR-013, §SC-005]
- [x] CHK047 Are trust and review requirements stated for imported workflows, including what the review screen lists? [Non-Functional, Spec §FR-028, §SC-006]
- [ ] CHK048 Is it required that event-supplied values (app, drive, device, Wi-Fi names, which another party can choose) are treated as untrusted text when used by actions such as shell commands? [Non-Functional, Security, Gap, Spec §FR-005] Gap: the plan keeps user text off command lines and unit files, but no requirement covers the `${event_*}` variables inside a workflow.
- [x] CHK049 Is the least-privilege rule for new sandbox permissions stated as a requirement? [Non-Functional, Security, Spec §FR-031]
- [x] CHK050 Is a privacy rule stated for stored network names, drive labels, and Bluetooth addresses (kept and exported)? [Non-Functional, Assumption, plan research E18]

## Dependencies and Assumptions

- [x] CHK051 Are dependencies on 001, 003, 004, and 005 named with what each provides? [Dependencies, Spec §Dependencies, Context and Boundaries]
- [x] CHK052 Are platform assumptions stated (idle on KDE unverified, hardware needed, Steam only, owner-accepted app detection limit)? [Assumption, Spec §Assumptions]
- [x] CHK053 Are unverified host facts tracked with a fallback and an owner for checking? [Assumption, plan Phase 0 "[verify]" items, quickstart part B1]
- [x] CHK054 Are out-of-scope items stated (before sleep or shutdown, waking the machine, remote events, "and" for events, iOS-only triggers)? [Scope, Spec §Out of Scope, §Assumptions]
- [x] CHK055 Is the release scope (MVP `v0.1.0`, no migration) stated and consistent with `specs/README.md`? [Assumption, Spec §Clarifications, specs/README.md]

## Traceability

- [x] CHK056 Is a requirement and success-criteria ID scheme used (FR, SC, user stories, scenarios) so tasks can reference it? [Traceability, Spec §Requirements]

## Notes

- Mark items `[x]` only after review confirms the requirement-quality criterion is satisfied.
- Gaps CHK012 and CHK019 are conflicts between spec text and itself or the plan; fix them before `speckit-tasks`.
- CHK008 and CHK010 are settled in plan or research only; consider copying the rule into the spec.
- `/speckit-implement` reads checklist checkbox state as a gate and must not modify markers.
