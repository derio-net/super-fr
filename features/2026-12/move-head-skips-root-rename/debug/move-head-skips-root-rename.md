<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-move-head-skips-root-rename

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-10T19:46:52+00:00 -->
### repro-1 · repro · rehearse-cutover: the move's verify refuses, the quiet fold contests review-lenses-path-rules

Running the rehearse-cutover op (a mirror of origin, a clone, fr 9.2.0rc2: fr placement move --to quiet) stops at verify: 'the destination's acceptance fold differs from the source's (an amendment would apply in another order)'. Diffing the two folds of the clone: all 1007 rows, revisions and owners are equal; only the contested set differs, and review-lenses-path-rules is contested in the destination alone.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-10T19:46:55+00:00 -->
### root-cause · root-cause · the move dates a feature by its newest touching commit, and the root rename (#1970) touched almost every feature

_repo_groups takes a feature's head as git log --first-parent -1 <ref> -- <its files>. #1970 renamed docs/superpowers to docs/fr: 2605 of its 2623 changes under the two roots are R100 (no content change). So moved/2026-11-12-review-lenses got head af00dd22a (position 1226) while moved/2026-11-19-non-default-review-target, whose files are only a fragment outside the root, kept 419b065c1 (1047). The quiet fold orders amendments by that position, so review-lenses' base-0 reword applies after non-default-review-target's base-1..3 amendments, and the row is contested. A pure rename from the old root changes no feature's content and must not count as its head.

<!-- fr:journal kind=repro scope=debug id=repro-2 created=2026-12-10T20:26:02+00:00 -->
### repro-2 · repro · with the head fix the move passes; the next rehearsal step refuses: the product's .fr/ files read as stale

After fr placement move --to quiet switched, fr acceptance status on the clone's main refuses 'artifacts ... must be migrated': five quiet-config files (.fr/ci.yaml, docs.yaml, lenses.yaml, triage.yaml, candidate-install) are stamp 1 in the product. The move already copied each to fr-config with the same bytes; the product copies leave only with the removal PR (op land-removal). The real move-to-quiet op runs the same compare on the base clone's main, so it would refuse there too.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-2 created=2026-12-10T20:26:04+00:00 -->
### root-cause-2 · root-cause · quiet-config owns a product .fr/ file even when fr-config already holds it byte for byte

quiet_owns (fr/config/migrate.py) owned every R11 file below the product's .fr/, and quiet_stamp reads 1 for any product checkout, so a file already carried was stale until the removal PR landed, and fr never migrates on the default branch. Fix: a product file whose bytes equal the configuration space's copy is not owned (already carried, only its removal pending); a differing copy stays owned, and its migration still refuses with R12.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-3 created=2026-12-10T21:53:24+00:00 -->
### root-cause-3 · root-cause · the move copied archived artifacts at their old versions into frozen roots

Under repo nothing migrates or validates docs/fr/implemented/. The move writes each archived artifact at its live path in a feature root that is frozen from then on: 109 of 189 run cursors and ~460 journals were behind; hops that write a companion (run 6->7, the usage file) cannot run in memory, so ~27 cursors were skipped on every read, and 3 journals failed fr validate artifacts. Operator decision 2026-12-10: the move migrates every artifact as it copies it (_migrate_groups: one temporary tree, the disk runner once; one it cannot migrate is copied as it is and named).

<!-- fr:journal kind=root-cause scope=debug id=root-cause-4 created=2026-12-10T21:53:26+00:00 -->
### root-cause-4 · root-cause · a moved feature never archived read as archived, and 54 archived specs had a Test Plan heading fr refuses

Under quiet a merged: record is what archived means (R25) and the move wrote one for every feature, so 15 merged-but-unarchived plans dropped out of fr debt; the record now carries moved: true for such a feature, which orders it without archiving it. Separately the view stamped a run's .shape.md as a cursor (YAML parse, skipped on every read), and 54 archived specs carried numbered or suffixed Test Plan headings, unread under repo, refused once moved: each is now '## Test Plan' (operator decision).
