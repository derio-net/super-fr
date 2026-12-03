<!-- fr:journal-schema=5 -->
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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs-currency.md:110-111 says fr reads the CI-named branch without its conditions

git.py uses it only for this checkout and when origin/<name> exists.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · _ci_default_branch swallowed GitUnavailableError and a failed toplevel read into 'no CI name'

The resolver then fell through to the well-known names instead of failing closed like its other sources; a timeout was retried per pair.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · _event_default_branch did not catch RecursionError from a deeply nested event file

json.loads raises RecursionError, which escaped the shared resolver against R5.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · The no-default-ref refusal never says what the CI named or how to fetch it

amend.py refusal gave only the generic fetch.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · trigger.py kept the dead _FALSY alias and a renaming _truthy alias after the move

trigger.py:208-209.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · _default_ref_of's optional ci_named with a fallback lambda served no caller

git.py:343.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · _ci_default_branch was hard to follow (lambda pairs, redundant test, shared lazy top)

git.py:378-393.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-11-29T00:15:32+00:00 state=open review_scope=out -->
### l-simplicity-r4 · finding [open] (reviewer: out of scope) · trigger.py _SKIP_FALSY duplicates fr.ci_env.CI_FALSY

A duplicate from before this change.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test bites the R7 race window extra_watch guards

The loose-ref test passes via consulted alone.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · The bad-name test's docstring credits the leading '-' guard, which git already covers

Removing the guard kept every test green.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test pins the order of the two CI sources

Reversing the pairs passed the suite.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-29T00:15:32+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The rev-parse --show-toplevel failure path has no test

Deleting the early return passed the suite.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-29T00:15:32+00:00 -->
### lens-review-1 · review · lens review: 4 lenses, 12 findings (11 in scope, fixed; 1 out)

One dispatched reviewer per lens (docs-accuracy, errors, simplicity, tests) over merge_base..HEAD and the shape file. Fixed in bce544820: ci_default_branch is two plain checks with one helper, a toplevel failure is a GitRefusal and GitUnavailableError propagates, RecursionError caught, the refusal names `git fetch <remote> <name>`, the trigger aliases dropped, ci_named required, the redundant leading-'-' guard dropped (git refuses it), tests for source order, the race window (proven to fail with extra_watch disabled) and the toplevel failure, the docs sentence states the conditions, and the spec's Design follows. l-simplicity-r4 predates this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs-currency.md:110-111 says fr reads the CI-named branch without its conditions

docs-currency.md now says: the default branch the CI names for this checkout, when origin/<name> exists.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: _ci_default_branch swallowed GitUnavailableError and a failed toplevel read into 'no CI name'

_named_for returns a GitRefusal on a failed toplevel read; GitUnavailableError propagates; one toplevel read per question; test_a_failed_toplevel_read_is_a_refusal.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: _event_default_branch did not catch RecursionError from a deeply nested event file

RecursionError added to _event_default_branch's caught errors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: The no-default-ref refusal never says what the CI named or how to fetch it

_ci_named_unfetched; test_the_refusal_names_the_fetch_of_a_ci_named_branch_that_is_not_fetched.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: trigger.py kept the dead _FALSY alias and a renaming _truthy alias after the move

Both aliases dropped; trigger calls ci_truthy.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: _default_ref_of's optional ci_named with a fallback lambda served no caller

ci_named is required; the fallback is gone.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: _ci_default_branch was hard to follow (lambda pairs, redundant test, shared lazy top)

ci_default_branch is two sequential checks sharing _named_for and _is_branch_name.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-11-29T00:15:32+00:00 state=open resolves=l-simplicity-r4 out_of_scope=true -->
### l-simplicity-r4-resolved · finding [out-of-scope] · resolves l-simplicity-r4: trigger.py _SKIP_FALSY duplicates fr.ci_env.CI_FALSY

_SKIP_FALSY existed in trigger.py before CI_FALSY moved; it guards FR_SKIP_MIGRATION, a different variable.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test bites the R7 race window extra_watch guards

test_a_ci_ref_appearing_while_git_answers_is_not_cached fails with extra_watch disabled.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: The bad-name test's docstring credits the leading '-' guard, which git already covers

Guard removed as redundant; the docstring credits git's own check.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test pins the order of the two CI sources

test_ci_default_branch_wins_over_the_event_file.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-29T00:15:32+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The rev-parse --show-toplevel failure path has no test

test_a_failed_toplevel_read_is_a_refusal.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-11-29T00:26:49+00:00 phase=1 state=open resolves=p1-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1799 -->
### p1-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1799] · resolves p1-r5: commit._default_branch docstring still describes four sources / steps 1-2 though it delegates to the three-source resolver (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1799.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved-2 created=2026-11-29T00:26:57+00:00 state=open resolves=l-simplicity-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1800 -->
### l-simplicity-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1800] · resolves l-simplicity-r4: trigger.py _SKIP_FALSY duplicates fr.ci_env.CI_FALSY

Filed at deliver as https://github.com/derio-net/super-fr/issues/1800.
