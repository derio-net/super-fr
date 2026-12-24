<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-queue-landing--queue-landing-proof

<!-- fr:journal kind=repro scope=debug id=repro-five created=2026-12-24T20:41:58+00:00 -->
### repro-five · repro · All five members reproduce at e28aeaaeb (v11.5.0)

Throwaway pytest over the real functions, 5 passed (each asserts its defect).
- #2081: a commit with the tested combination's parents and an extra file; land_push returned landed and main moved to it.
- #1816: slot_check with ci-ok=failure beside a cancelled job of the same run: verdict failing.
- #1861: merge_ref_trust_allowed is True under push (nothing required) and under merge while the branch has no non_fast_forward rule; branch_rules is never asked.
- #1894: the R12 scanner run over fr/commands finds pr_branches (prs, batch_prs) and _known_pr (prs, batch_prs).
- #1913: queue add builds ForgeLoginAuthority with a lambda that drops its repo argument.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-one-cause created=2026-12-24T20:42:10+00:00 -->
### hyp-one-cause · hypothesis · Hypothesis: one root cause behind the five members

The batch rule assumes one cause. Candidate: the queue accepts indirect evidence (parents, a conclusion, time) for the tree it lands.

<!-- fr:journal kind=ruled-out scope=debug id=out-one-cause created=2026-12-24T20:42:24+00:00 -->
### out-one-cause · ruled-out · Ruled out: the five do not share one cause

Only #2081, #1816 and #1861 touch the landing proof, and each fails at a different place: land_push, slot_check, merge_ref_trust_allowed. #1894 is PR lookup in fr/commands and #1913 an unused lambda argument with no effect. No single edit fixes two of them.

<!-- fr:journal kind=discovery scope=debug id=live-exposure created=2026-12-24T20:42:38+00:00 -->
### live-exposure · discovery · On this repo main forbids force-push and requires ci-ok, so #1861 is not reachable here

rules/branches/main holds deletion, non_fast_forward and required_status_checks (ci-ok). Under land: push merge_ref_trust_allowed is already off. #1861 matters for a consumer repo with trust_merge_ref on.

<!-- fr:journal kind=decision scope=debug id=five-causes-answered created=2026-12-24T20:48:43+00:00 -->
### five-causes-answered · decision · Fix all five causes in this PR; rebuild-and-halt for #2081; one re-run for #1816; no follow-up

Asked in one form after the investigation found five causes; the answers came back at 20:45:48Z: scope all-five, tree rebuild-halt, cancelled rerun-once, followup none. Recorded without answered-by: the form was opened while the entries above were still being written, so fr's transcript check, which counts only a question asked after the last entry, refuses the claim.

<!-- fr:journal kind=root-cause scope=debug id=root-causes created=2026-12-24T21:13:28+00:00 -->
### root-causes · root-cause · Five separate causes, one per member

- #2081: landing evidence is the recorded commit's parents (queue_exec.land_push), because the tree was only ever computed at build and never again; the record naming the commit is on the unreviewed state branch.
- #1816: slot_check judges a required check by its own conclusion; the cancelled-only rule (ci_rerun.rerun_verdict) admitted pull_request runs alone and no queue reader called it.
- #1861: queue_trust pins time on the premise that main only moves forward, and merge_ref_trust_allowed read required checks but never the rule that makes the premise true.
- #1894: pr_branches and _known_pr predate Facts.collected_prs, and the R12 tripwire scans fr/triage only.
- #1913: queue add's client factory closes over one client and drops its repo argument.

<!-- fr:journal kind=finding scope=debug id=fixed-five created=2026-12-24T21:13:52+00:00 state=fixed -->
### fixed-five · finding [fixed] · Fixed, one commit per cause, each pinned by a test that failed first

27 tests failed before the fixes (plus one file that could not load) and pass after.
- #2081: queue_tree_proof.prove_trees merges the entries again before the push; another tree halts. test_queue_land.py, test_queue_regen.py.
- #1816: read_slots asks read_verdict with event push; the queue-rerun action starts the failed jobs once. test_queue_exec.py, test_wave_queue_trains.py, test_triage_batch_drive_cmd.py.
- #1861: trust is off unless a ruleset blocks force-pushes, under both land modes. test_queue_trust_rules.py.
- #1894 and #1913: the accessors, the repo argument, and the tripwire over fr/commands. test_triage_queue_cmd.py, test_tripwire_collected_prs.py.

