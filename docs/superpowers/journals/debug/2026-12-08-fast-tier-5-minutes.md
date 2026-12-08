<!-- fr:journal-schema=5 -->
# Journal: 2026-12-08-fast-tier-5-minutes

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-08T08:10:32+00:00 -->
### repro-1 · repro · fast tier selects ~18k tests (~4,500 CI worker-s) for a run branch; host runs take 32-72 min

Measured 2026-12-08 07:53-08:10 UTC+1, host load 9-14 (another fr-goal run active).

- Collected suite: 24,698 items (-m ""), 16,643 with a CI duration in .test_durations.
- The fast tier's selection for branch feat/metadata-off-product-branch (149 changed paths, 51 source modules): 612 of 1,086 test files, 18,169 items, ~4,490 CI worker-seconds (imports 4,029 s, own_artifacts 452 s, smoke 10 s).
- Source changes alone: 12,825 items, ~3,660 CI-s. Tests that import a changed module directly (not through tests/ helpers): 368 files, ~2,490 CI-s.
- At CI speed, 8 workers need ~9 min for that selection. 5 min is not reachable by speeding tests up alone.

Repro: tests/fr_scope.select over the branch's `git diff --name-only --no-renames $(merge-base)`, costed with .test_durations.
