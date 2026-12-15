<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-unmerged-newer-stamp-ci

<!-- fr:journal kind=repro scope=debug id=15f3e27bcdf2 created=2026-12-15T08:17:20+00:00 -->
### 15f3e27bcdf2 · repro · fr validate artifacts fails on an unmerged feature's run cursor stamped 13

In a branch cut from origin/main (fr 9.2.8, run kind current_version 12), with origin/fr fetched: `uv run fr validate artifacts` prints `features/feat__omp-harness/docs/fr/runs/2026-12-15-feat-omp-harness.yaml: written for run artifact version 13, but fr 9.2.8 only understands up to version 12` and exits 1 (1 problem in 212 artifacts). feat/omp-harness is unmerged and moves the run kind 12 -> 13 in its own code. The same file fails test_validate_artifacts::test_this_repos_own_artifacts_are_structurally_valid and test_migration_run_provenance::test_this_repos_own_run_cursors_are_current.

<!-- fr:journal kind=root-cause scope=debug id=cf1d2c1d1d86 created=2026-12-15T08:17:23+00:00 -->
### cf1d2c1d1d86 · root-cause · Whole-tree own-artifact checks walk every feature root on origin/fr, unmerged included, and judge a newer stamp strictly

`validate_repo` and `iter_artifact_paths` find files through `paths.search_roots`, which under quiet returns every feature root of `read_space` (the fr worktree, or in CI the materialised origin/fr snapshot), leaving out only closed-out roots. `validate_artifact` then fails any `version > kind.current_version`, with no notion of whose feature it is. Under `repo` an unmerged branch never put its files in another checkout, so a strict newer-stamp check met only files this fr should read. Under quiet the shared artifact branch carries in-flight features, so one branch that legitimately bumps a kind turns every other checkout red. The cross-feature view (`ArtifactView.every`) already treats a newer stamp as a per-file problem; the validator and the cursor test never got the same rule, and they need a narrower one because they are gates: excuse only a feature positively in flight.

<!-- fr:journal kind=hypothesis scope=debug id=55bfa40bf67f created=2026-12-15T08:17:25+00:00 -->
### 55bfa40bf67f · hypothesis · Excuse a newer stamp only for a feature git says is unmerged, whose branch is live and which has no merge record

New `fr.artifacts.inflight.in_flight(repo_root, path)`: the path lies in a feature root of `read_space`, the root names its OWNER branch, `merged_features` (git only, no forge) has a readable default ref and lists the feature as unmerged, the branch is not the default one, `merged.yaml` holds no record and reads cleanly, and the branch still has a local or remote ref (`merged.has_live_branch`). Every doubt returns None, which keeps the strict failure. `validate_artifact` lists such a file as `newer, unmerged` in `ValidationReport.in_flight` (it passes; `ok` ignores it); the cursor test skips it.
