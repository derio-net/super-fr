<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-gate-blockers-shared

<!-- fr:journal kind=discovery scope=plan id=gate-held-only-when-rows-walked created=2026-12-01T00:24:17+00:00 phase=1 -->
### gate-held-only-when-rows-walked · discovery · gate-held is planned only where a gate-pass would have been (phase 1)

pr_gates plans `gate-held` at the one site a `gate-pass` would be appended (every row
walked, instance not run-level or ops-promoted). A gate whose rows are not all walked
still plans nothing, as before: the walker is what it waits for. The existing tests that
built walked ledgers now carry `NO_BLOCKERS` (tests/unit/triage_board_fixtures.py), and
their `gated_rows_at` mocks accept `**kw` for `blockers=True`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

read_cursors gained two raises where it had two continues; no duplication or structure to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the new fields and helpers (_journal_paths, _blockers) are single-purpose and sit beside the code they extend; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T00:24:17+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a one-clause constant (TESTER_HINT) replaced an inline conditional; nothing further to clean.
