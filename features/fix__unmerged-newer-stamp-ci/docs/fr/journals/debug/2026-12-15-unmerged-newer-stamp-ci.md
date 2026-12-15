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

<!-- fr:journal kind=finding scope=debug id=fix-inflight-newer created=2026-12-15T08:21:16+00:00 state=fixed -->
### fix-inflight-newer · finding [fixed] · fr validate artifacts and the own-cursor test excuse a newer stamp only for a feature positively in flight

`fr.artifacts.inflight.in_flight(repo_root, path)` (new) judges the feature root holding a file in flight only on positive git evidence: `merged_features` (git, no forge) has a readable default ref and lists it unmerged, its `OWNER` branch is not the default one and still has a local or remote ref (`merged.has_live_branch`, new), and its `merged.yaml` holds no record and reads cleanly. Every doubt, and any error while judging, keeps the strict failure.

`validate_artifact` takes an `in_flight` judge; a file stamped past this fr in such a feature is listed in `ValidationReport.in_flight` as `newer, unmerged` and does not fail the report. `fr validate artifacts` prints it beside the migratable ones. `test_this_repos_own_run_cursors_are_current` skips the same files.

Failing test first: `tests/unit/test_validate_in_flight_newer.py` (8 cases: in flight passes; merged, deleted branch, merge record, unreadable stamp, another feature's merged file, unreadable default ref all still fail). Each guard was mutation-checked: removing it turns its case red. Verified on this repo's own tree, both through the live `fr` worktree and through a detached clone that reads the origin/fr snapshot as CI does (exit 0, the omp-harness cursor listed as in flight).

<!-- fr:journal kind=discovery scope=debug id=pr-2028-same-gap created=2026-12-15T08:21:16+00:00 -->
### pr-2028-same-gap · discovery · PR #2028 (feat/fr-branch-layout) has two gaps of its own; reported, its branch not touched

1. `test_fr_branch_convert_real_copy` fails in a test helper, not in fr: `tests/unit/old_answers.py:246` (on that branch only) calls `view_for(root).every(kind)` with no `problems=`, the strict form, so the released fr raises `ViewFileError` on the omp-harness v13 cursor. The released readers (`features.every`, `ArtifactView.readable`) already skip a newer file per file. The scenario's copy holds no `feat/omp-harness` branch, so this fix would not place it as in flight either: the helper should read with `problems=` and compare the files both frs read.
2. That branch reads the new layout (`features/<yyyy-mm>/<slug>/`, the branch in `feature.yaml`), while `fr.artifacts.inflight.feature_of` and `owner_of` read the old `features/<feature-id>/OWNER`. When #2028 merges after this fix, `feature_of`/`in_flight` must be ported to its layout, or the in-flight rule silently stops applying (it fails strict, so CI goes red again rather than hiding anything).

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-15T08:37:06+00:00 -->
### review-1 · review · Independent adversarial review of the in-flight newer-stamp excuse: five in-scope findings

One reviewer, dispatched with the code and the requirement (not the fixer's conclusion), read-only, confined to the workspace and the quiet artifact worktree. It confirmed the fix on the real repo and on the detached CI snapshot path, that unreadable and negative stamps and git-merged features still fail, that files outside `features/<id>` are never excused, and that a crafted OWNER on a git-merged feature is still caught. It raised five in-scope findings, d-r1 to d-r5, each fixed below with a test.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-15T08:37:06+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · in_flight treated merged_features' 'cannot tell' (no/unknown BASE, tip None, unreadable history) as unmerged

inflight.py read `fid in view.unmerged` and ignored `view.notices`; a feature with no BASE, a BASE the clone lacks, an unresolvable tip or an unreadable history lands in `unmerged` with a notice, so a merged feature's newer file was excused.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-15T08:37:06+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · a squash/rebase-merged feature whose branch is kept (local branch included) was excused: no forge read

`has_live_branch` counted `refs/heads/<b>` as well as the remote ref, and nothing read the forge, so a squash merge with a kept branch, or the local branch left on a developer host, kept the file excused.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-15T08:37:06+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · four test_this_repos_own_live_records_are_current tests stayed strict over newer record stamps

test_migration_record_{delegated,visual,input_unconfirmed,questions}.py assert `read_version == current_version` over every record on origin/fr, so a branch moving the record kind would break every suite the same way.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-15T08:37:06+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · no test covered the detached CI snapshot path the fix targets

Every test ran with HEAD on a branch and the live quiet worktree; CI is detached and reads `read_space`'s materialised copy.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-15T08:37:06+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · validate._in_flight's bare except swallowed why the judgement failed

Any error became None silently, leaving only the generic 'upgrade fr' failure.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-15T08:37:06+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: in_flight treated merged_features' 'cannot tell' (no/unknown BASE, tip None, unreadable history) as unmerged

`in_flight` now returns `Doubt(why)` unless the evidence is positive: the default ref and its tip resolve; no notice of the view names the feature or says the history could not be read; the root's BASE is a commit this clone holds; then the unmerged verdict. Tests: test_a_root_with_no_base_is_not_judged_unmerged, test_an_unreadable_history_is_doubt (red without the notice guard). The explicit BASE check sits behind merged_features' own notice for the same root, so it is a second layer no test isolates.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-15T08:37:06+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: a squash/rebase-merged feature whose branch is kept (local branch included) was excused: no forge read

`merged.has_remote_branch` (replacing has_live_branch) counts only `refs/remotes/<remote>/<branch>`. `in_flight` takes an optional forge and asks it about the ONE branch: any merged PR makes the file strict. `fr validate artifacts` passes `forge_for(repo_root)`, and ci.yml's validate-artifacts step gets `GH_TOKEN: github.token` with `pull-requests: read`. A forge read that fails leaves the git verdict and prints a notice, so a rate limit cannot turn CI red; without a forge (offline tests) a squash merge whose REMOTE branch was kept remains the one documented gap. Tests: test_a_local_branch_alone_is_no_evidence, test_a_squash_merge_the_forge_reports_is_strict (asks only feat/a), test_a_forge_with_no_merged_pr_keeps_the_feature_in_flight, test_a_forge_that_cannot_be_read_leaves_the_git_verdict.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-15T08:37:06+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: four test_this_repos_own_live_records_are_current tests stayed strict over newer record stamps

`tests/own_current.py::assert_own_current(repo_root, kind)` is the one check; the four record tests and the run test call it. A newer file of a merged or unjudgeable feature fails naming the doubt.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-15T08:37:06+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: no test covered the detached CI snapshot path the fix targets

test_a_detached_checkout_reads_the_snapshot_and_judges_the_same detaches the checkout, asserts the files read are the `fr-artifacts-` snapshot copy, the in-flight one excused and the merged one failing.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-15T08:37:06+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: validate._in_flight's bare except swallowed why the judgement failed

A raised judgement becomes `Doubt('the in-flight judgement failed (<type>: <message>)')`, and every strict newer-stamp failure ends `; not excused as in flight: <why>`. Test: test_a_judgement_that_raises_is_strict_and_says_so.
