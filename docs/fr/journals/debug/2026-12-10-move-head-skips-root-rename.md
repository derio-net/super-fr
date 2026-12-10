<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-move-head-skips-root-rename

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-10T19:46:52+00:00 -->
### repro-1 · repro · rehearse-cutover: the move's verify refuses, the quiet fold contests review-lenses-path-rules

Running the rehearse-cutover op (a mirror of origin, a clone, fr 9.2.0rc2: fr placement move --to quiet) stops at verify: 'the destination's acceptance fold differs from the source's (an amendment would apply in another order)'. Diffing the two folds of the clone: all 1007 rows, revisions and owners are equal; only the contested set differs, and review-lenses-path-rules is contested in the destination alone.
