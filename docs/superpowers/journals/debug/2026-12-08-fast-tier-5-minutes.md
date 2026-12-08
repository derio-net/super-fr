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

<!-- fr:journal kind=hypothesis scope=debug id=h-per-test-cost created=2026-12-08T08:18:07+00:00 -->
### h-per-test-cost · hypothesis · Per-test CPU cost on the host is several times CI's

Tested 09:10-09:18 (load 13-50; the other run's 8 workers busy): a random 40-file sample worth 140 CI worker-seconds used ~175 CPU-seconds across 4 workers (~1.2x CI), but took over 7 minutes of wall clock. One CPU-bound test (test_dispatch_lint_corpus, 38 s in CI) took over 100 CPU-s on an efficiency core. Verdict: partly ruled out. Per-test CPU is 1.2-2x CI; the wall-clock loss is contention (~20 busy pytest workers plus mds/fseventsd on 12 cores, load 40-70).

<!-- fr:journal kind=root-cause scope=debug id=rc-child-temproot created=2026-12-08T08:18:12+00:00 -->
### rc-child-temproot · root-cause · A pytest started by a test cleans the host's shared 13 GB temp root at exit while the test waits

Every pytest process runs _pytest.pathlib.cleanup_numbered_dir over $TMPDIR/pytest-of-<user>/ at exit, deleting the old numbered dirs that no live session locks. On this host that root held 13 GB from earlier full runs. On 2026-12-08 08:34-09:04 an inner pytest started by tests/unit/test_suite_isolation_inherited_columns.py spent ~30 min in atexit_callfuncs (sampled), holding one xdist worker; the same command run standalone took 9 s. Reproduced in a private root: a trivial pytest deleted pytest-1 and pytest-2, two other sessions' dirs, at exit. Seven test files start an inner pytest.

<!-- fr:journal kind=root-cause scope=debug id=rc-selection created=2026-12-08T08:18:16+00:00 -->
### rc-selection · root-cause · --fr-scope keeps most of the suite for a branch touching widely imported modules, and collects all of it in every worker

For feat/metadata-off-product-branch: 612 of 1,086 test files, ~4,490 CI-s. Direct importers of changed modules alone are ~2,490 CI-s, so no import rule can reach 5 minutes; the tier needs a time budget. Two smaller leaks: a run artifact (a plan's _meta.yaml, 01.yaml) selected every test that names that file name (94 files each), and every xdist worker collected all 24,698 items (~40 s each) before deselecting.
