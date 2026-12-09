<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-release-still-red

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-09T21:45:11+00:00 -->
### repro · repro · Release run 48409378277 (after #1963): 1 failure, shard 2

test_under_quiet_the_validator_creates_no_fr_branch_or_worktree: fr settings paths refuses refs/remotes/origin/fr:settings.yaml as an old configuration path. The other 5 shards pass. Locally: passes with --fr-ended at 9.1.0, fails after bump-version.py 9.2.0-rc.1.
