<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-move-head-skips-root-rename

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-10T19:46:52+00:00 -->
### repro-1 · repro · rehearse-cutover: the move's verify refuses, the quiet fold contests review-lenses-path-rules

Running the rehearse-cutover op (a mirror of origin, a clone, fr 9.2.0rc2: fr placement move --to quiet) stops at verify: 'the destination's acceptance fold differs from the source's (an amendment would apply in another order)'. Diffing the two folds of the clone: all 1007 rows, revisions and owners are equal; only the contested set differs, and review-lenses-path-rules is contested in the destination alone.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-10T19:46:55+00:00 -->
### root-cause · root-cause · the move dates a feature by its newest touching commit, and the root rename (#1970) touched almost every feature

_repo_groups takes a feature's head as git log --first-parent -1 <ref> -- <its files>. #1970 renamed docs/superpowers to docs/fr: 2605 of its 2623 changes under the two roots are R100 (no content change). So moved/2026-11-12-review-lenses got head af00dd22a (position 1226) while moved/2026-11-19-non-default-review-target, whose files are only a fragment outside the root, kept 419b065c1 (1047). The quiet fold orders amendments by that position, so review-lenses' base-0 reword applies after non-default-review-target's base-1..3 amendments, and the row is contested. A pure rename from the old root changes no feature's content and must not count as its head.
