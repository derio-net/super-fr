<!-- fr:journal-schema=5 -->
# Journal: 2026-12-ci-acceptance-own-feature--ci-acceptance-own-feature

<!-- fr:journal kind=repro scope=debug id=a7a5e5c3f153 created=2026-12-16T07:43:51+00:00 -->
### a7a5e5c3f153 · repro · A detached CI checkout's read space names no feature of its own

On a quiet repo's Actions pull_request checkout (detached, no fr worktree), `fr.artifacts.paths.read_space` returns the origin/fr snapshot with `feature=None`, so `fold._outside_fold` adds no own fragments: a PR's amendments to merged rows are not folded and `fr acceptance check` reports the old refs (#2028, #2034). Pinned by `tests/unit/test_ci_quiet_reads.py::test_a_pull_requests_ci_folds_its_own_unmerged_feature` (red: `assert None == '2026-12-b'`).

<!-- fr:journal kind=root-cause scope=debug id=e6ae253aad87 created=2026-12-16T07:44:02+00:00 -->
### e6ae253aad87 · root-cause · reader_layout names a branch only when the placement worktree is here

`fr.placement.unconverted.reader_layout` sets `branch = _branch_for(product) if space is not None ...`: with no fr worktree (CI) `space` is None, so the snapshot layout is built with no branch and therefore no own feature. Even if asked, `branch_of` reads a detached HEAD or a marker, neither of which a CI checkout has; the PR's head is known only from the Actions event (`pull_request.head.ref`, plus the fork owner when the head repo is not the base).

<!-- fr:journal kind=finding scope=debug id=fix-2042 created=2026-12-16T07:52:23+00:00 state=fixed -->
### fix-2042 · finding [fixed] · The CI snapshot names the PR's feature from the Actions event

`fr.git.ci_pull_request_head` (head ref plus fork owner from GITHUB_EVENT_PATH, only for the checkout at GITHUB_WORKSPACE) feeds `fr.placement.unconverted.reader_layout` when no fr worktree is there; `_layout` now passes `fork` to `feature_of_branch`/`feature_for_branch`. A pull_request event without head or fork owner raises SettingsError (fail closed). Tests: `tests/unit/test_ci_quiet_reads.py::test_a_pull_requests_ci_folds_its_own_unmerged_feature` (red before: snapshot feature None; now `acceptance check`/`summary` fold the amendment), `::test_a_ci_run_that_is_no_pull_request_folds_merged_features_alone`, `::test_a_fork_pr_with_the_same_branch_name_is_not_given_that_feature`, `::test_a_pr_whose_head_cannot_be_told_refuses_rather_than_folding_merged_alone`.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T07:55:14+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · No test for a PR whose branch has no feature yet, a push event file, or a GITHUB_WORKSPACE mismatch

Reviewer: every PR test uses feat/b, which already has a feature.yaml; the common case (feature_for_branch mints an id absent from the index, then acceptance check/summary run on the snapshot) is untested, as are a push event file on a detached checkout and GITHUB_WORKSPACE naming another checkout.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T07:58:04+00:00 -->
### review-1 · review · One reviewer over 4f4f9cb25: fix correct, one in-scope test gap (d-r1)

An independent reviewer read the fix against push, schedule, merge_group, pull_request_target, local detached checkouts and stealth with a given root; fail-closed paths; fork handling against feature.yaml's `fork` and `_lookup`; `feature_for_branch` minting an id in a snapshot; the `_READ` key. It found the behaviour correct and raised d-r1 (in): no test for a PR whose branch has no feature yet, a push event file, or a GITHUB_WORKSPACE mismatch.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T07:58:04+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: No test for a PR whose branch has no feature yet, a push event file, or a GITHUB_WORKSPACE mismatch

Added tests/unit/test_ci_quiet_reads.py::test_a_pr_whose_branch_has_no_feature_yet_reads_the_merged_rows_and_passes (fails without the fix: the snapshot names no feature) and ::test_a_push_event_or_another_checkouts_event_names_no_feature[push-event|another-workspace].

<!-- fr:journal kind=finding scope=debug id=pr2051-mint created=2026-12-16T08:56:17+00:00 state=fixed -->
### pr2051-mint · finding [fixed] · CI minted a feature id for a PR head that names none, so an unnameable branch failed the check

From t8's review of #2051. `_layout` now takes `mint`; the CI snapshot path passes False and keeps no own feature when the head names none. Pinned by tests/unit/test_ci_quiet_reads.py::test_a_pr_whose_branch_has_no_feature_and_no_name_left_folds_merged_alone (red: NamingError on '___'). Fixed in 7617362b5.

<!-- fr:journal kind=finding scope=debug id=pr2051-unset-event created=2026-12-16T08:56:38+00:00 state=fixed -->
### pr2051-unset-event · finding [fixed] · A pull_request run with no GITHUB_EVENT_PATH read as no pull request

From t8's review of #2051. `ci_pull_request_head` refuses when GITHUB_EVENT_NAME is a pull_request-family event and no event file is named. Pinned by ::test_a_pull_request_run_whose_event_cannot_be_read_refuses[unset-path]; missing/malformed files and a fork-claimed feature are pinned beside it. Fixed in 7617362b5.

<!-- fr:journal kind=decision scope=debug id=6cba05b98ea7 created=2026-12-16T08:56:56+00:00 -->
### 6cba05b98ea7 · decision · A checkout below GITHUB_WORKSPACE keeps the pre-#2042 fold; no sha match

t8's optional nit: an actions/checkout with path: sub is not at GITHUB_WORKSPACE's root and silently gets the merged-only fold. Not changed. Matching HEAD to a sha is ambiguous: under pull_request_target GITHUB_SHA is the base tip, so a sha match would read a base checkout as the PR's own, and a merge sha in the event can be stale. The fallback is the old, safe answer, never a wrong feature, and this repo's workflows check out at the workspace root. Follow-up for the fr-queue/** run: #2054.
