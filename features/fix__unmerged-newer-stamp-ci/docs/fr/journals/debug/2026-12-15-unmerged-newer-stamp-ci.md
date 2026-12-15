<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-unmerged-newer-stamp-ci

<!-- fr:journal kind=repro scope=debug id=15f3e27bcdf2 created=2026-12-15T08:17:20+00:00 -->
### 15f3e27bcdf2 · repro · fr validate artifacts fails on an unmerged feature's run cursor stamped 13

In a branch cut from origin/main (fr 9.2.8, run kind current_version 12), with origin/fr fetched: `uv run fr validate artifacts` prints `features/feat__omp-harness/docs/fr/runs/2026-12-15-feat-omp-harness.yaml: written for run artifact version 13, but fr 9.2.8 only understands up to version 12` and exits 1 (1 problem in 212 artifacts). feat/omp-harness is unmerged and moves the run kind 12 -> 13 in its own code. The same file fails test_validate_artifacts::test_this_repos_own_artifacts_are_structurally_valid and test_migration_run_provenance::test_this_repos_own_run_cursors_are_current.
