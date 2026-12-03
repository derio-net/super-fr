<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-restart-fresh-sessions

<!-- fr:journal kind=decision scope=plan id=p1-revive-called-before-the-start-step created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-revive-called-before-the-start-step · decision · revived_actions is called once before the close-out start loop, its actions appended in the archive step (phase 1)

The plan says the archive step calls `revived_actions` and suppresses the repo's start, but in `drive_pass` the start loop (step 2) runs before the archive step (step 3). The call is made once just before the start loop, so its repo set can skip the start, and its actions are appended at the top of step 3; the outcome is the spec's (R8, R9).

<!-- fr:journal kind=decision scope=plan id=p1-adopt-one-per-batch-set-per-pass created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-adopt-one-per-batch-set-per-pass · decision · two revived markers of the same batches in one pass adopt only the first (phase 1)

`revived_actions` treats a marker it adopts as covering its batches for the markers after it, so a second revived marker of the same batches is a `closeout-duplicate` Need naming the first, never a second reopened close-out.

<!-- fr:journal kind=discovery scope=plan id=p1-scenario-needs-a-fake-ps created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-scenario-needs-a-fake-ps · discovery · the herdr-restart-idle scenario replays a process-info capture whose pids belong to the capturing host (phase 1)

With the age check on by default, `fr-herdr restart-idle` would read `ps` for pid 24531 on whatever host runs the scenario. `tests/scenarios/fixtures/herdr-restart/ps` is a fake `ps` on the scenario's PATH (every process an hour old, `HERDR_FAKE_YOUNG_PID` 30 s), and the scenario now also proves `skip fresh` and `--grace 0`. Ran it locally: `test_herdr_restart_idle` passed.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-check-wider-than-planned created=2026-12-01T19:20:44+00:00 phase=1 -->
### p1-docs-check-wider-than-planned · discovery · fr docs check also needed fr-wave-driver, fr-triage, fr-dispatch, index and dispatch-lifecycle (phase 1)

The plan named only docs/herdr-control-sessions.md. The touched modules are also covered by docs/explainers/fr-wave-driver.md (gained a paragraph on the late close-out PR and the fresh-session restart) and fr-triage.md, fr-dispatch.md, index.md and reference/dispatch-lifecycle.md (reviewed stamps). The writing-standard check (scripts/check-writing-standards.sh at the pinned blog-craft) passes.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

session_age.py holds one constant and its docstring; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

fresh_handles is one generator plus a filter, and the driver change is one load and one exclude argument; restart_exclude already keeps the load out of wave_driver_execute.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the age check is two lines in classify and one read in _inputs; _process_age is a single parse with its ps call injected for tests

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the agent-list read in _restore_name was extracted into _listed while going green (it is read twice now); the driver's lines come from one builder in fresh_sessions.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

closeout_revive.py is one pure function; the executor branch shares the closeout-reopened Need path rather than adding a second one

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-01T19:20:44+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

docs and acceptance rows only; no code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T19:23:00+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · restart-idle --grace accepts negative values, which silently disable the age check like 0 (phase 1)

packages/fr-herdr/src/fr_herdr/cli.py:35 used type=float; spec R3 says only 0 turns the check off.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-01T19:23:00+00:00 phase=1 -->
### review-phase-1 · review · phase 1 review: 1 finding (p1-r1), fixed (phase 1)

Independent reviewer (feature-dev:code-reviewer) checked R1-R9 against fresh_sessions.py, wave_driver_execute.py, restart.py, runner.py, cli.py, wave_driver_snapshot.py, closeout_revive.py, batch_drive.py, views.py, kanban.py and the layering/import rules; all requirements pass. One in-scope finding p1-r1, fixed with a test (negative, nan, inf refused, exit 2, engine never asked).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T19:23:00+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: restart-idle --grace accepts negative values, which silently disable the age check like 0 (phase 1)

cli.py `_grace` refuses a negative or non-finite value; tests/unit/test_fr_herdr_cli.py::test_a_grace_that_is_not_a_finite_non_negative_number_is_refused.

