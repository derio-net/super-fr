<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-move-verify-fold-order

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T06:09:37+00:00 -->
### repro-1 · repro · move --to quiet on main after #1982 refuses: acceptance fold differs

Operator rehearsal (rc.5, mirror of main at 7d6ce7615 plus a fragment-removal commit): fr placement move --to quiet stops at verify with 'the destination's acceptance fold differs from the source's (an amendment would apply in another order); nothing was switched'. Comparing fold(root, ref=source_sha) to fold_of_space over the copied fr worktree in that clone: one row differs, ci-under-time-budget: notes differ and it is contested only in the destination. Rehearsal 6 (main before #1982) passed.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-11T06:09:39+00:00 -->
### root-cause-1 · root-cause · a moved feature is ordered by its newest edit of any file, and #1982 edited 40 archived specs

move._content_head dates a moved feature by the newest first-parent commit that changed any of its files; the destination fold orders each feature's amendments by that position (fold._outside_fold, intro = feature.position). #1982 normalised Test Plan headings in ~40 archived specs, among them 2026-09-26-ci-time-budget-design.md, so moved__2026-09-26-ci-time-budget got position 1235 (c9dae26), after moved__2026-11-17-batch-acceptance-edits (1034). Its amendment base 0 (added #1464, 2026-11-14) then applies after batch-acceptance-edits' base 1 (#1533, 2026-11-17): the row is contested and keeps base 0's note. The source fold orders each amendment by the commit that introduced it (fold._introductions), which no spec edit moves. Same class as root-cause-3 of 2026-12-10-move-head-skips-root-rename, one level wider: any non-fragment edit reorders.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-1 created=2026-12-11T06:09:42+00:00 -->
### hyp-1 · hypothesis · order a moved feature by the commit that introduced its newest amendment

For a group whose fragments carry amendments, take the head from the per-amendment introductions over the source ref (the positions the source fold uses), the newest of them; a group with no amendment keeps _content_head. The destination then reproduces the source order whenever one feature's amendments do not interleave with another's on one row, and verify still refuses when they do.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-11T06:34:54+00:00 state=fixed -->
### fix-1 · finding [fixed] · a feature with amendments is dated by its newest amendment

fr.acceptance.fold.amendment_heads gives each fragment the first-parent commit that introduced its newest amendment, from the same _introduced_at the source fold orders by; move._repo_groups dates a group whose fragments carry amendments by the newest of them, and keeps _content_head otherwise. Pinned by tests/unit/test_placement_move_amendment_head.py (red before: the heading edit was alpha's head). Rehearsal 7 on main 7d6ce7615 with this branch's fr: move verified 2840 files, acceptance and debt identical, validation clean.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-11T06:36:09+00:00 -->
### review-1 · review · code review of the amendment-head fix: no findings

One dispatched reviewer read 6c1f47cab (fold.amendment_heads/_introduced_at, move._repo_groups, the test). No finding at confidence 80 or above: positions index one commits list per call and order like the first-parent line, so the max over a group's fragments is sound; respelled fragments are keyed by their tip path, which is in the group's file list; the head's other uses (group commit date, frozen_commit, HEADS/BASE, base=head^1, the merged record) hold when the head is older than the newest spec edit; the new head is never newer than the old and equals the source fold's position for the feature's newest amendment, so no pair the old code ordered right is now wrong. Noted, not raised: one position per feature cannot order a feature whose amendments interleave with another's on one row (pre-existing; verify refuses it); the test does not run verify itself (the real-data rehearsal does).
