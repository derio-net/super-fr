<!-- fr:journal-schema=5 -->
# Journal: 2026-12-run-name-followups--run-name-followups

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T14:01:27+00:00 -->
### repro-1 · repro · four quiet run-name faults reproduce in tests/unit/test_run_name_followups.py

11 tests fail on origin/main 24531f0: (1) _run_found refuses a branch two features named even when one merged (2026-10-a merged, 2026-11-a unmerged); (2) drift.cursor_for returns the cursor's run: (y) for x's cursor, under quiet and repo; (3) load_run_state(root,'x') returns run y from x.yaml, and save_run_state then writes y.yaml; (4) ledger.read_cursors(branch=feat/x) with an older merged feature of feat/x reads the honest converted cursor under its new name 2026-12-x, not its old id.

<!-- fr:journal kind=root-cause scope=debug id=rc-1 created=2026-12-16T14:02:10+00:00 -->
### rc-1 · root-cause · the triage readers and the run model never ask which feature a branch is, and load never checks run: against the file

_one_feature counts every feature whose cursors name the branch instead of using the layout's feature_of_branch (unmerged first, then newest); drift.cursor_for and read_cursor take run: unchecked; ledger.read_cursors passes owner None when two features hold the branch, so check_cursor_run only accepts the served name; load_run_state returns whatever run: says and save_run_state writes run_path(state.run).

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-16T14:26:46+00:00 state=fixed -->
### fix-1 · finding [fixed] · the four run-name faults are fixed, each pinned by a failing test first

tests/unit/test_run_name_followups.py (14 tests, 11 failed on origin/main). ArtifactView.feature_of
(repo: the one feature; quiet/stealth: the layout's feature_of_branch) is the one question the
driver (_run_found via _branch_feature/_of_feature), drift.cursor_for (checked_run_id) and
ledger.read_cursors (cursor owner) now ask. load_run_state applies refuse_misnamed;
save_run_state refuses to write a state over an existing cursor of its run it never read when it
read that run from another file. test_run_name_checked's two-feature refusal test now pins the
narrowed refusal (only when the layout cannot tell, naming the fix).

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T14:31:27+00:00 -->
### review-1 · review · one independent reviewer over the fix; no findings

The reviewer read run/model.py, run/cursors.py, run/running.py, run_cmd._existing_run_for_workflow,
wave_driver_items.py, ledger.py, artifacts/view.py, placement/view.py and clean_layout._lookup.
It checked the save guard (no false refusal for scan-only readers, new runs, loads of both x and y,
converted cursors, in-process resolve re-entry), the load refusal under repo and quiet, feature_of
under repo (""), and the driver's Need remedy. Returned `none`. Its one cost note (build the
read-only layout only when run: differs) was taken in 2f0fab928a.

<!-- fr:journal kind=finding scope=debug id=adv-1 created=2026-12-16T15:13:09+00:00 state=open review_scope=in -->
### adv-1 · finding [open] (reviewer: in scope) · save guard bypassed after a scan: read_run_state of x and y lets x's state overwrite y.yaml (fr run claim --open-unit via runs_on_branch)

t8's adversarial review of #2063 at 3b3ca8b9; probe test_a_scan_that_read_both_lets_x_overwrite_y.

<!-- fr:journal kind=finding scope=debug id=adv-2 created=2026-12-16T15:13:31+00:00 state=open review_scope=in -->
### adv-2 · finding [open] (reviewer: in scope) · _READ_AS keyed by bare run id leaks across repos, tests and driver passes; a refused load still records

probe test_a_read_in_one_repo_blocks_a_save_in_another.

<!-- fr:journal kind=finding scope=debug id=adv-3 created=2026-12-16T15:13:52+00:00 state=open review_scope=in -->
### adv-3 · finding [open] (reviewer: in scope) · load_run_state builds the read-only layout per load when run: differs from the served id (0.84-1.67 s vs 0.05 s)

all 215 live cursors took 3 min 47 s.