<!-- fr:journal kind=discovery scope=plan id=p2-allowlist-wider-than-spec created=2026-12-01T19:55:50+00:00 phase=2 -->
### p2-allowlist-wider-than-spec · discovery · the tripwire also allowlists lanes.unlisted_gated_prs and pr_gates.loose_prs, and check.stale_dispatches (phase 2)

Design E's allowlist omitted two readers of facts.gated_prs (lanes.py, pr_gates.py), which mean the gate-labelled merged set and not every collected PR, and check.stale_dispatches' per-issue i.prs read. Each is allowlisted with its reason. Facts.collected_prs itself reads self.<list>, a name the scanner never judges, so it needs no entry.

<!-- fr:journal kind=discovery scope=plan id=p2-truncation-test-location created=2026-12-01T19:55:50+00:00 phase=2 -->
### p2-truncation-test-location · discovery · the prs Truncation test lives in test_triage_collected_prs.py (phase 2)

No existing test file held Truncation.describe assertions for sources, so the R13 test sits beside the accessor tests.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

two small methods added; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the switch itself removed the duplicated list chains (snapshot._all_prs, check, components); nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-01T19:55:50+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

one new describe branch; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Dead prs remedy and _LIST_WORDS entry after the R13 early return (phase 2)

model.py Truncation.describe; docstring also stale.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · check/snapshot now include gated_prs (and judged_prs) with no test (phase 2)

check.py _missing_reason/classify and snapshot._all_prs widened to every collected PR, intended by R11 but unpinned.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · Switched readers other than operator entries have no behaviour test (phase 2)

probe, batch._branch_prs, Linker.from_facts, kanban, views, wave_driver_snapshot find_pr, wave_driver_reads export orphans.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Function-granular allowlist masks other raw reads in check.classify (phase 2)

The judged_prs read in classify passed under the unranked-PR reason.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Tripwire scanner misses self.facts.prs, facts.issues[n].prs and aliased issue loops (phase 2)

Spec-conformant but weak; For binding code duplicated.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Three extra allowlist entries are absent from the spec's reader table (phase 2)

check.stale_dispatches, lanes.unlisted_gated_prs, pr_gates.loose_prs are justified but the spec table did not name them.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Lineage test stub ignores collected_prs' repo argument (phase 2)

tests/unit/test_operator_entries_lineage.py _facts no longer exercises per-repo filtering.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-01T20:17:16+00:00 phase=2 state=open review_scope=out -->
### p2-r8 · finding [open] (reviewer: out of scope) · Raw PR-list reads remain in fr/commands outside the R12 scan (phase 2)

commands/triage_batch_cmd.py:415-416 and commands/triage_queue_cmd.py:116-117 build PR pools by hand and miss judged_prs/gated_prs; they predate this change and the spec scopes R11/R12 to fr/triage.

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2026-12-01T20:17:16+00:00 phase=2 -->
### review-phase-2 · review · phase 2 review: 8 findings, 7 fixed, 1 out of scope (phase 2)

Independent reviewer checked R10-R13 and Design E/F: accessor semantics, every switched reader's state filters, Linker precedence (unchanged: GitHub shares one number space per repo), operator-entry admission through the real _read path, the tripwire, R13 wording; ran the targeted tests (149 passed). Findings p2-r1..p2-r7 in scope, fixed in b0f9cab23 and the spec table edit; p2-r8 out of scope. Post-fix run: 6341 passed, 9 skipped.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Dead prs remedy and _LIST_WORDS entry after the R13 early return (phase 2)

b0f9cab23 removes the unreachable remedy and _LIST_WORDS entry and fixes the docstring; test_the_prs_truncation_names_the_all_state_history still pins the wording.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: check/snapshot now include gated_prs (and judged_prs) with no test (phase 2)

tests/unit/test_triage_collected_pr_readers.py: test_a_judged_key_naming_a_pr_only_in_gated_prs_is_found_not_orphaned, test_a_judged_key_naming_a_pr_only_in_an_issues_prs_is_found_not_orphaned, test_the_snapshot_covers_a_pr_only_in_judged_prs_or_gated_prs.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: Switched readers other than operator entries have no behaviour test (phase 2)

