<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-ci-reliability

<!-- fr:journal kind=discovery scope=spec id=brief-2354 created=2026-12-31T07:38:08+00:00 input=true -->
### brief-2354 · discovery · Operator brief: issue #2354 and batch ci-reliability

Batch ci-reliability: one run and one PR for all three parts of #2354. Use disposable fixtures, not a live train. Leave the PR draft; do not approve or merge.

CI reliability: refresh shard timings from green queue runs, speed up slow integration tests and distinguish timeouts from test failures

## Why this is one issue

On #2339, [release combination CI](https://github.com/derio-net/super-fr/actions/runs/52734142137) and the [retest](https://github.com/derio-net/super-fr/actions/runs/52742169137) each exhausted two attempts. Six shard jobs reported “The job has exceeded the maximum execution time of 20m0s”. The queue ejected the PR and handed it back as failed. Moving from seven shards to ten gave the [revised PR](https://github.com/derio-net/super-fr/actions/runs/52752051283) a green run (8m46s–15m05s per shard), but did not solve why a slow shard repeatedly stalls delivery. Address the distribution of work, the cost of the longest tests and the queue response together.

## Required changes

1. **Refresh balancing data from successful queue runs.** The Dec 30 plan restored `test-durations-51657442147`, created Dec 24. The workflow saves only on a full main push; a landed lane reuses the train’s proof and skips this job. Make complete, validated timings from successful queue CI available to later PR and train plans, including across GitHub cache branch boundaries. Prove a later plan actually consumes them. Keep one immutable timing input for every shard in a run, a good fallback on absent or invalid data, and prevent incomplete, failed, untrusted or older runs from replacing fresh data. Report source and age. Do not rerun the suite on main just to harvest timings.
2. **Profile and optimize the slowest integration tests.** Start with `test_fr_branch_convert_real_copy` (512.47s on that green PR), `test_placement_stealth` (242.51s), `test_cutover_rehearsal` (184.72s) and `test_placement_quiet` (166.59s). Measure where time goes, reduce redundant work and show comparable before/after timings and impact on the slowest shard. Preserve real conversion, placement, isolation and end-to-end coverage. Do not solve this by dropping tests, relaxing assertions, merely adding runners or raising timeouts.
3. **Distinguish confirmed infrastructure timeouts from test failures in queue recovery.** Use explicit job/step evidence; a cancelled conclusion alone is not proof. For timeout-only failures, retry safely on the unchanged candidate within a bounded budget that survives driver restart. Surface persistent timeouts as an actionable infrastructure hold with run, shard, attempts and next action, not an automatic code-fix handback or release fault. Keep genuine test failures on normal recovery, including mixed failures. Handle cancellation, superseded runs and unreadable evidence conservatively. Never treat a timeout as a pass, duplicate retries or reuse proof for another candidate.

## Acceptance

Demonstrate with fixtures and real CI evidence: fresh queue timings reach a subsequent plan even when the landed lane skips tests; invalid and stale inputs retain the last good plan or fallback; split-check, coverage and ci-ok remain enforced. Report measured performance and coverage for the slowest scenarios. Replay the timeout pattern above, a real assertion failure, mixed outcomes, manual cancellation, exhausted retries, changed candidate and a restart mid-recovery. Only a green proof for the exact landing combination may land. Use disposable fixtures, not a live train, for failure injection.

Related but distinct from #2337 (pre-admission PR evidence), #2351 (dependent checkout) and #2352 (worker budgets). Keep all three changes in this single wave 40 work item.

<!-- fr:journal kind=decision scope=spec id=d-retry-budget created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-retry-budget · decision · Two automatic retries per pull-request head on a confirmed timeout

Question 1. Three runs in all, only the jobs that did not succeed, on the same commit; the count survives a restart and a rebuild.

<!-- fr:journal kind=decision scope=spec id=d-hold-scope created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-hold-scope · decision · Spent retries set only that pull request aside

Question 2. An infrastructure hold keeps the approval and asks for no code fix; the other entries go on. `fr triage queue retry` or a new head brings it back, with a new green run.

<!-- fr:journal kind=decision scope=spec id=d-perf-scope created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-perf-scope · decision · The speed-up may change scenario scripts and fr code

Question 3. Wherever profiling shows repeated work; behaviour and assertions stay the same.

<!-- fr:journal kind=decision scope=spec id=d-perf-bar created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-perf-bar · decision · Real-copy at most half, the other three at least 25% less

Question 4. Same kind of runner before and after. A target that cannot be met without losing coverage is reported with its measurements and put to the operator.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-31T07:38:08+00:00 decided_by=operator -->
### d-verification · decision · candidate, plus one live row held by the tester gate

Question 5. The storing job runs only on main, so only a landing can show a later plan reading queue timings.

<!-- fr:journal kind=discovery scope=spec id=baseline-profile created=2026-12-31T07:38:08+00:00 -->
### baseline-profile · discovery · Where the slow scenarios spend their time (macOS host under load, 2026-12-31)

real-copy 1113 s: commit search about 155 s over 5463 commits, two says reads at least 370 s (one read profiled: 10,619 git processes, 168 of 262 s), convert about 306 s. With git_cache.scope and one_reading open, says gives byte-identical output in 106 s unprofiled. placement-quiet 304 s, 295 s of it in about 75 fr calls. fr --version 0.67 s, 0.53 s of it imports.

<!-- fr:journal kind=discovery scope=spec id=timeout-evidence created=2026-12-31T07:38:08+00:00 -->
### timeout-evidence · discovery · What a timed-out shard looks like on the forge

Runs 52734142137 and 52742169137: the shard job concludes cancelled with the annotation "The job has exceeded the maximum execution time of 20m0s"; ci-ok fails. The timed-out shard still uploads its unmodified copy of the plan as durations-shard-N.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-31T07:38:08+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · CI cache and artifact trust, and forge evidence deciding what the merge queue does

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T07:38:08+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · The speed-up must not lose coverage or weaken an assertion