<!-- fr:journal kind=finding scope=debug id=adv-4 created=2026-12-16T15:14:10+00:00 state=open review_scope=in -->
### adv-4 · finding [open] (reviewer: in scope) · verify load_run_state raises nothing but RunStateError past _load_or_exit (SettingsError, ViewUnreachable)

t8 item 4.

<!-- fr:journal kind=finding scope=debug id=adv-5 created=2026-12-16T15:14:29+00:00 state=open review_scope=in -->
### adv-5 · finding [open] (reviewer: in scope) · tests: pin the served name for a misnamed cursor in drift, and load an honest converted cursor by its served id

t8 item 5.

<!-- fr:journal kind=finding scope=debug id=adv-1-resolved created=2026-12-16T15:18:14+00:00 state=fixed resolves=adv-1 -->
### adv-1-resolved · finding [fixed] · resolves adv-1: save guard bypassed after a scan: read_run_state of x and y lets x's state overwrite y.yaml (fr run claim --open-unit via runs_on_branch)

bbffa2a2dd: RunState carries the resolved path it was read from (private attr, kept by model_copy); save refuses any other target. Pinned by test_adv1_* (red first); t8's probe now refuses.

<!-- fr:journal kind=finding scope=debug id=adv-2-resolved created=2026-12-16T15:18:40+00:00 state=fixed resolves=adv-2 -->
### adv-2-resolved · finding [fixed] · resolves adv-2: _READ_AS keyed by bare run id leaks across repos, tests and driver passes; a refused load still records

bbffa2a2dd: the process-wide _READ_AS map is gone, so nothing outlives a state; no conftest reset is needed (none to reset). Pinned by test_adv2_a_read_in_one_repo_never_blocks_a_save_in_another (red first).

<!-- fr:journal kind=finding scope=debug id=adv-3-resolved created=2026-12-16T15:19:04+00:00 state=fixed resolves=adv-3 -->
### adv-3-resolved · finding [fixed] · resolves adv-3: load_run_state builds the read-only layout per load when run: differs from the served id (0.84-1.67 s vs 0.05 s)

bbffa2a2dd: load_run_state judges the name with the writer layout that found the file. Live: 1.55 s first load (the layout build, as run_path paid before), 0.03-0.04 s after; all 215 cursors 14 s. Pinned by test_adv3_a_load_builds_no_second_layout (red first).

<!-- fr:journal kind=finding scope=debug id=adv-4-resolved created=2026-12-16T15:19:34+00:00 state=fixed resolves=adv-4 -->
### adv-4-resolved · finding [fixed] · resolves adv-4: verify load_run_state raises nothing but RunStateError past _load_or_exit (SettingsError, ViewUnreachable)

bbffa2a2dd: a SettingsError (ViewUnreachable is one) from the name check becomes RunStateError; the layout itself is the one run_path already built, so no new raise site. Pinned by test_adv4_* (red first).

<!-- fr:journal kind=finding scope=debug id=adv-5-resolved created=2026-12-16T15:20:13+00:00 state=fixed resolves=adv-5 -->
### adv-5-resolved · finding [fixed] · resolves adv-5: tests: pin the served name for a misnamed cursor in drift, and load an honest converted cursor by its served id

bbffa2a2dd: test_adv5_drift_names_a_misnamed_cursor_by_the_name_it_is_served_by and test_adv5_an_honest_converted_cursor_loads_by_its_served_id_and_saves_in_place pin both (they pass: the behaviour was right, now pinned).

<!-- fr:journal kind=finding scope=debug id=ci-1 created=2026-12-16T15:40:30+00:00 state=fixed -->
### ci-1 · finding [fixed] · the read origin broke RunState equality and refused a copy deliberately given a new run id (CI red on d692ee5)

a34076716b: __eq__/__hash__ over fields only; the origin is (path, run as read) and the save refuses only while state.run is still that run. test_run_target, test_run_adopt, test_run_adopt_supersede pass with test_run_name_followups (129 passed).
