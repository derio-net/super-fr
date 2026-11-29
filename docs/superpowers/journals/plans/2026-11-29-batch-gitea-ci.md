<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-gitea-ci

<!-- fr:journal kind=discovery scope=plan id=p1-trigger-reexport created=2026-11-28T23:56:13+00:00 phase=1 -->
### p1-trigger-reexport · discovery · trigger re-exports need explicit aliases (phase 1)

ruff --fix drops an unused re-export from fr.artifacts.trigger and mypy then rejects in_ci imports from it; the `X as X` form keeps both quiet.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the template edit was a pure deletion; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

a one-regex widening; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the move itself was the cleanup; trigger keeps thin aliases

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a message and docs edit; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-29T00:04:43+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Acceptance rows gitea-scaffold-no-upload and ci-default-branch-source left not-implemented with no levels although this PR adds their tests (phase 1)

docs/acceptance/features/2026-11-29-batch-gitea-ci.yaml; the acceptance-matrix rule moves them in the same PR.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-29T00:04:43+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · test_a_bad_name_is_ignored passes even with the name check removed (phase 1)

No origin/<name> existed and @{-1} had no previous branch, so the resolver answered origin/main either way (tests/unit/test_git_ci_default_branch.py).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-29T00:04:43+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The cache test passes on the packed-refs fingerprint alone, so it does not pin R7 (phase 1)

update-ref -d rewrites packed-refs, which every fingerprint stats; a loose CI ref is needed to prove the CI name is watched.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-29T00:04:43+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · _ci_default_branch runs twice per cache miss in CI and reads the event file eagerly (phase 1)

git.py: extra_watch and _default_ref_of each called it; the event file was read even when CI_DEFAULT_BRANCH answered.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-29T00:04:43+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · commit._default_branch docstring still describes four sources / steps 1-2 though it delegates to the three-source resolver (phase 1)

packages/fr/src/fr/artifacts/commit.py:176-205; the wording was already loose before this change.

<!-- fr:journal kind=review scope=plan id=review-p1-1 created=2026-11-29T00:04:43+00:00 phase=1 -->
### review-p1-1 · review · phase 1 review: 5 findings (4 in scope, fixed; 1 out) (phase 1)

Dispatched reviewer (separate context) checked R1-R10 against git.py, ci_env.py, trigger.py, scaffold.py, amend.py, the tests, goldens and docs: no correctness bug in the resolver. p1-r1 fixed by fr acceptance set-status (both rows -> ci with level refs); p1-r2 and p1-r3 fixed by tests that assert _ci_default_branch directly with refs only the guard stops, and a loose CI ref with packed-refs unchanged; p1-r4 fixed by one memoised CI-name lookup per question shared by the watch list and the git work, the event file read lazily, and no strip (exact input, the reviewer's R5 note), with a call-count test; p1-r5 out of scope.

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-29T00:04:43+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-1 · lens · two new test groups passed with the code they guard removed; sweep the rest of the new tests for the same (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-29T00:04:43+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Acceptance rows gitea-scaffold-no-upload and ci-default-branch-source left not-implemented with no levels although this PR adds their tests (phase 1)

fr acceptance set-status moved both rows to ci with their level refs (ded6028, 51b211f).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-29T00:04:43+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: test_a_bad_name_is_ignored passes even with the name check removed (phase 1)

test_a_bad_name_is_ignored now builds a previous branch and an origin/-x ref, adds ' dev', and asserts _ci_default_branch is None.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-29T00:04:43+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The cache test passes on the packed-refs fingerprint alone, so it does not pin R7 (phase 1)

test_a_loose_ci_ref_appearing_invalidates_the_cached_answer: loose ref written, packed-refs byte-identical.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-29T00:04:43+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: _ci_default_branch runs twice per cache miss in CI and reads the event file eagerly (phase 1)

remote_default_ref memoises the CI name once per question; the event pair is read lazily; test_a_cache_miss_asks_for_the_ci_name_once.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-29T00:04:43+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: commit._default_branch docstring still describes four sources / steps 1-2 though it delegates to the three-source resolver (phase 1)

The docstring drift predates this change: commit._default_branch already delegated steps 1-2 to remote_default_ref before the CI source was added.
