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

<!-- fr:journal kind=discovery scope=plan id=phase1-review-round-1 created=2026-12-27T06:06:29+00:00 phase=1 -->
### phase1-review-round-1 · discovery · Review round 1 (P1ReviewA, P1ReviewB): 16 findings, all in scope, all fixed with a test (phase 1)

This run is driven by fr 11.7.9, which voids a review at every fix, so the first three rounds belong to
abandoned tickets and their findings are kept here by hand.
P1ReviewA: a checker's new finding was lost on a lens review; the writer of a fix could check it; a
checker passed as the whole review's reviewer; a second checker undid a void; an unreadable block was
ignored; a round was tied to its session; a fix left out of --fixes could not be checked; undoing a fix
did not release the review; a comma in a file name voided it; a pruned commit stopped advance;
reading answers took quadratic work.
P1ReviewB: reshape --reopen-debug reset the count; a debug run's marked findings were never filed under
repo placement; an answer given at advance was asked for again; unreadable was read as empty; three
guards had no test.
Fixed in 661b73dbc0 to afd597c628.

<!-- fr:journal kind=discovery scope=plan id=phase1-review-round-2 created=2026-12-27T06:06:29+00:00 phase=1 -->
### phase1-review-round-2 · discovery · Review round 2 (P1ReviewC, P1ReviewD): 12 distinct findings, all in scope, all fixed with a test (phase 1)

Undoing an answered fix erased its round, so the limit was never reached (found by both); findings were
lost when the session changed; two checkers with one id lost one finding; a formatting slip voided the
review; a malformed answer counted as differing; a repeated id blocked the resolve; an old lost
transcript made rounds count; advance advised to abandon a review with an open check; the order of
--fixes mattered; the operator was asked twice; a mark covered findings he never saw; a custom reviewer
step got stuck at the limit.
Fixed in 73fc1314df to 88886f5b76 by one classification of a round, run/rounds.py, that every caller asks.

<!-- fr:journal kind=discovery scope=plan id=phase1-review-round-3 created=2026-12-27T06:06:29+00:00 phase=1 -->
### phase1-review-round-3 · discovery · Review round 3 (P1ReviewE, P1ReviewF): 10 findings in scope, all fixed with a test, and 1 out of scope (phase 1)

A checker that followed the brief was refused under repo placement; fixes without a code change, or
with a forgotten id, or that removed a file a lens reviewer had read, got stuck; a slip in a findings
block had no cure; an emptied lens set and a lost transcript lost findings; the queue held a debug fix
that was taken back; the question did not say what marking undoes; a wrong count in one line.
Fixed in be01f56b58 to a5b7d00036. The one out of scope is session-change-reviewer.

<!-- fr:journal kind=decision scope=plan id=phase1-last-round created=2026-12-27T06:06:29+00:00 phase=1 -->
### phase1-last-round · decision · The operator chose to fix all of round 3 and then have one last round that reads only those fixes (phase 1)

Asked after round 3, with the choice between that, another full review, and filing eight of the ten. His
choice included that a way past a review or a lost finding is fixed and told to him, and that smaller
ones go into phase 2. The five findings of the last round are filed against phase 2, whose review they gate.

<!-- fr:journal kind=finding scope=plan id=p1g-r1 created=2026-12-27T06:06:29+00:00 phase=2 state=open review_scope=in -->
### p1g-r1 · finding [open] (reviewer: in scope) · A void round can be replaced by naming a finding its own checker raised about the unrelated change, so that change passes without a whole review, and fr prints the command (phase 2)

Proof and fix: P1ReviewG. run/rounds.py classify (`unnamed`) and run/fix_check.py open_round (`more`). Leave out findings raised by a check of this same change, earlier replaced rounds over the same code included, in the advice and in what fix-check accepts.

<!-- fr:journal kind=finding scope=plan id=p1g-r2 created=2026-12-27T06:06:29+00:00 phase=2 state=open review_scope=in -->
### p1g-r2 · finding [open] (reviewer: in scope) · A void round still cannot be cured by naming a forgotten finding that an earlier round had already answered fixed (phase 2)

run/rounds.py classify (`unnamed`) drops findings answered fixed. Count them as nameable, apart from those p1g-r1 excludes.

