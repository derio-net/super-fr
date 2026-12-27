<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-review-convergence--review-convergence

<!-- fr:journal kind=finding scope=plan id=exec2-omp-restart created=2026-12-26T21:59:57+00:00 phase=1 state=fixed review_scope=in -->
### exec2-omp-restart · finding [fixed] (reviewer: in scope) · An omp child that outlived a restart read as never returned (phase 1)

When omp restarts while a subagent runs, the parent file records the child's `job_result` as
`aborted`, then a `custom` `subagent_reactivation` whose `data` is the child's id, and at the real
end a `custom_message` `async-result` with `details.jobs[]` of {jobId, type: task, status, agentId}.
omp_store._job_statuses read only the first, so staffing refused "no observed return from
Phase1Finisher" for a child that had finished (the loss of this phase's first return).
Now a reactivation reopens the child, and only a `task` job of an async-result after its last
reactivation that says `completed` finishes it. An aborted child never reactivated, a reactivated
one with no later completion, a completion before the reactivation and a completion naming another
child stay unfinished; the agent and prompt still come from the spawn's progress entry.
Capture tests/fixtures/omp/restart/main.jsonl (omp 19.8.14, redacted as the resume capture),
tests tests/unit/test_run_observed_omp_restart.py; commit 82412da20e.

<!-- fr:journal kind=decision scope=plan id=exec2-limit-module created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-limit-module · decision · The limit lives in run/review_limit.py, the count in run/fix_check.py (phase 1)

fix_check.py was near its thousand lines. rounds_used and MAX_ROUNDS = 3 stay there; the question,
the permission for one more round and the marking are review_limit.py. Three callers:
open_round, tickets.Decision.issue (so every way `advance` issues a review passes before_issue) and
the record engine (to_mark at a resolve).

<!-- fr:journal kind=decision scope=plan id=exec2-budget created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-budget · decision · An allowed round raises the limit by one and is recorded where it was used (phase 1)

The round's fix-check transition, or the new ticket's `extra_round`, keeps the request id and what
was allowed (`One more round`, or `unread` where fr could not read the session). grants() collects
them over the unit's attempts since its last completed one, so abandoning neither resets nor doubles
them. After an unread round, an operator later readable is still offered both options. A second
round beyond the limit without a readable answer is refused, and marking without one is refused.

<!-- fr:journal kind=decision scope=plan id=exec2-settled-at-issue created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-settled-at-issue · decision · A check answered before its review was abandoned still counts (phase 1)

A round is settled when the next one opens or the review resolves. Decision.issue
(review_limit.before_issue) reads a pending round of an abandoned attempt and writes its
`fix-checked` into that closed attempt, in the write that issues the next review. rounds_used counts
a failed attempt like an abandoned one. A review issued over the code the last attempt had checked
is no round (its reviewer was lost).

<!-- fr:journal kind=decision scope=plan id=exec2-request-binding created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-request-binding · decision · The request id is a digest of the run, the unit, the checked commit and the open findings (phase 1)

It is the same at `fix-check`, `advance` and `resolve`, so one answer serves whichever command runs
again. The request is kept in the git dir under the kind `review-rounds`, never committed. Its
answer is the newest one that names it (ask.newest_choice, also what run/leftovers.py reads).
Answers fr cannot pair with their question count as an unreadable session; a moved session store
is refused.

<!-- fr:journal kind=decision scope=plan id=exec2-marking created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-marking · decision · Marking happens inside the review's own step record, and its decision id is reserved (phase 1)

The record engine adds the decision (id = the request id, one `- <finding>` line each) and an
out-of-scope record per finding, answered by the operator, before anything lands on disk; a refusal
restores all of it. A resolve by flags at the limit asks too, then points to --record. No journal
verb or record may write an id starting `review-rounds-`. journal.model.known_open_defects is the
one reader: `deliver` skips those findings, the PR body lists them under `## Known open defects`
ahead of the findings and never cut for size, and closeout._read_feature also reads the debug
journal a planless run names, so close-out files them there too. Marking is refused while the code
is not the checked commit's (revert first).

<!-- fr:journal kind=decision scope=plan id=exec2-fixed-needs-a-check created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-fixed-needs-a-check · decision · In a review that went through a fix check, every finding recorded fixed needs a checker's fixed (phase 1)

fix_check.unchecked_fixes: each finding of the review's grammar journaled since it opened, the
checker's new ones included, needs a checker's last answer `fixed` before it can be recorded fixed.
A review without a fix check is judged as before (R18).

<!-- fr:journal kind=decision scope=plan id=exec2-void-stays-void created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-void-stays-void · decision · A voided round is never replaced by moving the code again (phase 1)

`fr run fix-check` refuses with the void when the pending round's checker named an unrelated change
or left a changed file to no finding; only abandon and reissue go on. The one cure short of that is
the same checker correcting its own block, because fr takes each agent's last answer; that is also
the way out when two checkers differ.

<!-- fr:journal kind=decision scope=plan id=exec2-who-counts created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-who-counts · decision · A resumed agent counts only as a first reviewer or earlier checker that did nothing since (phase 1)

Activity is measured from the agent's review (or the check of its last round): a tool call after an
answer is activity even with no new message. Only an agent first dispatched before the review's
first finding came back is a first reviewer, so an agent dispatched to fix whose report carries a
review-findings block never passes as one. One function (who_counts_refusal) builds R13's four
refusals for run/evidence/review.py and run/fix_check.py; implementers() is shared too.

