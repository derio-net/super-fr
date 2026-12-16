<!-- fr:journal-schema=5 -->
# Journal: 2026-12-ci-acceptance-own-feature--ci-acceptance-own-feature

<!-- fr:journal kind=repro scope=debug id=a7a5e5c3f153 created=2026-12-16T07:43:51+00:00 -->
### a7a5e5c3f153 · repro · A detached CI checkout's read space names no feature of its own

On a quiet repo's Actions pull_request checkout (detached, no fr worktree), `fr.artifacts.paths.read_space` returns the origin/fr snapshot with `feature=None`, so `fold._outside_fold` adds no own fragments: a PR's amendments to merged rows are not folded and `fr acceptance check` reports the old refs (#2028, #2034). Pinned by `tests/unit/test_ci_quiet_reads.py::test_a_pull_requests_ci_folds_its_own_unmerged_feature` (red: `assert None == '2026-12-b'`).
