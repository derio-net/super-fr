<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-test-flakes

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-02T05:30:28+00:00 input=true -->
### brief · discovery · Batch test-flakes dispatch brief (super-fr#1719, #1636, #1791)

/fr-goal batch test-flakes

Batch `test-flakes` of derio-net/super-fr: 3 issues, delivered as ONE pull request.

> Batch title: Test flakes: placement-move scenario's uncommitted fragment, bare bash on PATH, same-second tick
>
> #### super-fr#1719
> test_placement_move_and_drift flakes in the release shards: uncommitted acceptance fragment at the R27 check
> `test_placement_move_and_drift` flakes in release shards: the fixture workspace has an uncommitted acceptance fragment at the R27 check, so `placement move` refuses. Failed a release run once (passed on re-run).
>
> #### super-fr#1636
> test_isolation_decision_core.py:663 runs bare bash under a PATH of git's dir
> `tests/unit/test_isolation_decision_core.py` runs bare `bash` under a PATH that holds only git's directory, so it fails on hosts where bash lives elsewhere (e.g. `/usr/local/bin`).
> Note: pr-readiness-wait follow-ups; with #1637
>
> #### super-fr#1791
> test_tick_idempotent cannot see a re-stamp, because _now_iso has one-second resolution
> `test_tick_idempotent` compares `ticked_at` across two ticks in the same second, so a re-stamp is invisible. Fix: move the clock between ticks.
>
> #### Why these belong together
> A release shard failed on #1719; small, independent fixes.

Delivery rules: branch `feat/batch-test-flakes`; a draft PR once the spec is committed,
one `Closes derio-net/super-fr#<n>` line per member; no member issue as a phase
`tracking_issue`; batch `push-settings-gate` also touches
tests/integration/test_scenarios.py (the second to land resolves the hand-back); the wave
driver owns mergeability and CI (no `fr pr settle` loop); never add `approved-fr`.

<!-- fr:journal kind=decision scope=spec id=q1-1719-fix created=2026-12-02T05:30:28+00:00 decided_by=operator -->
### q1-1719-fix · decision · #1719: fix the product (gc reads take no optional locks) and harden the scenario

Question: `fr isolation up` fires a detached `fr isolation gc` whose `git status` takes
the workspace's index.lock while the scenario's `fr acceptance add` commits; a lost race
prints "not committed" and exits 0. Options: product + scenario (recommended), scenario
only, diagnostics only.
Answer (operator): Product + scenario — gc's read-only status runs with
`--no-optional-locks`, and the scenario asserts each `acceptance add` left the workspace
clean. A patch change fragment ships it. (Spec R1, R2.)

<!-- fr:journal kind=decision scope=spec id=q2-verification created=2026-12-02T05:30:28+00:00 decided_by=operator -->
### q2-verification · decision · Verification: strategy none — the CI suite, scenarios included

Question: how is this verified before merge? Options: none — CI suite (recommended),
candidate.
Answer (operator): none — CI suite. No walk owed, no post-merge Test Plan, no
close-out gate.

<!-- fr:journal kind=decision scope=spec id=q3-rows created=2026-12-02T05:30:28+00:00 decided_by=operator -->
### q3-rows · decision · Acceptance: one row for the gc taking no index lock; none for the test-only fixes

Question: which acceptance rows? Options: one row for the gc (recommended), no rows.
Answer (operator): one row, isolation-gc-takes-no-index-lock (R1). R2–R4 change tests
only and are not product behaviour.