<!-- fr:journal kind=finding scope=plan id=p1g-r3 created=2026-12-27T06:06:29+00:00 phase=2 state=open review_scope=in -->
### p1g-r3 · finding [open] (reviewer: in scope) · A finding whose code fix was undone and which was then fixed without code can be neither checked nor recorded fixed, and the two refusals point at each other (phase 2)

run/fix_check.py _wanted, the branch on _went_through. Allow the round for named findings that are not answered fixed.

<!-- fr:journal kind=finding scope=plan id=p1g-r4 created=2026-12-27T06:06:29+00:00 phase=2 state=open review_scope=in -->
### p1g-r4 · finding [open] (reviewer: in scope) · A finding in a findings block fr cannot parse is lost silently when the same checker answers a later round over the same commits (phase 2)

run/checkers.py _answered_again. Report the broken block before the next round opens, or excuse it only when the later answer repeats its ids.

<!-- fr:journal kind=finding scope=plan id=p1g-r5 created=2026-12-27T06:06:29+00:00 phase=2 state=open review_scope=in -->
### p1g-r5 · finding [open] (reviewer: in scope) · When the reviewed commit is missing from the queue's clone, a debug run is held as read again later for good instead of being told to reopen the debug step (phase 2)

triage/cursor.py _covers through leads in triage/gitseam.py. When the commit is still missing after the refresh, answer not covered.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-27T06:06:29+00:00 phase=1 lens=errors step=review-phase -->
### lens-errors-1 · lens · Three phase reviewers asked for it: unreadable, malformed, void and empty answers were mixed up more than once, and refusals named steps that were refused in turn (phase 1)

<!-- fr:journal kind=review scope=plan id=phase1-review created=2026-12-27T06:06:29+00:00 phase=1 -->
### phase1-review · review · Phase 1 reviewed in four rounds; the last one read the fixes of the third and raised p1g-r1 to p1g-r5 (phase 1)

Reviewer P1ReviewG, over 88886f5b76..a5b7d00036. All eleven findings of round 3 are settled for the cases
reported. It raised five new ones, all in scope and all filed against phase 2. p1g-r1 is a way past
the review and p1g-r4 loses a finding; the other three strand rare honest runs. It looked for product code
hidden in bookkeeping paths, implementers let in through another session and unread code let through by the
queue, and found none. One test failed once for the fixer and not in 24 further builds; its cause is not known.

<!-- fr:journal kind=finding scope=plan id=session-change-reviewer-resolved-2 created=2026-12-27T06:06:29+00:00 phase=1 state=fixed resolves=session-change-reviewer answered_by=operator -->
### session-change-reviewer-resolved-2 · finding [fixed] · resolves session-change-reviewer: After a change of session the held review's first reviewer is refused as never dispatched (phase 1)

The operator chose to fix it in this PR. The first reviewer is looked up over all sessions of the review: 5a5c4240f9, test_review_honest_runs.py test_the_first_reviewer_counts_after_the_session_changed.

<!-- fr:journal kind=decision scope=plan id=exec3-p2-lineage-module created=2026-12-27T08:22:05+00:00 phase=2 -->
### exec3-p2-lineage-module · decision · R14 to R16 live in run/review_lineage.py, and the findings an abandon keeps are written by the cursor save (phase 2)

keep() does not write the journal itself. It holds the entries in the command's RunWrites, and
writes.save_run_state_noted writes them just before the cursor. If either write fails, both files are restored, so an
abandon that is refused or crashes leaves nothing on disk. Both `claim --abandoned` and `advance --redispatch`
(through review_limit.before_issue) keep this way. The ticket that `advance` issues pins the journal text including the
kept entries (tickets.Decision.issue). An earlier attempt's returns end at the current attempt's dispatch, which fr
stamps to the second.

<!-- fr:journal kind=decision scope=plan id=exec3-p2-superseded-one-reader created=2026-12-27T08:22:05+00:00 phase=2 -->
### exec3-p2-superseded-one-reader · decision · journal.model.superseded is the one reader of same-as links; every reader that lists findings one by one asks it (phase 2)

The fold gives an older finding the newer one's state. Each reader that lists or files findings one at a time shows
only the newest finding of a line: open_finding_ids, leftover_ids, known_open_defects, ends_of, closeout,
evidence/journals, the PR body, unaccounted, and now `fr journal check`'s deferred and out-of-scope lists and the debug
stub (commit 8ee23f0b08). An operator's mark on a finding also covers the finding it came back as.