tests/unit/test_triage_collected_pr_readers.py adds a behaviour test per switched reader (probe, batch x2, linker, kanban, views, wave_driver_snapshot, wave_driver_reads x2); five fail on the pre-phase code.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Function-granular allowlist masks other raw reads in check.classify (phase 2)

Allowlist keys are (module, function, attribute); check.classify has separate prs and judged_prs entries with their own reasons; test_an_allowance_names_its_attribute.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Tripwire scanner misses self.facts.prs, facts.issues[n].prs and aliased issue loops (phase 2)

Scanner flags any *.facts.<list>, facts.issues[n].prs, loops over facts.issues or a local alias of it; one shared _bound helper; self-tests per shape; docstring states the no-type-inference limit.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Three extra allowlist entries are absent from the spec's reader table (phase 2)

Spec Design E table now lists check.stale_dispatches, lanes.unlisted_gated_prs and pr_gates.loose_prs with their reasons, and the allowlist key shape.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Lineage test stub ignores collected_prs' repo argument (phase 2)

The _facts stub filters by repo case-blind; test_another_repos_pr_head_is_not_read_for_this_repo.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-01T20:17:16+00:00 phase=2 state=open resolves=p2-r8 out_of_scope=true -->
### p2-r8-resolved · finding [out-of-scope] · resolves p2-r8: Raw PR-list reads remain in fr/commands outside the R12 scan (phase 2)

The two command-module PR pools predate this change; R11/R12 are scoped to fr/triage by the spec. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-01T20:24:57+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · closeout-adopt with a missing marker does nothing yet reports reopened

wave_driver_execute.py _act returned action.detail (success wording) when the marker lookup missed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-01T20:24:57+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · Several open trusted PRs on a revived close-out branch: only the newest kept, the rest dropped silently

wave_driver_snapshot.py revived read kept late[0] only.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-01T20:24:57+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · restart_exclude's min(pass_started, now - grace) cutoff untested for short passes

The long-pass test passes with a pass_started-only cutoff.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-01T20:24:57+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Young-pane restart test shares one pid, so mixed young/old panes are never exercised

tests/unit/test_fr_herdr_restart.py::test_restart_idle_skips_a_young_pane_and_sends_it_nothing.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-01T20:24:57+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy none, errors 2, tests 2 — all fixed

One reviewer per lens over the whole diff from b82ac97cc and the shape file. docs-accuracy: every added or edited page claim matches the code, none. errors: l-errors-r1, l-errors-r2. tests: l-tests-r1, l-tests-r2. Fixed in b6c113357 and 328be80c1 with tests; also removed the repeated 'name not restored' prefix. 339 targeted tests passed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-01T20:24:57+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: closeout-adopt with a missing marker does nothing yet reports reopened

_act now returns 'close-out marker <key> not found; nothing reopened'; test_a_missed_marker_on_closeout_adopt_says_so_and_reopens_nothing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-01T20:24:57+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: Several open trusted PRs on a revived close-out branch: only the newest kept, the rest dropped silently

Snapshot carries collected_revived_extra; the adopt text names 'also open on <branch>: #a, #b; close the extras'; test_the_snapshot_keeps_the_newest_revived_pr_and_carries_the_others, test_a_revived_marker_with_several_open_prs_names_the_extras_in_the_adopt_text.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-01T20:24:57+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: restart_exclude's min(pass_started, now - grace) cutoff untested for short passes

test_a_short_pass_spares_what_started_within_the_grace_before_it and test_a_long_pass_spares_what_it_started_itself; the short-pass test fails under a pass_started-only cutoff (mutation checked and restored).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-01T20:24:57+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Young-pane restart test shares one pid, so mixed young/old panes are never exercised

test_restart_idle_spares_only_the_young_pane_when_pids_differ, test_a_claude_process_with_a_non_integer_pid_reads_age_unreadable, test_a_process_exactly_as_old_as_the_grace_is_restarted_not_fresh.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved-2 created=2026-12-01T20:25:14+00:00 phase=2 state=open resolves=p2-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1894 -->
### p2-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1894] · resolves p2-r8: Raw PR-list reads remain in fr/commands outside the R12 scan (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1894.
