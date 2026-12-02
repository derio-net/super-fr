<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-resilience

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a new pure module and a fragment; nothing existing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

functions added to the new module; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

one function added beside current_identity; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the old _installed_version helper and its importlib.metadata import were removed in the same change; nothing further

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

one error class, one walker and one early return in classify; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-11-30T20:54:49+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

one branch in the loop boundary; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · the newer-state R3 restart line and its _run_driver exec path have no test (phase 1)

the newer-state R3 restart line and its _run_driver exec path have no test

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None (phase 1)

_post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · newer_schema walks any .original attribute without an isinstance(BaseException) check (phase 1)

newer_schema walks any .original attribute without an isinstance(BaseException) check

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice (phase 1)

classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5) (phase 1)

the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5)

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver (phase 1)

running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-30T21:08:49+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · _ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class (phase 1)

_ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class

<!-- fr:journal kind=review scope=plan id=review-p1-1 created=2026-11-30T21:08:49+00:00 phase=1 -->
### review-p1-1 · review · phase 1 code review: 7 minor findings, all in scope, all fixed (phase 1)

Independent reviewer over 5035286e..bf4a78b (packages, tests, .changes): R1-R6 implemented as specified; no critical or important issues; seven minor robustness/coverage findings p1-r1..p1-r7, each verified against the code and fixed with a regression test.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: the newer-state R3 restart line and its _run_driver exec path have no test (phase 1)

tests/unit/test_triage_batch_drive_restart.py::test_a_newer_state_restart_says_so_and_execs_once drives the CLI with a pass whose collect raises NewerStateSchema (wrapped in ForgeReadError) and a newer installed identity: one exec, R3's newer-state line.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _post_merge reads installed_code (child process + fingerprint, up to 30s) even when start_code is None (phase 1)

wave_driver_recovery._post_merge reads the port only when start_code is set; test_a_driver_without_start_code_never_restarts now asserts the port is never called.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: newer_schema walks any .original attribute without an isinstance(BaseException) check (phase 1)

drive_errors.newer_schema walks an `original` only when it is a BaseException; test_the_walk_skips_an_original_that_is_no_exception.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: classify's newer-schema refusal drops said/FAIL_MESSAGE, so a fail_exit-wrapped error prints twice (phase 1)

classify sets said when exc carries FAIL_MESSAGE or said; test_a_fail_exit_wrapping_it_is_already_said (and a ForgeReadError wrap stays unsaid).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the paced rate-limit branch can read a ForgeReadError wrapping NewerStateSchema as a rate limit and retry (R5) (phase 1)

_loop skips the rate-limit branch when newer_schema(exc) is set; test_a_newer_state_forge_read_is_no_rate_limit_even_with_the_budget_gone (one pass, no wait, exit 2).

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: running() at _run_driver start is unguarded; an OSError while fingerprinting crashes the driver (phase 1)

_run_driver catches OSError, warns once, leaves start_code None; test_an_unfingerprintable_start_runs_on_without_restarting (no traceback, no exec, refusal exit 2).

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-30T21:08:49+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: _ledger_failure records DriverRefusal, not NewerStateSchema, as the exception class (phase 1)

_ledger_failure reads failure.original for both kinds; test_the_ledger_records_the_newer_schema_class.

<!-- fr:journal kind=decision scope=plan id=p2-release-port-name created=2026-11-30T21:24:46+00:00 phase=2 -->
### p2-release-port-name · decision · the release port is `release_now`, and it takes the holder's identity (phase 2)

DriverPorts.release_now (wired `_late("triage_cmd", "release_now")`, one line in triage_batch_cmd) because test_each_port_is_wired_to_its_own_name requires the field to name its target. release_now(scope, target, identity) takes the identity as a third argument: the lease was already removed locally, so the holder can only come from the driver's LeaseTerms.

<!-- fr:journal kind=decision scope=plan id=p2-unpushed-compare-excludes-lease created=2026-11-30T21:24:46+00:00 phase=2 -->
### p2-unpushed-compare-excludes-lease · decision · the R9 comparison ignores lease.yaml and needs a state repo (phase 2)

state_ref.unpushed_changes compares local_tree and ref_tree(read_base) without lease.yaml (the release removed it locally; the base still carries it until the push), and the driver warns only when scope-durable.yaml names a state repo; a scope with no state repo has no ref to be ahead of.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T21:24:46+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

one new gitseam function beside commit_tree_from_paths; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T21:24:46+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

release_lease_ref shares only _repo/_write_base with push_state; the recreate fallback must not be shared, so no real duplication

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-30T21:24:46+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

