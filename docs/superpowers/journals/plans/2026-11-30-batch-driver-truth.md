<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-truth

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-11-30T09:22:53+00:00 lens=errors step=plan -->
### lens-errors-1 · lens · R8-R10 add a retry loop whose discharge and give-up paths can loop or stall silently

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T09:22:53+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the herdr and eject fixes rest on faked herdr CLI and fake messengers; tests must prove skip-at-eject and owe-before-eject

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T09:40:08+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

cap_occupants is step 4's comprehension moved verbatim; nothing else to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T09:44:23+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The R2 executor test reached R36 only by patching cap_occupants to empty (phase 1)

No test drove the executor over real R36-exempt PRs, as P1.T3.S1 and the driver-cap-one-rule row ask; one assertion checked a string that no longer exists.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T09:44:23+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · views.next_up kept a third in-flight count without R36 (phase 1)

next_up's 'the in-flight cap holds it (N of M)' tallied IN_FLIGHT stages itself although the plan's occupants were at hand; it also left out the batches the pass starts.

<!-- fr:journal kind=lens scope=plan id=lens-tests-2 created=2026-11-30T09:44:23+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-2 · lens · the R2 executor test first reached its result by patching a collaborator (phase 1)

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-30T09:44:23+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 2 findings, both fixed (phase 1)

Independent reviewer (feature-dev:code-reviewer) over spec R1/R2, plan phase 1 and the code: R1 and R2 met, no correctness bug; p1-r1 (test gap) and p1-r2 (board count) in scope. Both verified against the code and fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T09:44:23+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The R2 executor test reached R36 only by patching cap_occupants to empty (phase 1)

The executor test now runs the real planner over the real R36 snapshot against a world of four live batches at a cap of 4; it fails under the old LIVE_STAGES count (checked) and passes now.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T09:44:23+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: views.next_up kept a third in-flight count without R36 (phase 1)

next_up reads len(plan.occupants) + the batches the pass starts; test_next_up_carries_tier_size_dependencies_and_the_reason pins '(3 of 3 in flight)' (it read '0 of 3' before).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T09:52:26+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

takes_message replaced four scattered idle/done tests in one pass; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T09:52:26+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

a one-condition change in _whose_move; nothing to clean
