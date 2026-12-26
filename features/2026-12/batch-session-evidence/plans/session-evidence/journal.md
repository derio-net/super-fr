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

<!-- fr:journal kind=finding scope=plan id=se-review-1 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-1 · finding [open] (reviewer: in scope) · A log quoting two failing logs under -rA, or a nested unittest failure, is refused though the run passed; a failing -rA --tb=no run before a passing one can be accepted (phase 1)

suite_end.py: a quoted summary ended the report section, so the next quoted log was judged as the real run.

<!-- fr:journal kind=finding scope=plan id=se-review-2 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-2 · finding [open] (reviewer: in scope) · `0 failed` / `0 errors` counts as a failure, now anywhere in the log (phase 1)

suite_end._FAILURES matched a zero count, so a linter's line before a passing run refused the log.

<!-- fr:journal kind=finding scope=plan id=se-review-3 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-3 · finding [open] (reviewer: in scope) · The refused-resolution text gives advice that does not fit owed, refuted, deferred or plain open entries, and never says to drop --answered-by operator (phase 1)

journal/operator.py printed one FIX_INSTEAD text for every case.

<!-- fr:journal kind=finding scope=plan id=se-review-4 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-4 · finding [open] (reviewer: in scope) · `fr journal check` and the grow-or-hand-off question offer --answered-by operator without saying it needs a readable session (R3a) (phase 1)

commands/journal_cmd.py and run/leftovers.py Ask.refusal.

<!-- fr:journal kind=finding scope=plan id=se-review-5 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-5 · finding [open] (reviewer: in scope) · The Hermes reason printed for plain decisions, narrowings and lowered exits describes a rule about resolutions (phase 1)

operator.py quoted the parity row's scope note as the reason.

<!-- fr:journal kind=finding scope=plan id=se-review-6 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-6 · finding [open] (reviewer: in scope) · The docs omit omp's own PI_CODING_AGENT_DIR, which moves its store and which fr does not follow (R4) (phase 1)

Same for OpenCode's OPENCODE_DB, which the installed binary reads.

<!-- fr:journal kind=finding scope=plan id=se-review-7 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-7 · finding [open] (reviewer: in scope) · The gate notice says "X and Y moves the session store" when two variables are set (phase 1)

run/provenance.py.

<!-- fr:journal kind=finding scope=plan id=se-review-8 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-8 · finding [open] (reviewer: in scope) · P1.T4.S2 is ticked but the four acceptance rows still have no levels and status not-implemented (phase 1)

The step's record cannot carry an acceptance section, so the executor returned the levels instead.

<!-- fr:journal kind=finding scope=plan id=se-review-9 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=out -->
### se-review-9 · finding [open] (reviewer: out of scope) · deliver trusts the body of any exit-change-* decision, so a hand-written plain decision can cover a lowered exit (phase 1)

verification/baseline.py operator_covered; older than this change.

<!-- fr:journal kind=finding scope=plan id=se-review-10 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-10 · finding [open] (reviewer: in scope) · The refused-claim way forward is wrong for a finding already out of scope or already flagged as an unauthorized fix; it must say to reopen first (phase 1)

Second review. journal/operator.py _way_forward.

<!-- fr:journal kind=finding scope=plan id=se-review-11 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-11 · finding [open] (reviewer: in scope) · After any PASSES heading `quoting` is never cleared, so a passing -rA run, a failed run and a passing run are accepted (phase 1)

Second review. Brought in by the first fix of se-review-1.

<!-- fr:journal kind=finding scope=plan id=se-review-12 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-12 · finding [open] (reviewer: in scope) · The suite_end docstring names a pytest log that does not occur (-rA --tb=no with only a PASSES heading) (phase 1)

Second review.

<!-- fr:journal kind=finding scope=plan id=se-review-13 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-13 · finding [open] (reviewer: in scope) · An honest -rA/-rP log is refused when one captured test quotes a header-less -q run and a later one a failing run with a header (phase 1)

Third review. Brought in by the fix of se-review-11.

<!-- fr:journal kind=finding scope=plan id=se-review-14 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-14 · finding [open] (reviewer: in scope) · _way_forward gives wrong advice for findings tagged out: an open one is told to be fixed, a flagged run-authored one is sent back to a leftover (phase 1)

Third review.

<!-- fr:journal kind=finding scope=plan id=se-review-15 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-15 · finding [open] (reviewer: in scope) · The refusal of an unread narrowing claim advises dropping --narrows, which removes deliver's guard against closing the narrowed issue (phase 1)

