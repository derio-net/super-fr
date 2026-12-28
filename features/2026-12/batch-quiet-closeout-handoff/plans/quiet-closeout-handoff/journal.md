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
