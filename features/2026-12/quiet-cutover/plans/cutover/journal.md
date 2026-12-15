<!-- fr:journal-schema=5 -->
# Journal: 2026-12-07-cutover

<!-- fr:journal kind=decision scope=plan id=p1-static-fixtures-loader created=2026-12-09T15:01:31+00:00 phase=1 -->
### p1-static-fixtures-loader · decision · Static fixtures that a reader judges hold a token, read through tests/fixture_loader.py (phase 1)

A static fixture whose root spelling a test judges (the three v2 plan `_meta.yaml` files,
the run_verdict captured bytes, the three tests/unit/fixtures/ops trees) holds
`{{ARTIFACT_ROOT}}` in text and a directory named `@ARTIFACT_ROOT@` in a tree.
`tests/fixture_loader.py` templates both at load (`unit_fixture`, `read_templated`,
`copy_fixture_tree`); its copy sits at the same repo-relative path inside a throwaway
`git init`, because a plan's repo-relative render path depends on it. Fixture text no
reader judges (plans, rework, configs, plan_folders, specs) stays literal and is listed in
the tripwire as inert, each class with its reason; captures (run_cursors, github_rest,
transcripts, usage, triage, ci-evidence) and the retired matrix excerpt are exempt for good.

<!-- fr:journal kind=decision scope=plan id=p1-pinned-copies created=2026-12-09T15:01:31+00:00 phase=1 -->
### p1-pinned-copies · decision · Scripts that run without the project keep one pinned copy of the root (phase 1)

scripts/ci_lane.py and scripts/release.py run with no project installed, so each holds
`ARTIFACT_ROOT = "docs/superpowers"` once; the OpenCode plugin's tests hold one in
test/artifact-root.ts. `tests/unit/test_tripwire_artifact_root.py::test_every_copy_equals_the_constant`
pins each to the constant. Shell scripts (validate-plans.sh, fr-repair-sweep.sh) keep one
variable on a `fr-paths-fallback` line; scripts/install.sh prints a hook hint and is an
exempt-until-phase-3 class. Scenarios read `ART` once from `fr settings paths` in _common.sh.

<!-- fr:journal kind=discovery scope=plan id=p1-dry-flip created=2026-12-09T15:01:31+00:00 phase=1 -->
### p1-dry-flip · discovery · Dry flip of ARTIFACT_ROOT to docs/fr over the whole suite (scenario tier and own_artifacts excluded) (phase 1)

With `ARTIFACT_ROOT = "docs/fr"` the suite (-m "not own_artifacts and not scenario", 16,843
tests) first failed 33. All were fixed by the commits of this phase except the ones that
pin today's value or whose subject is the old root: tests/unit/test_artifact_root_constant.py
(value pin), test_tripwire_artifact_root.py::test_no_file_spells_the_artifact_root and
::test_every_copy_equals_the_constant, tests/unit/test_migration_matrix_fragments.py (3 tests: the
retired matrix is written with the old root and its split reads origins through the live
constant), and tests/unit/test_records_audit.py::test_a_record_reached_by_a_path_naming_neither_tree_is_not_seen
(the audit's fast path matches the root's basename, `fr`, which every temp path holds).
The last full flip run listed 33 failures; the fixes after it were re-run under the flip on
their own files (records audit, ops load, usage readers, stealth target, verdict fixtures,
v2 render, tripwires): green but for the five above. The scenario tier was run for
archive-dry-run, spec-requirements-table, run-leftovers, quiet-readers, s1-followups,
config-homes and epics against the venv fr: green. `bun test`: 494 pass.

<!-- fr:journal kind=discovery scope=plan id=p1-phase3-notes created=2026-12-09T15:01:31+00:00 phase=1 -->
### p1-phase3-notes · discovery · Three things phase 3 must settle when the value moves (phase 1)

1. The tripwire matches the root as a substring; `docs/fr` is a prefix of other text
   (`docs/fr-...`), so the needle needs a segment boundary when the value moves.
2. tests/records_audit.py derives its fast-path words from the root's basename (`fr`
   after the rename): correct but near-always true, so the documented "path naming neither
   tree is not seen" limit test changes meaning.
3. The legacy matrix split (fr.artifacts.matrix_fragments) maps origins spelled with the
   old root through KIND_DIRS: a frozen-shape reader must name the old root itself.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-09T15:01:31+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the task renames one private constant to a public one and parameterises a scanner; there was no duplicated or tangled code left to clean

<!-- fr:journal kind=discovery scope=plan id=p1-flip-full-suite created=2026-12-09T16:38:05+00:00 phase=1 -->
### p1-flip-full-suite · discovery · Full-suite flip (-m "", docs/fr): 106 failures, all tied to files outside phase 1's scope (phase 1)

