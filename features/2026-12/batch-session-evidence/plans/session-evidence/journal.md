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

<!-- fr:journal kind=finding scope=plan id=se-lens-1 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-1 · finding [open] (reviewer: in scope) · 01-fr-goal.md says fr reads the session for three things, but it also checks screenshots, the walk and a phase holder's test log

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-2 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-2 · finding [open] (reviewer: in scope) · 01-fr-goal.md advises "Fix the finding instead" for every refused claim, which fits neither an out-of-scope finding, a narrowing nor a lowered exit

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-3 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-3 · finding [open] (reviewer: in scope) · docs/epics.md and the fr-wayfinding skill still describe an `advisory` notice this change removed

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-4 created=2026-12-26T15:32:29+00:00 state=open review_scope=out -->
### se-lens-4 · finding [open] (reviewer: out of scope) · docs/omp.md says a typed message counts as the answer without `ask`, but push and PR approvals and Grow or Hand off refuse it

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-5 created=2026-12-26T15:32:29+00:00 state=open review_scope=out -->
### se-lens-5 · finding [open] (reviewer: out of scope) · 01-fr-goal.md quotes fr-goal.yaml without saying that the excerpt is shortened

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-6 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-6 · finding [open] (reviewer: in scope) · On Claude Code the refusal of an unread claim names neither ~/.claude/projects nor a missing session id

Round 1, errors. run/observed.py why_unobservable.

<!-- fr:journal kind=finding scope=plan id=se-lens-7 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-7 · finding [open] (reviewer: in scope) · A failed pytest log with no recorded exit is refused quoting only the FAILURES heading, not the summary with the count

Round 1, errors. run/evidence/suite_end.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-8 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-8 · finding [open] (reviewer: in scope) · The reserved exit-id refusal names the wrong writer for exit-baseline and never says to use another id

Round 1, errors. record/apply.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-9 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-9 · finding [open] (reviewer: in scope) · A fenced yaml block in `fr verification set --reason` is read by `deliver` instead of fr's own block

Round 1, security. verification/baseline.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-10 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-10 · finding [open] (reviewer: in scope) · The shape file and the reserved-id refusal say only `fr verification set` writes these ids, but fr writes exit-baseline itself

Round 1, security.

<!-- fr:journal kind=finding scope=plan id=se-lens-11 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-11 · finding [open] (reviewer: in scope) · No test has a passing run followed by a collect-only or empty run

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-12 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-12 · finding [open] (reviewer: in scope) · No test log counts a pytest error

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-13 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-13 · finding [open] (reviewer: in scope) · The unittest cases miss Python 3.14's `NO TESTS RAN` and a failed run followed by a passing one

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-14 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-14 · finding [open] (reviewer: in scope) · No test covers a failing last run after a PASSES section

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-15 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-15 · finding [open] (reviewer: in scope) · The quoted-run counter is not pinned for one captured test that prints two failing logs in a row

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-16 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-16 · finding [open] (reviewer: in scope) · No test claims an owed entry as the operator on an unread session

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-17 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-17 · finding [open] (reviewer: in scope) · Four R3a messages have no test for the readable-session sentence and the way forward

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-18 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-18 · finding [open] (reviewer: in scope) · The omp `store` argument is tested only for a main session, not for a subagent

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-19 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-19 · finding [open] (reviewer: in scope) · The exit ids are reserved for decisions only, so a discovery named exit-baseline turns the lowered-exit guard off

Round 2, security. record/apply.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-20 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-20 · finding [open] (reviewer: in scope) · The moved-store text says to unset the variable and run again, which has no effect where each command gets a new shell

Round 2, errors. run/telemetry.py and run/provenance.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-21 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-21 · finding [open] (reviewer: in scope) · fr docs check fails: fr-brainstorming-and-plan.md covers the edited fr-wayfinding skill

Round 2, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-22 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-22 · finding [open] (reviewer: in scope) · 01-fr-goal.md says to reopen every finding the run owes before fixing it, though only one filed out of scope needs that

Round 2, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-23 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-23 · finding [open] (reviewer: in scope) · No test pins that a FAILURES or ERRORS heading refuses a log

Round 2, tests.

<!-- fr:journal kind=finding scope=plan id=se-lens-24 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-24 · finding [open] (reviewer: in scope) · The printed `unset X; <this command>` is denied by fr's shell guard when the command leads with `cd <worktree>`

Round 3, errors. Brought in by the fix of se-lens-20.

<!-- fr:journal kind=finding scope=plan id=se-lens-25 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-25 · finding [open] (reviewer: in scope) · 01-fr-goal.md leaves out omp's XDG_DATA_HOME and PI_CONFIG_DIR

Round 3, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-26 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-26 · finding [open] (reviewer: in scope) · 01-fr-goal.md leaves out omp's OMP_PROFILE, PI_PROFILE and PI_CODING_AGENT_SESSION_DIR

