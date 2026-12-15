<!-- fr:journal-schema=5 -->
# Journal: 2026-12-clean-layout-run-id--clean-layout-run-id

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-15T18:45:30+00:00 -->
### repro-1 · repro · Close-out holds every run converted to the clean layout: its cursor's run: is read as no run

fr 9.3.0rc1, `fr ops gate --run 2026-12-12-feat-fr-branch-layout --yes` stage 8: `held: run cursor 2026-12-fr-branch-layout.yaml of 2026-12-fr-branch-layout names run 2026-12-12-feat-fr-branch-layout, not 2026-12-fr-branch-layout: it is read as no run`. On origin/fr the cursor is features/2026-12/fr-branch-layout/runs/fr-branch-layout/run.yaml with `run: 2026-12-12-feat-fr-branch-layout`; feature.yaml records `formerly.runs: {fr-branch-layout: 2026-12-12-feat-fr-branch-layout}`. Every one of the 204 converted runs on origin/fr has this shape.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-15T18:45:41+00:00 -->
### root-cause-1 · root-cause · Three readers turn a served cursor name back into a run id; under the clean layout the name is the folder's, not the run's

CleanLayout serves a run cursor as `<month>-<folder>` (`held`, `every`), and a converted run keeps its old id only in its own `run:` field and in feature.yaml `formerly.runs`. Readers that take `name.removesuffix(".yaml")` as the run id: (1) `closeout._read_feature` holds when `state.run != name` (the reported hold); (2) `run.cursors.every_cursor` yields the served name as the run id, so `fr gate pass --run <old id>` cannot match it in its every-feature fallback; (3) `placement.move._own_run` refuses `fr placement move --run <id>` unless the id is a `held()` key, so a converted stealth run called by its own id is "not in this workspace". The layout already answers which names an artifact has or had: `Layout.known_as` (R9). Sites checked and not affected (they read the field, or use the name only in a message): archive.find_run_for_plan, closeout._owed_orphan_runs/_merged_feature_trees, triage cursor/plan_overlap/drift, debt engine, acceptance amend, isolation preserve, run_cmd, ops_cmd, quiet, adopt, record apply, verification walk, move_check.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-emitted-named created=2026-12-15T18:54:26+00:00 -->
### ruled-out-emitted-named · ruled-out · fr.artifacts.emitted.named/kept derive a feature from the run id, but no converted cursor reaches that branch

named() rewrites only feature-relative values (spec.md, plans/<n>, debug/<n>.md), taking the feature from the run id; a converted run id gives a wrong feature. All 204 converted cursors on origin/fr emit repo-style paths (175 docs/superpowers/specs, 3 docs/fr/specs, plans and debug likewise), never feature-relative ones, and kept() writes a repo-style path back for any run whose id is not its feature id, so the round trip stays repo-style. Not changed; a first test fixture that emitted spec.md under an old run id was unrealistic and was replaced by one that emits the old-root path, as the conversion does.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-15T18:54:36+00:00 state=fixed -->
### fix-1 · finding [fixed] · The run id is a name the layout files at the cursor's own path (names_run), at all three readers

fr.artifacts.layout.names_run(layout, served, field, feature=) holds when field == served, or when layout.path("run", field, feature=fid) is the same path as the served one: under repo only the file name (the p5-r5 safeguard, unchanged), under the clean layout also formerly.runs[folder]; an id another run or feature has is refused (SettingsError/AmbiguousArtifactError -> False). ArtifactView.names_run (repo: equality) and PlacementView.names_run (its own ref layout) carry it to closeout._read_feature (run id and printed --run selector are the field, validated as a run id), run.cursors.every_cursor (the field, else the served name) and placement.move._own_run (--run accepts the field of a held cursor). Failing tests first: test_closeout_quiet::test_a_converted_run_is_named_by_its_own_run_field_and_closes (failed with the operator message), ::test_a_converted_cursor_naming_another_features_old_run_holds; test_run_found_anywhere::test_every_cursor_names_a_converted_run_by_its_own_id; test_placement_move_clean::test_a_converted_stealth_run_is_moved_by_its_own_run_id[its own id / an id it never had].

<!-- fr:journal kind=finding scope=debug id=fix-2 created=2026-12-15T19:05:34+00:00 state=fixed -->
### fix-2 · finding [fixed] · names_run trusted formerly.runs from the unreviewed branch: another feature's old run id could be claimed

Raised by an automated security review of the fix commit. A branch could write formerly.runs {a: <another feature's old run id>} and name that id in its cursor; the close-out then closed it and printed `--run <the other run>`. names_run now also requires layout.path("run", field) (no feature: every feature's ids) to be the same cursor, so an id another feature holds is ambiguous (AmbiguousArtifactError) or resolves elsewhere, and holds. Test first: test_closeout_quiet::test_a_branch_that_records_another_features_run_as_its_own_holds (failed: closed; now held).

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-15T19:17:57+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · test_every_cursor_reads_every_features_cursors now fails: it expects the served name, every_cursor returns the converted run's old id

tests/unit/test_gatebackfill_quiet_features.py:107 expects ('2026-12-a','2026-12-r1'); every_cursor now returns ('2026-12-a','r1'). CI red.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-15T19:18:07+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · gatebackfill trackers runs_by_head takes the cursor's unchecked run: and prints it unquoted in fr gate pass --run

gatebackfill/trackers.py:145-160 ignores every_cursor's checked id; pass_command (trackers.py:192) prints --run {run_id} unvalidated and unquoted, though the fix's test docstring says the gate backfill uses the checked id.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-15T19:18:16+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · every_cursor's _run_id returns the field unvalidated: a normalise_id alias such as 2026-12/x passes names_run

run/cursors.py _run_id returns the raw field after names_run with no validate_run_id; closeout validates, this path does not; no test covers the alias.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-15T19:18:26+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · placement move _own_run accepts any alias of the run and never validates ctx.run

placement/move.py _own_run accepts e.g. 2026-12/s; ctx.run flows into commit messages and move state.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-15T19:18:36+00:00 state=open review_scope=out -->
### d-r5 · finding [open] (reviewer: out of scope) · origin/fr claude-vigilant-hopper-sfd7vk-2's cursor names the sibling feature's run; it holds correctly and needs a data fix

features/2026-11/claude-vigilant-hopper-sfd7vk-2/runs/claude-vigilant-hopper-sfd7vk-second-pass/run.yaml carries run: 2026-11-12-claude-vigilant-hopper-sfd7vk (its sibling's); the mismatch predates the conversion.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-15T19:18:46+00:00 state=open review_scope=out -->
### d-r6 · finding [open] (reviewer: out of scope) · find_run and isolation/preserve._runs_in take a cursor's run: without checking it against the name it was found by

Predates this branch: run/cursors.find_run and isolation/preserve._runs_in (line 389).