<!-- fr:journal kind=decision scope=plan id=exec3-p2-rounds-limit-scenario created=2026-12-27T08:22:05+00:00 phase=2 -->
### exec3-p2-rounds-limit-scenario · decision · review-rounds-limit's second reviewer now returns the next id with a link, as R14 requires (phase 2)

Phase 1's scenario had reviewer-2 return d-r1 again after a reissue. R14 refuses that now. The reviewer returns
`d-r2 ... (same as d-r1)` instead, and the marked known open defect is d-r2, the newest finding of the line.
To make this possible, resolve_review in tests/scenarios/_sessions.sh accepts an optional `<id>:<state>:<same as>`.

<!-- fr:journal kind=discovery scope=plan id=exec3-p2-acceptance-levels created=2026-12-27T08:22:05+00:00 phase=2 -->
### exec3-p2-acceptance-levels · discovery · The levels the seven acceptance rows can take (this step may not write rows) (phase 2)

review-fix-check-resolves: unit tests/unit/test_fix_check_answers.py, test_review_rounds.py; scenario tests/scenarios/review-fix-check.sh.
review-unrelated-change-voids: unit tests/unit/test_review_last_round.py, test_review_rounds.py; scenario tests/scenarios/review-fix-check-refused.sh.
review-rounds-end-with-the-operator: unit tests/unit/test_review_limit.py; scenario tests/scenarios/review-rounds-limit.sh.
review-reissue-keeps-findings: unit tests/unit/test_review_lineage.py; scenario tests/scenarios/review-reissue-lineage.sh.
review-who-counts-before-dispatch: unit tests/unit/test_who_counts*.py, test_review_honest_runs.py; scenario tests/scenarios/review-resumed-reviewer.sh.
review-upgrade-keeps-runs: unit tests/unit/test_migration_runner.py, test_review_lineage.py (the journal and record hops); scenario tests/scenarios/review-upgrade-in-flight.sh.
review-one-procedure-everywhere: scenario tests/scenarios/review-one-procedure.sh (the skills and their mirrors against the printed refusal, brief and question at the limit).
All seven scenarios pass against this branch's installed fr.

<!-- fr:journal kind=discovery scope=plan id=exec3-p2-numstat-flake created=2026-12-27T08:22:05+00:00 phase=2 -->
### exec3-p2-numstat-flake · discovery · The numstat ValueError is not explained by reading proportionality._changes; left as it is (phase 2)

`git diff -z --no-renames --numstat` gives `added<TAB>deleted<TAB>path<NUL>` for every path. A record without a tab
appears only in rename or copy output, and --no-renames turns that off. Reading the function does not show how
`expected 3, got 1` could happen, so it was left unchanged, as the brief asks.

<!-- fr:journal kind=finding scope=plan id=p1g-r1-resolved created=2026-12-27T08:22:05+00:00 phase=2 state=fixed resolves=p1g-r1 -->
### p1g-r1-resolved · finding [fixed] · resolves p1g-r1: A void round can be replaced by naming a finding its own checker raised about the unrelated change, so that change passes without a whole review, and fr prints the command (phase 2)

c1c70bb35d; tests/unit/test_review_last_round.py::test_a_finding_raised_about_the_unrelated_change_does_not_cure_its_void and ::test_what_a_replaced_void_rounds_checker_raised_is_kept_and_names_nothing, passed

<!-- fr:journal kind=finding scope=plan id=p1g-r2-resolved created=2026-12-27T08:22:05+00:00 phase=2 state=fixed resolves=p1g-r2 -->
### p1g-r2-resolved · finding [fixed] · resolves p1g-r2: A void round still cannot be cured by naming a forgotten finding that an earlier round had already answered fixed (phase 2)

c1c70bb35d; tests/unit/test_review_last_round.py::test_a_finding_checked_fixed_before_may_be_named_to_cure_a_void, passed

<!-- fr:journal kind=finding scope=plan id=p1g-r3-resolved created=2026-12-27T08:22:05+00:00 phase=2 state=fixed resolves=p1g-r3 -->
### p1g-r3-resolved · finding [fixed] · resolves p1g-r3: A finding whose code fix was undone and which was then fixed without code can be neither checked nor recorded fixed, and the two refusals point at each other (phase 2)

