<!-- fr:journal-schema=5 -->
# Journal: 2026-12-run-name-followups--run-name-followups

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T14:01:27+00:00 -->
### repro-1 · repro · four quiet run-name faults reproduce in tests/unit/test_run_name_followups.py

11 tests fail on origin/main 24531f0: (1) _run_found refuses a branch two features named even when one merged (2026-10-a merged, 2026-11-a unmerged); (2) drift.cursor_for returns the cursor's run: (y) for x's cursor, under quiet and repo; (3) load_run_state(root,'x') returns run y from x.yaml, and save_run_state then writes y.yaml; (4) ledger.read_cursors(branch=feat/x) with an older merged feature of feat/x reads the honest converted cursor under its new name 2026-12-x, not its old id.

<!-- fr:journal kind=root-cause scope=debug id=rc-1 created=2026-12-16T14:02:10+00:00 -->
### rc-1 · root-cause · the triage readers and the run model never ask which feature a branch is, and load never checks run: against the file

_one_feature counts every feature whose cursors name the branch instead of using the layout's feature_of_branch (unmerged first, then newest); drift.cursor_for and read_cursor take run: unchecked; ledger.read_cursors passes owner None when two features hold the branch, so check_cursor_run only accepts the served name; load_run_state returns whatever run: says and save_run_state writes run_path(state.run).