Round 4, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=se-lens-27 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-27 · finding [open] (reviewer: in scope) · The refusal of a pasted journal header says to indent the line, but the unverified note strips that indent, so a second operator entry is written

Round 4, errors. record/apply.py. The refusal came in round 3, for a weakness the security lens mentioned.

<!-- fr:journal kind=finding scope=plan id=se-lens-28 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-28 · finding [open] (reviewer: in scope) · Gate decisions skip the pasted-header check, so a --no-questions reason can write an exit-change entry decided by the operator

Round 4, errors. run/provenance.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-29 created=2026-12-26T15:32:29+00:00 state=open review_scope=in -->
### se-lens-29 · finding [open] (reviewer: in scope) · No test covers the gate reason as a writer of a pasted journal header

Round 4, tests.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-26T15:32:29+00:00 -->
### lens-review-1 · review · Lens review: 29 findings over four rounds, all fixed; none in the fifth

The four lenses docs-accuracy, errors, security and tests, started together in one `task` call each round: 18 findings, 5, 2, 4, then none. A finding l-<lens>-r<k> of an earlier round is se-lens-<k> here, because fr matches reviewer ids with the last round only. Two weaknesses the security lens mentioned without raising were closed too: a session id that is a path or a pattern, and a pasted journal header read back as an entry.

<!-- fr:journal kind=finding scope=plan id=se-lens-1-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-1 -->
### se-lens-1-resolved · finding [fixed] · resolves se-lens-1: 01-fr-goal.md says fr reads the session for three things, but it also checks screenshots, the walk and a phase holder's test log

The page names every use.

<!-- fr:journal kind=finding scope=plan id=se-lens-2-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-2 -->
### se-lens-2-resolved · finding [fixed] · resolves se-lens-2: 01-fr-goal.md advises "Fix the finding instead" for every refused claim, which fits neither an out-of-scope finding, a narrowing nor a lowered exit

The page has one way forward per case.

<!-- fr:journal kind=finding scope=plan id=se-lens-3-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-3 -->
### se-lens-3-resolved · finding [fixed] · resolves se-lens-3: docs/epics.md and the fr-wayfinding skill still describe an `advisory` notice this change removed

Both say that the entry itself notes an unverified answer.

<!-- fr:journal kind=finding scope=plan id=se-lens-4-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-4 -->
### se-lens-4-resolved · finding [fixed] · resolves se-lens-4: docs/omp.md says a typed message counts as the answer without `ask`, but push and PR approvals and Grow or Hand off refuse it

The page names the exceptions. Fixed here because the brief asks for small findings to be fixed in this PR.

<!-- fr:journal kind=finding scope=plan id=se-lens-5-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-5 -->
### se-lens-5-resolved · finding [fixed] · resolves se-lens-5: 01-fr-goal.md quotes fr-goal.yaml without saying that the excerpt is shortened

The page says that the excerpt is shortened. Fixed here for the same reason.

<!-- fr:journal kind=finding scope=plan id=se-lens-6-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-6 -->
### se-lens-6-resolved · finding [fixed] · resolves se-lens-6: On Claude Code the refusal of an unread claim names neither ~/.claude/projects nor a missing session id

The reason names the place, or the unset session id. The captured gate notice follows.

<!-- fr:journal kind=finding scope=plan id=se-lens-7-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-7 -->
### se-lens-7-resolved · finding [fixed] · resolves se-lens-7: A failed pytest log with no recorded exit is refused quoting only the FAILURES heading, not the summary with the count

The refusal quotes the summary where the log has one.

<!-- fr:journal kind=finding scope=plan id=se-lens-8-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-8 -->
### se-lens-8-resolved · finding [fixed] · resolves se-lens-8: The reserved exit-id refusal names the wrong writer for exit-baseline and never says to use another id

The text names the writer per id and says to use another id.

<!-- fr:journal kind=finding scope=plan id=se-lens-9-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-9 -->
### se-lens-9-resolved · finding [fixed] · resolves se-lens-9: A fenced yaml block in `fr verification set --reason` is read by `deliver` instead of fr's own block

fr reads the last block, which is its own. Test test_a_yaml_block_in_the_reason_is_not_read_as_frs_own.

<!-- fr:journal kind=finding scope=plan id=se-lens-10-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-10 -->
### se-lens-10-resolved · finding [fixed] · resolves se-lens-10: The shape file and the reserved-id refusal say only `fr verification set` writes these ids, but fr writes exit-baseline itself

Both name fr's own write at the spec review.

<!-- fr:journal kind=finding scope=plan id=se-lens-11-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-11 -->
### se-lens-11-resolved · finding [fixed] · resolves se-lens-11: No test has a passing run followed by a collect-only or empty run

Cases added in test_killed_suite.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-12-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-12 -->
### se-lens-12-resolved · finding [fixed] · resolves se-lens-12: No test log counts a pytest error

Cases an-error and an-error-then-passed, and a heading case.

