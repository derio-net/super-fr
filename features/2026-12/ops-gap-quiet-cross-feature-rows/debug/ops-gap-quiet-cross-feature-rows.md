<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-ops-gap-quiet-cross-feature-rows

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-15T12:44:48+00:00 -->
### repro-1 · repro · ops gate stage 1 refuses under quiet when the run amends another feature's row

Materialising feat__fr-branch-layout at artifact pin 524a0a6f3ebb with ArtifactCheckout.materialise(pin, _head_paths(...)) yields a scratch tree holding only that feature's fragment. exit_for_spec(scratch, spec, repo='super-fr') -> load_effective(scratch) -> effective(): scratch is no git work tree, so fold_texts(own fragments only); the pending add-level amendment of placement-defects-fixed (defined in moved__2026-12-03-metadata-off-product-branch) raises FoldError 'names unknown row', which gate.py turns into the stage-1 refusal under quiet (l-errors-r5).

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-15T12:45:24+00:00 -->
### root-cause-1 · root-cause · under quiet the ops-gap fold sees only the run's own fragments

gate._refuse_an_ops_gap materialises only the run's feature root at the pin, then exit_for_spec folds that scratch tree alone (fold_texts: no git work tree, no other feature). Under repo the whole docs/acceptance/features dir was materialised, so every row was visible; under quiet/stealth each feature's rows live in its own root, so a pending amendment of another feature's row names an unknown row and the fail-closed quiet branch refuses. Confirmed: fr.acceptance.fold._outside_fold(primary, <scratch's fragments>, space=<the run's feature>) at pin 524a0a6f3ebb folds 1018 rows incl. placement-defects-fixed and finds the 11 rows citing the spec.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-15T12:49:59+00:00 state=fixed -->
### fix-1 · finding [fixed] · the quiet ops-gap check folds the pinned feature root over every merged feature

