<!-- fr:journal-schema=4 -->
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
