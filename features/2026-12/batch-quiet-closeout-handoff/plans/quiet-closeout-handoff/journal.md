<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-quiet-closeout-handoff--quiet-closeout-handoff

<!-- fr:journal kind=decision scope=plan id=delivered-inputs-of-its-own-feature created=2026-12-28T20:54:39+00:00 phase=1 -->
### delivered-inputs-of-its-own-feature · decision · A delivered run's inputs are read in the feature its cursor is filed under (R6, R7, Design D) (phase 1)

Design D drops the blockers only when all of them are in `inputs.misplaced`. Every real delivered run
read from the base clone has one more: `unreadable or unowned plan` (or spec, debug), because `collect`
looks for what `deliver` needs in the checkout's own feature, and there is none. As written, #2287 would
have stayed for all of them. That error is R7's "its feature is not the run's". So when the finished cursor
is the pushed one, and only then, `tickets.decide` reads the inputs again as a checkout of the run's
feature. One that is really missing there still blocks, with the blockers of today; an unfinished or
unpublished run keeps every blocker. Agreed with the orchestrator before it was built.

<!-- fr:journal kind=decision scope=plan id=evidence-leaves-out-another-features-head created=2026-12-28T20:54:39+00:00 phase=1 -->
### evidence-leaves-out-another-features-head · decision · evidence lists the heads recorded before the merge record, not every head on the default ref (R3, R9, Design B) (phase 1)

Design B writes all of `heads` as `evidence`. `heads` holds the branch's live ref too, so after a
fast-forward and a second use of the branch name it names the other feature's merged head.
`feature_of_pr` would then file that later pull request's gate pass under the first feature, or refuse,
where the old record answered right (R9). `MergedFeature.evidence` therefore holds the heads recorded
before any merge record, and all of `heads` only when none was recorded.

<!-- fr:journal kind=discovery scope=plan id=planless-tests-merge-by-fast-forward created=2026-12-28T20:54:39+00:00 phase=1 -->
### planless-tests-merge-by-fast-forward · discovery · The planless close-out tests now merge by fast-forward (phase 1)

Their fake forge named a head that the true merge did not have. Git's proof now comes first (R5), so
the tests that are about the forge's answer use a merge that git cannot prove.

<!-- fr:journal kind=discovery scope=plan id=pickup-run-slow-in-the-base-clone created=2026-12-28T20:54:39+00:00 phase=1 -->
### pickup-run-slow-in-the-base-clone · discovery · fr pickup --run does not answer within four minutes from this repository's base clone (phase 1)

Seen with the installed 11.10.1 and with this branch alike (stopped after 240 s of a loaded host, most of
it CPU and system time, no unit printed), for a delivered run. `fr run status <run> --json` of the same runs
answers in seconds. Older than this change: a profile of 150 s shows the brief, not the unit. `awaiting_live_lines` and
`devops_gated` make a layout per acceptance row (144 of them, 2,360 processes) and ask the forge per feature.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-28T20:54:39+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

one helper (proof) and one property (CacheRecord.known) came with the change; nothing was left to join

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-28T20:54:39+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the change is one early return and one branch removed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-28T20:54:39+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a scenario, its test and the pages; no product code

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T21:32:53+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A delivered fr-debugging@2 run still projects wait/repair from another checkout: its followup is judged against the checkout's code tree (phase 1)

Inputs.delivered swapped the feature but kept the checkout's product head, so the followup declaration was compared with main's code tree. Five real delivered debug runs still said wait/repair.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T21:32:53+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · landed_head names an earlier head after a fast-forward over an unrecorded internal merge, though the landed head was recorded (phase 1)

The rule only refused when the introducing commit was itself a known head. It did not see that a later known head on the default ref's own line shows a fast-forward.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T21:32:53+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The landed_head docstring and 01-fr-goal.md say a branch brought up to the default ref has no landed head only while the ref is there, but a recorded tip leaves it untold too (phase 1)

fr archive and the close-out record that tip as a late head, so the answer stays None after the branch is deleted.

<!-- fr:journal kind=decision scope=plan id=landed-head-needs-no-head-on-the-line created=2026-12-28T21:32:53+00:00 phase=1 -->
### landed-head-needs-no-head-on-the-line · decision · No landed head while any known head is on the default ref's own line at or after the merge (R1, Design A) (phase 1)

This replaces Design A's last condition, that the introducing commit is itself no known head. The spec
also says the undetectable case takes a push outside fr. With this rule that is true again: a landed
head that was pushed with `fr push` is on the line, and the answer is None.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-28T21:32:53+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 2 findings, 1 more from the first fix check; all fixed and checked (phase 1)

PhaseReview read the whole diff against R1-R9 and ran 218 tests. FixCheck1 and FixCheck2 checked the fixes.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T21:32:53+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A delivered fr-debugging@2 run still projects wait/repair from another checkout: its followup is judged against the checkout's code tree (phase 1)

6f48291959: a delivered run's followup is not compared with a code tree; the declaration and proof checks stay. Checked by FixCheck1; the five runs now read complete.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T21:32:53+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: landed_head names an earlier head after a fast-forward over an unrecorded internal merge, though the landed head was recorded (phase 1)

47ef671987: None when any known head is on the default ref's own line at or after the merge. Checked by FixCheck1.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T21:32:53+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The landed_head docstring and 01-fr-goal.md say a branch brought up to the default ref has no landed head only while the ref is there, but a recorded tip leaves it untold too (phase 1)

0b9551fc1c: both texts name the recorded tip. Checked by FixCheck2.