gate._refuse_an_ops_gap now computes the matrix under quiet/stealth with _pinned_matrix -> fr.acceptance.fold.fold_feature_tree(primary, <the run's feature space>, scratch), i.e. _outside_fold with the run's own fragments read from the pinned scratch tree; exit_for_spec takes it as matrix=. A row no feature defines still refuses (FoldError, fail-closed). Failing test first: tests/unit/test_ops_gap_quiet_fold.py::test_the_ops_gap_check_knows_a_row_another_merged_feature_defines (red with the operator's message, green after); twin test_an_amendment_of_a_row_no_feature_defines_still_refuses. Live read-only check at pin 524a0a6f3ebb: gates {devops}, no ops gap.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-15T12:53:29+00:00 -->
### review-1 · review · one reviewer over the quiet ops-gap fold fix: no findings

Reviewer (standard tier) checked the ArtifactSpace built in _pinned_matrix for quiet and stealth (matches quiet_space / stealth_space), t.primary as the fold's root, fail-closed behaviour (FoldError and wrapped git/ViewUnreachable failures all land in the existing except), the frozen-commit vs pin semantics (benign: merged rows only add knowledge), exit_for_spec's new matrix argument, the tests and the docs. Returned `none`. It could not run the revert check; the orchestrator ran the new test before the fix, red with the operator's message.

<!-- fr:journal kind=finding scope=debug id=ind-1 created=2026-12-15T13:09:12+00:00 state=open review_scope=in -->
### ind-1 · finding [open] (reviewer: in scope) · the pinned ops-gap fold read other features and ledgers from the live origin/fr, not the pin

Independent adversarial review of #2036 (session t8). _pinned_matrix took only the run's own fragments from the pin; _outside_fold / read_ledgers read every other feature root and ledger amendment at the pushed origin/fr, so the gap verdict was not a function of the recorded pin (a ledger retire or a feature added after the pin could change which rows cite the spec).

<!-- fr:journal kind=finding scope=debug id=ind-2 created=2026-12-15T13:09:15+00:00 state=open review_scope=in -->
### ind-2 · finding [open] (reviewer: in scope) · the fold's notices were dropped

Independent adversarial review of #2036 (session t8). _pinned_matrix returned .matrix only, so a merged feature the fold skipped (e.g. no frozen commit) vanished silently, with any devops-gated row it defines.

<!-- fr:journal kind=finding scope=debug id=ind-3 created=2026-12-15T13:09:18+00:00 state=open review_scope=in -->
### ind-3 · finding [open] (reviewer: in scope) · a SettingsError from the fold crashed stage 1 instead of refusing

Independent adversarial review of #2036 (session t8). The quiet fold can raise SettingsError (ledger_root on a bad feature id, a view refusal), which is outside _refuse_an_ops_gap's caught tuple.

<!-- fr:journal kind=finding scope=debug id=ind-4 created=2026-12-15T13:09:20+00:00 state=open review_scope=in -->
### ind-4 · finding [open] (reviewer: in scope) · tests did not prove a real gap, an already-merged own feature, or stealth

Independent adversarial review of #2036 (session t8). Test 1 only showed no refusal (an empty fold would pass it); no case where another feature's devops-gated row citing the spec refuses; none where the run's own feature is merged (frozen and pin copies overlap); no stealth case.

<!-- fr:journal kind=finding scope=debug id=ind-5 created=2026-12-15T13:09:23+00:00 state=open review_scope=in -->
### ind-5 · finding [open] (reviewer: in scope) · the space root came from froot.parent.parent

Independent adversarial review of #2036 (session t8). nit: derive the space root from the checkout's features dir rather than path arithmetic.

<!-- fr:journal kind=finding scope=debug id=ind-6 created=2026-12-15T13:09:26+00:00 state=open review_scope=in -->
### ind-6 · finding [open] (reviewer: in scope) · exit_for_spec ignored matrix= when repo is None

Independent adversarial review of #2036 (session t8). nit: refuse or document it.

<!-- fr:journal kind=finding scope=debug id=ind-1-resolved created=2026-12-15T13:13:36+00:00 state=fixed resolves=ind-1 -->
### ind-1-resolved · finding [fixed] · resolves ind-1: the pinned ops-gap fold read other features and ledgers from the live origin/fr, not the pin

_pinned_matrix folds over pushed_space(ArtifactView(placement, checkout, pin, features dir)): feature roots, frozen commits and ledgers all come from the pin. Test: test_the_fold_is_read_at_the_pin (a feature merged and a ledger amendment after the pin change nothing); red before (cbd129d81)

<!-- fr:journal kind=finding scope=debug id=ind-2-resolved created=2026-12-15T13:13:39+00:00 state=fixed resolves=ind-2 -->
### ind-2-resolved · finding [fixed] · resolves ind-2: the fold's notices were dropped

the fold's notices are said through gate.say before its matrix is read. Test: test_the_folds_notices_are_said; red before (cbd129d81)

<!-- fr:journal kind=finding scope=debug id=ind-3-resolved created=2026-12-15T13:13:41+00:00 state=fixed resolves=ind-3 -->
### ind-3-resolved · finding [fixed] · resolves ind-3: a SettingsError from the fold crashed stage 1 instead of refusing

SettingsError joins the caught tuple, so under quiet/stealth it is the clean code-2 refusal. Test: test_a_settings_error_from_the_fold_refuses; red before (cbd129d81)

<!-- fr:journal kind=finding scope=debug id=ind-4-resolved created=2026-12-15T13:13:44+00:00 state=fixed resolves=ind-4 -->
### ind-4-resolved · finding [fixed] · resolves ind-4: tests did not prove a real gap, an already-merged own feature, or stealth

added test_another_features_devops_row_citing_the_spec_is_a_gap (a real gap refuses; an empty fold would pass), test_a_merged_own_feature_is_folded_once (revision 1, red before on the new seam), and every case runs over quiet and stealth (cbd129d81)

<!-- fr:journal kind=finding scope=debug id=ind-5-resolved created=2026-12-15T13:13:47+00:00 state=fixed resolves=ind-5 -->
### ind-5-resolved · finding [fixed] · resolves ind-5: the space root came from froot.parent.parent

the space root is pushed_space's at the pin and the feature id the checkout's feature_rel name; no parent.parent arithmetic (cbd129d81)

<!-- fr:journal kind=finding scope=debug id=ind-6-resolved created=2026-12-15T13:13:50+00:00 state=fixed resolves=ind-6 -->
### ind-6-resolved · finding [fixed] · resolves ind-6: exit_for_spec ignored matrix= when repo is None

exit_for_spec raises ValueError for matrix= without repo=, documented. Test: test_exit_for_spec_refuses_a_matrix_without_a_repo; red before (cbd129d81)
