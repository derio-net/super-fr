<!-- fr:journal-schema=6 -->
# Journal: 2026-12-convert-real-copy-flake--convert-real-copy-flake

<!-- fr:journal kind=repro scope=debug id=9e040cf01a9f created=2026-12-17T15:19:39+00:00 -->
### 9e040cf01a9f · repro · fr-branch-convert-real-copy fails 'is under stale' for 9 moved__ plans (release run 50078840539) and 'clones of the copy' on tmp_pack (CI 49976100485)

Release run 50078840539 (2026-12-17 14:42Z): fr placement convert's own check refused 9 plans, 'debt: the plan <X> is under stale', all moved__ features of old tip a9fe7c6c89. Unit repro: tests/unit/test_placement_convert_check.py::test_a_plan_dated_otherwise_is_no_difference_whatever_the_clock_says (old side dates the open plan 13 days before now, new side 15) fails with the same line.
