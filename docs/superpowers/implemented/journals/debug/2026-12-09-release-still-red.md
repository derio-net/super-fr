<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-release-still-red

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-09T21:45:11+00:00 -->
### repro · repro · Release run 48409378277 (after #1963): 1 failure, shard 2

test_under_quiet_the_validator_creates_no_fr_branch_or_worktree: fr settings paths refuses refs/remotes/origin/fr:settings.yaml as an old configuration path. The other 5 shards pass. Locally: passes with --fr-ended at 9.1.0, fails after bump-version.py 9.2.0-rc.1.

<!-- fr:journal kind=root-cause scope=debug id=cause created=2026-12-09T21:45:14+00:00 -->
### cause · root-cause · The test builds the subprocess env from scratch, so --fr-ended never reaches the fr it runs, and its fixture writes only the old quiet switch

--fr-ended reaches a subprocess only through FR_OLD_PATHS in the environment. The test passes env={PATH, HOME, ...}, dropping it, so in PR CI the child fr (9.1.0) ran the open side and accepted push_fr_branch's old switch. In the release the child fr is itself 9.2 and refuses. #1963 listed this test in cluster C, but --fr-ended could not show it still red.

<!-- fr:journal kind=finding scope=debug id=quiet-validator-test created=2026-12-09T21:46:01+00:00 state=fixed -->
### quiet-validator-test · finding [fixed] · The test forwards FR_OLD_PATHS and uses push_quiet_switch

Red first under --fr-ended once the env forwarded the flag; green on both sides at 9.1.0 and after a real bump to 9.2.0-rc.1 (17 passed).

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-09T21:48:20+00:00 -->
### review-1 · review · Independent review of the quiet validator test fix: no in-scope findings, 2 out of scope

The test passes plain and --fr-ended, still fails when --no-create is removed from validate-plans.sh, and no other test was broken at the release version (five shards green).

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-09T21:48:20+00:00 state=open review_scope=out -->
### d-r1 · finding [open] (reviewer: out of scope) · test_run_idle_guard.py strips every FR_* variable before running the real fr, so --fr-ended never reaches it

tests/integration/test_run_idle_guard.py:147-151. Not broken: the release shards passed it at 9.2; the blind spot closes once fr itself is 9.2.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-09T21:48:20+00:00 state=open review_scope=out -->
### d-r2 · finding [open] (reviewer: out of scope) · The quiet validator test never asserts that fr answered quiet

validate-plans.sh falls back to the repo literals on any non-refusal fr failure and exits 0, so a crashing child fr that creates nothing would still pass test_under_quiet_the_validator_creates_no_fr_branch_or_worktree.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-09T21:48:20+00:00 state=open resolves=d-r1 out_of_scope=true -->
### d-r1-resolved · finding [out-of-scope] · resolves d-r1: test_run_idle_guard.py strips every FR_* variable before running the real fr, so --fr-ended never reaches it

Pre-existing, not broken at the release version.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-09T21:48:20+00:00 state=open resolves=d-r2 out_of_scope=true -->
### d-r2-resolved · finding [out-of-scope] · resolves d-r2: The quiet validator test never asserts that fr answered quiet

Pre-existing weakness of the assertion, not caused by this fix.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved-2 created=2026-12-09T21:48:42+00:00 state=open resolves=d-r1 tracked_by=https://github.com/derio-net/super-fr/issues/1965 -->
### d-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1965] · resolves d-r1: test_run_idle_guard.py strips every FR_* variable before running the real fr, so --fr-ended never reaches it

Filed at deliver as https://github.com/derio-net/super-fr/issues/1965.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved-2 created=2026-12-09T21:48:42+00:00 state=open resolves=d-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1966 -->
### d-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1966] · resolves d-r2: The quiet validator test never asserts that fr answered quiet

Filed at deliver as https://github.com/derio-net/super-fr/issues/1966.