Fifth review. record/apply.py.

<!-- fr:journal kind=finding scope=plan id=se-review-16 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-16 · finding [open] (reviewer: in scope) · fr journal check and the review-phase refusal tell the run to move its own unauthorized fix back out of scope, which makes it a leftover (phase 1)

Sixth review. commands/journal_cmd.py and run/evidence/journals.py.

<!-- fr:journal kind=finding scope=plan id=se-review-17 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-17 · finding [open] (reviewer: in scope) · A refused Hand off offers Grow, but recording Grow under the printed request id is refused as already existing (phase 1)

Seventh review. run/leftovers.py.

<!-- fr:journal kind=finding scope=plan id=se-review-18 created=2026-12-26T14:00:13+00:00 phase=1 state=open review_scope=in -->
### se-review-18 · finding [open] (reviewer: in scope) · The reopen command in the way forward fails as printed: it leaves out --kind, --scope, --slug, --title and --phase (phase 1)

Seventh review. journal/operator.py.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-26T14:00:13+00:00 phase=1 -->
### review-phase-1 · review · Phase 1 review: eighteen findings over seven rounds, none in the last (phase 1)

Independent reviewers over the spec and the diff at its time: PhaseReviewEvidence se-review-1 to se-review-9, PhaseReviewFixes se-review-10 to se-review-12, PhaseReviewThird se-review-13 and se-review-14, PhaseReviewFourth none, PhaseReviewFinal se-review-15, PhaseReviewClosing se-review-16, PhaseReviewSettled se-review-17 and se-review-18, PhaseReviewRunnable none. A finding p1-r<k> of a round is se-review-<k> here, because fr matches reviewer ids with the last round only. A change of the product code ends a review's ticket, so each round had a fresh reviewer. PhaseReviewFourth was started before its unit opened, so it does not count as evidence.

<!-- fr:journal kind=finding scope=plan id=se-review-1-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-1 -->
### se-review-1-resolved · finding [fixed] · resolves se-review-1: A log quoting two failing logs under -rA, or a nested unittest failure, is refused though the run passed; a failing -rA --tb=no run before a passing one can be accepted (phase 1)

After a PASSES heading only the last summary is judged (`quoting`). Test two-quoted-failing-logs. The two cases a log cannot show, a nested failing unittest and a failed -rA --tb=no run before a passing one, are named in the docstring.

<!-- fr:journal kind=finding scope=plan id=se-review-2-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-2 -->
### se-review-2-resolved · finding [fixed] · resolves se-review-2: `0 failed` / `0 errors` counts as a failure, now anywhere in the log (phase 1)

_FAILURES needs a count above zero. Test a-linters-zero-errors.

<!-- fr:journal kind=finding scope=plan id=se-review-3-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-3 -->
### se-review-3-resolved · finding [fixed] · resolves se-review-3: The refused-resolution text gives advice that does not fit owed, refuted, deferred or plain open entries, and never says to drop --answered-by operator (phase 1)

_way_forward has one text per case, and says to resolve without the claim where that works. Tests in test_unread_operator_claim.py for every state and for a fix of an out-of-scope finding.

<!-- fr:journal kind=finding scope=plan id=se-review-4-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-4 -->
### se-review-4-resolved · finding [fixed] · resolves se-review-4: `fr journal check` and the grow-or-hand-off question offer --answered-by operator without saying it needs a readable session (R3a) (phase 1)

Both messages say what they need and what works without it.

<!-- fr:journal kind=finding scope=plan id=se-review-5-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-5 -->
### se-review-5-resolved · finding [fixed] · resolves se-review-5: The Hermes reason printed for plain decisions, narrowings and lowered exits describes a rule about resolutions (phase 1)

The reason is why_unobservable's, as at every other gate; the rule stays in the parity row. Test test_the_reason_on_hermes_fits_a_plain_decision.

<!-- fr:journal kind=finding scope=plan id=se-review-6-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-6 -->
### se-review-6-resolved · finding [fixed] · resolves se-review-6: The docs omit omp's own PI_CODING_AGENT_DIR, which moves its store and which fr does not follow (R4) (phase 1)

The page names CLAUDE_CONFIG_DIR, OPENCODE_DB and PI_CODING_AGENT_DIR with the link to make for each.

