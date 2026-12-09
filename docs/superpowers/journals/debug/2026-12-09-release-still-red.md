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
