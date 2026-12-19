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
