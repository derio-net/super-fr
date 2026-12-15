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

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-15T19:26:58+00:00 -->
### review-1 · review · Independent adversarial review of the converted-run id fix: approach correct, repo layout unchanged; four in-scope gaps, two out of scope

One reviewer, given the diff and the goal and not the fixer's conclusions, checked all 205
cursors on origin/fr (204 carry the served name or exactly formerly.runs[folder]; no old id
sits in two features' formerly.runs, so the global check never makes a real cursor
ambiguous), ran the new tests against origin/main's fr (the positive cases fail there, the
safeguard cases pass on both sides) and grepped every reader of a run cursor. Findings
d-r1..d-r6: an existing gate-backfill test still expected the served name (CI red); the gate
backfill's runs_by_head and printed `--run` bypassed the checked id; every_cursor and
placement move accepted the layout's `<month>/<name>` alias, which is no run id; and, out of
scope, one origin/fr cursor that names its sibling feature's run (held, correctly) and two
older readers (find_run, isolation preserve) that take `run:` unchecked.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-15T19:26:58+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: test_every_cursor_reads_every_features_cursors now fails: it expects the served name, every_cursor returns the converted run's old id

The test expected the inconsistency the fix removes; it now expects the converted run's own id `r1`, the same id runs_by_head always gave (commit 6c44f2166).

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-15T19:26:58+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: gatebackfill trackers runs_by_head takes the cursor's unchecked run: and prints it unquoted in fr gate pass --run

runs_by_head takes every_cursor's checked id and drops a cursor whose `run:` names another run; pass_command shlex-quotes the id. Tests: test_run_found_anywhere::test_the_gate_backfill_prints_only_a_run_id_its_cursor_holds, ::test_a_cursor_naming_its_run_by_an_alias_is_named_by_the_file (both failed first).

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-15T19:26:58+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: every_cursor's _run_id returns the field unvalidated: a normalise_id alias such as 2026-12/x passes names_run

every_cursor's _run_id returns the field only when validate_run_id accepts it, else the served name. Test: test_run_found_anywhere::test_a_cursor_naming_its_run_by_an_alias_is_named_by_the_file (failed first).

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-15T19:26:58+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: placement move _own_run accepts any alias of the run and never validates ctx.run

_own_run refuses a --run that is not a run id before it reaches a commit message or the move's state. Test: test_placement_move_clean::test_a_converted_stealth_run_is_moved_by_its_own_run_id[an alias of its name] (failed first).

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-15T19:26:58+00:00 state=open resolves=d-r5 out_of_scope=true -->
### d-r5-resolved · finding [out-of-scope] · resolves d-r5: origin/fr claude-vigilant-hopper-sfd7vk-2's cursor names the sibling feature's run; it holds correctly and needs a data fix

A data defect on origin/fr that predates the conversion: the cursor of claude-vigilant-hopper-sfd7vk-2 names its sibling feature's run. The fix holds it, as p5-r5 requires; the cursor needs a data fix, not a code change.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-15T19:26:58+00:00 state=open resolves=d-r6 out_of_scope=true -->
### d-r6-resolved · finding [out-of-scope] · resolves d-r6: find_run and isolation/preserve._runs_in take a cursor's run: without checking it against the name it was found by

find_run and isolation/preserve._runs_in took a cursor's `run:` unchecked before this branch; neither turns a file name into a run id, which is this fix's scope.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved-2 created=2026-12-15T19:27:52+00:00 state=open resolves=d-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2045 -->
### d-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2045] · resolves d-r5: origin/fr claude-vigilant-hopper-sfd7vk-2's cursor names the sibling feature's run; it holds correctly and needs a data fix

Filed at deliver as https://github.com/derio-net/super-fr/issues/2045.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved-2 created=2026-12-15T19:27:52+00:00 state=open resolves=d-r6 tracked_by=https://github.com/derio-net/super-fr/issues/2046 -->
### d-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2046] · resolves d-r6: find_run and isolation/preserve._runs_in take a cursor's run: without checking it against the name it was found by

Filed at deliver as https://github.com/derio-net/super-fr/issues/2046.

<!-- fr:journal kind=finding scope=debug id=t8-1 created=2026-12-15T20:30:07+00:00 state=fixed -->
### t8-1 · finding [fixed] · names_run let a feature claim another feature's converted run by the <month>-<folder> name the layout lists it under

From the S3 cutover session's independent review of #2044 at 168084f37 (a regression from main). CleanLayout._owner asked index.old('runs') and fell back to index.run_feature only when that found nothing, and the field == served shortcut skipped the global check: with b's run in runs/q (listed <month>-q) and a recording formerly.runs {a: <month>-q} and naming it, close_out(a) closed and every_cursor gave both cursors that id. _owner now takes the union of the old-id holders and the listed-name holders, so a name two features answer to is ambiguous, and names_run applies the global check on the shortcut too. Test first: test_closeout_quiet::test_a_branch_that_records_another_features_listed_run_name_as_its_own_holds (failed: closed; now held, every_cursor and runs_by_head give no cursor of a the id).

<!-- fr:journal kind=finding scope=debug id=t8-2 created=2026-12-15T20:30:19+00:00 state=fixed -->
### t8-2 · finding [fixed] · Only one test covered the global-uniqueness clause

The t8-1 test also asserts the cross-feature claim through every_cursor and runs_by_head (the gate backfill's printed --run).

<!-- fr:journal kind=finding scope=debug id=t8-3 created=2026-12-15T20:30:32+00:00 state=fixed -->
### t8-3 · finding [fixed] · gate_cmd labelled a cursor {feature}/{run_id}.yaml, a file the clean layout does not hold for a converted run

commands/gate_cmd.py: _cursor_label names the run and its feature outside repo; under repo it keeps the real <id>.yaml file.
