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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The explainer says an unfinished run says wait; in its own workspace it names its next unit

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · The explainer says pickup and run status never write; the migration check before them may

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The explainer promises complete from the base checkout or a fresh clone without naming a placement

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · workflow-shapes.md and the change fragment say complete from any checkout; the checkout must be able to read the cursor

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · In its own workspace a delivered run says local only once the merged branch is deleted and pruned

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · The explainer says pickup refuses an unfinished delivery with exit 2; a schema-2 run prints its unit and exits 0

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · The shape file draws evidence as all heads, one source of landed_head and no other blocker

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · The explainer says the migration check runs before both commands; the --json reads skip it

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test matches a PR to its feature through a record's evidence alone

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The evidence fallback for a feature with no head recorded before the merge is untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The byte-for-byte comparison of a delivered cursor is untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · A finished run whose cursor was never pushed is tested only under quiet

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-28T22:18:45+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The shape file omits that nothing else may block

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-28T22:18:45+00:00 -->
### review-lenses · review · Lens review: 13 findings (docs-accuracy 8, tests 5), all fixed and checked

LensDocs and LensTests read the whole diff, the second with mutations in a throwaway copy. FixCheck3 raised l-docs-accuracy-r8 and checked the first twelve fixes; FixCheck4 checked the last.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The explainer says an unfinished run says wait; in its own workspace it names its next unit

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: The explainer says pickup and run status never write; the migration check before them may

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The explainer promises complete from the base checkout or a fresh clone without naming a placement

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: workflow-shapes.md and the change fragment say complete from any checkout; the checkout must be able to read the cursor

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: In its own workspace a delivered run says local only once the merged branch is deleted and pruned

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: The explainer says pickup refuses an unfinished delivery with exit 2; a schema-2 run prints its unit and exits 0

fce6aef057, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: The shape file draws evidence as all heads, one source of landed_head and no other blocker

The shape file is redrawn, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: The explainer says the migration check runs before both commands; the --json reads skip it

98a15c7e84, checked by FixCheck4

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test matches a PR to its feature through a record's evidence alone

c23ced1863, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The evidence fallback for a feature with no head recorded before the merge is untested

c23ced1863, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The byte-for-byte comparison of a delivered cursor is untested

c23ced1863, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: A finished run whose cursor was never pushed is tested only under quiet

c23ced1863, checked by FixCheck3

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-28T22:18:45+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The shape file omits that nothing else may block

The shape file is redrawn, checked by FixCheck3