<!-- fr:journal kind=finding scope=debug id=retry-dead-end created=2026-12-24T21:14:16+00:00 state=fixed -->
### retry-dead-end · finding [fixed] · A halt over a planted commit could not be retried

queue_retry only lifts the halt; the recorded commit stayed in the train, so the next landing would halt on it again until main moved. The halt text promised a rebuild. The halt now also ends the train, for a planted release commit too.

<!-- fr:journal kind=finding scope=debug id=rework-1 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-1 · finding [open] (reviewer: in scope) · A refused re-run is remembered only in the process, so a one-process-per-pass driver keeps the combination pending forever with no Need

Raised by the first reviewer: ci_rerun.rerun remembers a refusal in RerunMemo alone.

<!-- fr:journal kind=finding scope=debug id=rework-2 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-2 · finding [open] (reviewer: in scope) · A driver killed during the tree proof leaves a dirty prove-<scope> worktree that blocks every later landing

Raised by the first reviewer: Checkout.add_worktree refuses a leftover with local changes.

<!-- fr:journal kind=finding scope=debug id=rework-3 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-3 · finding [open] (reviewer: in scope) · A tree proof that fails permanently is retried every pass without limit and never raises a Need

Raised by the first reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-4 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-4 · finding [open] (reviewer: in scope) · An unproven landing still counts as acted because the train-end line is not quiet, so batch merge never reaches its one-hour stop

Raised by the first reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-5 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-5 · finding [open] (reviewer: in scope) · After a tamper halt the same pass still ejects and hands back the PR that was red only on top of the refused combination

Raised by the first reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-6 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-6 · finding [open] (reviewer: in scope) · A kill between the queue_halt and train_end writes makes the first retry halt again on the same planted commit

Raised by the first reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-7 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-7 · finding [open] (reviewer: in scope) · The re-run bound counts from the build, so a cancellation first seen after check_wait_minutes is never re-run and reads as failing, or as a release at fault

Raised by the second reviewer on the fix of rework-1.

<!-- fr:journal kind=finding scope=debug id=rework-8 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-8 · finding [open] (reviewer: in scope) · An eject skipped by the new break is still announced in the PR comment, which tells the PR behind an unproven or refused landing that it is red and must be fixed

Raised by the second reviewer on the fix of rework-5.

<!-- fr:journal kind=finding scope=debug id=rework-9 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-9 · finding [open] (reviewer: in scope) · The proof wait and the required-check wait share one clock that a successful proof never ends, so a later one-off failure or first check refusal halts the queue at once

Raised by the second reviewer on the fix of rework-3.

<!-- fr:journal kind=finding scope=debug id=rework-10 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-10 · finding [open] (reviewer: in scope) · rerun_verdict ignores run_status, so a combination's re-run read between its last job and the new ci-ok is final red and the slot is rebuilt, ejected or its release faulted while CI is still going

Raised by the fourth reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-11 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-11 · finding [open] (reviewer: in scope) · A plain TriageError from the version source during the landing proof escapes execute and aborts the whole pass instead of waiting and then halting the queue

Raised by the fourth reviewer.

<!-- fr:journal kind=finding scope=debug id=rework-12 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-12 · finding [open] (reviewer: in scope) · rerun_verdict waits on any failing gate whose run is still going, so a real failure on attempt 1 beside a slow or approval-held job is no longer red at once, against R13 and its existing test

Raised by the fifth reviewer on the fix of rework-10.

<!-- fr:journal kind=finding scope=debug id=rework-13 created=2026-12-24T22:28:18+00:00 state=open review_scope=in -->
### rework-13 · finding [open] (reviewer: in scope) · The wave driver explainer still says the merge queue's own builds are not changed by the cancelled-job re-run, which #1816 makes false

Raised by the fifth reviewer.

<!-- fr:journal kind=review scope=debug id=review-fix created=2026-12-24T22:28:18+00:00 -->
### review-fix · review · Six independent reviews: thirteen findings, all in scope and fixed; the last, of the final head, raised none

QueueLandingReview raised rework-1 to rework-6 on the whole diff, QueueLandingRecheck rework-7 to rework-9, QueueLandingFinalCheck none, QueueLandingHeadReview rework-10 and rework-11 on the whole diff, QueueLandingLastReview rework-12 and rework-13. Those reviewers named them d-r1 to d-r13, in the same order; their dispatches were abandoned when the fixes changed the code, so the journal holds the findings under ids of its own. QueueLandingCloseReview read the whole diff at 4df6ce7ecd and raised none. Each reviewer that judged the follow-up declaration of none found it right.

