<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-session-evidence--session-evidence

<!-- fr:journal kind=decision scope=plan id=se-impl-binding-instead created=2026-12-26T12:07:33+00:00 phase=1 -->
### se-impl-binding-instead · decision · verify_operator_answer takes binding plus an `instead` text for the way forward (phase 1)

A resolution names fixing the finding, a narrowing decision names recording it as the agent's without --narrows, a lowered exit names keeping the exit. A moved store is caught inside verify_operator_answer, so record.apply and verification.set refuse it with no extra code.

<!-- fr:journal kind=decision scope=plan id=se-impl-fixture-at-home created=2026-12-26T12:07:33+00:00 phase=1 -->
### se-impl-fixture-at-home · decision · Tests reach an operator's answer through the harness's own place under the sandboxed HOME (phase 1)

conftest's one fixture removes the three variables and XDG_DATA_HOME. omp_fixture.lay_out(at_home=True), opencode_env(at_home=True), _invoke_measurable and test_run_cli use tests/unit/session_store.py; reader tests pass store=. Usage, dispatch and log tests keep their variable (R2).

<!-- fr:journal kind=decision scope=plan id=se-impl-scenario-step created=2026-12-26T12:07:33+00:00 phase=1 -->
### se-impl-scenario-step · decision · session-evidence.sh judges logs at a schema-2 step with `evidence: [tests]`, not a whole deliver (phase 1)

The step goes through the same read_suite_log gate deliver uses; driving a full run to deliver in a scenario costs far more and adds nothing to R5.

<!-- fr:journal kind=discovery scope=plan id=se-impl-logs-without-summary created=2026-12-26T12:07:33+00:00 phase=1 -->
### se-impl-logs-without-summary · discovery · About 50 test logs said only `n passed` or `ok`, which R5 now refuses (phase 1)

They became real pytest summaries (`N passed in Xs`); two captured gate outputs (tests/fixtures/run_verdict) took the new R3a wording.

<!-- fr:journal kind=discovery scope=plan id=se-impl-commit-order created=2026-12-26T12:07:33+00:00 phase=1 -->
### se-impl-commit-order · discovery · The R5 commit lands before the commit that updates the test logs (phase 1)

Commit 19b6eae897 alone fails those tests; the branch head is green. Squash-merge hides it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-26T12:07:33+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

Nothing left to clean once T4.S3 put every sandboxed store behind tests/unit/session_store.py; MovedStoreError is one class, raised in one place (answered_rounds_since).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-26T12:07:33+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

verify_operator_answer was split into the check and _why_unread while turning it binding; set.py lost its now-dead UNVERIFIED branch in the same step.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-26T12:07:33+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

suite_end's new helpers (_passes, _failed, _verdict, _shown) are each one rule; the walk stayed a single linear pass.
