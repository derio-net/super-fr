<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-pre-split-branch-carry--pre-split-branch-carry

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T19:56:52+00:00 -->
### repro-1 · repro · migrate-branch refuses pre-split forms on v11.1.0

Synthetic repos (d0dcff48f5): a repo-placement WIP branch, then the repo goes quiet. (1) branch adds docs/acceptance/matrix.yaml v5: refused, no rule says where it belongs. (2) adds docs/acceptance/report_local.html: same. (3) edits a matrix its base held: same. All rolled back. (4) changes .devcontainer/fr-profiles.yaml: the carry succeeds and leaves the file; fr migrate artifacts then refuses because it differs from the default branch copy.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T19:58:51+00:00 -->
### cause-1 · root-cause · migrate-branch joins raw files and never migrates the retired forms

fr.placement.move_branch.into hands a branch's files to fr.placement.join as they are. The join knows live kinds only, so the retired matrix kind and the derived reports have no rule. fr placement move does not hit this: move_tree._migrate runs the registered hops on its copy first. The same omission leaves .devcontainer/fr-profiles.yaml on the branch, and fr migrate artifacts then demands it land on the default branch, which stopped holding it when the configuration moved.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T20:17:19+00:00 state=open -->
### fix-1 · finding [open] · Retired forms are converted before the join

fr.placement.pre_split judges each matrix row three ways (branch, its base, merged rows): added rows go to the branch's fragment, changed ones become amendments that must reproduce the row exactly, a row changed on both sides or one whose merge cannot be read refuses the whole carry. Reports are derived and left behind. A changed old profiles file is proposed on fr-config and leaves the branch once merged. Pinned by tests/unit/test_placement_pre_split_branch.py, which failed before the change.

<!-- fr:journal kind=finding scope=debug id=fix-1-resolved created=2026-12-22T20:17:19+00:00 state=fixed resolves=fix-1 -->
### fix-1-resolved · finding [fixed] · resolves fix-1: Retired forms are converted before the join

Fixed with the failing tests committed first.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-22T21:06:00+00:00 -->
### review-1 · review · Independent review of the pre-split carry: 21 findings in five rounds, all in scope and fixed

CarryFixReview raised d-r1 to d-r9, CarryFixRecheck d-r10 to d-r13, CarryFinalReview d-r14 to d-r19, CarryLastReview d-r20 and d-r21. CarryDeltaReview reviewed d9e34de217 and raised none. The one commit after it changes only the reviewed stamp of docs/explainers/fr-isolation.md.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A row held by another in-flight feature was defined twice

Rows of every fragment on the placement branch are read; an equal or untouched one stays its owner's, a differing one refuses. test_a_row_of_the_branch_below_this_one_is_not_defined_twice.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · An edit to a gate-pending row undid its walk

A row in Effective.awaiting is never amended; the carry refuses and names it. test_a_change_of_a_row_that_waits_for_a_gate_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · An AcceptanceError escaped and left the marker changed

Fragments with no rows are supported and the error is a refusal. test_a_fragment_with_no_rows_yet_takes_the_matrixs.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · A second run refused a row the first had amended

Rows are compared after the branch's own amendments. test_a_changed_row_that_comes_again_is_known.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The profiles check could strand a pending push

The pending pair is pushed first and profiles are left to the next run. test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · A repo-defined strategy was looked up in a scratch directory

v5_text gives the 4 to 5 hop the real checkout. test_a_strategy_of_the_repository_is_known_to_an_earlier_matrix.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · Refusals named remedies that cannot run in a drifted workspace

The messages name migrate-branch and the branch's own file; an unreadable base no longer blocks. test_a_refusal_names_only_what_works_in_a_drifted_workspace, test_an_unreadable_base_matrix_does_not_stop_the_branchs.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · A matrix of another repository was pushed and broke the fold

Refused before anything is written. test_a_matrix_of_another_repository_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · Rows were announced before the write

The lines are held until the push landed. test_a_push_that_is_refused_announces_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · The branch's fragment could go over a newer one on fr

The branch's fragment is merged into the one on fr row by row. test_a_stale_fragment_adds_to_the_one_on_fr_and_takes_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · A refusal after a finished push said nothing was written

That path no longer judges profiles; it says to run again and keeps the new marker. Asserted in test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · Stealth dropped the notes when there was nothing to copy

The notes are printed whenever the copy returns. test_a_report_left_behind_is_said_under_stealth_too.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · A flow-style amendments list could be lost

The read-back compares every earlier row and amendment as well. test_an_amendment_the_fragment_had_is_never_lost.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · A stale fragment with no matrix beside it still replaced the newer one on fr

Every fragment carry of a branch with a feature goes through the row-by-row merge. test_a_stale_fragment_adds_to_the_one_on_fr_and_takes_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · The remedy for a differing fragment dropped rows only it held

Such rows are added; only differing rows refuse, by id. Same test, and test_a_row_the_branch_and_fr_say_otherwise_of_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · A second stealth copy of an unchanged branch was refused

