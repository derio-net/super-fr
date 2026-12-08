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

<!-- fr:journal kind=finding scope=debug id=f-bounded-tier created=2026-12-08T09:14:00+00:00 state=fixed -->
### f-bounded-tier · finding [fixed] · The fast tier is bounded: budget 120 CI-s, deadline 240 s, nearest tests first

tests/fr_scope.py gains rank/file_costs/within_budget/order_key/may_collect; tests/conftest.py gains --fr-scope-budget and --fr-scope-deadline (each refuses without --fr-scope, each prints one line naming what CI runs instead), skips collecting files the tier cannot keep, and sends its summary lines from xdist workers to the controller (before, a parallel tier printed none). A run artifact no longer selects by file name. .fr/ci.yaml's fast_tier uses both bounds at -n 4; .test_durations is refreshed from CI run 47135818464 (it lacked 8,055 of 24,698 tests, which the budget would have priced at the median).

Pinned by tests/unit/test_fr_scope.py (ranking, budget, deadline, collection, xdist lines, run-artifact mentions) and tests/unit/test_tests_mode.py::test_this_repo_declares_its_own_fast_tier.

Measured on this host: a change to the 44 widely imported modules the other run touches took 4 min 18 s (load 21-33): 1,561 tests run, 22 left by the deadline. Before, the same selection at a 300 CI-s budget took 26 min (load 36-47) and the unbudgeted tier 32-72 min. This branch's own tier: 3 min 12 s, 5,843 passed. Not run locally any more: the selected files beyond the budget, listed by count each run; CI's full lane still runs every test.

<!-- fr:journal kind=finding scope=debug id=f-temp-root created=2026-12-08T09:14:03+00:00 state=fixed -->
### f-temp-root · finding [fixed] · pytest sessions and the pytests tests start no longer clean the host's shared temp root

tests/conftest.py: a session (not an xdist worker, no --basetemp, no PYTEST_DEBUG_TEMPROOT given) uses $TMPDIR/fr-suite-<hash of the checkout>, only when it is a real directory owned by this user with no group/other access (private_dir); the session fixture points PYTEST_DEBUG_TEMPROOT for child processes at a dir inside the session's basetemp. Pinned by tests/unit/test_suite_child_temproot.py.

<!-- fr:journal kind=discovery scope=debug id=d-import-cost created=2026-12-08T09:14:16+00:00 -->
### d-import-cost · discovery · Importing fr.cli costs ~0.9 s on this host, paid by every fr subprocess a test starts

python -X importtime: fr.cli 0.91 s cumulative at load ~30, spread over pydantic model modules (fr.triage.model 53 ms self, fr.types 17 ms, ...). Not changed here: making it cheaper is a lazy-import refactor of the CLI, not a fast-tier fix.
