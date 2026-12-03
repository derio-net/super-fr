<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-gate-blockers-shared

<!-- fr:journal kind=discovery scope=plan id=gate-held-only-when-rows-walked created=2026-12-01T00:24:17+00:00 phase=1 -->
### gate-held-only-when-rows-walked · discovery · gate-held is planned only where a gate-pass would have been (phase 1)

pr_gates plans `gate-held` at the one site a `gate-pass` would be appended (every row
walked, instance not run-level or ops-promoted). A gate whose rows are not all walked
still plans nothing, as before: the walker is what it waits for. The existing tests that
built walked ledgers now carry `NO_BLOCKERS` (tests/unit/triage_board_fixtures.py), and
their `gated_rows_at` mocks accept `**kw` for `blockers=True`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

read_cursors gained two raises where it had two continues; no duplication or structure to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the new fields and helpers (_journal_paths, _blockers) are single-purpose and sit beside the code they extend; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a one-clause constant (TESTER_HINT) replaced an inline conditional; nothing further to clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · _journal_paths resolved journal paths through space_for(cwd): the driver's cwd decided the snapshot paths and an unreadable cwd marker failed every ledger read (phase 1)

ledger.py _journal_paths via journal_read_candidates(Path('.')).

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · blockers_unknown reasons embedded the temp snapshot path, so gate-held re-printed every pass on the loose route (phase 1)

ledger.py _blockers; wave_driver_execute once-key includes the detail.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · _held_by said 'its blockers were not read' for an instance the exit does not hold; gate-held said 'walk it with' not 'record them with' (phase 1)

pr_gates.py _held_by and the gate-held line.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · fr-exit-gates.md Tester bullet claimed ops matter for tester and named only fr tester gate (phase 1)

docs/explainers/fr-exit-gates.md ~102-105.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · tests: a signature-only test; no archived-journal test; no unparseable-journal test (phase 1)

tests/unit/test_triage_gate_blockers.py.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · snapshot omitted a runbook .fr/ops.yaml names outside .fr/, holding an unpromoted devops instance fr gate pass would pass (phase 1)

ledger.py snapshot paths; fr/ops/load.py _runbook.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-01T00:36:16+00:00 phase=1 state=open review_scope=out -->
### p1-r7 · finding [open] (reviewer: out of scope) · gate_cmd._refuse_on_blockers does not catch TestPlanInstanceError, so fr gate pass can end in a traceback (phase 1)

Pre-existing in commands/gate_cmd.py _refuse_on_blockers; the driver path added here catches it.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-01T00:36:16+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 7 findings (6 in, 1 out) (phase 1)

Independent reviewer read ledger, pr_gates, holds, snapshot, execute, loose, lanes, kanban, release_cmd and the touched tests; R1-R5 hold; six in-scope defects fixed with tests (f93657646, bd12a416a, 0a562ff2d).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: _journal_paths resolved journal paths through space_for(cwd): the driver's cwd decided the snapshot paths and an unreadable cwd marker failed every ledger read (phase 1)

_journal_paths builds the four paths from KIND_DIRS + <slug>.md; test_p1_r1_an_unreadable_cwd_marker_does_not_affect_the_read.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: blockers_unknown reasons embedded the temp snapshot path, so gate-held re-printed every pass on the loose route (phase 1)

_blockers strips the temp root; test_p1_r2_unknown_reasons_name_no_temp_root.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: _held_by said 'its blockers were not read' for an instance the exit does not hold; gate-held said 'walk it with' not 'record them with' (phase 1)

"run <run>'s exit holds no <instance> gate" and "record them with <walker>"; test_r2_blockers_never_read_hold_the_pass.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: fr-exit-gates.md Tester bullet claimed ops matter for tester and named only fr tester gate (phase 1)

The Tester bullet names which instance needs which record and both walkers (bd12a416a).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: tests: a signature-only test; no archived-journal test; no unparseable-journal test (phase 1)

test_r1_gate_blockers_uses_a_given_exit_and_does_not_read_one, test_r1_an_outcome_in_the_archived_spec_journal_clears_the_blocker, test_r1_a_spec_journal_that_does_not_parse_holds_the_gate.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: snapshot omitted a runbook .fr/ops.yaml names outside .fr/, holding an unpromoted devops instance fr gate pass would pass (phase 1)

_runbook_paths reads .fr/ops.yaml at the ref and snapshots its runbook; test_p1_r6_a_runbook_outside_dot_fr_is_snapshotted.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-01T00:36:16+00:00 phase=1 state=open resolves=p1-r7 out_of_scope=true -->
### p1-r7-resolved · finding [out-of-scope] · resolves p1-r7: gate_cmd._refuse_on_blockers does not catch TestPlanInstanceError, so fr gate pass can end in a traceback (phase 1)

Predates this change: fr gate pass's own exception set; this phase changed only the driver's read. Filed at deliver.

<!-- fr:journal kind=discovery scope=plan id=p2-d1 created=2026-12-01T00:52:12+00:00 phase=2 -->
### p2-d1 · discovery · OpsTree.is_ancestor takes a full sha only, so R9 needed a ref variant (phase 2)

Added OpsTree.contains_ref(ref) (fetch, then git merge-base --is-ancestor ref HEAD) to the protocol, the real tree in commands/ops_gate_cmd.py and the FakeTree; is_ancestor stays for the refresh merge.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T00:52:12+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the change deleted the label branch of _passed and shared one wording helper; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T00:52:12+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the new helper _rebase_unless_pushed is the extraction; stage_3 stayed short

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-01T00:52:12+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

two small except clauses; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · docs/ops.md stage-6 row still said a pass label marks stage 6 done (phase 2)

docs/ops.md:254, ~383; explainer ~121.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · R9 push-window recovery required the moving origin/<default> tip and its refusal named stages that cannot run (phase 2)

gate.py _rebase_unless_pushed; spec R9 amended (23d1da796) to test the verified PR head.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · contains_ref docstring said a missing ref raises; git_ok returned False (phase 2)

gate.py protocol ~183, ops_gate_cmd.py OpsWorkspace.contains_ref.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · held_after_last_devops catch-all did not say what could not be read (phase 2)

gate.py run().

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · R10 one-line guarantee not enforced for multi-line exception text (phase 2)

gate.py _say_done and run().

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · docs said stage 3 refuses once a push is recorded, omitting the push-window case (phase 2)

docs/ops.md stage-3 row and ~359, explainer ~109, SKILL row.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · missing tests: unreadable branch state, scoped R6 through run(), real git ref check (phase 2)

tests/unit/test_ops_gate*.py.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-01T00:58:35+00:00 phase=2 state=open review_scope=out -->
### p2-r8 · finding [open] (reviewer: out of scope) · dying between push and set_pushed loses the lease, so the next stage 3 rebases and its push is refused (phase 2)

Gate.publish; outside R9's window and true before this change.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-01T00:58:35+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 8 findings (7 in, 1 out) (phase 2)