one new command function, one port line, one driver method split in two; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T21:29:50+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · release_lease warns 'remote lease was left to expire' on every clean stop of a scope with no state repo (phase 2)

release_lease warns 'remote lease was left to expire' on every clean stop of a scope with no state repo

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T21:29:50+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · release_lease_ref returns a bare literal, so the warning reason is '(nothing)'/'(lost)' instead of why (phase 2)

release_lease_ref returns a bare literal, so the warning reason is '(nothing)'/'(lost)' instead of why

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T21:29:50+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · release_lease/_warn_unpushed_state catch only TriageError; OSError can escape the soft stop (phase 2)

release_lease/_warn_unpushed_state catch only TriageError; OSError can escape the soft stop

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T21:29:50+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · release_lease returns before the R9 unpushed-state check when the local lease is not this holder's (phase 2)

release_lease returns before the R9 unpushed-state check when the local lease is not this holder's

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-30T21:29:50+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · unpushed_changes treats a recorded base missing from the clone as an empty tree, warning falsely (phase 2)

unpushed_changes treats a recorded base missing from the clone as an empty tree, warning falsely

<!-- fr:journal kind=review scope=plan id=review-p2-1 created=2026-11-30T21:29:50+00:00 phase=2 -->
### review-p2-1 · review · phase 2 code review: security argument holds; 1 important and 4 minor findings, all fixed (phase 2)

Independent reviewer over 748d2850..1e39b522: the release commit is a strict subset of the base tree, CAS exactly onto the base, no recreate, holder read from the base blob, privacy scan skipped correctly. Findings p2-r1 (false warning on local-only stop, important) and p2-r2..p2-r5 (minor), each verified against the code and fixed with a regression test.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T21:29:50+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: release_lease warns 'remote lease was left to expire' on every clean stop of a scope with no state repo (phase 2)

release_now returns ('local', ...) for a scope with no state repo or clone, and release_lease warns only on 'nothing'/'lost'; test_a_scope_with_no_state_repo_stops_silently.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T21:29:50+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: release_lease_ref returns a bare literal, so the warning reason is '(nothing)'/'(lost)' instead of why (phase 2)

