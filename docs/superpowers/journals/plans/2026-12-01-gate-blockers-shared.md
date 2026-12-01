<!-- fr:journal-schema=4 -->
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