<!-- fr:journal kind=finding scope=plan id=se-lens-13-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-13 -->
### se-lens-13-resolved · finding [fixed] · resolves se-lens-13: The unittest cases miss Python 3.14's `NO TESTS RAN` and a failed run followed by a passing one

Cases added in test_killed_suite.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-14-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-14 -->
### se-lens-14-resolved · finding [fixed] · resolves se-lens-14: No test covers a failing last run after a PASSES section

Case added in test_killed_suite.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-15-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-15 -->
### se-lens-15-resolved · finding [fixed] · resolves se-lens-15: The quoted-run counter is not pinned for one captured test that prints two failing logs in a row

Case added in test_killed_suite.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-16-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-16 -->
### se-lens-16-resolved · finding [fixed] · resolves se-lens-16: No test claims an owed entry as the operator on an unread session

Test added in test_unread_operator_claim.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-17-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-17 -->
### se-lens-17-resolved · finding [fixed] · resolves se-lens-17: Four R3a messages have no test for the readable-session sentence and the way forward

Tests added in test_unread_operator_claim.py.

<!-- fr:journal kind=finding scope=plan id=se-lens-18-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-18 -->
### se-lens-18-resolved · finding [fixed] · resolves se-lens-18: The omp `store` argument is tested only for a main session, not for a subagent

Test test_a_store_argument_is_read_from_an_omp_subagent_up_to_the_main_session.

<!-- fr:journal kind=finding scope=plan id=se-lens-19-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-19 -->
### se-lens-19-resolved · finding [fixed] · resolves se-lens-19: The exit ids are reserved for decisions only, so a discovery named exit-baseline turns the lowered-exit guard off

Every kind of entry is refused. Test test_a_hand_written_exit_record_is_refused.

<!-- fr:journal kind=finding scope=plan id=se-lens-20-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-20 -->
### se-lens-20-resolved · finding [fixed] · resolves se-lens-20: The moved-store text says to unset the variable and run again, which has no effect where each command gets a new shell

The text puts the removal on the call itself, `env -u X fr`.

<!-- fr:journal kind=finding scope=plan id=se-lens-21-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-21 -->
### se-lens-21-resolved · finding [fixed] · resolves se-lens-21: fr docs check fails: fr-brainstorming-and-plan.md covers the edited fr-wayfinding skill

The page is stamped in the docs review file; the check passes.

<!-- fr:journal kind=finding scope=plan id=se-lens-22-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-22 -->
### se-lens-22-resolved · finding [fixed] · resolves se-lens-22: 01-fr-goal.md says to reopen every finding the run owes before fixing it, though only one filed out of scope needs that

Reworded: fix it, and reopen first only if it was filed out of scope.

<!-- fr:journal kind=finding scope=plan id=se-lens-23-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-23 -->
### se-lens-23-resolved · finding [fixed] · resolves se-lens-23: No test pins that a FAILURES or ERRORS heading refuses a log

Cases failures-heading-then-passed and errors-heading-then-passed.

<!-- fr:journal kind=finding scope=plan id=se-lens-24-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-24 -->
### se-lens-24-resolved · finding [fixed] · resolves se-lens-24: The printed `unset X; <this command>` is denied by fr's shell guard when the command leads with `cd <worktree>`

`env -u X fr` works after a leading cd. The fourth round ran it through the real guard.

<!-- fr:journal kind=finding scope=plan id=se-lens-25-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-25 -->
### se-lens-25-resolved · finding [fixed] · resolves se-lens-25: 01-fr-goal.md leaves out omp's XDG_DATA_HOME and PI_CONFIG_DIR

Both are on the page's list.

<!-- fr:journal kind=finding scope=plan id=se-lens-26-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-26 -->
### se-lens-26-resolved · finding [fixed] · resolves se-lens-26: 01-fr-goal.md leaves out omp's OMP_PROFILE, PI_PROFILE and PI_CODING_AGENT_SESSION_DIR

All three are on the page's list, with the flags --profile and --session-dir.

<!-- fr:journal kind=finding scope=plan id=se-lens-27-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-27 -->
### se-lens-27-resolved · finding [fixed] · resolves se-lens-27: The refusal of a pasted journal header says to indent the line, but the unverified note strips that indent, so a second operator entry is written

The refusal is gone: JournalEntry indents such a line itself, and the note keeps the indent. Test test_a_pasted_entry_that_opens_an_unverified_decision_stays_text.

<!-- fr:journal kind=finding scope=plan id=se-lens-28-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-28 -->
### se-lens-28-resolved · finding [fixed] · resolves se-lens-28: Gate decisions skip the pasted-header check, so a --no-questions reason can write an exit-change entry decided by the operator

Fixed at the same place, for every writer of an entry.

<!-- fr:journal kind=finding scope=plan id=se-lens-29-resolved created=2026-12-26T15:32:29+00:00 state=fixed resolves=se-lens-29 -->
### se-lens-29-resolved · finding [fixed] · resolves se-lens-29: No test covers the gate reason as a writer of a pasted journal header

Test test_a_pasted_entry_in_a_gate_reason_stays_text.