Independent reviewer read 19d3c5c08 in context: R6 resume and scoped bookkeeping, R9 lease and fetch, R10 control flow. Seven in-scope defects fixed (b938ac224, 165aa9476), spec R9 amended (23d1da796).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: docs/ops.md stage-6 row still said a pass label marks stage 6 done (phase 2)

Stage-6 row and both restart paragraphs say a label stage 6 has not recorded is re-checked (165aa9476).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: R9 push-window recovery required the moving origin/<default> tip and its refusal named stages that cannot run (phase 2)

Push window = pushed == HEAD and the verified merged PR head an ancestor of HEAD; refusal names isolation down + rerun; test_r9_a_pushed_head_holding_the_merged_pr_head_is_not_rebased_though_main_moved, test_r9_any_other_pushed_state_refuses_with_a_runnable_recovery.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: contains_ref docstring said a missing ref raises; git_ok returned False (phase 2)

contains_ref removed; is_ancestor(sha) used; test_r9_the_real_workspace_asks_git_whether_a_commit_is_in_the_branch against a real repo.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: held_after_last_devops catch-all did not say what could not be read (phase 2)

Prefix names the tester-held read; test_r10_the_held_read_names_what_it_could_not_read_on_one_line.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: R10 one-line guarantee not enforced for multi-line exception text (phase 2)

Both catch-alls collapse whitespace; test_r10_the_dod_read_is_one_line and the held-read test.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: docs said stage 3 refuses once a push is recorded, omitting the push-window case (phase 2)

Push-window clause in ops.md, explainer and SKILL (+ mirrors).

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: missing tests: unreadable branch state, scoped R6 through run(), real git ref check (phase 2)

test_r9_an_unreadable_branch_state_is_exit_2, test_r6_a_scoped_pass_label_the_host_has_not_recorded_is_rechecked_by_stage_6, real-repo test.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-01T00:58:35+00:00 phase=2 state=open resolves=p2-r8 out_of_scope=true -->
### p2-r8-resolved · finding [out-of-scope] · resolves p2-r8: dying between push and set_pushed loses the lease, so the next stage 3 rebases and its push is refused (phase 2)

Predates this change: the lease bookkeeping in Gate.publish; R9 covers only the push-then-mark window. Filed at deliver.

<!-- fr:journal kind=discovery scope=plan id=p3-fail-closed-guard created=2026-12-01T01:34:51+00:00 phase=3 -->
### p3-fail-closed-guard · discovery · gate commands fail closed under quiet and stealth until phase 5 (R14) (phase 3)

