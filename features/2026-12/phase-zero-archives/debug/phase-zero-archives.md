<!-- fr:journal-schema=6 -->
# Journal: 2026-12-phase-zero-archives--phase-zero-archives

<!-- fr:journal kind=repro scope=debug id=1c233746c2a8 created=2026-12-19T17:30:24+00:00 -->
### 1c233746c2a8 · repro · Archived 00.yaml fails plan structure validation

Issue #2119: put a v2 plan with phase.number 0 and P0.T1.S1 in the implemented plans folder and validate its _meta.yaml directly. The historical corpus had three explicit failures. A repository sweep skips the archive, so a clean sweep or a successful placement move alone cannot prove this read.

<!-- fr:journal kind=root-cause scope=debug id=bda5df30b41f created=2026-12-19T17:32:10+00:00 -->
### bda5df30b41f · root-cause · The ordinary phase header rejects zero before strict numbering runs

structure.validate_plan strict-loads YAML then calls parse, whose parse_folder sends every file to PhaseDoc. PhaseHeader.number has a lower bound of 1. parse_strict is not involved. A move lays the archive out as live, and move_check._valid only refuses new diagnostics versus _issues. Equal failures can pass. A clean feature instead carries a closeout or the specific old plan in a moved record. Use that evidence, not the version switch, to read 00.yaml. The v1 writer also targets both archive directories and must retain the ordinary schema.

<!-- fr:journal kind=hypothesis scope=debug id=archived-numbering created=2026-12-19T17:40:09+00:00 -->
### archived-numbering · hypothesis · A read-only phase schema selected by archive identity can keep the original ids

A version override alone also reads live plans. The archived path or a converted folder's former id and merge records distinguish the historical read from dispatch, authoring and v1 conversion.

<!-- fr:journal kind=finding scope=debug id=phase-zero created=2026-12-19T17:40:09+00:00 state=fixed -->
### phase-zero · finding [fixed] · Read archived phase zero as written

The ordinary phase model still starts at one. Only the archived 00.yaml reader accepts integer zero, inheriting the other checks. test_phase_zero_archives.py checks positive structure validation, unchanged bytes, P0.T1.S1 and its state, dependencies, issue link and manual operation before and after a quiet move, plus an old branch conversion. The old negative corpus exceptions are gone. Fresh v1 conversions use the live schema even in archive directories.

<!-- fr:journal kind=review scope=debug id=phase-zero-review created=2026-12-19T18:01:21+00:00 -->
### phase-zero-review · review · ArchiveReadReview examined archive identity in both directions

The native read-only review of f1ec7deffc09 raised d-r1, d-r2 and d-r3, all in scope. No out-of-scope findings.

<!-- fr:journal kind=finding scope=debug id=archive-provenance created=2026-12-19T18:01:21+00:00 state=fixed -->
### archive-provenance · finding [fixed] · Preserve both old archive forms and distinguish live aliases

Independent review found a lost implemented path, an unrecognized legacy archive, a stale earlier closeout and a live symlink. Conversion retains the original implemented file names in formerly.paths, with the conversion cache keyed at engine 9. Legacy archived plans keep their own shared folder. Parse checks the normalized name and the resolved directory separately. Regression tests include a genuine archive reached through a parent segment and unchanged plan bytes after pinned conversion.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T18:01:21+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A mixed feature anchored by a live run loses the archived plan’s identity when only the last part’s record is read.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T18:01:21+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · A stale last merge record can grant historical phase numbering to a live converted plan.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-19T18:01:21+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Moving an archived phase-zero plan back to repo restores it under live plans, making it unreadable.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T18:01:21+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A mixed feature anchored by a live run loses the archived plan’s identity when only the last part’s record is read.

Retain the source paths of zero-based archives before parts are joined, independent of which part owns the feature. Both archive kinds are exercised with a live cursor in test_a_live_run_does_not_hide_an_archive_on_either_move.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T18:01:21+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: A stale last merge record can grant historical phase numbering to a live converted plan.

For older moves with no archive path, require the ordinary merge judge to corroborate the current record. The test uses an actual unrelated merge of the same product as the stale last record, both closeout and moved variants.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-19T18:01:21+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Moving an archived phase-zero plan back to repo restores it under live plans, making it unreadable.

The inverse move reads formerly.paths to restore each file to the archive. Resolve the spec below the restored artifact root even while the placement switch still names quiet. The return move checks positive validation, spec path, references, operations and original bytes.