c1c70bb35d; tests/unit/test_review_last_round.py::test_a_finding_fixed_without_code_after_its_code_fix_was_undone_is_checked, passed

<!-- fr:journal kind=finding scope=plan id=p1g-r4-resolved created=2026-12-27T08:22:05+00:00 phase=2 state=fixed resolves=p1g-r4 -->
### p1g-r4-resolved · finding [fixed] · resolves p1g-r4: A finding in a findings block fr cannot parse is lost silently when the same checker answers a later round over the same commits (phase 2)

c1c70bb35d; tests/unit/test_review_last_round.py::test_a_findings_block_fr_cannot_parse_stands_until_a_later_answer_repeats_its_ids, passed

<!-- fr:journal kind=finding scope=plan id=p1g-r5-resolved created=2026-12-27T08:22:05+00:00 phase=2 state=fixed resolves=p1g-r5 -->
### p1g-r5-resolved · finding [fixed] · resolves p1g-r5: When the reviewed commit is missing from the queue's clone, a debug run is held as read again later for good instead of being told to reopen the debug step (phase 2)

808f9f7dcb; tests/unit/test_triage_planless_debug.py::test_a_reviewed_commit_the_clone_does_not_hold_sends_the_run_back_to_its_debug_step, passed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-27T08:22:05+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

run/review_lineage.py was written as the one shared place for ids from the start; fix_check.next_ids asks it rather than counting, which removed the only duplicate, so nothing was left to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-27T08:22:05+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

Words, manifest comments and scenarios only; the one helper change (resolve_review takes an optional same-as) is the smallest that serves both scenarios, so nothing was left to clean.

<!-- fr:journal kind=finding scope=plan id=held-review-resolve-advice created=2026-12-27T13:38:35+00:00 phase=2 state=open review_scope=out -->
### held-review-resolve-advice · finding [open] (reviewer: out of scope) · The open-findings refusal prints a command that fails while a phase or debug review is held (phase 2)

Raised by reviewer P2ReviewA (p2a-r12) as out of scope: the refusal prints 'fr journal resolve ... --state fixed', which answers 'use the issued step record; cannot amend this input' while the review holds that journal. main does the same. The step record's resolves entry is what works.

<!-- fr:journal kind=finding scope=plan id=held-review-resolve-advice-resolved created=2026-12-27T13:38:45+00:00 state=open resolves=held-review-resolve-advice out_of_scope=true -->
### held-review-resolve-advice-resolved · finding [out-of-scope] · resolves held-review-resolve-advice: The open-findings refusal prints a command that fails while a phase or debug review is held

Not caused by this change; put to the operator whether to fix it here.

<!-- fr:journal kind=discovery scope=plan id=phase2-review-round-1 created=2026-12-27T15:45:56+00:00 phase=2 -->
### phase2-review-round-1 · discovery · Review round 1 (P2ReviewA): 11 findings in scope, all fixed with a test, and 1 out of scope (phase 2)

This run is driven by fr 11.7.9, which voids a review at every fix, so the first three rounds belong to
abandoned tickets and their findings are kept here by hand.
Where fr cannot read returns, a reissued review could never close a fixed finding; the journal's version
hop broke every phase or debug review held across an upgrade; a review reissued with --redispatch got stuck
after a fix check; findings in an unreadable block or under a clashing id were lost at an abandon; a link was
lost at a second abandon; any step's record could link findings; a broken block was excused too easily; a link
with a full stop was not read; a closed earlier finding called fixed blocked the resolve; a finding whose lens
left the set was in no brief; two readers counted a linked pair twice.
Fixed in 43430626a8 to ae060f70b5. The one out of scope is held-review-resolve-advice.

<!-- fr:journal kind=discovery scope=plan id=phase2-review-round-2 created=2026-12-27T15:45:56+00:00 phase=2 -->
### phase2-review-round-2 · discovery · Review round 2 (P2ReviewB): 3 findings in scope, all fixed with a test (phase 2)

A checker's slip could no longer be corrected once a second round was open; a finding that came back with the
words of a closed one was dropped at the abandon; a finding closed as fixed between abandon and reissue needed
no reviewer's word. Fixed in eafe7fdf8a to fa067bd0e2.