Removing `refuse_under_quiet` from `fr ops gate` and `fr tester gate` (R17) would let a
`--yes` run reach stages whose writes are still the repo-placement paths (finish commits
docs/ on the product ops branch and pushes it, stage 8 archives and opens a housekeeping
PR, the tester walker publishes). Per the coordinator's security review, one guard holds
them: `fr.ops.placement.publishing_refusal` / `refuse_publishing`, called by both
commands when `--yes` is given ("`fr ops gate` does not yet publish under placement
<p>: preview only", exit 2, before any host port is built), and again at the top of
`fr.ops.gate.run` and `fr.tester.gate.run` as an engine backstop. Lookup and the preview
work under quiet and stealth. Phase 5 (spec R14) removes the guard and the backstop.

<!-- fr:journal kind=finding scope=plan id=p3-tester-branch-grammar created=2026-12-01T01:34:51+00:00 phase=3 state=open review_scope=in -->
### p3-tester-branch-grammar · finding [open] (reviewer: in scope) · R13 names chore/tester-<slug>, but the tester walker brings up chore/archive-<slug> (phase 3)

`fr.tester.gate.TesterGate.branch` is the ops branch for a run with a devops instance,
else `chore/archive-<plan-slug>`; no code brings up `chore/tester-<slug>`. As briefed,
`--acts-for` accepts the grammar the stages actually use
(`fr.placement.quiet.ACTS_FOR_BRANCH`: `chore/ops-<slug>` or `chore/archive-<slug>`) and
nothing else. Spec R13's wording should be amended to `chore/archive-<slug>`.

<!-- fr:journal kind=discovery scope=plan id=p3-acts-for-checks created=2026-12-01T01:34:51+00:00 phase=3 -->
### p3-acts-for-checks · discovery · acts_for is checked before up creates anything, and again at every space read (phase 3)

`fr isolation up --acts-for` runs `fr.isolation.acts_for.check` before the target's `up`
(placement from the stealth flag or the local switch, the branch grammar, the feature's
OWNER, and a prior state acting for another branch), then `record` writes the key to the
state and the marker; a resume without the flag keeps it (`carried_state` carries
`acts_for`). `quiet_space` and `stealth_space` re-check through `acts_for_holds` and raise
`SettingsError` on a failing marker: there is no fallback to the workspace's own feature.
An OWNER that is absent fails the check (stricter than `check_owner`, which lets an
unrecorded owner pass). The shell hooks and the OpenCode plugin read named marker keys
only, so they ignore `acts_for`; nothing changed there.

<!-- fr:journal kind=discovery scope=plan id=p3-ops-imports-commands created=2026-12-01T01:34:51+00:00 phase=3 -->
### p3-ops-imports-commands · discovery · fr.ops.placement lazily imports gate_cmd.find_run and RunLookupError (phase 3)

The plan has repo placement delegate to `fr.commands.gate_cmd.find_run`, and both commands
already catch its `RunLookupError`, so `fr.ops.placement` imports them inside functions:
the one place `fr.ops` reaches into `fr.commands`. Moving `find_run` and the error into a
non-command module would remove it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-01T01:34:51+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

locate_run is new code in its own module, split by placement into three short helpers; the two commands share one `locate` wrapper, so nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-01T01:34:51+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the R13 conditions live in one function (quiet.acts_for_problem) that up's pre-check and both *_space readers share; up's before/after halves sit in their own module (isolation/acts_for.py), so local.py was not touched

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · a reused ops/archive workspace was never checked for acts_for, and a failed first up left a key-less marker (phase 3)

ops/gate.py stage_1 reuse branch; tester/gate.py workspace(); isolation/local.py up.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · acts_for.record() refused only after the workspace existed and wrote the marker non-atomically (phase 3)

isolation/acts_for.py record().

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · fr.ops.placement imported fr.commands.gate_cmd and matched 'no run' in messages (phase 3)

ops/placement.py.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · fr docs check stale for cli.md, ops.md and fr-devops-gate.md (phase 3)

docs currency.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=out -->
### p3-r5 · finding [open] (reviewer: out of scope) · R13 did not tie the gate workspace's slug to the acted-for feature, so any grammar-matching branch could act for any feature (phase 3)

Reviewer tagged out (spec-level hardening). acts_for is introduced by this change; the operator decided to record it fixed. Spec R13 amended (839050e68).

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-01T05:53:53+00:00 phase=3 state=open review_scope=out -->
### p3-r6 · finding [open] (reviewer: out of scope) · stealth.find_run finds only live runs; an archived stealth run is not found, unlike quiet's R11 (phase 3)

placement/stealth.py find_run globs runs/*.stealth.json only; the spec names stealth.find_run as is.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-01T05:53:53+00:00 phase=3 -->
### review-p3 · review · phase 3 review: 6 findings (5 in, 1 out) (phase 3)

Independent reviewer verified the preview-only guard is fail-closed on every entry point, the acts_for grammar/owner checks, R11/R12/R17 and hook indifference; five in-scope defects fixed (4fca9ebe7, 5ba3d5ed0, c9add0edb, 8b4dd67f7, 362260ab7, e0139c662).

<!-- fr:journal kind=finding scope=plan id=p3-tester-branch-grammar-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=fixed resolves=p3-tester-branch-grammar -->
### p3-tester-branch-grammar-resolved · finding [fixed] · resolves p3-tester-branch-grammar: R13 names chore/tester-<slug>, but the tester walker brings up chore/archive-<slug> (phase 3)

Spec R13 amended to the tester walker's chore/archive-<slug> workspace (commit after phase 3's report); the code already used it.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: a reused ops/archive workspace was never checked for acts_for, and a failed first up left a key-less marker (phase 3)

up writes acts_for with state and marker before the devcontainer; reuse_problem checked in Gate.tree()/TesterGate.tree(); test_a_reused_workspace_that_acts_for_nothing_is_a_problem, test_a_failed_devcontainer_leaves_a_marker_that_already_acts_for and four more.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: acts_for.record() refused only after the workspace existed and wrote the marker non-atomically (phase 3)

Every refusal precedes creation; record() removed; the existing marker writer writes the key; test_the_target_refuses_acts_for_under_repo_before_creating_anything.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: fr.ops.placement imported fr.commands.gate_cmd and matched 'no run' in messages (phase 3)

find_run, RunLookupError, RunNotFoundError in fr.run.cursors; test_the_placement_module_imports_no_command_module.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: fr docs check stale for cli.md, ops.md and fr-devops-gate.md (phase 3)

Stamps bumped on cli.md, ops.md, fr-devops-gate.md, workflow-shapes.md (362260ab7).

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=open resolves=p3-r5 out_of_scope=true -->
### p3-r5-resolved · finding [out-of-scope] · resolves p3-r5: R13 did not tie the gate workspace's slug to the acted-for feature, so any grammar-matching branch could act for any feature (phase 3)

Reviewer tag kept: spec-level hardening of acts_for. The hardening is already built on this branch (4fca9ebe7, R13 amended); the operator confirms it fixed in a later resolution.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-01T05:53:53+00:00 phase=3 state=open resolves=p3-r6 out_of_scope=true -->
### p3-r6-resolved · finding [out-of-scope] · resolves p3-r6: stealth.find_run finds only live runs; an archived stealth run is not found, unlike quiet's R11 (phase 3)

Predates this change: stealth.find_run's live-only glob; this phase only calls it. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved-2 created=2026-12-01T06:02:32+00:00 phase=3 state=fixed resolves=p3-r5 answered_by=operator -->
### p3-r5-resolved-2 · finding [fixed] · resolves p3-r5: R13 did not tie the gate workspace's slug to the acted-for feature, so any grammar-matching branch could act for any feature (phase 3)

Operator confirmed: fixed on this branch by 4fca9ebe7 (the gate workspace slug must be the plan slug of a run of the acted-for feature; R13 amended in 839050e68). Tests: test_up_refuses_a_slug_no_run_of_the_feature_plans, test_a_run_of_another_branch_does_not_lend_its_slug, test_a_space_read_rechecks_the_slug.

<!-- fr:journal kind=decision scope=plan id=p4-one-pin-store created=2026-12-01T06:35:48+00:00 phase=4 -->
### p4-one-pin-store · decision · the tester walker keeps its pin in the run's HostGateState, not in HostTesterState (phase 4)

Both walkers already share one `HostGateState` per run (the tester command builds it at
`gate_state_path(primary, run)`), and every head reader takes the pin from `gate.state`.
A second copy in `HostTesterState` would be a second store that could disagree with the
first. So the four pin accessors live on `HostGateState` and the `GateState` protocol
only; `HostTesterState` gained `untouched()` (no step started, nothing passed or
finished), which decides whether the tester walk may record the pin itself. The walk
records it (`fr.tester.gate.record_pin`, before `pick_instance` reads evidence) only on
its own archive branch; on the ops branch the DevOps stage's stage 1 owns it.

<!-- fr:journal kind=decision scope=plan id=p4-pin-only-when-fresh created=2026-12-01T06:35:48+00:00 phase=4 -->
### p4-pin-only-when-fresh · decision · stage 1 records a pin only while stage 1 is unrecorded; afterwards every read refuses (phase 4)

`ensure_pin(gate, fresh=...)` records nothing once stage 1 is recorded (or, for the
tester walk, once its state is touched): a pin taken then would postdate evidence the
stage may not have written. Such a run gets the R8 refusal naming
`--artifact-pin <sha>`. `record_pin` refuses a sha after which the plan or spec journal
gained an entry whose id starts `gate-stage-`, `test-plan-step-` or `op-`
(`STAGE_WRITTEN_PREFIXES`, held equal to `STAGE_PREFIX` and `OUTCOME_PREFIX` by a test),
so a pin chosen by hand is at or after the stage's own writes: those are then excluded
and redone, never a PR-era entry counted. A recorded pin never moves, and
`--artifact-pin` with `--yes` (or `--reset-step`) is refused.

<!-- fr:journal kind=discovery scope=plan id=p4-exclusions-lazy-head created=2026-12-01T06:35:48+00:00 phase=4 -->
### p4-exclusions-lazy-head · discovery · Exclusions reads the pin eagerly and the PR head lazily, so repo placement reads what it read before (phase 4)

`fr.ops.placement.exclusions(gate, tree)` checks the pin and reads all of its sets (walks
in every `features/*/docs/acceptance/features`, the run's spec and plan journals, the
`[manual]` phase files) at once, so any R8 failure refuses every reader. The PR head's
sets are `cached_property`s computed as each reader computed them before, so under repo
no reader gains a read (and a refusal) it did not make. `head_entry_ids` now reads
`journal_read_rels` (new beside `journal_read_candidates`, identical under repo but
independent of the cwd's placement), and `head_walks` reads the product's
`FRAGMENTS_DIR` at the head instead of returning `{}` when the artifact root is outside
the product. The artifact checkout's git goes through `fr.triage.gitseam`, as the rest
of the gate's git does: `fr.git` exposes no public runner for these calls.

<!-- fr:journal kind=discovery scope=plan id=p4-quiet-tests-no-checkout created=2026-12-01T06:35:48+00:00 phase=4 -->
### p4-quiet-tests-no-checkout · discovery · the phase-3 quiet stage-1 and tester-workspace tests now stub artifact_checkout (phase 4)

Those two tests drive stage 1 and the tester workspace under quiet with a fake host
and no real artifact checkout, which now refuses (exit 2, no feature root). They patch
`ops_placement.artifact_checkout` to None, keeping them about R13's `isolation up`
arguments; the pin itself is tested in `tests/unit/test_ops_gate_artifact_pin.py`
against a real clone of a bare origin.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-01T06:35:48+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

ArtifactCheckout and ensure_pin are new code in fr.ops.placement; stage_1 gained one call and the tester walk one function, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-01T06:35:48+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the five head readers now share one Exclusions value instead of three ad-hoc reads, which was the cleanup; head_walks lost its outside-product branch

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-12-01T06:35:48+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

record_pin is one function in placement.py and both commands share one record_artifact_pin wrapper, so nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · fetch_and_fast_forward moved the shared fr worktree / stealth clone without fr_worktree_lock or an in-progress-merge check (phase 4)

ops/placement.py ArtifactCheckout.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · record_pin judged against the local unfetched tip, missing stage entries pushed elsewhere (phase 4)

ops/placement.py record_pin.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · record_pin accepted an arbitrarily early ancestor, so PR-era walks and entries counted inside the stage (R8 gap) (phase 4)

Spec R8 amended twice (6876ab580, 20bc5500b): the one valid pin is the parent of the first gate-stage ledger entry.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · fr closeout outcome --pr-head judged walked status with no pin exclusion (phase 4)

gate.py ~1436 → closeout_cmd._row_walks/_head_walks.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · the tester walk on the ops branch before stage 1 named --artifact-pin instead of fr ops gate stage 1 (phase 4)

tester/gate.py.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-01T07:03:35+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · missing tests: archived journal at the pin, stealth target-dir prefix, record_pin on an archived journal (phase 4)

tests/unit/test_ops_gate_artifact_pin.py.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-01T07:03:35+00:00 phase=5 state=open review_scope=out -->
### p4-r7 · finding [open] (reviewer: out of scope) · refresh._settle_pending_merge reads head_entry_ids from the product tree, which holds no journals under quiet/stealth (phase 5)

ops/refresh.py; belongs to phase 5's R15 refresh work, filed against phase 5.

<!-- fr:journal kind=decision scope=plan id=d-p4-ledger-only-pin created=2026-12-01T07:03:35+00:00 phase=4 -->
### d-p4-ledger-only-pin · decision · The pin is derived from gate-stage ledger entries only; the quiet/stealth no-author-separation limit is stated, not closed (phase 4)

Executor found that test-plan-step-/op- entries a feature run writes could move the derived pin earlier. Narrowed to gate-stage-<n> ledger entries (b53f41624); R8 states that a writer of the artifact branch who forges a ledger entry is not stopped, since quiet/stealth has no author separation.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-12-01T07:03:35+00:00 phase=4 -->
### review-p4 · review · phase 4 review: 7 findings (6 in, 1 out → phase 5) (phase 4)

Independent reviewer confirmed every head reader goes through exclusions(), fail-closed paths, pin paths, ordering, the guard exception for --artifact-pin and repo-placement identity; six in-scope fixes (273088aa3, d2897952b, e78a74d63, b53f41624).

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: fetch_and_fast_forward moved the shared fr worktree / stealth clone without fr_worktree_lock or an in-progress-merge check (phase 4)

Lock held and in-progress merge refused; test_fast_forward_refuses_while_another_fr_command_holds_the_lock, test_fast_forward_refuses_a_merge_left_in_progress.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: record_pin judged against the local unfetched tip, missing stage entries pushed elsewhere (phase 4)

record_pin fetches into origin/<branch> and judges the fetched tip; test_record_pin_refuses_when_the_fetch_fails and the pushed-entry cases.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: record_pin accepted an arbitrarily early ancestor, so PR-era walks and entries counted inside the stage (R8 gap) (phase 4)

Only the parent of the first gate-stage ledger entry is accepted; test_record_pin_accepts_only_the_commit_before_the_first_ledger_entry, test_only_the_stage_ledger_marks_the_stages_first_write.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: fr closeout outcome --pr-head judged walked status with no pin exclusion (phase 4)

closeout outcome --artifact-pin unions the pin's walks; test_p4_r4_a_walk_the_artifact_pin_carries_does_not_discharge_a_harness and two more.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: the tester walk on the ops branch before stage 1 named --artifact-pin instead of fr ops gate stage 1 (phase 4)

Names fr ops gate --run <id> --yes; test_the_tester_walk_on_the_ops_branch_without_a_pin_names_devops_stage_1.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-01T07:03:35+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: missing tests: archived journal at the pin, stealth target-dir prefix, record_pin on an archived journal (phase 4)

test_an_archived_journal_entry_at_the_pin_is_excluded, test_a_stealth_feature_root_below_a_target_dir_is_read_at_its_prefix, archived record_pin cases.

<!-- fr:journal kind=decision scope=plan id=p5-push-rule-kept created=2026-12-01T07:45:17+00:00 phase=5 -->
### p5-push-rule-kept · decision · the artifact branch is pushed from stage 3 on, as the ops branch was (FIRST_PUSHED_STAGE kept) (phase 5)

Stages 1 and 2 commit their ledger entries on the artifact branch locally; from stage 3 on
`Gate.finish` also pushes it (`placement_writes.push_placement`). The quiet `fr` branch is
shared, so another feature's `fr push` may carry those earlier local commits sooner; they
hold only fr artifacts, never PR code.

<!-- fr:journal kind=decision scope=plan id=p5-no-lease-on-placement created=2026-12-01T07:45:17+00:00 phase=5 -->
### p5-no-lease-on-placement · decision · the placement push takes no lease; HostGateState.pushed stays unset under quiet and stealth (phase 5)

Under quiet the push is `atomic_push(code=False)` of `fr` alone, never forced (a rejected push is
fetched, replayed and retried); under stealth the tracking clone's commit pushes with
compare-and-swap and its failure is fatal. Neither can overwrite the other walker's push, so the
R8a lease (which guarded the forced ops-branch push) is not used there.

<!-- fr:journal kind=decision scope=plan id=p5-clean-start created=2026-12-01T07:45:17+00:00 phase=5 -->
### p5-clean-start · decision · a stage starts only on a clean feature root and commits only the run's journals and the feature's fragments (phase 5)

`placement_writes.require_clean` runs before every DevOps stage (`_act`) and before the tester walk;
`commit_evidence` commits only `stage_owned` paths (the run's plan and spec journals, live or
archived, and the feature's acceptance fragments) and refuses (exit 2) any other uncommitted file,
naming it. A stage that stops part-way commits what it wrote (`keep_partial`, best effort), so the
next run's clean-start check is not blocked by the stage's own evidence.

<!-- fr:journal kind=decision scope=plan id=p5-absolute-plan-arg created=2026-12-01T07:45:17+00:00 phase=5 -->
### p5-absolute-plan-arg · decision · every fr ops call of the stage names the plan directory the stage reads, absolute under quiet and stealth (phase 5)

`Gate.plan_arg` gives `plan_rel` under repo (unchanged) and `ops_placement.plan_dir` (the feature
root's plan, absolute) under quiet and stealth, for trust, status, apply, attest and ready. So
`fr ops`'s own `_plan_dir` needed no placement-aware fallback. `plan_dir` refuses (exit 2) when the
product workspace also holds `plan_rel`.

<!-- fr:journal kind=discovery scope=plan id=p5-tester-local-merge created=2026-12-01T07:45:17+00:00 phase=5 -->
### p5-tester-local-merge · discovery · under quiet the tester walker still merges the default branch into chore/archive-<slug> locally; it is product code, never pushed (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-laundering created=2026-12-01T07:45:17+00:00 phase=5 state=open review_scope=in -->
### p5-sec-laundering · finding [open] (reviewer: in scope) · commit_evidence committed every uncommitted file under the feature root, laundering others' files into gate evidence (phase 5)

Security review of 26d0a88ce. Fixed in a5a909285: clean start, stage-owned paths only, other files
refused by name; no placement push before stage 3.

<!-- fr:journal kind=finding scope=plan id=p5-sec-plan-differential created=2026-12-01T07:45:17+00:00 phase=5 state=open review_scope=in -->
### p5-sec-plan-differential · finding [open] (reviewer: in scope) · plan_dir read the feature root's plan while the gate's fr ops calls could resolve another plan_rel (trust/load differential) (phase 5)

Security review. Fixed in a5a909285: every fr ops call passes the absolute plan_dir under quiet and
stealth, and a product workspace holding plan_rel refuses (exit 2).

<!-- fr:journal kind=finding scope=plan id=p5-devcontainer-plan-path created=2026-12-01T07:45:17+00:00 phase=5 state=open review_scope=out -->
### p5-devcontainer-plan-path · finding [open] (reviewer: out of scope) · under quiet in devcontainer mode, the absolute plan path the stage passes to `fr isolation exec … fr ops` may not exist inside the container (phase 5)

The fr worktree lives under the host's ~/.cache/fr/worktrees; whether a devcontainer mounts it was not
checked. Host-worktree and external modes see the path. Not exercised by this phase's tests.

<!-- fr:journal kind=finding scope=plan id=p5-ops-gap-quiet created=2026-12-01T07:45:17+00:00 phase=5 state=open review_scope=out -->
### p5-ops-gap-quiet · finding [open] (reviewer: out of scope) · stage 1's ops-gap check reads the run's spec and plan at the PR head, which holds none under quiet and stealth, so it says "not checked" (phase 5)

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-01T07:45:17+00:00 phase=5 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: refresh._settle_pending_merge reads head_entry_ids from the product tree, which holds no journals under quiet/stealth (phase 5)

3c2875f02: _settle_pending_merge reads the pending commit's plan journal through the artifact checkout (journal_entry_ids) under quiet and stealth; refresh_artifact fetches first so the commit is there

<!-- fr:journal kind=finding scope=plan id=p5-sec-laundering-resolved created=2026-12-01T07:45:17+00:00 phase=5 state=fixed resolves=p5-sec-laundering -->
### p5-sec-laundering-resolved · finding [fixed] · resolves p5-sec-laundering: commit_evidence committed every uncommitted file under the feature root, laundering others' files into gate evidence (phase 5)

a5a909285: require_clean before each stage and the tester walk; commit_evidence commits stage_owned paths only and refuses others by name; the placement push only from stage 3

<!-- fr:journal kind=finding scope=plan id=p5-sec-plan-differential-resolved created=2026-12-01T07:45:17+00:00 phase=5 state=fixed resolves=p5-sec-plan-differential -->
### p5-sec-plan-differential-resolved · finding [fixed] · resolves p5-sec-plan-differential: plan_dir read the feature root's plan while the gate's fr ops calls could resolve another plan_rel (trust/load differential) (phase 5)

a5a909285: Gate.plan_arg passes the absolute plan_dir to every fr ops call under quiet and stealth; plan_dir refuses a product workspace holding plan_rel

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-01T07:45:17+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

the writes are new code in fr.ops.placement_writes; gate.py and tester/gate.py gained one branch per write path, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-12-01T07:45:17+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

refresh_artifact is a new function beside refresh; drift only gained keyword arguments, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t3 created=2026-12-01T07:45:17+00:00 phase=5 -->
### no-refactor-p5-t3 · discovery · no-refactor-because P5.T3 (phase 5)

artifact_entries and artifact_tree are new functions in ops/trust.py and _current_fingerprint gained one merge, so there was nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t4 created=2026-12-01T07:45:17+00:00 phase=5 -->
### no-refactor-p5-t4 · discovery · no-refactor-because P5.T4 (phase 5)

a scenario and docs; no code to clean

<!-- fr:journal kind=decision scope=plan id=p5-r1-refuse-devcontainer created=2026-12-01T08:03:25+00:00 phase=5 -->
### p5-r1-refuse-devcontainer · decision · under quiet and stealth the gate stages refuse a devcontainer workspace instead of mounting the artifact checkout (review p5-r1) (phase 5)

A bind mount of the quiet fr worktree (or stealth tracking clone) at its host path is not enough: an in-container fr computes those paths from the container's own HOME (fr.placement.quiet.worktree_path), so it would not find the mount, and with create=True ensure_worktree could register a second fr worktree in the mounted shared git dir. Making it work needs a path override honoured by every quiet/stealth path reader and passed into the container, which is a design change beyond this phase. So devcontainer_refusal (fr.ops.placement) stops both stages before anything is fetched or brought up, naming FR_ISOLATION_TARGET=worktree, and fr isolation up --acts-for refuses in devcontainer mode before it creates anything. Commit ffefc7329.

<!-- fr:journal kind=finding scope=plan id=p5-devcontainer-plan-path-resolved created=2026-12-01T10:53:08+00:00 phase=5 state=fixed resolves=p5-devcontainer-plan-path answered_by=operator -->
### p5-devcontainer-plan-path-resolved · finding [fixed] · resolves p5-devcontainer-plan-path: under quiet in devcontainer mode, the absolute plan path the stage passes to `fr isolation exec … fr ops` may not exist inside the container (phase 5)

Operator confirmed: same defect as review finding p5-r1; fixed by ffefc7329 and the devcontainer support that follows (R13a).

<!-- fr:journal kind=finding scope=plan id=p5-ops-gap-quiet-resolved created=2026-12-01T10:53:11+00:00 phase=5 state=fixed resolves=p5-ops-gap-quiet answered_by=operator -->
### p5-ops-gap-quiet-resolved · finding [fixed] · resolves p5-ops-gap-quiet: stage 1's ops-gap check reads the run's spec and plan at the PR head, which holds none under quiet and stealth, so it says "not checked" (phase 5)

Operator confirmed: same defect as review finding p5-r2; fixed by 83f6fee16 (stage 1 reads the ops gap at the artifact pin).

<!-- fr:journal kind=decision scope=plan id=p5-r13a-devcontainer-mount created=2026-12-01T10:59:23+00:00 phase=5 -->
### p5-r13a-devcontainer-mount · decision · a quiet or stealth gate workspace may be a devcontainer that mounts the artifact checkout at its host path (R13a; replaces p5-r1-refuse-devcontainer) (phase 5)

The operator chose to build devcontainer support instead of refusing it. fr isolation up --acts-for in devcontainer mode records the artifact checkout's absolute host path (quiet: the fr worktree; stealth: the tracking clone) in the isolation state and the marker before the container starts, and devcontainer up bind-mounts it read-write at that same path, like the git common dir (so the fr worktree's .git file, which points into the common dir's worktrees/fr, resolves in the container). Inside the workspace fr.placement.recorded makes quiet_space and stealth_space read the recorded path instead of the HOME-derived one, only once it is this repo's fr worktree on fr (same git common dir, its own toplevel) or the tracking clone of the marker's ref, after which R13's acts_for_holds still applies; nothing is ever created at a recorded path, and a devcontainer acting for a feature with no recorded path refuses, naming fr isolation down. The p5-r1 refusal (devcontainer_refusal, the up refusal) is removed. Commits 498209df6, de7b846eb.

<!-- fr:journal kind=finding scope=plan id=p5-sec-recorded-checkout created=2026-12-01T11:12:22+00:00 phase=5 state=open review_scope=in -->
### p5-sec-recorded-checkout · finding [open] (reviewer: in scope) · a host-side fr honoured the marker's artifact_checkout, which the container can write, so the container could redirect host reads and writes (phase 5)

Security review of 498209df6 (fr/placement/recorded.py). The marker lives in the workspace the devcontainer mounts read-write. The isolation state is stored under the git common dir (<common>/fr/isolation/), which the container also mounts read-write, so the marker==state check catches a marker edited alone but not a container that rewrites both; the host rule (the derived path wins where it exists) and the identity checks are what bound it.

<!-- fr:journal kind=finding scope=plan id=p5-sec-recorded-checkout-resolved created=2026-12-01T11:12:29+00:00 phase=5 state=fixed resolves=p5-sec-recorded-checkout -->
### p5-sec-recorded-checkout-resolved · finding [fixed] · resolves p5-sec-recorded-checkout: a host-side fr honoured the marker's artifact_checkout, which the container can write, so the container could redirect host reads and writes (phase 5)

228495eae: where the $HOME-derived checkout exists (the host) it is always used and a marker naming another path refuses; inside the container the recorded path is used only when the isolation state records the same path and the identity checks pass. Tests: test_on_the_host_a_marker_naming_another_directory_refuses, test_on_the_host_a_marker_naming_a_valid_second_clone_refuses, test_in_a_container_a_marker_the_state_disagrees_with_refuses, test_in_a_container_quiet_resolves_under_the_recorded_checkout.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · under quiet/stealth in devcontainer mode the in-container fr ops calls got an unmounted host path, so the stage failed at stage 1 (phase 5)

ops_gate_cmd.py tree.fr / exec_args; isolation/local.py _devcontainer_up. Operator chose to build support (R13a), later narrowed to quiet.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · stage 1's ops-gap check read the product PR head, so under quiet/stealth it always said 'not checked' (phase 5)

ops/gate.py _refuse_an_ops_gap.

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · refresh recorded the diffed tip while the checkout fast-forwarded past it (phase 5)

ops/refresh.py refresh_artifact; placement.py _fast_forward.

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · docs over-claimed that the artifact branch is pushed only from stage 3 on (phase 5)

docs/explainers/fr-devops-gate.md, docs/ops.md.

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=out -->
### p5-r5 · finding [open] (reviewer: out of scope) · stage 8 under quiet/stealth runs bare fr archive --branch, which files none of the run's out-of-scope findings (phase 5)

placement_writes.archive_record; archive_cmd _record_merged has no issue filing (R25).

<!-- fr:journal kind=finding scope=plan id=p5b-r1 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5b-r1 · finding [open] (reviewer: in scope) · recorded.py treated a missing derived checkout as 'in the container', so the host trusted a container-writable marker (phase 5)

placement/recorded.py:56-67.

<!-- fr:journal kind=finding scope=plan id=p5b-r2 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5b-r2 · finding [open] (reviewer: in scope) · stealth in a devcontainer could not work (in-container sync and push, unmounted config clone) yet was documented as supported (phase 5)

placement/stealth.py stealth_space; config_space. Operator decided stealth + devcontainer refuses (R13a amended).

<!-- fr:journal kind=finding scope=plan id=p5b-r3 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5b-r3 · finding [open] (reviewer: in scope) · stage 1 pinned before the ops-gap check, so a refused gap stayed stuck on the old pin (phase 5)

ops/gate.py stage_1 ensure_pin vs _refuse_an_ops_gap.

<!-- fr:journal kind=finding scope=plan id=p5b-r4 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=out -->
### p5b-r4 · finding [open] (reviewer: out of scope) · the read-write git common-dir mount already lets a container run code on the host and rewrite the fr ref; marker checks are defence in depth (phase 5)

Predates this change: every devcontainer workspace mounts the common dir read-write (hooksPath, fsmonitor).

<!-- fr:journal kind=finding scope=plan id=p5b-r5 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5b-r5 · finding [open] (reviewer: in scope) · a devcontainer acting for a feature with no recorded path refused on the host too (phase 5)

placement/recorded.py:47-54.

<!-- fr:journal kind=finding scope=plan id=p5b-r6 created=2026-12-01T12:01:50+00:00 phase=5 state=open review_scope=in -->
### p5b-r6 · finding [open] (reviewer: in scope) · no test covered refresh_artifact exhausting MAX_MOVES (phase 5)

ops/refresh.py.

<!-- fr:journal kind=review scope=plan id=review-p5 created=2026-12-01T12:01:50+00:00 phase=5 -->
### review-p5 · review · phase 5 review: two reviewers, 11 findings (9 in, 2 out) (phase 5)

Reviewer a checked every write path once the guard was removed (no product writes, own-path commits, trust/load, refresh, repo identity); reviewer b checked R13a's container-to-host trust and the p5-r1..r4 fixes. Fixes: ffefc7329..cc9e3883e, 498209df6..228495eae, 59e96cce8, 1bebadab6, 11a52dafb, 62347ae81; spec R13a added and amended (505f297ab, eca7a5562).

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: under quiet/stealth in devcontainer mode the in-container fr ops calls got an unmounted host path, so the stage failed at stage 1 (phase 5)

Quiet: devcontainer mounts the fr worktree at its host path and resolves it in-container (R13a, 498209df6, 59e96cce8); stealth: refused up front (1bebadab6). test_up_acting_for_a_feature_in_devcontainer_mode_records_and_mounts_the_checkout, test_stage_1_under_stealth_refuses_a_devcontainer_before_anything.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: stage 1's ops-gap check read the product PR head, so under quiet/stealth it always said 'not checked' (phase 5)

Gap read at the artifact pin; a missing spec refuses (83f6fee16). test_stage_1_refuses_an_ops_gap_the_artifact_branch_carries, test_stage_1_refuses_a_spec_missing_at_the_pin.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: refresh recorded the diffed tip while the checkout fast-forwarded past it (phase 5)

fast_forward_to(tip); a moved checkout is re-diffed (ff6d7e0a9). test_the_update_fast_forwards_to_the_diffed_tip_not_a_newer_one, test_a_checkout_moved_past_the_tip_is_diffed_again.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: docs over-claimed that the artifact branch is pushed only from stage 3 on (phase 5)

Docs state when stage 1-2 evidence reaches the remote (f9b3c468e).

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=open resolves=p5-r5 out_of_scope=true -->
### p5-r5-resolved · finding [out-of-scope] · resolves p5-r5: stage 8 under quiet/stealth runs bare fr archive --branch, which files none of the run's out-of-scope findings (phase 5)

Predates this change: fr archive under a placement (R25) has no issue filing; filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p5b-r1-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5b-r1 -->
### p5b-r1-resolved · finding [fixed] · resolves p5b-r1: recorded.py treated a missing derived checkout as 'in the container', so the host trusted a container-writable marker (phase 5)

Recorded path read only with container evidence (59e96cce8). test_on_the_host_a_missing_fr_worktree_is_derived_again_never_the_recorded_path.

<!-- fr:journal kind=finding scope=plan id=p5b-r2-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5b-r2 -->
### p5b-r2-resolved · finding [fixed] · resolves p5b-r2: stealth in a devcontainer could not work (in-container sync and push, unmounted config clone) yet was documented as supported (phase 5)

Stealth + devcontainer refuses at up and at stage 1/tester walk; docs updated (59e96cce8, 1bebadab6, 62347ae81). test_up_acting_for_a_feature_under_stealth_refuses_in_devcontainer_mode, test_the_tester_walk_under_stealth_refuses_a_devcontainer.

<!-- fr:journal kind=finding scope=plan id=p5b-r3-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5b-r3 -->
### p5b-r3-resolved · finding [fixed] · resolves p5b-r3: stage 1 pinned before the ops-gap check, so a refused gap stayed stuck on the old pin (phase 5)

A refused gap drops the pin this run took (11a52dafb). test_a_gap_refused_then_fixed_pins_the_fixed_tip, test_a_gap_refusal_keeps_a_pin_an_earlier_run_recorded.

<!-- fr:journal kind=finding scope=plan id=p5b-r4-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=open resolves=p5b-r4 out_of_scope=true -->
### p5b-r4-resolved · finding [out-of-scope] · resolves p5b-r4: the read-write git common-dir mount already lets a container run code on the host and rewrite the fr ref; marker checks are defence in depth (phase 5)

Predates this change: the common-dir mount; filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p5b-r5-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5b-r5 -->
### p5b-r5-resolved · finding [fixed] · resolves p5b-r5: a devcontainer acting for a feature with no recorded path refused on the host too (phase 5)

Refuses only inside the container (59e96cce8). test_on_the_host_a_devcontainer_with_no_recorded_path_resolves_as_before.

<!-- fr:journal kind=finding scope=plan id=p5b-r6-resolved created=2026-12-01T12:01:50+00:00 phase=5 state=fixed resolves=p5b-r6 -->
### p5b-r6-resolved · finding [fixed] · resolves p5b-r6: no test covered refresh_artifact exhausting MAX_MOVES (phase 5)

test_an_update_whose_checkout_keeps_moving_refuses_and_stays_pending.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr tester gate --artifact-pin could never succeed for a run with no devops gate, and its refusal pointed at fr ops gate

ops/placement.py required_pin; docs/tester-gate.md:55-56.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · SKILL and ops.md said the missing-pin refusal names the sha; it printed a <sha> placeholder

ops/placement.py missing_pin.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · stage-6 pass notes and tester messages named the ops/evidence branch under quiet and stealth

ops/gate.py:1817; tester/gate.py:511,520.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · the shape file left out journal/model.py and commands/ops_cmd.py

shape file.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · require_clean covered only the run's feature root while the pin reads every feature's fragments

ops/placement_writes.py:57-70.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · rebuild/resume bind-mounted the container-writable state's artifact_checkout on the host

isolation/local.py ~342, ~390.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-01T12:43:13+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · the driver's gate_blockers check reads the default-branch snapshot, not head-free, so PR-carried outcomes still discharge an automated gate-pass

triage/ledger.py _blockers; matches fr gate pass --run, which predates this change.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · Gate.finish rewrapped a code-2 StageFailed with code 1

ops/gate.py ~806.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · keep_partial's workspace lookup ran outside its best-effort try

ops/gate.py ~2408; tester/gate.py ~620.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-01T12:43:13+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · two R13 refusals swallowed the read error behind them

placement/recorded.py ~77; placement/quiet.py ~1046.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-01T12:43:13+00:00 state=open review_scope=out -->
### l-errors-r4 · finding [open] (reviewer: out of scope) · a malformed journal reads as [] so the driver's gate-held says 'no recorded outcome' instead of 'journal unreadable'

ops/holds.py:78, ops/evidence.py:121; the swallow predates this change.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-01T12:43:13+00:00 state=open review_scope=out -->
### l-errors-r5 · finding [open] (reviewer: out of scope) · _refuse_an_ops_gap's fail-open 'not checked' also swallowed the new artifact-pin read

ops/gate.py ~1034; the fail-open policy predates this change.

<!-- fr:journal kind=decision scope=plan id=d-tester-only-pin created=2026-12-01T12:43:13+00:00 -->
### d-tester-only-pin · decision · A tester-only run takes no --artifact-pin; its walk pins itself

A walk on its own evidence branch records the pin whenever its host state is untouched (tester.record_pin -> ensure_pin(fresh=untouched)); only a walk started before pins existed is stuck, and a new tester ledger entry would not unstick it. So --artifact-pin is refused there and the refusal names removing the walk's host state and re-running fr tester gate (6d1681993).

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-01T12:43:13+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy, errors, security — 12 findings (9 in, 3 out)

Three lens reviewers over 1ce3a17cc..HEAD with the shape file; nine in-scope fixes (6c5cd31f9, 15f43a4bc, 6b8d51305, 92fbf85f5, 3249f5432, 0d43788f0, 4e49327f5, 6d1681993, 675b056c1, 2607ecf0c).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr tester gate --artifact-pin could never succeed for a run with no devops gate, and its refusal pointed at fr ops gate

Tester-only runs take no --artifact-pin and the remedy names the walk's own pin; test_artifact_pin_on_a_tester_only_run_refuses_naming_the_walks_own_pin, test_a_tester_only_run_with_no_pin_names_its_own_remedy.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: SKILL and ops.md said the missing-pin refusal names the sha; it printed a <sha> placeholder

missing_pin prints the accepted sha or names stage 1; test_the_missing_pin_refusal_names_the_one_sha_it_accepts.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: stage-6 pass notes and tester messages named the ops/evidence branch under quiet and stealth

Gate.evidence_where; test_stage_6_pass_notes_name_the_artifact_branch_under_quiet, test_the_tester_walkers_messages_name_the_artifact_branch_under_quiet.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: the shape file left out journal/model.py and commands/ops_cmd.py

Shape file names both modules (6c5cd31f9).

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: require_clean covered only the run's feature root while the pin reads every feature's fragments

require_clean covers every feature's fragments; test_an_uncommitted_walk_in_another_features_fragment_refuses_the_stage_start.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: rebuild/resume bind-mounted the container-writable state's artifact_checkout on the host

mount_source recomputes on the host; test_a_tampered_state_value_never_reaches_the_mount.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-01T12:43:13+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: the driver's gate_blockers check reads the default-branch snapshot, not head-free, so PR-carried outcomes still discharge an automated gate-pass

Predates this change: fr gate pass --run reads the same non-head-free evidence, which the driver now matches; filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: Gate.finish rewrapped a code-2 StageFailed with code 1

test_finish_keeps_a_refusals_exit_code.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: keep_partial's workspace lookup ran outside its best-effort try

test_a_failed_workspace_lookup_never_replaces_a_stages_own_stop, test_a_failed_workspace_lookup_never_replaces_a_walks_result.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-01T12:43:13+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: two R13 refusals swallowed the read error behind them

test_an_unreadable_isolation_state_is_named_never_read_as_none, test_an_unreadable_cursor_is_named_in_the_acts_for_problem.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-01T12:43:13+00:00 state=open resolves=l-errors-r4 out_of_scope=true -->
### l-errors-r4-resolved · finding [out-of-scope] · resolves l-errors-r4: a malformed journal reads as [] so the driver's gate-held says 'no recorded outcome' instead of 'journal unreadable'

Predates this change: holds/evidence journal swallow; filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-01T12:43:13+00:00 state=open resolves=l-errors-r5 out_of_scope=true -->
### l-errors-r5-resolved · finding [out-of-scope] · resolves l-errors-r5: _refuse_an_ops_gap's fail-open 'not checked' also swallowed the new artifact-pin read

Reviewer tag kept: the fail-open policy predates this change. The new pin read is already made to refuse (4e49327f5); the operator confirms it fixed in a later resolution.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved-2 created=2026-12-01T12:43:35+00:00 state=fixed resolves=l-errors-r5 answered_by=operator -->
### l-errors-r5-resolved-2 · finding [fixed] · resolves l-errors-r5: _refuse_an_ops_gap's fail-open 'not checked' also swallowed the new artifact-pin read

Operator confirmed: fixed by 4e49327f5 — under an artifact checkout a failed ops-gap read at the pin refuses (exit 2); test_a_failed_read_at_the_artifact_pin_refuses_never_not_checked. Repo placement's older fail-open is unchanged.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved-2 created=2026-12-01T12:46:23+00:00 phase=1 state=open resolves=p1-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1880 -->
### p1-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1880] · resolves p1-r7: gate_cmd._refuse_on_blockers does not catch TestPlanInstanceError, so fr gate pass can end in a traceback (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1880.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved-2 created=2026-12-01T12:46:32+00:00 phase=2 state=open resolves=p2-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1881 -->
### p2-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1881] · resolves p2-r8: dying between push and set_pushed loses the lease, so the next stage 3 rebases and its push is refused (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1881.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved-2 created=2026-12-01T12:46:41+00:00 phase=3 state=open resolves=p3-r6 tracked_by=https://github.com/derio-net/super-fr/issues/1882 -->
### p3-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1882] · resolves p3-r6: stealth.find_run finds only live runs; an archived stealth run is not found, unlike quiet's R11 (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1882.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved-2 created=2026-12-01T12:46:52+00:00 phase=5 state=open resolves=p5-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1883 -->
### p5-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1883] · resolves p5-r5: stage 8 under quiet/stealth runs bare fr archive --branch, which files none of the run's out-of-scope findings (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1883.

<!-- fr:journal kind=finding scope=plan id=p5b-r4-resolved-2 created=2026-12-01T12:47:00+00:00 phase=5 state=open resolves=p5b-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1884 -->
### p5b-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1884] · resolves p5b-r4: the read-write git common-dir mount already lets a container run code on the host and rewrite the fr ref; marker checks are defence in depth (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1884.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-01T12:47:09+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1885 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1885] · resolves l-security-r3: the driver's gate_blockers check reads the default-branch snapshot, not head-free, so PR-carried outcomes still discharge an automated gate-pass

Filed at deliver as https://github.com/derio-net/super-fr/issues/1885.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved-2 created=2026-12-01T12:47:17+00:00 state=open resolves=l-errors-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1886 -->
### l-errors-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1886] · resolves l-errors-r4: a malformed journal reads as [] so the driver's gate-held says 'no recorded outcome' instead of 'journal unreadable'

Filed at deliver as https://github.com/derio-net/super-fr/issues/1886.

<!-- fr:journal kind=finding scope=plan id=followup-stealth-devcontainer created=2026-12-01T12:47:34+00:00 state=open review_scope=out -->
### followup-stealth-devcontainer · finding [open] (reviewer: out of scope) · Stealth gate workspaces cannot be devcontainers: running fr ops gate / fr tester gate for a stealth run inside a container needs the tracking repo's credentials in the container and the stealth config clone mounted

Operator decision d-stealth-devcontainer-refuse (spec R13a): this batch refuses stealth + devcontainer at fr isolation up --acts-for and at stage 1, naming FR_ISOLATION_TARGET=worktree. Supporting it needs: mounting the stealth tracking clone and its config clone at their host paths, skipping the in-container reachability check and sync (the host stage already syncs and pins), and pushing every stealth commit to the tracking repo from inside the container, with that repo's credentials in the container's secrets. Quiet + devcontainer is supported (R13a).

<!-- fr:journal kind=finding scope=plan id=followup-stealth-devcontainer-resolved created=2026-12-01T12:47:37+00:00 state=open resolves=followup-stealth-devcontainer out_of_scope=true -->
### followup-stealth-devcontainer-resolved · finding [out-of-scope] · resolves followup-stealth-devcontainer: Stealth gate workspaces cannot be devcontainers: running fr ops gate / fr tester gate for a stealth run inside a container needs the tracking repo's credentials in the container and the stealth config clone mounted

Scoped out by operator decision d-stealth-devcontainer-refuse; filed as a follow-up.

<!-- fr:journal kind=finding scope=plan id=followup-stealth-devcontainer-resolved-2 created=2026-12-01T12:47:46+00:00 state=open resolves=followup-stealth-devcontainer tracked_by=https://github.com/derio-net/super-fr/issues/1887 -->
### followup-stealth-devcontainer-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1887] · resolves followup-stealth-devcontainer: Stealth gate workspaces cannot be devcontainers: running fr ops gate / fr tester gate for a stealth run inside a container needs the tracking repo's credentials in the container and the stealth config clone mounted

Filed at deliver as https://github.com/derio-net/super-fr/issues/1887.
