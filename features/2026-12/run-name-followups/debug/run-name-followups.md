<!-- fr:journal-schema=5 -->
# Journal: 2026-12-run-name-followups--run-name-followups

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T14:01:27+00:00 -->
### repro-1 · repro · four quiet run-name faults reproduce in tests/unit/test_run_name_followups.py

11 tests fail on origin/main 24531f0: (1) _run_found refuses a branch two features named even when one merged (2026-10-a merged, 2026-11-a unmerged); (2) drift.cursor_for returns the cursor's run: (y) for x's cursor, under quiet and repo; (3) load_run_state(root,'x') returns run y from x.yaml, and save_run_state then writes y.yaml; (4) ledger.read_cursors(branch=feat/x) with an older merged feature of feat/x reads the honest converted cursor under its new name 2026-12-x, not its old id.