<!-- fr:journal kind=finding scope=debug id=rework-1-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-1 -->
### rework-1-resolved · finding [fixed] · resolves rework-1: A refused re-run is remembered only in the process, so a one-process-per-pass driver keeps the combination pending forever with no Need

read_slots reads a run still to be started check_wait_minutes after the queue first asked as failing. Test: test_a_rerun_the_forge_keeps_refusing_ends_as_failing_without_any_memory.

<!-- fr:journal kind=finding scope=debug id=rework-2-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-2 -->
### rework-2-resolved · finding [fixed] · resolves rework-2: A driver killed during the tree proof leaves a dirty prove-<scope> worktree that blocks every later landing

Each proof merges in its own temporary directory. The second reviewer left a half-made one behind and the next pass landed.

<!-- fr:journal kind=finding scope=debug id=rework-3-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-3 -->
### rework-3-resolved · finding [fixed] · resolves rework-3: A tree proof that fails permanently is retried every pass without limit and never raises a Need

The wait is recorded and the queue halts after check_wait_minutes, naming the cause and keeping the train. Test: test_a_proof_that_keeps_failing_halts_naming_its_cause.

<!-- fr:journal kind=finding scope=debug id=rework-4-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-4 -->
### rework-4-resolved · finding [fixed] · resolves rework-4: An unproven landing still counts as acted because the train-end line is not quiet, so batch merge never reaches its one-hour stop

The plan stops at an unproven landing and its one line is quiet. Test: test_a_landing_that_cannot_make_the_combination_again_waits_and_halts_nothing.

<!-- fr:journal kind=finding scope=debug id=rework-5-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-5 -->
### rework-5-resolved · finding [fixed] · resolves rework-5: After a tamper halt the same pass still ejects and hands back the PR that was red only on top of the refused combination

A tamper halt ends the pass. Test: test_a_pr_red_on_a_planted_combination_is_not_handed_back.

<!-- fr:journal kind=finding scope=debug id=rework-6-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-6 -->
### rework-6-resolved · finding [fixed] · resolves rework-6: A kill between the queue_halt and train_end writes makes the first retry halt again on the same planted commit

train_end is written before queue_halt. Test: test_a_planted_release_halts_the_queue_and_lands_nothing asserts the order.

<!-- fr:journal kind=finding scope=debug id=rework-7-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-7 -->
### rework-7-resolved · finding [fixed] · resolves rework-7: The re-run bound counts from the build, so a cancellation first seen after check_wait_minutes is never re-run and reads as failing, or as a release at fault

The first request is recorded as a queue_wait on rerun:<commit> and the bound counts from it. Test: test_a_cancelled_only_combination_is_pending_with_the_run_to_start_again.

<!-- fr:journal kind=finding scope=debug id=rework-8-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-8 -->
### rework-8-resolved · finding [fixed] · resolves rework-8: An eject skipped by the new break is still announced in the PR comment, which tells the PR behind an unproven or refused landing that it is red and must be fixed

A pass cut short writes no queue comment. Test: test_a_pass_cut_short_at_its_landing_comments_on_no_pr.

<!-- fr:journal kind=finding scope=debug id=rework-9-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-9 -->
### rework-9-resolved · finding [fixed] · resolves rework-9: The proof wait and the required-check wait share one clock that a successful proof never ends, so a later one-off failure or first check refusal halts the queue at once

The proof wait has its own key and a later proof ends it. Test: test_a_proof_failure_long_after_an_earlier_one_was_made_good_starts_its_own_clock.

<!-- fr:journal kind=finding scope=debug id=rework-10-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-10 -->
### rework-10-resolved · finding [fixed] · resolves rework-10: rerun_verdict ignores run_status, so a combination's re-run read between its last job and the new ci-ok is final red and the slot is rebuilt, ejected or its release faulted while CI is still going

A failing gate in a run that is still going is waited for once every check of it has finished, and is never final. Test: test_a_gate_whose_run_is_still_going_waits_though_every_check_finished.