release_lease_ref returns (outcome, reason) naming the cause (never fetched, base not in clone, no lease, unreadable lease, another holder's, remote refused, ref moved); test_each_release_outcome_says_why, test_a_moved_ref_says_another_writer_pushed.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T21:29:50+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: release_lease/_warn_unpushed_state catch only TriageError; OSError can escape the soft stop (phase 2)

release_lease, _warn_unpushed_state and release_now also catch OSError; test_an_os_error_in_the_release_is_a_warning_not_a_raise.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T21:29:50+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: release_lease returns before the R9 unpushed-state check when the local lease is not this holder's (phase 2)

release_lease runs _warn_unpushed_state on that path too; test_unpushed_state_is_named_even_when_the_local_lease_is_not_ours.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-30T21:29:50+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: unpushed_changes treats a recorded base missing from the clone as an empty tree, warning falsely (phase 2)

unpushed_changes returns False when the recorded base is not a commit in the clone; test_a_base_missing_from_the_clone_is_not_unpushed_state.

<!-- fr:journal kind=decision scope=plan id=p3-memo-key-repo-head created=2026-11-30T21:51:29+00:00 phase=3 -->
### p3-memo-key-repo-head · decision · the re-run memo is keyed (repo, head), not (repo, head, run_id, attempt) (phase 3)

The spec keys a finished verdict by run id and attempt, which are unknown until commit_checks is read, so a lookup keyed by them could not avoid the read. The memo keeps only final red verdicts, keyed (repo, head), plus the runs the driver already re-ran. A re-run is never memoised as a verdict, so the attempt-2 result is read afresh and judged red.

<!-- fr:journal kind=decision scope=plan id=p3-rerun-verdict-type-in-types created=2026-11-30T21:51:29+00:00 phase=3 -->
### p3-rerun-verdict-type-in-types · decision · RerunVerdict lives in batch_drive_types, re-used by ci_rerun (phase 3)

test_triage_drive_split.py requires batch_drive_types to import the standard library only, even under TYPE_CHECKING, and LivePr must carry the verdict. The dataclass is defined there; fr.triage.ci_rerun imports it.

<!-- fr:journal kind=decision scope=plan id=p3-rerun-already-done-waits created=2026-11-30T21:51:29+00:00 phase=3 -->
### p3-rerun-already-done-waits · decision · a re-run the driver made but the forge still shows at attempt 1 waits, never re-runs (phase 3)

The forge can lag after rerun-failed-jobs. The memo records each (repo, head, run) re-run, and read_verdict turns a rerun verdict whose runs were all re-run into wait, so a second POST (and its refusal read as a red hand-back) cannot happen.

<!-- fr:journal kind=discovery scope=plan id=p3-acceptance-rows-owed created=2026-11-30T21:51:29+00:00 phase=3 -->
### p3-acceptance-rows-owed · discovery · four acceptance rows of this spec are still not-implemented (phase 3)

fr acceptance check lists driver-restarts-on-new-code, driver-newer-state-stops-or-restarts, driver-lease-release-without-state and driver-reruns-cancelled-ci-once as not-implemented. Tests now exist for all four across phases 1-3; moving them is a set-status the orchestrator owns at deliver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T21:51:29+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

one method added to four client classes beside rerun_workflow_run, and one rename; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-30T21:51:29+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

a new pure module; nothing existing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-30T21:51:29+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

rerun_actions is shared by the batch and close-out branches from the start; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-30T21:51:29+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

the snapshot's two read sites share one helper (_cancelled_only); nothing to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · read_verdict makes red final per head on a read that is not finished (phase 3)

read_verdict makes red final per head on a read that is not finished

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · the wait after a POST has no bound, and a restart loses memo.done so a second POST is refused and handed back red while the re-run goes (phase 3)

the wait after a POST has no bound, and a restart loses memo.done so a second POST is refused and handed back red while the re-run goes

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md's example 'when a newer push replaced a run' is wrong (phase 3)

fr-wave-driver.md's example 'when a newer push replaced a run' is wrong

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md covers: does not name triage/ci_rerun.py or handback_plan.py (phase 3)

fr-wave-driver.md covers: does not name triage/ci_rerun.py or handback_plan.py

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · test gaps: summary.pending/done/stalled for ci-rerun; snapshot wiring; executor ci-rerun branch (phase 3)

test gaps: summary.pending/done/stalled for ci-rerun; snapshot wiring; executor ci-rerun branch

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · batch_drive.py's ci-rerun pending increment is redundant and its comment overstates its role (phase 3)

batch_drive.py's ci-rerun pending increment is redundant and its comment overstates its role

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-11-30T21:59:25+00:00 phase=3 state=open review_scope=out -->
### p3-r7 · finding [open] (reviewer: out of scope) · the board (needs_you, built from facts) still shows a cancelled-only PR the driver will re-run as a failing-ci Need (phase 3)

the board (needs_you, built from facts) still shows a cancelled-only PR the driver will re-run as a failing-ci Need

<!-- fr:journal kind=review scope=plan id=review-p3-1 created=2026-11-30T21:59:25+00:00 phase=3 -->
### review-p3-1 · review · phase 3 code review: R10-R16 as specified, the memo deviation sound; 6 minor in-scope findings fixed, 1 out of scope (phase 3)

Independent reviewer over df225fe8..c8f6f58f: R10/R11 rule by rule, errors caught locally, handed-back heads not read, pass state, R15 untouched, tripwires green. Findings p3-r1..p3-r6 (in scope) verified against the code and fixed with tests; p3-r7 out of scope (board Need predates this change).

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: read_verdict makes red final per head on a read that is not finished (phase 3)

ci_rerun.settled: red is memoised only when a gate failed and every check of its run finished; test_a_red_read_of_an_unsettled_run_is_not_final, test_a_live_read_with_no_failing_gate_is_not_final.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: the wait after a POST has no bound, and a restart loses memo.done so a second POST is refused and handed back red while the re-run goes (phase 3)

memo.done records when each run was re-run; a re-run unseen after RERUN_SHOWN_S (30 min) is handed back, said once; a refusal saying 'already running' records the run and waits; test_the_wait_after_a_rerun_is_bounded, test_an_already_running_refusal_waits_instead_of_handing_back.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: fr-wave-driver.md's example 'when a newer push replaced a run' is wrong (phase 3)

The example is now a job that ran out of time or a lost runner (also in ci_rerun.py's docstring); the paragraph names the 30-minute bound.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: fr-wave-driver.md covers: does not name triage/ci_rerun.py or handback_plan.py (phase 3)

covers: now names packages/fr/src/fr/triage/handback_plan.py and ci_rerun.py.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: test gaps: summary.pending/done/stalled for ci-rerun; snapshot wiring; executor ci-rerun branch (phase 3)

test_drive_pass_counts_a_ci_rerun_as_pending_work asserts not done and not stalled; test_a_ci_rerun_action_is_routed_to_the_rerun_executor drives WaveDriver._act; the snapshot read path is covered by test_the_driver_fills_rerun_only_for_a_failing_unhanded_head (handed flag, non-failing).

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: batch_drive.py's ci-rerun pending increment is redundant and its comment overstates its role (phase 3)

Kept as belt and braces; the comment now says a ci-rerun's batch is already in flight or closing and the count keeps that true if either changes.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-11-30T21:59:25+00:00 phase=3 state=open resolves=p3-r7 out_of_scope=true -->
### p3-r7-resolved · finding [out-of-scope] · resolves p3-r7: the board (needs_you, built from facts) still shows a cancelled-only PR the driver will re-run as a failing-ci Need (phase 3)

Not caused by this change: needs_you built its snapshot from facts before this PR and showed every failing PR as a Need; R1-R16 do not touch the board. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md said every stop releases the lease and the newer-state file cannot block a stop; a refusal keeps its lease and skipped R9

fr-wave-driver.md said every stop releases the lease and the newer-state file cannot block a stop; a refusal keeps its lease and skipped R9

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md's re-run conditions omitted the cancelled job

fr-wave-driver.md's re-run conditions omitted the cancelled job

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · shape file said 'R9 on every stop' while the code ran it only through release_lease

shape file said 'R9 on every stop' while the code ran it only through release_lease

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · installed_identity() failure was silent and the newer-schema refusal could give wrong advice

installed_identity() failure was silent and the newer-schema refusal could give wrong advice

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · R9 was never said on refusal stops or lease-less stops

R9 was never said on refusal stops or lease-less stops

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · _warn_unpushed_state swallowed its own failure

_warn_unpushed_state swallowed its own failure

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-11-30T22:11:27+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · 'remote lease was left to expire' was false for no lease, another holder's, and a landed push whose base write failed

'remote lease was left to expire' was false for no lease, another holder's, and a landed push whose base write failed

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-30T22:11:27+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy 3, errors 4, security none — all fixed

Three reviewers over the diff 5035286e..HEAD with the shape file: docs-accuracy (l-docs-accuracy-r1..r3), errors (l-errors-r1..r4), security (none: the lease-only release carries no new byte, CAS onto the base, no recreate; the re-run is int-cast, --yes only, gates from the base). Every finding fixed in code, docs, shape or spec, with tests.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-wave-driver.md said every stop releases the lease and the newer-state file cannot block a stop; a refusal keeps its lease and skipped R9

The paragraph now says a clean or restarting stop releases the lease, a refusal keeps it, and R9 runs on every stop (code changed to match: _run_driver calls warn_unpushed_state on a refusal).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md's re-run conditions omitted the cancelled job

The condition list now includes 'at least one job in it was cancelled' (ci_rerun.rerun_verdict, spec R11).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: shape file said 'R9 on every stop' while the code ran it only through release_lease

Code now runs R9 on every --yes stop (clean, refusal, no lease) and the shape names warn_unpushed_state and the per-outcome release line.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: installed_identity() failure was silent and the newer-schema refusal could give wrong advice

installed_identity returns IdentityUnread(reason); _post_merge says once why it could not read it; the newer-state refusal names the reason; spec R2 amended. Tests: test_installed_identity_says_why_it_could_not_be_read, test_an_unread_installed_identity_after_post_merge_is_said, test_an_unread_installed_identity_is_named_in_the_refusal.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: R9 was never said on refusal stops or lease-less stops

_run_driver runs warn_unpushed_state on a refusal; release_lease runs it when the driver holds no lease; spec R9 amended. Tests: test_a_refusal_stop_still_names_unpushed_state, test_a_driver_holding_no_lease_still_names_unpushed_state.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: _warn_unpushed_state swallowed its own failure

warn_unpushed_state says it could not tell, with the reason, and names fr triage state push; test_an_r9_check_that_cannot_be_made_says_so.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-11-30T22:11:27+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: 'remote lease was left to expire' was false for no lease, another holder's, and a landed push whose base write failed

release_lease_ref returns absent / foreign, and pushed with a note when _write_base fails; _release_line words each outcome; spec R8 amended. Tests: test_the_release_line_is_worded_per_outcome, test_a_landed_release_whose_base_write_fails_is_still_pushed.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved-2 created=2026-11-30T22:13:04+00:00 phase=3 state=open resolves=p3-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1847 -->
### p3-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1847] · resolves p3-r7: the board (needs_you, built from facts) still shows a cancelled-only PR the driver will re-run as a failing-ci Need (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1847.