<!-- fr:journal kind=discovery scope=plan id=phase2-review-round-3 created=2026-12-27T15:45:56+00:00 phase=2 -->
### phase2-review-round-3 · discovery · Review round 3 (P2ReviewC): 1 finding in scope, fixed with a test after the operator allowed one more round (phase 2)

A reviewer that reused an earlier id was refused for ever, also after correcting it as fr asked. Fixed in
d0c085a572, together with four neighbouring refusals whose own correction was refused.

<!-- fr:journal kind=finding scope=plan id=p2d-r1 created=2026-12-27T15:45:56+00:00 phase=2 state=open review_scope=in -->
### p2d-r1 · finding [open] (reviewer: in scope) · A finding vanishes with exit 0 and no word when a checker's newer answer to the same round, the second reviewer of an id clash, or a lens reviewer before any fix check leaves it out (phase 2)

Proof and proposed fix: super-fr#2278.

<!-- fr:journal kind=finding scope=plan id=p2d-r2 created=2026-12-27T15:45:56+00:00 phase=2 state=open review_scope=in -->
### p2d-r2 · finding [open] (reviewer: in scope) · After a reissue, a reviewer that returned a finding as come back and then says the earlier one is fixed leaves no id to name, so the committed fix can no longer get a fix check (phase 2)

Proof and proposed fix: super-fr#2279.

<!-- fr:journal kind=decision scope=plan id=phase2-ends-with-two-issues created=2026-12-27T15:45:56+00:00 phase=2 -->
### phase2-ends-with-two-issues · decision · The operator ended phase 2's review and chose to track its last two findings instead of fixing them here (phase 2)

Asked after the extra round, with the choice between fixing both and one more round, fixing only p2d-r1, and
stopping. He chose to stop: both go into follow-up issues in derio-net/super-fr, and the run goes on to
the lens reviews. p2d-r1 loses a finding now and then; p2d-r2 is a rare dead end. Neither lets unread code pass.

<!-- fr:journal kind=review scope=plan id=phase2-review created=2026-12-27T15:45:56+00:00 phase=2 -->
### phase2-review · review · Phase 2 reviewed in four rounds; the last one confirmed the last two fixes and raised p2d-r1 and p2d-r2 (phase 2)

Reviewer P2ReviewD, over 3ea2fc14e6..c01d825482: both fixes hold on the phase, lens and debug reviews, and
54 of the 86 tests of the two new files fail without them. The changed refusals are true and work. Named but not
raised: a reviewer that puts two findings under one reused id in successive answers loses the first, and the
refusal for a finding missing from the journal still suggests a command that is refused while the review is held.

<!-- fr:journal kind=finding scope=plan id=held-review-resolve-advice-resolved-2 created=2026-12-27T15:45:56+00:00 phase=2 state=fixed resolves=held-review-resolve-advice answered_by=operator -->
### held-review-resolve-advice-resolved-2 · finding [fixed] · resolves held-review-resolve-advice: The open-findings refusal prints a command that fails while a phase or debug review is held (phase 2)

The operator chose to fix it in this PR. The refusal names the record's resolves entry while a ticket holds the journal: c01d825482, tests/unit/test_review_open_findings_advice.py.

<!-- fr:journal kind=finding scope=plan id=p2d-r1-resolved created=2026-12-27T15:45:56+00:00 phase=2 state=open resolves=p2d-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2278 -->
### p2d-r1-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2278] · resolves p2d-r1: A finding vanishes with exit 0 and no word when a checker's newer answer to the same round, the second reviewer of an id clash, or a lens reviewer before any fix check leaves it out (phase 2)

Tracked instead of fixed here, by the operator's decision phase2-ends-with-two-issues.

<!-- fr:journal kind=finding scope=plan id=p2d-r2-resolved created=2026-12-27T15:45:56+00:00 phase=2 state=open resolves=p2d-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2279 -->
### p2d-r2-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2279] · resolves p2d-r2: After a reissue, a reviewer that returned a finding as come back and then says the earlier one is fixed leaves no id to name, so the committed fix can no longer get a fix check (phase 2)

Tracked instead of fixed here, by the operator's decision phase2-ends-with-two-issues.

<!-- fr:journal kind=discovery scope=plan id=lens-review-round-1 created=2026-12-27T18:34:10+00:00 -->
### lens-review-round-1 · discovery · Lens round 1 over the whole diff: 16 findings in scope, all fixed, code findings with a test