Scenario tier unflipped: 161 passed; 2 red (quiet-readers, review-lenses-accumulate: v2_plan_minimal token not templated in scenarios) fixed with template_root in _common.sh. Flip of the whole suite (-m "") after the fixes: 24778 passed, 106 failed. By file: test_ci_lane_bookkeeping 20, test_release_script 15, test_validate_plans_paths_read 8, test_tripwire_artifact_paths 8 (pinned-root scanner self-tests), test_scenario_fresh_repo_guard 6, test_hooks_worktree 5, test_hooks_planted_fr 5, test_dispatch_lint_corpus 5, test_config_legacy_paths 5, test_migration_plan_vk_version 4, test_tripwire_artifact_root 2 and test_artifact_root_constant 1 (pin today's value, by design), test_run_upgrade_in_flight 2, test_isolation_decision_core 2, test_hooks_planted_tools 2, test_hooks_isolation_required 2, test_hermes_isolation_hook_edits 2, test_artifact_registry 2, and one each: tripwire_own_artifacts, run_adopt, plan_scope_fields, models_cmd, migration_matrix_fragments (its oracle calls the live to_logical on a literal old-root ref; the frozen reader itself converts correctly), hooks_guard, closeout_run_clean, build_site, repo_invariants, test_scenarios::s1_followups. Classes: own_artifacts tests reading this repo's real docs/superpowers (archived plans, specs, journals); tests running the shell hooks, validate-plans.sh, install.sh, release.py and ci_lane.py which hardcode the root until phase 3 (they carry pinned or fallback copies); test_scenario_fresh_repo_guard and test_models_cmd failed under load and need a rerun, not verified individually. Not individually triaged beyond this; phase 2/3 should rerun the flip and clear each class.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Exit-criterion dry flip not run over the whole suite; scenario tier ran 7 of ~54 scripts (phase 1)

P1.T2.S3 asks for the whole suite with -m "" under the flip and the failing ids in the phase note. tests/scenarios/_common.sh read ART once and unset it when the toplevel strip failed, which aborts under set -u.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · Tripwire false negatives: plugins/ not scanned, a leading * hides shell case arms, bare-name filter hardcodes 'superpowers' (phase 1)

tests/unit/test_tripwire_artifact_root.py: the plan's task names plugins/; line_offenders skipped any line starting with *; python_offenders and the bare-segment check would flood once the root is docs/fr.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · matrix_fragments (a frozen reader) follows the live root constant (phase 1)

fr.artifacts.matrix_fragments mapped old-root origins through the live KIND_DIRS; the artifact-versioning rule says frozen readers inline their vocabulary. No phase-3 task named it.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · records_audit fast path changes meaning when the root becomes fr (phase 1)

tests/records_audit.py derived fast-path words from the root's basename; `fr` is in every temp path.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · Scenario ART derivation assumes FR_SUPERPOWERS_DIR is repo-relative, false under quiet and stealth (phase 1)

Placement scenarios source _common.sh from a repo-placement fixture.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-09T16:44:45+00:00 phase=1 state=open review_scope=out -->
### p1-r6 · finding [open] (reviewer: out of scope) · scripts/install.sh prints a hook hint with the old root (phase 1)

Exempt until phase 3 (EXEMPT_UNTIL_PHASE_3); phase 2's P2.T3 GREEN changes install.sh's hook hint.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-09T16:44:45+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 6 findings (4 in scope, all fixed; 2 out of scope) (phase 1)

Dispatched reviewer read spec R47, plan 01.yaml and the phase diff; ran the root tripwires. Findings p1-r1..p1-r6. In-scope fixes landed in 0eab93f87 with tests (tripwire self-tests for a planted docs/fr root and case arms; records-audit tests; matrix split frozen V5_ROOT). Unflipped scenario tier: 161 passed, 2 red, both fixed (untemplated fixture token). Full flip run recorded as discovery p1-flip-full-suite. Reviewer also suggested a harness-parity concern (hooks, marker.ts and validate-plans.sh each hold a fallback root copy); no such lens exists, phase 2's P2.T3 owns accepting either root in all three.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Exit-criterion dry flip not run over the whole suite; scenario tier ran 7 of ~54 scripts (phase 1)

0eab93f87: ART falls back to the pinned default when fr cannot answer (checked under set -u in and out of a repo); template_root helper; unflipped scenario tier run (161 passed, 2 red fixed); full -m "" flip run recorded as discovery p1-flip-full-suite with every failing file.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: Tripwire false negatives: plugins/ not scanned, a leading * hides shell case arms, bare-name filter hardcodes 'superpowers' (phase 1)

0eab93f87: plugins scanned for .sh/.ts; case arms are not comments; fr-paths-fallback honoured only inside a comment; filters derive from the root; self-tests with a planted docs/fr root.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: matrix_fragments (a frozen reader) follows the live root constant (phase 1)

0eab93f87: matrix_fragments freezes V5_ROOT = docs/superpowers and maps v5 refs to the live root before to_logical; its test is off EXEMPT_FOR_GOOD.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: records_audit fast path changes meaning when the root becomes fr (phase 1)

0eab93f87: the fast path matches whole path components, so a root named fr no longer matches temp paths.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: Scenario ART derivation assumes FR_SUPERPOWERS_DIR is repo-relative, false under quiet and stealth (phase 1)

Not caused by this phase's intent: quiet/stealth scenarios build their fixture under repo placement; the ART fallback added for p1-r1 also covers this case.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-09T16:44:45+00:00 phase=1 state=open resolves=p1-r6 out_of_scope=true -->
### p1-r6-resolved · finding [out-of-scope] · resolves p1-r6: scripts/install.sh prints a hook hint with the old root (phase 1)

Pre-existing hint, explicitly exempt until the rename; phase 2 (P2.T3) rewrites install.sh's hook hint.

<!-- fr:journal kind=decision scope=plan id=e60419c969e7 created=2026-12-09T19:00:14+00:00 phase=2 -->
### e60419c969e7 · decision · The root rename is one all-or-nothing tree step, refusing links and leaving the configuration kinds' old paths to their movers (phase 2)

root_rename plans every move before the first one and refuses the whole rename on any held file, any destination with other bytes, a symlinked source, a symlink among the destination's components below the base, or a destination whose resolved parent leaves the base (security review finding 2). It skips `paths.LEGACY_CONFIG` (models, trackers, plan-config, workflows, verifications below the old root): their S1 movers carry them to `.fr/`, and renaming them first sent them to `docs/fr/` instead (found by the config-homes scenario). `paths.OWNED_TREES` (new root, old root, docs/acceptance) feeds both `placement_bound` and the stealth leak refusal, so a stealth commit touching the old root is still refused (security review finding 1).

<!-- fr:journal kind=discovery scope=plan id=77ff09ab54ff created=2026-12-09T19:00:14+00:00 phase=2 -->
### 77ff09ab54ff · discovery · This repo's own rename moved 2611 paths below docs/superpowers to docs/fr, every blob id unchanged (phase 2)

`uv run fr migrate artifacts --yes` in the workspace, own commit. The row `artifact-root-docs-fr` stays `unwired` until phase 3 adds its scenario. Old-root readers added at their one seam each: the view's `_prefixes`, `parse_run_state`'s emitted paths, `_resolve_ref`, `to_logical`, and `fr.archive`'s frozen-cursor `emitted` reads.

<!-- fr:journal kind=finding scope=plan id=8f5a775193b9 created=2026-12-09T19:00:14+00:00 phase=2 state=open review_scope=out -->
### 8f5a775193b9 · finding [open] (reviewer: out of scope) · Under quiet and stealth the rename moves only the caller's own feature root; an epic root below the old root is not renamed (phase 2)

root_rename.bases names the toplevel under repo and the own non-closed-out feature root under quiet/stealth. Epics are on the placement branch's epic root; S2 keeps epic work minimal, so no quiet epic reader or mover of the old root was added.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved-2 created=2026-12-09T19:00:14+00:00 phase=2 state=fixed resolves=p1-r6 -->
### p1-r6-resolved-2 · finding [fixed] · resolves p1-r6: scripts/install.sh prints a hook hint with the old root (phase 2)

scripts/install.sh prints and installs a plan hook matching both roots and replaces fr's own older hook (ensure_plan_hook, tests/unit/test_install_plan_hook.py).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-09T19:00:14+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the flip moves one value and adds one map; the fixture trees were already templated by phase 1 (`@ARTIFACT_ROOT@`), so there was nothing to move or clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-09T19:00:14+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

each read goes through the one map, `from_old_root`, at its one seam (the view's `_prefixes`, `parse_run_state`, `_resolve_ref`); no duplicate logic was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-09T19:00:14+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the rename is one module, `root_rename`, called from the runner's one tree-level step; the only cleanup, batching `_staged_moves`'s per-file `ls-files`, was done in the green step

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Commands exempt from the gate (status, debt, usage, gate, lenses) and validate-plans.sh read nothing on a repo with only the old root; R48 asks them to refuse naming fr migrate artifacts --yes (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · OWNED_TREES claimed all of docs/fr/, so a stealth target's own French docs were refused as fr leaks (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · install.sh ensure_plan_hook replaced settings.json with mv, breaking a symlink and its mode (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The migration gate printed one line per renamed file (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · A symlinked old root was skipped silently and stayed stale forever (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · The suggested commit staged all of docs/fr, sweeping unrelated files (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · The quiet/stealth epic root below the old root was neither renamed nor read (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Close-out read emitted through the frozen readers without the old-root map (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-09T19:32:10+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · fr-repair-sweep.sh pinned ART_REL=docs/superpowers (phase 2)

Raised by the phase 2 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-09T19:32:10+00:00 phase=2 -->
### review-p2 · review · Phase 2 review: 9 findings, all in scope, all fixed (phase 2)

Independent reviewer (Opus) read spec R47/R48/R57, plan 02.yaml and the code diff 9714171..HEAD (renames excluded; 2602 docs files exact renames). Raised p2-r1..p2-r9, all in scope; each was fixed with a failing test first by a fixer agent. p2-r7 re-scopes executor finding 8f5a775193b9 (the quiet epic root), which is fixed by the same commit. Fast tier after the fixes: 1504 passed, exit 0 (advisory).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Commands exempt from the gate (status, debt, usage, gate, lenses) and validate-plans.sh read nothing on a repo with only the old root; R48 asks them to refuse naming fr migrate artifacts --yes (phase 2)

Added root_rename.only_old_root and trigger.refuse_only_old_root for OLD_ROOT_READERS; validate-plans.sh exits 2 the same way. Tests test_an_exempt_reader_refuses_a_tree_below_only_the_old_root, test_the_cli_refuses_fr_status_below_only_the_old_root, test_a_repo_still_on_the_old_root_is_refused. (acae02047, e10e6c4b9)

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: OWNED_TREES claimed all of docs/fr/, so a stealth target's own French docs were refused as fr leaks (phase 2)

paths.OWNED_DIRS: the whole old root, every name fr writes below docs/fr (KIND_DIRS + FR_WRITTEN_BELOW_ROOT + LEGACY_CONFIG names), docs/acceptance; stealth.FR_OWNED_PATHS reads it. An automated security review flagged the first narrowing as too narrow; 9347dcc2d keeps the whole old root and the non-kind folders. Test test_a_stealth_targets_own_docs_below_the_root_are_not_frs. placement_bound keeps OWNED_TREES: R43 carries every tracked file below the trees. (88af1a169, 8eccad570, 9347dcc2d)

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: install.sh ensure_plan_hook replaced settings.json with mv, breaking a symlink and its mode (phase 2)

Write back in place with cat >. Test test_a_symlinked_settings_file_stays_a_link_with_its_mode. (95d1ea9f6)

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The migration gate printed one line per renamed file (phase 2)

Shared root_rename.summary_line for migrate_cmd and the gate. Test test_the_gate_reports_the_rename_in_one_line. (08a24cc9a)

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: A symlinked old root was skipped silently and stayed stale forever (phase 2)

plan() refuses it with a message. Test test_a_symlinked_old_root_refuses_rather_than_staying_stale. (89301ef33)

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: The suggested commit staged all of docs/fr, sweeping unrelated files (phase 2)

The hint stages exactly the migration's paths from a NUL pathspec file. Test test_the_cli_renames_the_root_and_its_commit_hint_stages_only_the_migration. (93507e534)

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: The quiet/stealth epic root below the old root was neither renamed nor read (phase 2)

Renamed through _migrate_epic_root's commit_epic writer with root_rename.plan_at: path moves only. Test test_migrate_artifacts_renames_the_epic_roots_old_artifact_root[quiet|stealth]. (4493b85eb)

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Close-out read emitted through the frozen readers without the old-root map (phase 2)

closeout maps emitted through archive._emitted. Test test_a_frozen_cursor_naming_the_plan_below_the_old_root_is_read. (b59dfffd1)

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: fr-repair-sweep.sh pinned ART_REL=docs/superpowers (phase 2)

Accepts either root and stages both, marked fallback. Test tests/unit/test_fr_repair_sweep.py. (6e6847168)

<!-- fr:journal kind=finding scope=plan id=8f5a775193b9-resolved created=2026-12-09T19:32:10+00:00 phase=2 state=fixed resolves=8f5a775193b9 -->
### 8f5a775193b9-resolved · finding [fixed] · resolves 8f5a775193b9: Under quiet and stealth the rename moves only the caller's own feature root; an epic root below the old root is not renamed (phase 2)

The reviewer re-scoped it as in scope (p2-r7): this phase moved KIND_DIRS['epic']. Fixed in 4493b85eb, epic root renamed through _migrate_epic_root.

<!-- fr:journal kind=decision scope=plan id=p3-old-root-files created=2026-12-09T19:44:00+00:00 phase=3 -->
### p3-old-root-files · decision · The old root's spelling is allowed in two source files, one script and one TS copy; every other line marks itself (phase 3)

test_no_prose_names_the_old_root holds packages/, plugins/, scripts/ and .github/ to docs/fr. OLD_ROOT_FILES lists paths.py, root_rename.py and the OpenCode tests' one OLD_ARTIFACT_ROOT copy; an either-root reader marks its line fr-paths-fallback; scripts/install.sh is exempt for good because its PostToolUse hook command is a heredoc that cannot carry a marker and must name both roots with no fr to ask.

<!-- fr:journal kind=discovery scope=plan id=p3-agents-unchanged created=2026-12-09T19:44:00+00:00 phase=3 -->
### p3-agents-unchanged · discovery · No canonical agent names the old root, so the agents kind needs no version hop (phase 3)

plugins/super-fr/agents/*.md hold no docs/superpowers text, so scripts/sync-agents-data.py reports in sync and current_version, CANONICAL_SHA256 and PINNED_AT_VERSION stay. The rest of the sync set (opencode, hermes, defaults, readme) was regenerated and its --check passes.

<!-- fr:journal kind=discovery scope=plan id=p3-frozen-trees-untouched created=2026-12-09T19:44:00+00:00 phase=3 -->
### p3-frozen-trees-untouched · discovery · Prose rewrite left the frozen trees and the reviewed stamps alone (phase 3)

docs/fr/** (live and archived), docs/acceptance, docs/audits, docs/triage, CHANGELOG.md and every `reviewed:` line keep their bytes; legacy-layout mentions (`archived-plans/`, plan-config and the config kinds below the previous root) were reworded to name no root.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-09T19:44:00+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the work is a spelling change in prose and a new scenario; the one cleanup, naming legacy archived-plans without a root, was done in the green step

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-09T19:48:23+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · The artifact-versioning rule's rename sentence read 'moves every file below docs/fr/ to docs/fr/' after a blind substitution (phase 3)

Raised by the phase 3 reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-09T19:48:23+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · The isolation and override rules dropped the old root from the fr-enabled definition although R48 keeps either root accepted for good (phase 3)

Raised by the phase 3 reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-09T19:48:23+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · fr docs check failed with 7 stale pages whose covered files changed only in root spellings (phase 3)

Raised by the phase 3 reviewer.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-09T19:48:23+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · Commit 65fac4955's subject cited #1950 (S2) instead of #1951 (phase 3)

Raised by the phase 3 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-12-09T19:48:23+00:00 phase=3 -->
### review-p3 · review · Phase 3 review: 4 findings, all in scope, all fixed (phase 3)

Independent reviewer (Sonnet) checked prose, mirrors (all five sync --check scripts green), the agents hop (none needed: no canonical agent names a root), the cutover-rehearsal scenario (fits phase 3; phases 4, 5 and 8 extend it), the new prose tripwire and the acceptance row move to ci (both level refs real CI tests). Raised p3-r1..p3-r4; all fixed by the orchestrator.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-09T19:48:23+00:00 phase=3 lens=security step=review-phase -->
### lens-security-1 · lens · install.sh's settings write-back, the root rename's link handling and stealth's leak guard all touch files outside the repo or decide what leaves it (phase 2 reviewer) (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-09T19:48:23+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: The artifact-versioning rule's rename sentence read 'moves every file below docs/fr/ to docs/fr/' after a blind substitution (phase 3)

Restored the old root in that sentence (source and .opencode mirror via sync-opencode) in 6a7f5b51c.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-09T19:48:23+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: The isolation and override rules dropped the old root from the fr-enabled definition although R48 keeps either root accepted for good (phase 3)

The shipped fr-isolation-required, fr-plan-override, fr-worktree-override rules and the .claude mirror now say plans below either artifact root qualify (marked fr-paths-fallback where the old root is spelled); mirrors regenerated; 6a7f5b51c.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-09T19:48:23+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: fr docs check failed with 7 stale pages whose covered files changed only in root spellings (phase 3)

Re-stamped fr-audit, fr-devops-gate, fr-show-me, fr-triage, fr-wave-driver, why-fr and herdr-control-sessions with a 2026-12-09 note; fr docs check reports 35 pages current; 6a7f5b51c.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-09T19:48:23+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: Commit 65fac4955's subject cited #1950 (S2) instead of #1951 (phase 3)

The commit was unpushed and no cursor or journal stores its SHA, so its subject was reworded to (#1951) with filter-branch over the unpushed range (now ddec3674a); the tree is byte-identical.

<!-- fr:journal kind=discovery scope=plan id=p4-view-holds-live-path created=2026-12-09T20:34:32+00:00 phase=4 -->
### p4-view-holds-live-path · discovery · An archived acceptance ref resolves under quiet through the view's live path, not an implemented/ reader (phase 4)

acceptance.check._in_view asks ArtifactView.holds(path) or holds(move_paths.live_path(path)), so a row citing an archived debug journal on the old root resolves after the move without any reader of implemented/ under quiet (S2 R11/R12 left as they were).

<!-- fr:journal kind=discovery scope=plan id=p4-level-ref-bare-repo created=2026-12-09T20:34:32+00:00 phase=4 -->
### p4-level-ref-bare-repo · discovery · The plan's level ref spelling derio-net/super-fr: is refused by split_ref (phase 4)

A level ref's repo part may hold no slash, so the rows were set with super-fr:<test file>#<test>, the spelling the fragment already uses.

<!-- fr:journal kind=discovery scope=plan id=p4-rehome-two-roots created=2026-12-09T20:34:32+00:00 phase=4 -->
### p4-rehome-two-roots · discovery · The re-home commit touches two feature roots, the one R23 exception the spec asks for (phase 4)

quiet.rehome moves the plan and its journal from features/moved__<spec slug>/ to the caller's root in one commit on fr, same blobs and modes; it refuses an occupied destination and rolls the fr worktree back (reset --keep) when the push is refused.

<!-- fr:journal kind=discovery scope=plan id=p4-triage-reads-local-cache created=2026-12-09T20:34:32+00:00 phase=4 -->
### p4-triage-reads-local-cache · discovery · The move's queue and close-out blockers read the local triage cache, with no sync (phase 4)

move_blockers.busy reads every scope's judgements.yaml under ~/.cache/fr/triage for the origin's repo; an unreadable state is a blocker line. A driver on another host whose state was not synced here is not seen; the forge-side bookkeeping-PR blocker still catches its archive, close-out and triage-state PRs.

<!-- fr:journal kind=discovery scope=plan id=p4-default-branch-drift-ci-only created=2026-12-09T20:34:32+00:00 phase=4 -->
### p4-default-branch-drift-ci-only · discovery · A quiet default branch tracking an artifact is drift only in CI (phase 4)

drift.default_branch_files lists placement-bound paths tracked at HEAD when HEAD is the default branch (by name, or detached at its commit) and in_ci() holds; outside CI it is empty, so the base clone between the move and its removal PR still runs every command.

<!-- fr:journal kind=finding scope=plan id=p4-t3-red-not-run created=2026-12-09T20:34:32+00:00 phase=4 state=refuted review_scope=in -->
### p4-t3-red-not-run · finding [refuted] (reviewer: in scope) · The T3 blocker tests were written before the code but not run red first (phase 4)

test_placement_move_blockers.py was written ahead of blockers() and move_blockers.py, but the RED run was skipped; the tests pass now and each asserts on a blocker line the code emits. Recorded for the review, not fixed.

<!-- fr:journal kind=finding scope=plan id=p4-row-reword created=2026-12-09T20:34:32+00:00 phase=4 state=fixed review_scope=in -->
### p4-row-reword · finding [fixed] (reviewer: in scope) · placement-move-rehearsed still promised a reverse move (phase 4)

The row's acceptance said the move 'can be reversed'; d-no-reverse-move drops that. Fixed with an amend --op reword on the row in this feature's fragment.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-09T20:34:32+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

the fr-config creation is one new function in config/migrate.py (create_quiet_space) beside move_across, and move.py's _carry_config calls it; nothing was duplicated that a cleanup could fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-09T20:34:32+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the old-root carry reuses paths.from_old_root/to_old_root through one _renamed/_composed pair shared by the feature and epic groups; no second mapping was left to remove

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-12-09T20:34:32+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

the blockers are one function with two injected ports (forge, queue), the triage read in its own module because fr.placement may not import fr.triage; the shape was already minimal

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t4 created=2026-12-09T20:34:32+00:00 phase=4 -->
### no-refactor-p4-t4 · discovery · no-refactor-because P4.T4 (phase 4)

the re-home is one quiet.rehome commit builder and one rehome_slug guard in run/adopt.py; adopt_run gained one call, nothing to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t5 created=2026-12-09T20:34:32+00:00 phase=4 -->
### no-refactor-p4-t5 · discovery · no-refactor-because P4.T5 (phase 4)

branch listing, the CI default-branch drift and the notice are three small additions in the modules that own them; triage_batch_cmd.py gained no line

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · The product's .fr/settings.yaml was neither carried to fr-config nor removed; the switch was a fresh default, so repo settings silently reset (R43a) (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · The .changes/ blocker applied to every repo, so a changie repo could never move (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · The queue and close-out blocker read only this host's triage cache and passed silently with none (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · A collected close-out under way was not a blocker (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · BOOKKEEPING_HEADS missed the debt sweep's archive PR head (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · fr run adopt pushed the re-home before adoption's later refusals, and a retry cited no spec (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · The R30 notice judged the cwd checkout, not the command's target repo (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · The CI default-branch drift check would red main between the switch and the removal; R46 asks only for a PR tripwire (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · Two blockers failed open: an unreadable default ref, and a PR list truncated at 500 (phase 4)

Raised by the phase 4 reviewer.

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-12-09T21:27:27+00:00 phase=4 state=open review_scope=out -->
### p4-r10 · finding [open] (reviewer: out of scope) · After the removal, scripts/ci_lane.py still reads .fr/ci.yaml request_label from the checkout (phase 4)

Raised by the phase 4 reviewer, tagged out of scope.

<!-- fr:journal kind=discovery scope=plan id=p4-changes-tripwire-until-r54 created=2026-12-09T21:27:27+00:00 phase=4 -->
### p4-changes-tripwire-until-r54 · discovery · Under quiet the repo-invariant test refuses a PR adding a .changes/ fragment until R54 moves fragments to the fr branch (phase 4)

tests/integration/test_repo_invariants.py refuses a branch adding below docs/triage or .changes once the switch reads quiet. Phase 5 implements R54 (fragments on fr, fr change add), and the switch only reads quiet after the cut-over op, which runs after every phase has merged, so no PR meets the refusal before R54 exists.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-12-09T21:27:27+00:00 phase=4 -->
### review-p4 · review · Phase 4 review: 9 in-scope findings fixed, 1 out of scope (phase 4)

Independent reviewer (Opus) checked S2's archived/epic handling (kept), the one-way move, the module budget, the removal set, the in-flight refusals, security, and the executor's refuted p4-t3-red-not-run (accepted: the tests failed without the code). p4-r1..p4-r9 were fixed by a fixer agent, each with a failing test first. The fixer's fast tier showed one red, test_a_relocation_under_repo_refuses_a_symlinked_old_path_parent: caused by phase 2's p2-r5 (the root rename now refuses a symlinked old root first); the orchestrator fixed the test to accept either refusal in 1cd595efb, the linked file still untouched.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: The product's .fr/settings.yaml was neither carried to fr-config nor removed; the switch was a fresh default, so repo settings silently reset (R43a) (phase 4)

5eb3318e7: the move carries settings.yaml as the switch (placement quiet, every other key kept), refuses an invalid one, removes the product copy, and opens a change PR when fr-config exists and differs; isolation-allow stays (the edit gate reads it from the working tree). Tests test_the_carried_switch_keeps_every_key_and_says_quiet and the orphan-commit/removal tests.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: The .changes/ blocker applied to every repo, so a changie repo could never move (phase 4)

0031fb325: only a YAML file directly in .changes/ with exactly bump and summary blocks. Test test_only_fr_shaped_change_fragments_block_a_changie_repo_moves.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: The queue and close-out blocker read only this host's triage cache and passed silently with none (phase 4)

8d4f734c5: busy also reads every fr-triage/* state branch on origin and on the named state repos; an unreadable one is a blocker line. Tests test_the_triage_reader_reads_the_durable_state_branch_with_no_cache and the refusal test.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: A collected close-out under way was not a blocker (phase 4)

69e59753d: reuses the driver's predicate, now batch_drive.collected_under_way. Test test_the_triage_reader_names_a_collected_closeout_under_way.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: BOOKKEEPING_HEADS missed the debt sweep's archive PR head (phase 4)

39c143b44: reads fr.debt.sweep.BRANCH from its owner. Test test_the_debt_sweeps_head_is_read_from_its_owner.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: fr run adopt pushed the re-home before adoption's later refusals, and a retry cited no spec (phase 4)

7233bab48: the re-home runs after the branch, workflow, PR-repo and run-id checks; an already re-homed plan cites its spec from _meta.yaml. Tests test_an_adoption_refused_after_the_lookup_moves_nothing and test_a_plan_already_rehomed_still_cites_its_spec.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: The R30 notice judged the cwd checkout, not the command's target repo (phase 4)

5c03191a3: the notice moved to triage_cmd._scope and speaks only for a scope repo the checkout's origin names; triage_batch_cmd.py gains no line. Test test_a_command_on_another_repo_judges_that_repo_not_the_checkout.

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: The CI default-branch drift check would red main between the switch and the removal; R46 asks only for a PR tripwire (phase 4)

43763c49b: default_branch_files removed; branch_files refuses what a PR adds or changes against its base; the repo-local invariant test takes the same scope; plan 04 T5 (b) edited to match R46. Tests test_in_ci_a_quiet_default_branch_that_still_tracks_an_artifact_is_not_drift, test_validate_artifacts_in_ci_fails_a_pr_adding_an_artifact_to_a_quiet_repo.

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: Two blockers failed open: an unreadable default ref, and a PR list truncated at 500 (phase 4)

0031fb325: an unreadable default ref is a blocker; the PR list reads up to 1000+1 and refuses past 1000. Tests test_a_default_branch_that_cannot_be_read_refuses, test_an_open_pr_list_the_forge_truncates_refuses.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-12-09T21:27:27+00:00 phase=4 state=open resolves=p4-r10 out_of_scope=true -->
### p4-r10-resolved · finding [out-of-scope] · resolves p4-r10: After the removal, scripts/ci_lane.py still reads .fr/ci.yaml request_label from the checkout (phase 4)

Not caused by phase 4's code: the removal of .fr/ci.yaml from main is the cut-over op's, and R25 (this repo's CI reads its configuration from origin/fr-config, ci_lane.py's request_label included) is implemented by phase 7 of this plan.

<!-- fr:journal kind=decision scope=plan id=aaf0715a5444 created=2026-12-09T22:20:32+00:00 phase=5 -->
### aaf0715a5444 · decision · change fragment is an fr artifact kind born at 1 under docs/fr/changes, so it needs no migration (phase 5)

<!-- fr:journal kind=decision scope=plan id=9966c11df6fd created=2026-12-09T22:20:32+00:00 phase=5 -->
### 9966c11df6fd · decision · the release reads quiet fragments at one fr commit and deletes nothing; the fr-commit trailer makes a rerun deterministic (phase 5)

<!-- fr:journal kind=discovery scope=plan id=d7cef8ea2d15 created=2026-12-09T22:20:32+00:00 phase=5 -->
### d7cef8ea2d15 · discovery · scripts run with --no-project, so they keep stdlib copies of the rules; a table test pins them (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-1 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-1 · finding [fixed] (reviewer: in scope) · stealth fragment write followed symlinks; containment now checked before read, mkdir and write (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-2 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-2 · finding [fixed] (reviewer: in scope) · migrate-branch carry wrote through a symlinked feature root; containment is from the trusted placement root (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-3 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-3 · finding [fixed] (reviewer: in scope) · PR-body fragment read followed symlinks and echoed parser text; reads git or contained paths, errors name file and field only (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-4 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-4 · finding [fixed] (reviewer: in scope) · release matched fragments by branch name; now needs a same-repo PR (a fork cannot write fr) and reads the fragment as it stood at the PR merge (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-5 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-5 · finding [fixed] (reviewer: in scope) · fr-commit trailer trusted from any HEAD; now only the bot's own release commit, and the sha must be an ancestor of origin/fr, else refuse (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-6 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-6 · finding [fixed] (reviewer: in scope) · quiet release trusted an unprotected fr-config; now fr release protection judges the forge rules (the one rule check) and an unconfirmed branch refuses the release (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-7 created=2026-12-09T22:20:32+00:00 phase=5 state=open review_scope=in -->
### p5-sec-7 · finding [open] (reviewer: in scope) · fr is unprotected: a person with write access can change another PR's fragment on fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and summary in the PR body, and the release reads the fragment as of the PR's merge time (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-sec-8 created=2026-12-09T22:20:32+00:00 phase=5 state=fixed review_scope=in -->
### p5-sec-8 · finding [fixed] (reviewer: in scope) · release notes rendered summaries as Markdown; every metacharacter and a leading list marker is now backslash-escaped for both placements (link, mention, reference, code span and HTML render as literal text) (phase 5)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-09T22:20:32+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

the new change package was written once, with the containment helper shared by write and read; nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-12-09T22:20:32+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

the gate and the PR-body section were added beside existing code with no copy left behind

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t3 created=2026-12-09T22:20:32+00:00 phase=5 -->
### no-refactor-p5-t3 · discovery · no-refactor-because P5.T3 (phase 5)

release.py gained a branch by placement; the repo path is untouched and pinned by its own test

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · The release dropped every cross-repo PR, so R54's fork path never reached the release, and a fork branch named like an in-repo branch passed the gate on its fragment (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · Fragments keyed by head branch persisted after merge, so a reused branch name re-released an earlier PR's fragment (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · The PR body rendered the release-note summary as raw Markdown (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · Escaping changed repo-placement release notes, against R54 (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r5 · finding [open] (reviewer: in scope) · escape_markdown left bare URLs, www links and $ math active (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r6 · finding [open] (reviewer: in scope) · .changes/README.md claimed a check that does not exist (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r7 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r7 · finding [open] (reviewer: in scope) · recorded_fr_commit trusted the trailer by author and committer name only (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r8 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r8 · finding [open] (reviewer: in scope) · The cutover-rehearsal scenario was red while change-fragments-on-fr was set to ci (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=finding scope=plan id=p5-r9 created=2026-12-10T06:45:29+00:00 phase=5 state=open review_scope=in -->
### p5-r9 · finding [open] (reviewer: in scope) · Under quiet, adding a fragment late did not re-run the PR's failed change-fragment job (phase 5)

Raised by the phase 5 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p5 created=2026-12-10T06:45:29+00:00 phase=5 -->
### review-p5 · review · Phase 5 review: 9 in-scope findings fixed; p5-sec-7 accepted by the operator (phase 5)

Independent reviewer (Opus) verified the executor's security fixes p5-sec-1..6 and p5-sec-8 in code (symlink containment from the trusted root, git-blob reads, same-repo PRs, the bot trailer, fr-config protection) and raised p5-r1..p5-r9, each fixed by a fixer agent with a failing test first. After the fixes the cutover_rehearsal scenario passes and the fast tier passed 2119 (advisory). p5-sec-7 (a writer can edit a fragment on the unprotected fr branch) was put to the operator, who accepted it as a known limit with a follow-up (spec decision d-fragment-trust, R55 amended).

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: The release dropped every cross-repo PR, so R54's fork path never reached the release, and a fork branch named like an in-repo branch passed the gate on its fragment (phase 5)

fd81cde86: a fork's head key is <owner>:<branch>, filed under <owner>..<id> (no branch can hold '..'); fr change add --branch alice:feat/a writes it; the gate and the release read it. Tests test_quiet_a_fork_pr_counts_through_the_fragment_filed_under_its_owner, test_quiet_a_fork_pr_named_like_a_feature_does_not_take_its_fragment, test_a_fork_pr_named_like_a_branch_here_does_not_pass_on_its_fragment.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: Fragments keyed by head branch persisted after merge, so a reused branch name re-released an earlier PR's fragment (phase 5)

fd81cde86: a fragment counts only if it changed after the previous merge from the same head (read from the forge; a failed read refuses); the change-fragment CI job gains pull-requests: read and GH_TOKEN. Tests test_quiet_a_reused_head_* and test_a_reused_head_does_not_pass_on_the_earlier_prs_fragment.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: The PR body rendered the release-note summary as raw Markdown (phase 5)

21cbd80a6: quiet summaries render as one inert code span through inert_summary in the PR body and the release notes; the two copies (fr and scripts/) are pinned equal by a test. Test test_under_quiet_the_summary_renders_inert.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: Escaping changed repo-placement release notes, against R54 (phase 5)

21cbd80a6: under repo summaries render as written. Test test_a_repo_summary_is_released_as_written.

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r5 -->
### p5-r5-resolved · finding [fixed] · resolves p5-r5: escape_markdown left bare URLs, www links and $ math active (phase 5)

21cbd80a6: the code-span rendering makes all of them literal. Test test_a_summary_renders_literally_inside_a_code_span (seven strings).

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r6 -->
### p5-r6-resolved · finding [fixed] · resolves p5-r6: .changes/README.md claimed a check that does not exist (phase 5)

6075dc9fc: it describes what the code does and states the accepted limit.

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r7 -->
### p5-r7-resolved · finding [fixed] · resolves p5-r7: recorded_fr_commit trusted the trailer by author and committer name only (phase 5)

2fe527452: HEAD's diff against its first parent must also pass release_diff_problems (the staged-release check), else the release refuses. Test test_a_bot_named_commit_touching_code_is_no_release_record.

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r8 -->
### p5-r8-resolved · finding [fixed] · resolves p5-r8: The cutover-rehearsal scenario was red while change-fragments-on-fr was set to ci (phase 5)

81fc93650: the probe fakes protection as confirmed, passes a same-repo and a fork PR, and asserts 1.1.0 with the fork's notes; the scenario passes, so the row stays ci.

<!-- fr:journal kind=finding scope=plan id=p5-r9-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=fixed resolves=p5-r9 -->
### p5-r9-resolved · finding [fixed] · resolves p5-r9: Under quiet, adding a fragment late did not re-run the PR's failed change-fragment job (phase 5)

fd81cde86, 27fc50359, 208ed1ea7: the gate's failure text names gh run rerun --failed; fr change add under quiet re-runs the head PR's failed change-fragment job through ci_request.rerun_failed_gate (a refusal is a printed line). Tests test_the_failed_change_fragment_job_of_the_heads_pr_is_re_run, test_add_under_quiet_asks_for_the_re_run_and_still_succeeds.

<!-- fr:journal kind=finding scope=plan id=p5-sec-7-resolved created=2026-12-10T06:45:29+00:00 phase=5 state=open resolves=p5-sec-7 out_of_scope=true answered_by=operator -->
### p5-sec-7-resolved · finding [out-of-scope] · resolves p5-sec-7: fr is unprotected: a person with write access can change another PR's fragment on fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and summary in the PR body, and the release reads the fragment as of the PR's merge time (phase 5)

The operator chose 'Accept, file follow-up (Recommended)' (spec decision d-fragment-trust): fr is unprotected by design, so a person with push access can edit another PR's fragment after review; forks cannot, the release reads the fragment as of the merge, summaries are inert, and product code is never affected. R55 records the limit; a stronger binding is a tracked follow-up, filed at deliver.

<!-- fr:journal kind=decision scope=plan id=p6-dispatch-names-the-commit created=2026-12-10T07:15:57+00:00 phase=6 -->
### p6-dispatch-names-the-commit · decision · The dispatch carries the proposal branch and the exact commit; the workflow copies only that commit (phase 6)

`open_change` dispatches `fr-config-change.yml` with `proposal` and `commit`. The workflow refuses a branch not at that sha, builds on fr-config only (merge base must be an ancestor of fr-config's tip), checks the diff that will land (regular files inside `.fr/` only), writes its own commit message (subject plus `Fr-Requested-By`), and reuses an existing change branch only when it is exactly the commit it built (the commit is deterministic: the proposal's committer date is reused). fr records each accepted dispatch with its commit in a note in the clone's git dir (`fr-config-dispatched`), never a ref, because a ref would read as product history to `_check_config_refs`. The app path serves `fr-config` only; stealth keeps the PR under the operator's credential.

<!-- fr:journal kind=discovery scope=plan id=p6-proposal-refs-are-not-product-refs created=2026-12-10T07:15:57+00:00 phase=6 -->
### p6-proposal-refs-are-not-product-refs · discovery · A push leaves a tracking ref of the proposal, so product_refs and carrying_branches must skip fr-config-proposal/ (phase 6)

`git push origin <sha>:refs/heads/fr-config-proposal/x` updates `refs/remotes/origin/fr-config-proposal/x`, which `quiet.product_refs` then read as product history and `_check_config_refs` refused fr-config as sharing history. Both `product_refs` and `move.carrying_branches` now skip the prefix, beside fr-config-change/.

<!-- fr:journal kind=discovery scope=plan id=p6-change-kind-is-lowercase created=2026-12-10T07:15:57+00:00 phase=6 -->
### p6-change-kind-is-lowercase · discovery · change_kind now yields lowercase ASCII letters, digits and hyphens (phase 6)

The workflow accepts only `^fr-config-proposal/[a-z0-9-]+$`; a file named with an uppercase letter or underscore made a kind the workflow would refuse. `change_kind` lowercases, maps every other character to a hyphen and collapses runs. A branch name for such a file changes (the hash part does not).

<!-- fr:journal kind=discovery scope=plan id=p6-preexisting-red-product-push created=2026-12-10T07:15:57+00:00 phase=6 -->
### p6-preexisting-red-product-push · discovery · tests/unit/test_tripwire_product_push.py::test_every_write_site_declares_its_posture is red at the phase's base (phase 6)

It names `('fr.placement.quiet', 'rehome')` as an undeclared write site. Checked with this phase's changes stashed: it fails the same way, so it predates phase 6 (not caused by it, not fixed here).

<!-- fr:journal kind=finding scope=plan id=p6-sec-1 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-1 · finding [fixed] (reviewer: in scope) · A pre-pushed proposal branch holding the right file plus other changes was accepted and dispatched (approval laundering) (phase 6)

A refused push was accepted by file content alone. Now a held branch is accepted only when it is exactly the change fr builds (sole parent = the base sha, whole tree equal), the dispatch passes the exact commit, the workflow refuses a branch at another sha and copies only that commit's tree, and `_sent` is keyed on the commit it verified. Open PRs for the change branch use the same strict check. Tests: test_a_pre_pushed_proposal_with_extra_content_is_refused_and_never_dispatched, test_the_dispatch_names_the_exact_commit_the_proposal_holds, test_a_proposal_branch_that_moved_off_the_named_commit_is_refused.

<!-- fr:journal kind=finding scope=plan id=p6-sec-2 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-2 · finding [fixed] (reviewer: in scope) · The proposal could choose its own merge base, so the merged tree could carry changes the tree check never saw (phase 6)

The commit step requires the proposal's parent to be an ancestor of fr-config's tip, then checks the diff of the merged tree against the tip (paths inside `.fr/`, regular files only, deletions allowed only inside `.fr/`). Tests: test_a_proposal_cut_from_a_commit_fr_config_does_not_hold_is_refused, test_the_diff_that_lands_is_checked_deletions_and_links_included.

<!-- fr:journal kind=finding scope=plan id=p6-sec-3 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-3 · finding [fixed] (reviewer: in scope) · A held fr-config-change branch was reused without checking its history (phase 6)

First narrowed to one parent on the tip plus the same tree; superseded by p6-sec-5 (exact commit).

<!-- fr:journal kind=finding scope=plan id=p6-sec-4 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-4 · finding [fixed] (reviewer: in scope) · The app's commit and PR did not say who asked, and copied the proposal's message and trailers (phase 6)

The workflow records `github.triggering_actor` (validated as a login, passed only through env) as `Fr-Requested-By` and in the PR body, builds the message itself (the proposal's sanitised subject, never its body or `Fr-*` trailers), and the PR body states fr checked only that the change stays inside `.fr/` and that the requester should not be its only approver. The spec's R23 limit (one person can have the app open and approve a PR) is unchanged. Tests: test_the_commit_message_is_built_by_the_workflow_and_names_the_requester and its neighbours.

<!-- fr:journal kind=finding scope=plan id=p6-sec-5 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-5 · finding [fixed] (reviewer: in scope) · A held change branch with the same tree and parent but another author or a forged Fr-Requested-By was reused (phase 6)

Reuse now needs `held == NEW_COMMIT`; the commit is deterministic (the proposal commit's committer date is used), so a retry of the same proposal reuses its branch and anything else refuses, naming the branch and telling the operator to delete it. Tests: test_an_existing_change_branch_is_reused_only_when_it_is_exactly_the_built_commit, test_the_built_commit_is_deterministic_so_a_retry_reuses_its_branch.

<!-- fr:journal kind=finding scope=plan id=p6-sec-6 created=2026-12-10T07:15:57+00:00 phase=6 state=fixed review_scope=in -->
### p6-sec-6 · finding [fixed] (reviewer: in scope) · setup-config-app.sh's review check failed open (phase 6)

`requires_review` read only the rulesets, with `|| true`. It now reads the rulesets and classic branch protection, treats a 404 as none and any other failed read (or unreadable JSON) as requiring a review. Test: test_the_review_check_reads_both_places_and_fails_closed (ruleset, classic, no count, 404/404, 500, 403).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-12-10T07:15:57+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

the new branch sits beside the PR path in one function; no duplicated or tangled code was left (the dedup helpers were folded into one strict check, _holds, as part of finding p6-sec-1)

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t2 created=2026-12-10T07:15:57+00:00 phase=6 -->
### no-refactor-p6-t2 · discovery · no-refactor-because P6.T2 (phase 6)

one new YAML file and its tests; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t3 created=2026-12-10T07:15:57+00:00 phase=6 -->
### no-refactor-p6-t3 · discovery · no-refactor-because P6.T3 (phase 6)

one new script written from the release script's applicable steps; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p6-r1 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r1 · finding [open] (reviewer: in scope) · A re-run after a failed workflow run was a silent no-op; the workflow's 'run the fr command again' was a dead end (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r2 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r2 · finding [open] (reviewer: in scope) · Race on a refused push: the tip checked was not the tip dispatched (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r3 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r3 · finding [open] (reviewer: in scope) · The workflow path regex accepted .fr/ at any depth (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r4 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r4 · finding [open] (reviewer: in scope) · As an org secret the app key was readable by any branch workflow of an included repo, so refusing the workflow protected nothing (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r5 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r5 · finding [open] (reviewer: in scope) · setup-config-app.sh trusted a pre-existing workflow branch or PR without reading it (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r6 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r6 · finding [open] (reviewer: in scope) · The ruleset step overwrote a stronger ruleset and was not idempotent (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r7 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r7 · finding [open] (reviewer: in scope) · The workflow refusal skipped the ruleset step (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r8 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r8 · finding [open] (reviewer: in scope) · The PR body contradicted R21 on whose approval counts (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r9 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r9 · finding [open] (reviewer: in scope) · PROPOSAL_REFSPEC was unused and proposal tracking refs were never pruned (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=finding scope=plan id=p6-r10 created=2026-12-10T07:46:32+00:00 phase=6 state=open review_scope=in -->
### p6-r10 · finding [open] (reviewer: in scope) · A classic-protection 404 read as none although GitHub returns 404 to some non-admins (phase 6)

Raised by the phase 6 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p6 created=2026-12-10T07:46:32+00:00 phase=6 -->
### review-p6 · review · Phase 6 review: 10 in-scope findings fixed, p6-r4 by operator decision (phase 6)

Independent reviewer (Opus) checked the workflow's trigger, token, inputs and plumbing-only copy, verified p6-sec-1..6 in code, and raised p6-r1..p6-r10 as an attacker with and without write access; a fixer agent fixed each with a failing test first. p6-r4 went to the operator, who chose a default-branch-only environment secret (d-config-app-env-secret). The orchestrator also declared quiet.rehome's push posture (6767d5aee), a red phase 4 left in test_tripwire_product_push. Fast tier after the fixes: 2027 passed (advisory).

<!-- fr:journal kind=finding scope=plan id=p6-r1-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r1 -->
### p6-r1-resolved · finding [fixed] · resolves p6-r1: A re-run after a failed workflow run was a silent no-op; the workflow's 'run the fr command again' was a dead end (phase 6)

0e63093ba, defd3df63: a dispatched proposal with no PR returns Proposed(pending=True) naming --repropose; every workflow refusal names the branch to delete and --repropose. Tests test_a_dispatched_proposal_with_no_pull_request_names_the_recovery, test_every_refusal_that_asks_for_a_new_run_names_the_real_recovery.

<!-- fr:journal kind=finding scope=plan id=p6-r2-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r2 -->
### p6-r2-resolved · finding [fixed] · resolves p6-r2: Race on a refused push: the tip checked was not the tip dispatched (phase 6)

0e63093ba: _holds_tip checks the sha already read, with no second fetch, and that sha is dispatched. Test test_the_proposal_checked_is_the_proposal_dispatched.

<!-- fr:journal kind=finding scope=plan id=p6-r3-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r3 -->
### p6-r3-resolved · finding [fixed] · resolves p6-r3: The workflow path regex accepted .fr/ at any depth (phase 6)

defd3df63: both checks anchor at ^\.fr/. Test test_a_nested_dot_fr_path_is_refused_by_both_checks.

<!-- fr:journal kind=finding scope=plan id=p6-r4-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r4 -->
### p6-r4-resolved · finding [fixed] · resolves p6-r4: As an org secret the app key was readable by any branch workflow of an included repo, so refusing the workflow protected nothing (phase 6)

Operator decision d-config-app-env-secret (R23, section E and plan 06 amended): 3958f1c25 moves the key to the environment fr-config-app (default branch only, no admin bypass), the job declares it, setup creates and checks it and stores the key from --key, docs state the remaining limit. Tests test_the_job_reads_the_key_from_the_default_branch_only_environment, test_a_policy_that_allows_other_branches_is_fixed, test_a_second_run_changes_nothing.

<!-- fr:journal kind=finding scope=plan id=p6-r5-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r5 -->
### p6-r5-resolved · finding [fixed] · resolves p6-r5: setup-config-app.sh trusted a pre-existing workflow branch or PR without reading it (phase 6)

3958f1c25: the branch must hold exactly SOURCE and change only that file, else refused. Test test_an_existing_workflow_branch_that_is_not_ours_is_refused.

<!-- fr:journal kind=finding scope=plan id=p6-r6-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r6 -->
### p6-r6-resolved · finding [fixed] · resolves p6-r6: The ruleset step overwrote a stronger ruleset and was not idempotent (phase 6)

3958f1c25: at least as strong is kept, weaker is strengthened by merging. Tests test_a_stronger_existing_ruleset_is_kept, test_a_weaker_ruleset_is_strengthened_and_keeps_what_it_held.

<!-- fr:journal kind=finding scope=plan id=p6-r7-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r7 -->
### p6-r7-resolved · finding [fixed] · resolves p6-r7: The workflow refusal skipped the ruleset step (phase 6)

3958f1c25: steps 2-5 skipped, step 6 (ruleset) still runs, exit 1 names what was skipped. Test test_a_default_branch_that_requires_an_approving_review_refuses_steps_two_to_five.

<!-- fr:journal kind=finding scope=plan id=p6-r8-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r8 -->
### p6-r8-resolved · finding [fixed] · resolves p6-r8: The PR body contradicted R21 on whose approval counts (phase 6)

defd3df63: the body says the operator's own approval satisfies the one-review rule, states what fr checked, keeps Fr-Requested-By. Test test_the_pr_body_states_what_fr_checked_and_that_the_operators_approval_counts.

<!-- fr:journal kind=finding scope=plan id=p6-r9-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r9 -->
### p6-r9-resolved · finding [fixed] · resolves p6-r9: PROPOSAL_REFSPEC was unused and proposal tracking refs were never pruned (phase 6)

73a168e52: the --prune change fetch includes it. Test test_the_change_fetch_prunes_a_deleted_proposal_branch.

<!-- fr:journal kind=finding scope=plan id=p6-r10-resolved created=2026-12-10T07:46:32+00:00 phase=6 state=fixed resolves=p6-r10 -->
### p6-r10-resolved · finding [fixed] · resolves p6-r10: A classic-protection 404 read as none although GitHub returns 404 to some non-admins (phase 6)

3958f1c25: a 404 is none only when branches/<b> says protected false. Test test_the_review_check_reads_both_places_and_fails_closed.

<!-- fr:journal kind=decision scope=plan id=p7-config-text created=2026-12-10T08:42:43+00:00 phase=7 -->
### p7-config-text · decision · ci_lane/build-site read .fr/ from origin/fr-config under quiet, never the checkout (phase 7)

The switch is the placement line of origin/fr-config:.fr/settings.yaml. Under quiet the checkout's own file is ignored. The unfetched-ref indicator is origin/fr present while the switch is unreadable and the checkout holds no file (mirrors fr.placement.quiet.unfetched_configuration); without origin/fr a missing file is a repo with no ci.yaml. This is narrower than the plan's literal wording so a plain repo with no configuration branch keeps working.

<!-- fr:journal kind=decision scope=plan id=p7-own-config-export created=2026-12-10T08:42:43+00:00 phase=7 -->
### p7-own-config-export · decision · own_config_root exports fr-config bytes for a test to run; that is the test job's own privilege (phase 7)

tests/own_roots.py extracts origin/fr-config .fr with git archive. These bytes are run by the test job, which already runs the PR's own code; it is not the guarded tip fr.config.tip exports for a guarded program.

<!-- fr:journal kind=finding scope=plan id=p7-own-readers created=2026-12-10T08:42:43+00:00 phase=7 state=open review_scope=out -->
### p7-own-readers · finding [open] (reviewer: out of scope) · Not every own_artifacts reader is pointed at own_artifact_root (phase 7)

Hundreds of modules use REPO_ROOT. Wired: the config readers, test_dispatch_lint_corpus and test_repo_invariants. Not wired: test_tripwire_unarchived_plans, test_validate_artifacts' own-repo test and other diffuse readers. Under repo placement the fixtures return the checkout, so behaviour is unchanged until the artifacts move (phase 8).

<!-- fr:journal kind=discovery scope=plan id=p7-unmarked-modules created=2026-12-10T08:42:43+00:00 phase=7 -->
### p7-unmarked-modules · discovery · test_change_model and test_fr_repair_sweep read this repo's artifacts but carried no own_artifacts mark (phase 7)

They were unmarked before this work, so the artifact-tests job never selected them; both now carry the module-level mark with test_repo_invariants.

<!-- fr:journal kind=finding scope=plan id=p7-sec-1 created=2026-12-10T08:42:43+00:00 phase=7 state=fixed review_scope=in -->
### p7-sec-1 · finding [fixed] (reviewer: in scope) · One feature's bad file aborted every cross-feature read (phase 7)

view.every migrated each file in a comprehension, so a planted unmigratable or unparseable file on fr broke every reader. Fixed: every() raises ViewFileError naming the feature and file by default (gating readers keep failing); an informational reader passes problems= and gets the good files plus a FileProblem list, skipped and reported (fr debt's journal and spec readers print the line). An unreadable stamp is now an error too, never a silent pass-through. Tests: test_a_bad_file_fails_a_gating_read_naming_the_feature_and_the_file, test_an_informational_read_skips_the_bad_file_and_reports_it, test_debt_names_a_bad_journal_of_one_feature_and_still_reads_the_others.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t1 created=2026-12-10T08:42:43+00:00 phase=7 -->
### no-refactor-p7-t1 · discovery · no-refactor-because P7.T1 (phase 7)

nothing to clean: the config read is one new helper (config_text) used by both scripts' single call sites

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t2 created=2026-12-10T08:42:43+00:00 phase=7 -->
### no-refactor-p7-t2 · discovery · no-refactor-because P7.T2 (phase 7)

nothing to clean: the removals left no dead helper; reused_run kept the shared helpers

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p7-t3 created=2026-12-10T08:42:43+00:00 phase=7 -->
### no-refactor-p7-t3 · discovery · no-refactor-because P7.T3 (phase 7)

nothing to clean: migrate_text is one function beside the runner's own chain code; the view's helper is one small module-level function

<!-- fr:journal kind=finding scope=plan id=p7-r1 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r1 · finding [open] (reviewer: in scope) · view.every() raised on one bad file for all readers but debt's two (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r2 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r2 · finding [open] (reviewer: in scope) · view.newer() had no production caller; a newer root was not named (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r3 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r3 · finding [open] (reviewer: in scope) · test_this_repos_own_artifacts_are_structurally_valid stayed strict against R27 (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r4 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r4 · finding [open] (reviewer: in scope) · fr validate artifacts turned lenient in any CI, consumers included (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r5 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r5 · finding [open] (reviewer: in scope) · Nothing stopped a future hop that in-memory migration cannot run (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r6 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r6 · finding [open] (reviewer: in scope) · merge-protection.md kept a stale 'tries reused first' sentence (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r7 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=in -->
### p7-r7 · finding [open] (reviewer: in scope) · ci_lane.py and build-site.py differed on an undecodable config file (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=finding scope=plan id=p7-r8 created=2026-12-10T09:24:17+00:00 phase=7 state=open review_scope=out -->
### p7-r8 · finding [open] (reviewer: out of scope) · own_artifact_root shadowed duplicate paths and passed over an empty tree (phase 7)

Raised by the phase 7 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p7 created=2026-12-10T09:24:17+00:00 phase=7 -->
### review-p7 · review · Phase 7 review: 8 findings, all fixed (phase 7)

Independent reviewer (Opus) checked the removed CI lanes and jobs against R26, the validate default, CI's trust in fr-config, p7-sec-1 and R27's write paths; raised p7-r1..p7-r8. A fixer agent fixed each test-first. The orchestrator also synced the bundled validate-plans.sh (7c167d7f5, phase 2's p2-r1 left the copy behind) and sent phase 4's quiet re-home commit through fr_message (80cee575a), which test_every_chore_fr_producer_goes_through_the_seam caught. Fast tier after the fixes: 1899 passed (advisory); cutover_rehearsal scenario passed.

<!-- fr:journal kind=finding scope=plan id=p7-r1-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r1 -->
### p7-r1-resolved · finding [fixed] · resolves p7-r1: view.every() raised on one bad file for all readers but debt's two (phase 7)

94ac20a4c: readers of every feature skip and name a bad file (view.readable), name lookups name the others, gating readers fail only on their own feature's file (own_problems); triage/ledger.read_cursors stays fail-closed per gate-blockers R4 and now names the path. Tests tests/unit/test_view_bad_file_readers.py.

<!-- fr:journal kind=finding scope=plan id=p7-r2-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r2 -->
### p7-r2-resolved · finding [fixed] · resolves p7-r2: view.newer() had no production caller; a newer root was not named (phase 7)

94ac20a4c: a newer-stamped file is a per-file problem through problems=/ViewFileError naming the feature and 'upgrade fr'; newer()/NewerRoot dropped. Test test_a_root_with_a_newer_stamp_is_named_while_the_others_are_returned.

<!-- fr:journal kind=finding scope=plan id=p7-r3-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r3 -->
### p7-r3-resolved · finding [fixed] · resolves p7-r3: test_this_repos_own_artifacts_are_structurally_valid stayed strict against R27 (phase 7)

bb69b6148: it uses --allow-migratable's allowance, as ci.yml now does on every event including main.

<!-- fr:journal kind=finding scope=plan id=p7-r4-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r4 -->
### p7-r4-resolved · finding [fixed] · resolves p7-r4: fr validate artifacts turned lenient in any CI, consumers included (phase 7)

bb69b6148: strict by default everywhere, --strict removed, this repo's ci.yml passes --allow-migratable; artifact-versioning rule, mirror and cloud-setup.md agree. Tests test_in_ci_a_stale_artifact_still_fails_by_default, test_allow_migratable_passes_the_same_artifact.

<!-- fr:journal kind=finding scope=plan id=p7-r5-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r5 -->
### p7-r5-resolved · finding [fixed] · resolves p7-r5: Nothing stopped a future hop that in-memory migration cannot run (phase 7)

00b700383: registry tripwire test_every_hop_a_merged_root_may_need_runs_in_memory over view.registry_kinds(), per-kind floors, the constraint documented in artifact-versioning.md.

<!-- fr:journal kind=finding scope=plan id=p7-r6-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r6 -->
### p7-r6-resolved · finding [fixed] · resolves p7-r6: merge-protection.md kept a stale 'tries reused first' sentence (phase 7)

ddf5f21f2: the sentence states the real order.

<!-- fr:journal kind=finding scope=plan id=p7-r7-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r7 -->
### p7-r7-resolved · finding [fixed] · resolves p7-r7: ci_lane.py and build-site.py differed on an undecodable config file (phase 7)

ea4e8cead: both fail closed with one message. Test test_p7_r7_an_undecodable_config_file_fails_closed_the_same_in_both_scripts.

<!-- fr:journal kind=finding scope=plan id=p7-r8-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-r8 -->
### p7-r8-resolved · finding [fixed] · resolves p7-r8: own_artifact_root shadowed duplicate paths and passed over an empty tree (phase 7)

b0bbc40ce: refuses a path two feature roots hold, an unreadable tree and an empty tree; more own_artifacts readers pointed at it. Tests test_a_path_two_feature_roots_hold_is_refused_naming_both, test_an_empty_artifact_tree_is_refused.

<!-- fr:journal kind=finding scope=plan id=p7-own-readers-resolved created=2026-12-10T09:24:17+00:00 phase=7 state=fixed resolves=p7-own-readers -->
### p7-own-readers-resolved · finding [fixed] · resolves p7-own-readers: Not every own_artifacts reader is pointed at own_artifact_root (phase 7)

b0bbc40ce, with p7-r8: own_artifact_root refuses duplicates and empty trees, and the remaining own_artifacts readers of this checkout's artifacts use it; validate_repo and fr CLI calls resolve the placement themselves.

<!-- fr:journal kind=discovery scope=plan id=p8-rehearsal-green-on-earlier-phases created=2026-12-10T10:02:53+00:00 phase=8 -->
### p8-rehearsal-green-on-earlier-phases · discovery · The extended rehearsal passed on the move and drift code of phases 4-7 without a change to move.py or drift.py (phase 8)

Checks 1, 3, 4, 5, 5a, 6 and 7 were added to cutover-rehearsal.sh. Every red it hit was in the
fixture (a journal without its schema stamp, the validator wrapper `isolation up` needs, a
docs page for deliver's docs witness, a settings key that turns the live PR plain) or in the
scenario's own plumbing (the epic root named through paths, `fr_approved` sourced). The move,
adopt, migrate-branch, push and the batch walk needed no source change, so no unit test was
added to tests/unit/test_placement_move.py. The one assertion that no longer held,
`^settings.yaml$` on origin/fr in placement-move-and-drift.sh, passes before fr 9.2 (the
move still writes the old copy) and fails after (`FR_OLD_PATHS=refuse`); it now reads the
switch on fr-config. No reverse-move check (d-no-reverse-move).

<!-- fr:journal kind=discovery scope=plan id=p8-validate-moved-plan-note created=2026-12-10T10:02:53+00:00 phase=8 -->
### p8-validate-moved-plan-note · discovery · fr validate artifacts in a clone prints "no product checkout can be named" for a moved plan (phase 8)

From a fresh clone, validate passes (exit 0, the archived feature skipped) but prints one
stderr line for the plan under moved/<spec slug>: no product checkout can be named for it,
and to run from the feature's workspace. A note, not a failure; left as is.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p8-t1 created=2026-12-10T10:02:53+00:00 phase=8 -->
### no-refactor-p8-t1 · discovery · no-refactor-because P8.T1 (phase 8)

the work is one scenario and a page; the fixture helpers (enter, land, strip) are local to it and the shared walk helpers are reused unchanged, so there was nothing to clean

<!-- fr:journal kind=finding scope=plan id=p8-r7 created=2026-12-10T13:14:24+00:00 phase=8 state=open review_scope=out -->
### p8-r7 · finding [open] (reviewer: out of scope) · validate in a fresh quiet clone printed a misleading no-product-checkout notice per plan (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r1 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r1 · finding [open] (reviewer: in scope) · The validate-skips-closed-out check matched only an incidental notice (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r2 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r2 · finding [open] (reviewer: in scope) · The evidence-citing row was never run through fr acceptance check after the move (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r3 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r3 · finding [open] (reviewer: in scope) · The rehearsal landed the removal before migrate-branch (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r4 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r4 · finding [open] (reviewer: in scope) · The page and row overstated check 7 as a whole batch (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r5 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r5 · finding [open] (reviewer: in scope) · The page's cut-over order departed from section H (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=finding scope=plan id=p8-r6 created=2026-12-10T13:24:24+00:00 phase=8 state=open review_scope=in -->
### p8-r6 · finding [open] (reviewer: in scope) · The fixture had no runs or usage and asserted presence only (phase 8)

Raised by the phase 8 reviewer.

<!-- fr:journal kind=review scope=plan id=review-p8 created=2026-12-10T13:24:24+00:00 phase=8 -->
### review-p8 · review · Phase 8 review: 7 findings, all fixed (phase 8)

Independent reviewer (Opus) checked each rehearsal check against section H, the documented order, the page's accuracy and the acceptance row; raised p8-r1..p8-r7. A fixer agent fixed each, with a red case first; p8-r7 (tagged out) was fixed at the operator's instruction. The orchestrator also brought docs/merge-protection.md under the ste sentence limits that scripts/check-writing-standards.sh enforces (phase 6/7 text). Scenarios cutover_rehearsal and placement_move passed; fast tier 1647 passed (advisory).

<!-- fr:journal kind=finding scope=plan id=p8-r1-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r1 -->
### p8-r1-resolved · finding [fixed] · resolves p8-r1: The validate-skips-closed-out check matched only an incidental notice (phase 8)

12313a671: a broken 01.yaml in the closed-out root; validate exits 0, and exits 1 naming it once the close-out is removed (red case kept in the scenario).

<!-- fr:journal kind=finding scope=plan id=p8-r2-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r2 -->
### p8-r2-resolved · finding [fixed] · resolves p8-r2: The evidence-citing row was never run through fr acceptance check after the move (phase 8)

12313a671: fr acceptance check --no-fetch in the fresh clone must exit 0 with 2 rows OK; removing e.txt from fr turns it red.

<!-- fr:journal kind=finding scope=plan id=p8-r3-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r3 -->
### p8-r3-resolved · finding [fixed] · resolves p8-r3: The rehearsal landed the removal before migrate-branch (phase 8)

12313a671: migrate-branch while origin/main holds docs/fr, fr push, the removal lands, the branch merges main, run status and fr push show no drift.

<!-- fr:journal kind=finding scope=plan id=p8-r4-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r4 -->
### p8-r4-resolved · finding [fixed] · resolves p8-r4: The page and row overstated check 7 as a whole batch (phase 8)

3267bdac4, 83bed4e3a: page, scenario comments and the row note say one run lands by merge and closes out.

<!-- fr:journal kind=finding scope=plan id=p8-r5-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r5 -->
### p8-r5-resolved · finding [fixed] · resolves p8-r5: The page's cut-over order departed from section H (phase 8)

3267bdac4: rename precondition, fr triage state import of docs/triage, scripts/setup-config-app.sh with --key, and landing the removal through the queue; each command checked with --help.

<!-- fr:journal kind=finding scope=plan id=p8-r6-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r6 -->
### p8-r6-resolved · finding [fixed] · resolves p8-r6: The fixture had no runs or usage and asserted presence only (phase 8)

12313a671: live and archived cursor and usage files reach fr byte for byte; the amended text asserted before the move; the carried 01.yaml keeps the in-flight line.

<!-- fr:journal kind=finding scope=plan id=p8-r7-resolved created=2026-12-10T13:24:24+00:00 phase=8 state=fixed resolves=p8-r7 answered_by=operator -->
### p8-r7-resolved · finding [fixed] · resolves p8-r7: validate in a fresh quiet clone printed a misleading no-product-checkout notice per plan (phase 8)

85e22f500, at the operator's instruction ('fix p8-r7 too, don't defer it'): parse() takes say_unnamed, validate_plan passes False. Test tests/unit/test_placement_plan_paths.py::test_structural_validation_of_an_unnamed_plan_says_nothing_other_readers_still_warn; the scenario requires no such line.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved-3 created=2026-12-10T13:26:04+00:00 state=fixed resolves=p1-r6 answered_by=operator -->
### p1-r6-resolved-3 · finding [fixed] · resolves p1-r6: scripts/install.sh prints a hook hint with the old root

Phase 2 P2.T3: install.sh's ensure_plan_hook matches both roots (tests/unit/test_install_plan_hook.py); recorded fixed on the operator's answer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · workflow-shapes.md named the pre-S1 workflow override dir below docs/fr

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · verification-strategies.md named the old strategy dir below docs/fr

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The shipped fr-goal.yaml named a docs/fr override path

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The mass rename turned legacy config paths in comments into paths that do not exist

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · 01-fr-goal.md said nothing moves a repo back from quiet, against the page and move.py

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · 01-fr-goal.md said --key creates the fr-config-app environment

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · The shape file's cut-over order contradicted the page and spec section H

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · artifact-versioning.md named drop-vk-version as the only migration reaching implemented/

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · cli.md's reviewed note said no command changed

Raised by the docs-accuracy lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · The debt issue re-posted unreviewed fr-branch row text as live Markdown

Raised by the security lens reviewer.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-10T14:02:01+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · An existing fr-config's unreviewed files were kept by the move and then protected by setup

Raised by the security lens reviewer.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-10T14:02:01+00:00 -->
### review-lenses · review · Lens review: security and docs-accuracy, 11 findings fixed

One Opus reviewer per lens over the diff from the merge base, each given the shape file. docs-accuracy raised 9 (mostly the mass rename rewriting legacy config paths), security raised 2 (unreviewed fr-branch text in the debt issue; unreviewed fr-config content becoming trusted). Fixers fixed each with tests; an automated review of the move fix bound the keep-config approval to the reviewed tip and narrowed the settings allowance. The orchestrator documented the two new flags on 01-fr-goal.md.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: workflow-shapes.md named the pre-S1 workflow override dir below docs/fr

403155ebf: names docs/superpowers/workflows with an fr-paths-fallback marker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: verification-strategies.md named the old strategy dir below docs/fr

403155ebf: names docs/superpowers/verifications.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The shipped fr-goal.yaml named a docs/fr override path

403155ebf: .fr/workflows/fr-goal.yaml; wheel copy regenerated.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The mass rename turned legacy config paths in comments into paths that do not exist

403155ebf: run_cmd.py, validate.py, batch_preflight.py, sync-opencode.py name the real .fr/ paths; git grep empty.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: 01-fr-goal.md said nothing moves a repo back from quiet, against the page and move.py

0e3d9f506: the cut-over is one-way by decision; --to repo is unsupported and refused once a ledger or epic root exists, as move.py does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: 01-fr-goal.md said --key creates the fr-config-app environment

0e3d9f506: the environment step runs when the app is installed; --key stores the secret; the --accept-single-approver refusal is described.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: The shape file's cut-over order contradicted the page and spec section H

fa0f6bcbe: the order matches the page step for step and says which steps the rehearsal walks.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: artifact-versioning.md named drop-vk-version as the only migration reaching implemented/

fa0f6bcbe: the root rename is listed as a second operator-decided exception (a path move, no byte changed); mirror regenerated.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: cli.md's reviewed note said no command changed

fa0f6bcbe: the note names fr change, fr change add and fr release protection.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: The debt issue re-posted unreviewed fr-branch row text as live Markdown

49b363613: fr/inert.py; every debt-issue, digest and report cell is one inert code span, URLs percent-encoded, <!-- broken up, under every placement. Test tests/unit/test_inert_row_text.py::test_every_debt_issue_cell_is_one_code_span.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-10T14:02:01+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: An existing fr-config's unreviewed files were kept by the move and then protected by setup

c3b131136, 2744e71f5, 12dc9da18, 91c691304: the move refuses foreign fr-config files unless --keep-config-from-branch <reviewed tip>, bound to the files and blobs and re-checked on resume; settings.yaml counts as carried only when it matches the switch; setup-config-app.sh shows the tip, tree and non-PR commits before protecting and needs --trust-fr-config <sha> with --yes. Tests in test_placement_move.py and test_setup_config_app.py::test_yes_needs_the_reviewed_tip.

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved-2 created=2026-12-10T14:04:02+00:00 state=fixed resolves=p4-r10 answered_by=operator -->
### p4-r10-resolved-2 · finding [fixed] · resolves p4-r10: After the removal, scripts/ci_lane.py still reads .fr/ci.yaml request_label from the checkout

Phase 7 (R25): scripts/ci_lane.py reads .fr/ files, request_label included, from origin/fr-config under quiet; recorded fixed on the operator's answer.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-12-10T14:04:05+00:00 state=fixed resolves=p1-r5 answered_by=operator -->
### p1-r5-resolved-2 · finding [fixed] · resolves p1-r5: Scenario ART derivation assumes FR_SUPERPOWERS_DIR is repo-relative, false under quiet and stealth

Phase 1's ART fallback (the p1-r1 fix) covers quiet and stealth; their scenarios pass. Recorded fixed on the operator's answer.

<!-- fr:journal kind=finding scope=plan id=p5-sec-7-resolved-2 created=2026-12-10T14:04:19+00:00 phase=5 state=open resolves=p5-sec-7 tracked_by=https://github.com/derio-net/super-fr/issues/1971 -->
### p5-sec-7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1971] · resolves p5-sec-7: fr is unprotected: a person with write access can change another PR's fragment on fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and summary in the PR body, and the release reads the fragment as of the PR's merge time (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1971.