<!-- fr:journal kind=finding scope=plan id=se-review-7-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-7 -->
### se-review-7-resolved · finding [fixed] · resolves se-review-7: The gate notice says "X and Y moves the session store" when two variables are set (phase 1)

moves_the_store words it once for the error and the notice. The notice test covers two variables.

<!-- fr:journal kind=finding scope=plan id=se-review-8-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-8 -->
### se-review-8-resolved · finding [fixed] · resolves se-review-8: P1.T4.S2 is ticked but the four acceptance rows still have no levels and status not-implemented (phase 1)

Levels and status set with fr acceptance set-status; the omp row cites its unit test and has strategy none.

<!-- fr:journal kind=finding scope=plan id=se-review-9-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-9 -->
### se-review-9-resolved · finding [fixed] · resolves se-review-9: deliver trusts the body of any exit-change-* decision, so a hand-written plain decision can cover a lowered exit (phase 1)

Fixed here because the brief asks for small findings to be fixed in this PR: the record engine refuses the ids exit-baseline and exit-change-* from anyone but fr verification set. Test test_a_hand_written_exit_record_is_refused.

<!-- fr:journal kind=finding scope=plan id=se-review-10-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-10 -->
### se-review-10-resolved · finding [fixed] · resolves se-review-10: The refused-claim way forward is wrong for a finding already out of scope or already flagged as an unauthorized fix; it must say to reopen first (phase 1)

The text says to reopen the run's own finding first. A test follows the advice and finds nothing left behind.

<!-- fr:journal kind=finding scope=plan id=se-review-11-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-11 -->
### se-review-11-resolved · finding [fixed] · resolves se-review-11: After any PASSES heading `quoting` is never cleared, so a passing -rA run, a failed run and a passing run are accepted (phase 1)

The next run's header clears `quoting`. Test ra-passed-then-failed-then-passed.

<!-- fr:journal kind=finding scope=plan id=se-review-12-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-12 -->
### se-review-12-resolved · finding [fixed] · resolves se-review-12: The suite_end docstring names a pytest log that does not occur (-rA --tb=no with only a PASSES heading) (phase 1)

Sentence removed; the captured log is a refused case.

<!-- fr:journal kind=finding scope=plan id=se-review-13-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-13 -->
### se-review-13-resolved · finding [fixed] · resolves se-review-13: An honest -rA/-rP log is refused when one captured test quotes a header-less -q run and a later one a failing run with a header (phase 1)

A section line after a summary shows that the summary was quoted. Test quoted-q-run-then-quoted-failing-log, and a real nested pytest log.

<!-- fr:journal kind=finding scope=plan id=se-review-14-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-14 -->
### se-review-14-resolved · finding [fixed] · resolves se-review-14: _way_forward gives wrong advice for findings tagged out: an open one is told to be fixed, a flagged run-authored one is sent back to a leftover (phase 1)

One rule, runs_own_finding, for leftover_ids and the text. Tests for both cases.

<!-- fr:journal kind=finding scope=plan id=se-review-15-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-15 -->
### se-review-15-resolved · finding [fixed] · resolves se-review-15: The refusal of an unread narrowing claim advises dropping --narrows, which removes deliver's guard against closing the narrowed issue (phase 1)

The text keeps the narrowing and drops the claim. The test follows it on every unread harness.

<!-- fr:journal kind=finding scope=plan id=se-review-16-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-16 -->
### se-review-16-resolved · finding [fixed] · resolves se-review-16: fr journal check and the review-phase refusal tell the run to move its own unauthorized fix back out of scope, which makes it a leftover (phase 1)

One rule, cure_without_operator, for the refused claim, fr journal check and the review-phase gate. Tests for a run's own finding and for another change's.

<!-- fr:journal kind=finding scope=plan id=se-review-17-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-17 -->
### se-review-17-resolved · finding [fixed] · resolves se-review-17: A refused Hand off offers Grow, but recording Grow under the printed request id is refused as already existing (phase 1)

_record_line names an id the journal does not hold. A test runs the printed line and the plan grows.

<!-- fr:journal kind=finding scope=plan id=se-review-18-resolved created=2026-12-26T14:00:13+00:00 phase=1 state=fixed resolves=se-review-18 -->
### se-review-18-resolved · finding [fixed] · resolves se-review-18: The reopen command in the way forward fails as printed: it leaves out --kind, --scope, --slug, --title and --phase (phase 1)

The text uses reopen_command, the whole line. A test runs it as printed.