<!-- fr:journal kind=finding scope=debug id=rework-11-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-11 -->
### rework-11-resolved · finding [fixed] · resolves rework-11: A plain TriageError from the version source during the landing proof escapes execute and aborts the whole pass instead of waiting and then halting the queue

Any other TriageError while the merge is made again means the proof could not be made. Test: test_a_version_that_cannot_be_read_accuses_nothing.

<!-- fr:journal kind=finding scope=debug id=rework-12-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-12 -->
### rework-12-resolved · finding [fixed] · resolves rework-12: rerun_verdict waits on any failing gate whose run is still going, so a real failure on attempt 1 beside a slow or approval-held job is no longer red at once, against R13 and its existing test

A first attempt with a job still to finish is red at once. Test: test_an_unfinished_run_at_attempt_one_is_red_not_rerun, now with run_status.

<!-- fr:journal kind=finding scope=debug id=rework-13-resolved created=2026-12-24T22:28:18+00:00 state=fixed resolves=rework-13 -->
### rework-13-resolved · finding [fixed] · resolves rework-13: The wave driver explainer still says the merge queue's own builds are not changed by the cancelled-job re-run, which #1816 makes false

The page now says the merge queue follows the same rule for its own builds.

<!-- fr:journal kind=discovery scope=debug id=ci-first-run created=2026-12-24T23:11:21+00:00 -->
### ci-first-run · discovery · The first CI run named two repo rules the targeted tests did not cover

The tripwire over readers of declared mirror commands did not know the landing proof, and the change fragment sat on the product branch, which the quiet placement keeps on the fr branch. Commit a91ec75298 names the proof and removes the file; fr change add wrote the fragment. No product code changed. CI is green at that head.

<!-- fr:journal kind=review scope=debug id=review-final-head created=2026-12-24T23:13:04+00:00 -->
### review-final-head · review · Independent review of the final head a91ec75298: no findings

QueueLandingFinalHead confirmed that no product code changed since QueueLandingCloseReview read the whole diff at 4df6ce7ecd with no findings, that the tripwire allowance is justified, and that the change fragment and the follow-up declaration of none are right.

<!-- fr:journal kind=discovery scope=debug id=main-merged created=2026-12-24T23:27:45+00:00 -->
### main-merged · discovery · Main moved to v11.5.1 after the green CI run, so it was merged in

deliver takes CI only against the base as it stands. The merge had no conflict. It brings batches ops-replay and release-facts, which change gitseam and the release facts the queue reads.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-24T23:30:49+00:00 state=open review_scope=out -->
### d-r14 · finding [open] (reviewer: out of scope) · gitseam._DENIED (from main) also searches the echoed push command, so a PR branch named with "unauthorized" turns a dead connection into a queue halt instead of a transient retry

packages/fr/src/fr/triage/gitseam.py, is_transport_failure, reached from push_leased. A GitError message holds the whole git push command line, so every PR branch name in it. Commit f41d57085e added the word unauthorized to the denial pattern, which is checked before the transport pattern. With branch fix/unauthorized-retry a DNS failure gives held and refused, which halts the queue until an operator retries; with fix/x it gives transient. Nothing wrong lands. Fix: keep git's own output on GitError as a field of its own and classify that.

<!-- fr:journal kind=review scope=debug id=review-merged-head created=2026-12-24T23:30:49+00:00 -->
### review-merged-head · review · Independent review of the merged head 6a2bdd73a5: one out-of-scope finding

QueueLandingMergedReview found no defect in the branch's change and no semantic conflict with v11.5.1, judged the follow-up declaration of none right, and raised d-r14, which came with main.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-24T23:30:49+00:00 state=open resolves=d-r14 out_of_scope=true -->
### d-r14-resolved · finding [out-of-scope] · resolves d-r14: gitseam._DENIED (from main) also searches the echoed push command, so a PR branch named with "unauthorized" turns a dead connection into a queue halt instead of a transient retry

True, but main's commit f41d57085e brought it and this branch does not change gitseam.py.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved-2 created=2026-12-24T23:31:51+00:00 state=open resolves=d-r14 tracked_by=https://github.com/derio-net/super-fr/issues/2233 -->
### d-r14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2233] · resolves d-r14: gitseam._DENIED (from main) also searches the echoed push command, so a PR branch named with "unauthorized" turns a dead connection into a queue halt instead of a transient retry

Filed at deliver as https://github.com/derio-net/super-fr/issues/2233.