<!-- fr:journal kind=decision scope=plan id=exec2-seal-without-stamp created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-seal-without-stamp · decision · A ticket's seal is computed as if the cursor were version 14 (phase 1)

The seal covered the version stamp, so the stamp-only hop to 15 would have broken every review held
across the upgrade. Tested end to end for a phase and a debug review (test_fix_check,
test_review_upgrade_in_flight).

<!-- fr:journal kind=decision scope=plan id=exec2-round-by-tree created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-round-by-tree · decision · Two rounds are the same when their code tree is (phase 1)

fr's own commits move HEAD but no code, so a reprinted round compares trees, not commits.

<!-- fr:journal kind=decision scope=plan id=exec2-every-answer created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-every-answer · decision · Checks of a reviewer's return read every answer it gave, not only the last (phase 1)

A reviewer resumed to check a fix answers twice, and its findings are in the first answer.
fix_check.returned_findings also reads the sessions the review and its rounds were opened in, so a
run handed to another session can still open a round.

<!-- fr:journal kind=discovery scope=plan id=exec2-readers-of-the-ticket-code created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-readers-of-the-ticket-code · discovery · Which readers of a ticket's code follow the checked commit (phase 1)

Checked commit: Ticket.product_changed (so input drift, check_supersession and boundary.prepare),
followup.reviewed_product (so the ops gate's review_covers), followup.pinned,
triage/cursor._proven_heads. As issued: the projected product_head and code_tree of
tickets.decide, the publication ancestry check, followup.delivered, tester/pre.py and the deliver
ticket in triage/cursor, which has no rounds.

<!-- fr:journal kind=discovery scope=plan id=exec2-resume-per-harness created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-resume-per-harness · discovery · A resume is readable on Claude Code and omp only (phase 1)

observed.RESUME_READABLE names the two, each tied by a test to a captured resume
(tests/fixtures/transcripts/claude-code-resume, tests/fixtures/omp/resume). OpenCode records a
resume as another dispatch of the same child and has no capture, so it offers fresh checkers only;
a whole review compares ChildDispatch.first_started there.

<!-- fr:journal kind=discovery scope=plan id=exec2-acceptance-levels created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-acceptance-levels · discovery · The levels the five acceptance rows can take (this step may not write them) (phase 1)

acceptance.yaml still has `levels: {}` and `status: not-implemented` for all five; the tests below
pass on 82412da20e.
- review-fix-check-resolves: unit tests/unit/test_fix_check_round.py; scenario
  tests/integration/test_scenarios.py#test_review_fix_check
- review-unrelated-change-voids: unit tests/unit/test_fix_check_round.py, tests/unit/test_who_counts.py;
  scenario #test_review_fix_check_refused
- review-rounds-end-with-the-operator: unit tests/unit/test_review_limit.py,
  tests/unit/test_closeout_planless_post.py; scenario #test_review_rounds_limit
- review-who-counts-before-dispatch: unit tests/unit/test_who_counts.py, tests/unit/test_agent_answers.py;
  scenario #test_review_resumed_reviewer
- review-upgrade-keeps-runs: unit tests/unit/test_fix_check.py, tests/unit/test_fix_check_round.py;
  scenario #test_review_upgrade_in_flight

<!-- fr:journal kind=discovery scope=plan id=exec2-for-phase-2 created=2026-12-26T21:59:57+00:00 phase=1 -->
### exec2-for-phase-2 · discovery · What phase 2 builds on (phase 1)

- review_limit.open_findings takes the findings of the newest attempt that returned any, plus what
  the journal holds open. Once abandoning keeps findings in the journal (R15), those arrive by the
  second way; a linked pair (same-as) must then count once there, in known_open_defects and in
  archive_followups.ends_of.
- review_limit.before_issue already reads the abandoned attempt's returns at the next issue; R15's
  writer wants the same fix_check.returned_findings and answers_of, at the abandon itself
  (`claim --abandoned`, `advance --redispatch`).
- fix_check.next_ids counts this attempt and the journal only, and the phase review's brief still
  says "k from 1" (R14).
- The refusal of closed_findings_witness still tells the driver to resolve an open finding as fixed,
  and the fr-goal and fr-debugging skills say nothing of fix checks or the limit yet (R17).
- tests/unit/review_flows.py and tests/scenarios/_sessions.sh (with _sessions.py) hold a review of
  each kind with its session.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-26T21:59:57+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Ticket.checked_head and checked_tree replace one-line reads of product_head and code_tree, and the stamp-only hop to 15 is new code; nothing was held twice.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-26T21:59:57+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

Written shared from the start: one implementers() and one who_counts_refusal() serve the whole-review check and the fix-check check.

<!-- fr:journal kind=finding scope=plan id=session-change-reviewer created=2026-12-27T02:01:52+00:00 phase=1 state=open review_scope=out -->
### session-change-reviewer · finding [open] (reviewer: out of scope) · After a change of session the held review's first reviewer is refused as never dispatched (phase 1)

Raised by reviewer P1ReviewE in the third review round as out of scope, with a probe on the phase, lens and debug reviews: verify_reviewer reads the dispatches of the current session only, so a review begun in one session and resolved in another needs a whole new reviewer. main does the same. It matters more now, because a review stays open longer.

<!-- fr:journal kind=finding scope=plan id=session-change-reviewer-resolved created=2026-12-27T02:02:00+00:00 state=open resolves=session-change-reviewer out_of_scope=true -->
### session-change-reviewer-resolved · finding [out-of-scope] · resolves session-change-reviewer: After a change of session the held review's first reviewer is refused as never dispatched

Not caused by this change; put to the operator whether to fix it here.