fr 11.7.9, which drives this run, voids a review at every fix, so this round belongs to an abandoned ticket
and its findings are kept here by hand.
Security (LensSecurity), 1: a change called unrelated with a reason after the path passed by a second checker.
Errors (LensErrors), 5: a lost session read as no findings; a draft and a journal that do not parse were taken
for empty; a round opened without its lens text; a refusal printed a quoted line as markup.
Docs (LensDocs), 7: statements on five pages that the code does not bear out.
Tests (LensTests), 3: no held review on omp, no failed review issued again, no plain-text agent.
Fixed in 373dae1b1f to f6b7a72457.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · A checker that calls a changed file unrelated in a list under `unrelated:`, in a finding's files column, or as `unrelated files:` or `unrelated -` is still read as malformed, so a second checker's answer resolves the review and the unrelated change passes

Proof and proposed fix: super-fr#2281.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · The shape file's list of round states omits `unclear`

Raised by three lenses (also l-errors-r7 and l-tests-r4).

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · At an abandon with unreadable returns, a draft step record with a repeated `journal:` key, a finding without a usable id or an item that is no mapping is still reported as kept as open (none), and its findings are lost

Proof and proposed fix: super-fr#2282.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The shape file lists six round states and leaves out `unclear`

The same as l-security-r3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · pr_body.py writes `filed at close-out` after every known open defect in the PR body, also where fr files no issue

Proof and proposed fix: super-fr#2283.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-27T18:34:10+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The shape file lists six states of a fix-check round and omits `unclear`

The same as l-security-r3.

<!-- fr:journal kind=decision scope=plan id=lens-review-ends-with-three-issues created=2026-12-27T18:34:10+00:00 -->
### lens-review-ends-with-three-issues · decision · The operator chose to deliver and to track the last three code findings instead of fixing them here

Asked after the second lens round, with the choice between fixing all three with one more short round and
delivering now with a follow-up issue for each. He was told that l-security-r2 is a way past the review that
the released fr does not have. He chose to deliver: super-fr#2281, #2282 and #2283.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-27T18:34:10+00:00 -->
### lens-review · review · Four lenses over the feature in two rounds; the second read the fixes of the first and left three findings to follow-up issues

Round 2, over c01d825482..f6b7a72457: security raised l-security-r2 and r3, errors l-errors-r6 and r7, docs
l-docs-accuracy-r8, tests l-tests-r4. The findings of round 1 are settled, but for the rest that r2 and r6 name.
The shape file is corrected. Named but not raised: a lost transcript of the checker that said unrelated, a
journal that is not UTF-8, an extra record in the omp test helper, and two mutations no test catches.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-27T18:34:10+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: The shape file's list of round states omits `unclear`

The shape file names `unclear`: 8b9e77c3ea on the fr branch.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-27T18:34:10+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The shape file lists six round states and leaves out `unclear`

The shape file names `unclear`: 8b9e77c3ea on the fr branch.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-27T18:34:10+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The shape file lists six states of a fix-check round and omits `unclear`

The shape file names `unclear`: 8b9e77c3ea on the fr branch.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-27T18:34:10+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2281 -->
### l-security-r2-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2281] · resolves l-security-r2: A checker that calls a changed file unrelated in a list under `unrelated:`, in a finding's files column, or as `unrelated files:` or `unrelated -` is still read as malformed, so a second checker's answer resolves the review and the unrelated change passes

Tracked instead of fixed here, by the operator's decision lens-review-ends-with-three-issues.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-27T18:34:10+00:00 state=open resolves=l-errors-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2282 -->
### l-errors-r6-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2282] · resolves l-errors-r6: At an abandon with unreadable returns, a draft step record with a repeated `journal:` key, a finding without a usable id or an item that is no mapping is still reported as kept as open (none), and its findings are lost

Tracked instead of fixed here, by the operator's decision lens-review-ends-with-three-issues.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-27T18:34:10+00:00 state=open resolves=l-docs-accuracy-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2283 -->
### l-docs-accuracy-r8-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2283] · resolves l-docs-accuracy-r8: pr_body.py writes `filed at close-out` after every known open defect in the PR body, also where fr files no issue

Tracked instead of fixed here, by the operator's decision lens-review-ends-with-three-issues.
