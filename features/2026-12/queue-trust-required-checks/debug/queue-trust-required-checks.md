<!-- fr:journal-schema=5 -->
# Journal: 2026-12-02-queue-trust-required-checks

<!-- fr:journal kind=repro scope=debug id=17768e6e9ab9 created=2026-12-02T06:13:55+00:00 -->
### 17768e6e9ab9 · repro · A trusted lone entry's push to main is refused (GH013 required ci-ok expected) and the queue halts for good

Drive log 2026-12-01T22:31Z: slot-1 6cd2d023d900 built on main 7f34b2386d5e; 22:35:16Z queue_trusted via merge ref 947cb6755593; 22:38:43Z the landing push is refused: `GH013 ... Required status check "ci-ok" is expected`; recorded as queue_halt (held). 22:39:37Z the combination's own ci-ok is green; every later pass says 'merge queue is held and lands nothing' because live_halt keeps a halt until queue.land changes or main moves.

<!-- fr:journal kind=root-cause scope=debug id=b04140e02da0 created=2026-12-02T06:14:00+00:00 -->
### b04140e02da0 · root-cause · Merge-ref trust is used under queue.land: push even when the default branch requires checks on the pushed commit, and land_push files the resulting refusal as a protection halt

1) wave_driver_queue passes block.trust_merge_ref straight to read_proven_slots: nothing asks whether the forge requires status checks on the default branch. Under land: push a required check must have reported on the exact pushed sha, so a combination proven only by its PR's merge ref can never land early. 2) queue_exec.refusal_reason maps every GH013/GH006 refusal to protection_reason and land_push returns 'held', which _land records as queue_halt; wave_queue.live_halt keeps it until queue.land changes or main moves, so a refusal whose cause (a pending required check) clears by itself is never retried.

<!-- fr:journal kind=finding scope=debug id=d-fix-1 created=2026-12-02T06:21:02+00:00 state=fixed -->
### d-fix-1 · finding [fixed] · Trust off under push when main requires checks; a pending-required-check refusal is a wait, not a halt

merge_ref_trust_allowed (queue_exec) gates trust_merge_ref in wave_driver_queue: under land push a non-empty required_check_names(default) turns it off, unreadable rules too. land_push returns 'wait' for a GH013 'Required status check ... is expected' refusal (wave_queue.is_check_pending); _land records nothing. wave_queue._last_halt passes over such a halt so the live queue's recorded one stops nothing. Pinned by test_the_witness_is_off_when_main_requires_checks_on_the_pushed_commit, test_a_push_refused_for_a_required_check_still_expected_is_a_wait, test_a_halt_for_a_required_check_still_expected_stops_nothing (all red before the fix), test_queue_trust_rules.py.

<!-- fr:journal kind=review scope=debug id=d-review-1 created=2026-12-02T06:26:21+00:00 -->
### d-review-1 · review · Independent code review of the #1905 fix: two in-scope findings (d-r1, d-r2), both fixed

One reviewer (feature-dev:code-reviewer) read queue_exec.py, wave_queue.py and wave_driver_queue.py at 6f000e6ce. It checked that every LandResult.outcome reader handles `wait` (only queue_exec branches on it), that the _last_halt skip leaves hold-halts and queue_retry alone, that trust stays on under land: merge, and the exception tuple of merge_ref_trust_allowed. Raised d-r1 and d-r2.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-02T06:26:21+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · CHECK_PENDING matches a required-check line even when the same GH013 lists a non-clearing rule, so a real protection refusal becomes a silent wait

A two-bullet GH013 (pull request required + ci-ok expected) matched the search regex, so land_push returned wait forever and _last_halt dropped such a halt.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-02T06:26:21+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The wait outcome has no cap: a check that never reports on the pushed sha retries forever with no Need

Every other non-landing outcome halts with a Need or is a transport failure; wait was unbounded.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-02T06:26:21+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: CHECK_PENDING matches a required-check line even when the same GH013 lists a non-clearing rule, so a real protection refusal becomes a silent wait

is_check_pending now parses the GH013 violation bullets and is true only when every bullet is a required-check-expected line (1c9a3c056). Pinned by test_is_check_pending_reads_every_violation_line and test_a_halt_naming_a_rule_besides_a_pending_check_still_stops_the_queue.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-02T06:26:21+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The wait outcome has no cap: a check that never reports on the pushed sha retries forever with no Need

QueueExecutor keeps when it first waited on each tip and, once queue.check_wait_minutes passed, records a held queue_halt whose detail is not itself read as a wait (1c9a3c056). Pinned by test_a_required_check_wait_retries_until_check_wait_minutes_then_halts.