test_a_second_stealth_copy_of_the_same_branch_says_the_same.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r17 · finding [open] (reviewer: in scope) · The carry's notes were lost when a push ended uncertain

They are printed whenever the carry is kept. Asserted in test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · A profiles file that only changed version was refused as a conflict

It is dropped as no change. test_a_profiles_file_that_only_changed_version_is_no_change.

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · The remedy for a row of an unmerged feature could not work

It names that feature's workspace, or waiting for the merge. test_a_changed_row_of_an_unmerged_feature_says_where_to_record_it.

<!-- fr:journal kind=finding scope=debug id=d-r20 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r20 · finding [open] (reviewer: in scope) · An older text brought back by a merge replaced the newer one on fr

The branch's text must descend from the one on fr to replace it. test_an_older_text_that_comes_back_does_not_replace_the_newer.

<!-- fr:journal kind=finding scope=debug id=d-r21 created=2026-12-22T21:06:00+00:00 state=open review_scope=in -->
### d-r21 · finding [open] (reviewer: in scope) · Amendments were compared as one list and not per row

Compared per row. test_amendments_are_compared_row_by_row.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A row held by another in-flight feature was defined twice

Rows of every fragment on the placement branch are read; an equal or untouched one stays its owner's, a differing one refuses. test_a_row_of_the_branch_below_this_one_is_not_defined_twice.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: An edit to a gate-pending row undid its walk

A row in Effective.awaiting is never amended; the carry refuses and names it. test_a_change_of_a_row_that_waits_for_a_gate_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: An AcceptanceError escaped and left the marker changed

Fragments with no rows are supported and the error is a refusal. test_a_fragment_with_no_rows_yet_takes_the_matrixs.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: A second run refused a row the first had amended

Rows are compared after the branch's own amendments. test_a_changed_row_that_comes_again_is_known.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: The profiles check could strand a pending push

The pending pair is pushed first and profiles are left to the next run. test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: A repo-defined strategy was looked up in a scratch directory

v5_text gives the 4 to 5 hop the real checkout. test_a_strategy_of_the_repository_is_known_to_an_earlier_matrix.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: Refusals named remedies that cannot run in a drifted workspace

The messages name migrate-branch and the branch's own file; an unreadable base no longer blocks. test_a_refusal_names_only_what_works_in_a_drifted_workspace, test_an_unreadable_base_matrix_does_not_stop_the_branchs.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: A matrix of another repository was pushed and broke the fold

Refused before anything is written. test_a_matrix_of_another_repository_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: Rows were announced before the write

The lines are held until the push landed. test_a_push_that_is_refused_announces_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: The branch's fragment could go over a newer one on fr

The branch's fragment is merged into the one on fr row by row. test_a_stale_fragment_adds_to_the_one_on_fr_and_takes_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: A refusal after a finished push said nothing was written

That path no longer judges profiles; it says to run again and keeps the new marker. Asserted in test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: Stealth dropped the notes when there was nothing to copy

The notes are printed whenever the copy returns. test_a_report_left_behind_is_said_under_stealth_too.

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: A flow-style amendments list could be lost

The read-back compares every earlier row and amendment as well. test_an_amendment_the_fragment_had_is_never_lost.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: A stale fragment with no matrix beside it still replaced the newer one on fr

Every fragment carry of a branch with a feature goes through the row-by-row merge. test_a_stale_fragment_adds_to_the_one_on_fr_and_takes_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: The remedy for a differing fragment dropped rows only it held

Such rows are added; only differing rows refuse, by id. Same test, and test_a_row_the_branch_and_fr_say_otherwise_of_is_refused.

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: A second stealth copy of an unchanged branch was refused

test_a_second_stealth_copy_of_the_same_branch_says_the_same.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r17 -->
### d-r17-resolved · finding [fixed] · resolves d-r17: The carry's notes were lost when a push ended uncertain

They are printed whenever the carry is kept. Asserted in test_a_pending_push_is_finished_before_the_profiles_are_judged.

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: A profiles file that only changed version was refused as a conflict

It is dropped as no change. test_a_profiles_file_that_only_changed_version_is_no_change.

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: The remedy for a row of an unmerged feature could not work

It names that feature's workspace, or waiting for the merge. test_a_changed_row_of_an_unmerged_feature_says_where_to_record_it.

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r20 -->
### d-r20-resolved · finding [fixed] · resolves d-r20: An older text brought back by a merge replaced the newer one on fr

The branch's text must descend from the one on fr to replace it. test_an_older_text_that_comes_back_does_not_replace_the_newer.

<!-- fr:journal kind=finding scope=debug id=d-r21-resolved created=2026-12-22T21:06:00+00:00 state=fixed resolves=d-r21 -->
### d-r21-resolved · finding [fixed] · resolves d-r21: Amendments were compared as one list and not per row

Compared per row. test_amendments_are_compared_row_by_row.
