<!-- fr:journal-schema=5 -->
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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-02T05:35:47+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R1 claims the sweep never takes an index lock, but the gc's reap path still runs a plain `git status` twice

check: codebase. evidence: gc.py:133-143 → _reap_or_classify; local.py:814 `_reap_hazard`
runs `git status --porcelain`; preserve.py:393-409 `_porcelain` runs `git status
--porcelain=v1 -z -uall --ignored=matching`. Both run inside the sweep's reap of a merged
workspace. Fix: add `--no-optional-locks` to both, test them alike, or narrow R1.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-02T05:35:47+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R1's real-git test names the wrong index file and has no control step, so it could pass on the old code

check: consistency. In a linked worktree `.git` is a file; the index is
`git rev-parse --git-path index`. The test must first show a plain `git status` rewrites
that index in its setup, and must run the status through GcSweeper's own call.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-02T05:35:47+00:00 state=open review_scope=out -->
### s3 · finding [open] (reviewer: out of scope) · Another background race remains in the scenario: the gc's reap of feat/old fetches origin/main while the scenario pulls and moves

check: codebase. placement-move-and-drift.sh:49-71; gc.py:142-143; local.py:860 (`git
fetch origin <default>` in the reaped worktree); local.py:1017-1019. Not the observed
failure, not reproduced; pre-existing.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-02T05:35:47+00:00 state=open review_scope=out -->
### s4 · finding [open] (reviewer: out of scope) · Out of scope's claim that /usr/bin:/bin holds bash on every supported host is unverified

check: codebase. test_isolation_decision_core.py:271, :338, :412-419, :430 narrow PATH to
/usr/bin:/bin; a host without /bin/bash fails them. Pre-existing; #1636 names only :663.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-02T05:35:47+00:00 -->
### spec-review · review · independent spec review: 4 findings

fr-spec-reviewer verified the spec's chain: gc.py:316 status in _merged_by_content;
runner.py:100-133 detached spawn; isolation_cmd.py:27,49 wiring; commit.py lock_wait waits
only for a lock already held; records_commit.py:31,53-103 never raises, prints
"not committed"; the scenario's run_fr swallows stderr; git's cmd_status takes the index
lock only with optional locks on; test_isolation_decision_core.py:663-682 bare bash under
a narrowed PATH; test_tick_idempotent through tests/plan_state.py into fr.record.apply,
whose call-time import of _now_iso a monkeypatch reaches. Findings s1, s2 (in), s3, s4 (out).

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-02T05:35:47+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R1 claims the sweep never takes an index lock, but the gc's reap path still runs a plain `git status` twice

R1 now covers all three status calls the sweep reaches (gc.py merged-and-clean check, local.py _reap_hazard, preserve.py _porcelain), each with its own argv unit test; the design shape lists local.py and preserve.py.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-02T05:35:47+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R1's real-git test names the wrong index file and has no control step, so it could pass on the old code

Design R1 now reads the index at `git rev-parse --git-path index`, adds a control step proving a plain `git status` rewrites it in the same fixture, and runs the status through GcSweeper's call.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-02T05:35:47+00:00 state=open resolves=s3 out_of_scope=true -->
### s3-resolved · finding [out-of-scope] · resolves s3: Another background race remains in the scenario: the gc's reap of feat/old fetches origin/main while the scenario pulls and moves

Not caused by this change and not the observed #1719 failure (which is the index-lock race R1 removes); the reap's fetch overlap predates it and is unreproduced. Named under the spec's Out of scope; a scenario-wide wait-or-disable for the sweep is its own decision.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-02T05:35:47+00:00 state=open resolves=s4 out_of_scope=true -->
### s4-resolved · finding [out-of-scope] · resolves s4: Out of scope's claim that /usr/bin:/bin holds bash on every supported host is unverified

The /usr/bin:/bin calls predate this change and #1636 names only the git-dir PATH call. The spec's Out-of-scope bullet now states the /bin/bash assumption instead of asserting it for every host.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-02T05:35:49+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  isolation-gc-takes-no-index-lock: none
row_kinds:
  isolation-gc-takes-no-index-lock: none
run_gate: none
run_kind: none
```

<!-- fr:journal kind=finding scope=spec id=s3-resolved-2 created=2026-12-02T06:04:17+00:00 state=open resolves=s3 tracked_by=https://github.com/derio-net/super-fr/issues/1903 -->
### s3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1903] · resolves s3: Another background race remains in the scenario: the gc's reap of feat/old fetches origin/main while the scenario pulls and moves

Filed at deliver as https://github.com/derio-net/super-fr/issues/1903.

<!-- fr:journal kind=finding scope=spec id=s4-resolved-2 created=2026-12-02T06:04:26+00:00 state=open resolves=s4 tracked_by=https://github.com/derio-net/super-fr/issues/1904 -->
### s4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1904] · resolves s4: Out of scope's claim that /usr/bin:/bin holds bash on every supported host is unverified

Filed at deliver as https://github.com/derio-net/super-fr/issues/1904.
