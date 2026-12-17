<!-- fr:journal-schema=6 -->
# Journal: 2026-12-convert-real-copy-flake--convert-real-copy-flake

<!-- fr:journal kind=repro scope=debug id=9e040cf01a9f created=2026-12-17T15:19:39+00:00 -->
### 9e040cf01a9f · repro · fr-branch-convert-real-copy fails 'is under stale' for 9 moved__ plans (release run 50078840539) and 'clones of the copy' on tmp_pack (CI 49976100485)

Release run 50078840539 (2026-12-17 14:42Z): fr placement convert's own check refused 9 plans, 'debt: the plan <X> is under stale', all moved__ features of old tip a9fe7c6c89. Unit repro: tests/unit/test_placement_convert_check.py::test_a_plan_dated_otherwise_is_no_difference_whatever_the_clock_says (old side dates the open plan 13 days before now, new side 15) fails with the same line.

<!-- fr:journal kind=root-cause scope=debug id=77ab3d6964fd created=2026-12-17T15:19:50+00:00 -->
### 77ab3d6964fd · root-cause · (a) convert_check compares the stale bucket at the wall clock while the conversion dates frozen features at their freeze commit, not fr's later move commit

Old branch: features/moved__2026-12-02-test-flakes/docs/fr/plans/... last touched by the move to quiet, 2026-12-03T15:12:39Z. Conversion (by design, convert.py docstring): one commit per feature dated as the old commit its files froze at, 2026-12-02T08:23:21Z (seen on the real converted origin/fr). debt.engine stale = no activity for 14 days; convert_check._debts computed both sides at datetime.now(), so from 12-16T08:23Z to 12-17T15:12Z the plans were stale after and not before. The release ran at 14:42Z, inside the window; main CI's run passed at the same minute only by its own timing/refs. Not a conversion defect: which plans CAN be stale (in progress or unmerged) is what the conversion decides; the hour they cross 14 days is the clock's.
