<!-- fr:journal-schema=5 -->
# Journal: 2026-12-02-consumer-ci-pin

<!-- fr:journal kind=decision scope=plan id=p1-pipeline-text-module created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-pipeline-text-module · decision · The pipeline text model lives in its own module, fr.artifacts.pipeline_text (phase 1)

The plan put the facts function in registry.py beside the agents helpers. The
migration needs more than the version (the line of each checkout step, its `with:`,
the GitLab job's `variables:` and where to insert), so the line model became
`fr.artifacts.pipeline_text` (pure, import-light: re, dataclasses,
fr.acceptance.ci, fr.acceptance.pin). registry.py keeps the kind's `owns`,
`read_stamp` and the verifying `write_version` as thin wrappers over it, as spec
R2/R3's design asks; the migration, `validate_consumer_pipeline` and the check's
`consumer_pipeline_errors` read the same facts.

<!-- fr:journal kind=decision scope=plan id=p1-check-reads-scaffold-paths created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-check-reads-scaffold-paths · decision · The check iterates the kind's locators and judges ownership on the committed text (phase 1)

`consumer_pipeline_errors` (fr.acceptance.pin) walks the kind's three locators
rather than `iter_artifact_paths`, which judges ownership on the working tree. It
reads `git show HEAD:./<rel>` and falls back to the working tree when there is no
HEAD or the file is untracked, so ownership and version are both judged on the
committed text (spec R8), and an in-place CI migration hides nothing.

<!-- fr:journal kind=decision scope=plan id=p1-gitlab-job-depth-overrides created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-gitlab-job-depth-overrides · decision · A GitLab job's own GIT_DEPTH overrides the top-level one (phase 1)

R3 says a job has full history when its own `variables:` or the top-level one sets
`GIT_DEPTH: "0"`. GitLab gives a job's variable precedence, so a job setting
`GIT_DEPTH: "1"` under a top-level `"0"` reads as shallow; the top-level value counts
only when the job sets none. The migration then fixes the job's own value.

<!-- fr:journal kind=discovery scope=plan id=p1-non-uv-install-refuses created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-non-uv-install-refuses · discovery · An unpinned super-fr line that is not a `uv tool install "git+…"` command refuses (phase 1)

Every scaffold era wrote `uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"`.
A hand-edited line in another form (`pip install git+…`) cannot be replaced by
`FrPin.install_line()` without guessing, so the migration raises, names the line
and the two ways out (block-form edit, `fr acceptance init --refresh-ci`), and
leaves the file byte-identical, as R4 does for a flow-style `with:`.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-pages-stale-until-phase-2 created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-docs-pages-stale-until-phase-2 · discovery · fr docs check flags fr-acceptance.md and reference/acceptance-matrix.md until phase 2 (phase 1)

This phase changes packages/fr/src/fr/acceptance/{check,pin}.py, which
docs/explainers/fr-acceptance.md and docs/reference/acceptance-matrix.md cover. Phase 2
(R12) edits the explainer and is told to fix any other page `fr docs check` names, so
both pages are left for it; `deliver` refuses until then.

<!-- fr:journal kind=discovery scope=plan id=p1-kind-pins-beyond-the-plans-list created=2026-12-02T14:43:46+00:00 phase=1 -->
### p1-kind-pins-beyond-the-plans-list · discovery · Two more tests pin the kind list and the scenario list (phase 1)

Beyond the tests P1.T1.S2 names, tests/unit/test_artifact_registry.py pins the full
kind set and each kind's locator (the new kind is a content-stamped, repo-config kind:
`CONTENT_KINDS`, `_REPO_CONFIG_KINDS`), and tests/integration/test_scenarios.py's
`test_every_scenario_script_has_a_test_here` lists every scenario by name. The fast
tier found both; both are updated in 62ab39103.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-02T14:43:46+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a skeleton registration with stub helpers; T2 replaced the stubs, nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-02T14:43:46+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

tests only; the scaffold already rendered version 2, so the facts model needed no change

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-02T14:43:46+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

a scenario script, its one-line test wiring, row moves and the fragment; no production code

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · GitLab variables insertion after a multi-line image: splits the mapping (consumer_pipeline.py) (phase 1)

GitLab variables insertion after a multi-line image: splits the mapping (consumer_pipeline.py)

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A key added to an existing variables: block used child+2, not the block's own indent (phase 1)

A key added to an existing variables: block used child+2, not the block's own indent

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A BOM is not stripped for facts, so a BOM file is never owned and the check never flags it (phase 1)

A BOM is not stripped for facts, so a BOM file is never owned and the check never flags it

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · _set_value replaces only the first token of a non-literal depth value such as ${{ ... }} (phase 1)

_set_value replaces only the first token of a non-literal depth value such as ${{ ... }}

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The validator's startswith('v') tag check is dead code because PIN_RE requires a v-tag (phase 1)

The validator's startswith('v') tag check is dead code because PIN_RE requires a v-tag

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Tests miss CRLF, no final newline, BOM, multi-line image, several checkouts and refusal byte-identity (phase 1)

Tests miss CRLF, no final newline, BOM, multi-line image, several checkouts and refusal byte-identity

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=out -->
### p1-r7 · finding [open] (reviewer: out of scope) · UNPINNED_INSTALL refuses an install line with flags or a trailing command, which needs a manual edit (phase 1)

UNPINNED_INSTALL refuses an install line with flags or a trailing command, which needs a manual edit

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-02T14:49:58+00:00 phase=1 state=open review_scope=out -->
### p1-r8 · finding [open] (reviewer: out of scope) · GitLab extends:/anchor inheritance of GIT_DEPTH is not followed (phase 1)

GitLab extends:/anchor inheritance of GIT_DEPTH is not followed

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-02T14:49:58+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 8 findings (6 in, 2 out) (phase 1)

Dispatched an independent read-only code reviewer over the phase-1 diff (spec R2-R4, R7, R8, R9, R10). p1-r1..r6 were verified against the code and fixed with tests; p1-r7, p1-r8 are recorded out of scope with reasons.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: GitLab variables insertion after a multi-line image: splits the mapping (consumer_pipeline.py) (phase 1)

The insert point now skips each stage:/image: key's nested block; test_gitlab_variables_go_after_a_multi_line_image_mapping.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A key added to an existing variables: block used child+2, not the block's own indent (phase 1)

Takes the indent of the block's first child; test_gitlab_existing_variables_keep_their_own_indent.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A BOM is not stripped for facts, so a BOM file is never owned and the check never flags it (phase 1)

consumer_pipeline_facts strips a leading BOM; test_a_bom_file_is_owned_and_migrated.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: _set_value replaces only the first token of a non-literal depth value such as ${{ ... }} (phase 1)

A value that is not one plain scalar refuses with the R4 ways out, writing nothing; test_a_non_literal_fetch_depth_refuses_and_writes_nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The validator's startswith('v') tag check is dead code because PIN_RE requires a v-tag (phase 1)

Removed the unreachable branch.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Tests miss CRLF, no final newline, BOM, multi-line image, several checkouts and refusal byte-identity (phase 1)

Added those tests (the CRLF, several-checkouts and unmatchable-line cases already passed and now guard it). A subdirectory cwd is not reachable: the check always passes the repo root.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=open resolves=p1-r7 out_of_scope=true -->
### p1-r7-resolved · finding [out-of-scope] · resolves p1-r7: UNPINNED_INSTALL refuses an install line with flags or a trailing command, which needs a manual edit (phase 1)

A design limit of the text edit the operator chose (q2), not a defect: the refusal names both ways out (block form or --refresh-ci), and fr never scaffolded such a line.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-02T14:49:58+00:00 phase=1 state=open resolves=p1-r8 out_of_scope=true -->
### p1-r8-resolved · finding [out-of-scope] · resolves p1-r8: GitLab extends:/anchor inheritance of GIT_DEPTH is not followed (phase 1)

fr's scaffold never used extends or anchors; the effect is a redundant job-level GIT_DEPTH key, harmless.

<!-- fr:journal kind=decision scope=plan id=p2-repin-commit-in-run-repin created=2026-12-02T15:52:28+00:00 phase=2 -->
### p2-repin-commit-in-run-repin · decision · fr run start's repin commit lives in fr/run/repin.py, and run_cmd's budget moves to 4123 (phase 2)

run_cmd.py sat exactly at its 4111-line budget, so the plan's "two calls plus the
refusal print" did not fit. `fr.run.repin.apply` commits the change itself
(`commit_records`, allowed below the CLI layer) and `refusal()` words the R7 line;
run_cmd keeps `_repin_or_exit` (8 lines), one import and the two calls (+12 lines).
The budget in tests/unit/test_tripwire_module_budget.py moves to 4123 with a comment
naming the spec. Placement: preflight runs right before `ensure_run_workspace`;
apply runs after the run-id and duplicate-run refusals and before the run file is
written, so a start that refuses later leaves no repin commit behind.

<!-- fr:journal kind=decision scope=plan id=p2-repin-rewrites-only-the-pin-span created=2026-12-02T15:52:28+00:00 phase=2 -->
### p2-repin-rewrites-only-the-pin-span · decision · repin rewrites only PIN_RE's span of a line, not the whole install command (phase 2)

The plan names the span `super-fr@<sha>#subdirectory=packages/fr"  # <tag>`.
`repin` replaces exactly PIN_RE's match with the same span of `FrPin.install_line()`,
so the YAML key or list marker, the `uv tool install "git+https://github.com/derio-net/`
prefix and anything after the tag stay byte-identical. CRLF endings and a BOM
survive (read_verbatim/split_lines, one write_text_atomic per file after every text
is built).

<!-- fr:journal kind=decision scope=plan id=p2-start-repin-workspace-fallback created=2026-12-02T15:52:28+00:00 phase=2 -->
### p2-start-repin-workspace-fallback · decision · preflight reads the base checkout; apply resolves the pin itself if only the workspace is older (phase 2)

R7 asks start to refuse a failed tag read before the workspace exists, so
`preflight(repo_root)` resolves the pin only when the base checkout holds an older
line. The workspace can differ from the base checkout (a fresh branch cut from the
default ref); when preflight found nothing older but the workspace has an older
line, `apply` resolves the pin itself, and a failed read then refuses (exit 2,
nothing written) after the workspace exists. The refusal line names the tag and
`FR_SKIP_MIGRATION=1`.

<!-- fr:journal kind=discovery scope=plan id=p2-workflow-shapes-page-covers-run created=2026-12-02T15:52:28+00:00 phase=2 -->
### p2-workflow-shapes-page-covers-run · discovery · docs/reference/workflow-shapes.md covers fr/run/** and run_cmd.py, so its stamp moved too (phase 2)

Beyond the two pages phase 1 named, `fr docs check` flagged
docs/reference/workflow-shapes.md for run_cmd.py and the new fr/run/repin.py. The
page describes no step or shape this changes; its `reviewed` stamp moved with a note.
docs/reference/acceptance-matrix.md now describes the kind's versions, the check
error, `fr acceptance repin`, the run-start repin and the push hint.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-02T15:52:28+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

after green the rewrite was narrowed to PIN_RE's own span (command, key and anything after the tag stay); nothing else to clean in the two new functions

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-02T15:52:28+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

one thin command over repin and commit_records, the same shape as init; nothing to extract

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-02T15:52:28+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the refactor was done in green: the FR_SKIP_MIGRATION test moved into trigger.skip_requested, which is_exempt now calls too, and the commit moved into fr/run/repin.py to keep run_cmd small

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-02T15:52:28+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

one pure function and one call at the existing failure report; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-02T15:52:28+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

docs, row moves and the change fragment; no production code

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-02T15:58:39+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · preflight reads only the base clone, so a branch-only older pin resolves the tag after the workspace exists (phase 2)

preflight reads only the base clone, so a branch-only older pin resolves the tag after the workspace exists

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-02T15:58:39+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · fr acceptance repin says 'already pins X or newer' when it skipped version-1 pipelines (phase 2)

fr acceptance repin says 'already pins X or newer' when it skipped version-1 pipelines

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-02T15:58:39+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · repin writes files sequentially, so a write failure part-way leaves partial moves with an uncaught OSError (phase 2)

repin writes files sequentially, so a write failure part-way leaves partial moves with an uncaught OSError

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-02T15:58:39+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · commit_records' result is ignored, so a refused repin commit leaves dirty pins for the run's commit to sweep up (phase 2)

commit_records' result is ignored, so a refused repin commit leaves dirty pins for the run's commit to sweep up

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-02T15:58:39+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · workflow_permission_hint matches 'refusing to allow' plus 'workflow' anywhere (phase 2)

workflow_permission_hint matches 'refusing to allow' plus 'workflow' anywhere

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-02T15:58:39+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 5 findings, all in scope, all fixed (phase 2)

Dispatched an independent read-only code reviewer over the phase-2 diff (R1, R5-R7, R11, R12). Each finding was verified against the code and fixed with a test. The reviewer also judged the run_cmd.py budget raise (+12 lines: the refusal helper, import and two call sites) acceptable.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-02T15:58:39+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: preflight reads only the base clone, so a branch-only older pin resolves the tag after the workspace exists (phase 2)

preflight(base_root, branch) also reads the run branch's committed scaffold paths (local ref, then origin) through git show into a scratch tree; test_preflight_reads_the_branch_tree_too.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-02T15:58:39+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: fr acceptance repin says 'already pins X or newer' when it skipped version-1 pipelines (phase 2)

The command lists each version-1 pipeline with `fr migrate artifacts --yes` and exits 1; test_repin_command_names_the_migration_for_an_unpinned_pipeline.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-02T15:58:39+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: repin writes files sequentially, so a write failure part-way leaves partial moves with an uncaught OSError (phase 2)

A failed write puts back every file already written and raises FrPinError, which both callers report as a refusal; test_a_failed_write_restores_the_files_already_written.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-02T15:58:39+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: commit_records' result is ignored, so a refused repin commit leaves dirty pins for the run's commit to sweep up (phase 2)

fr run start's apply now checks the outcome; on a refused commit it restores the paths and refuses. fr acceptance repin keeps writing without committing on the default branch, as documented, and commit_records reports the refusal there.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-02T15:58:39+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: workflow_permission_hint matches 'refusing to allow' plus 'workflow' anywhere (phase 2)

It now matches GitHub's phrase `refusing to allow … to create or update workflow`; an unrelated refusal on a branch named workflow gets no hint (test added).

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-02T17:12:42+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · repin.apply's rollback git checkout is unchecked, yet it reports the pipeline was put back

packages/fr/src/fr/run/repin.py (apply's refused-commit branch).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-02T17:12:42+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · pin.repin's rollback writes are unguarded, so an OSError masks the FrPinError and escapes as a traceback

packages/fr/src/fr/acceptance/pin.py (repin's write loop).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-02T17:12:42+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · no test for the refused repin commit in fr run start, where the files must be restored (R7)

packages/fr/src/fr/run/repin.py; tests/unit/test_run_start_repin.py.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-02T17:12:42+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · the R8 check-at-HEAD test covers only github-actions, not gitea or gitlab, nor the unpinned-and-shallow wording

tests/unit/test_consumer_pipeline_check.py.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-02T17:12:42+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy none; errors 2 and tests 2 in scope, all fixed

Three reviewers, one per lens, over the whole diff (merge-base 1868628e after merging main; the docs-accuracy reviewer was re-dispatched with the exact changed-file list). docs-accuracy (rule-required for the page globs) checked fr-acceptance.md, acceptance-matrix.md, cli.md, workflow-shapes.md and README against pin.py, check.py, run/repin.py, acceptance_cmd.py, run_cmd.py and git_policy/push.py, and found the shape file consistent: none. errors (spec-review: a network-dependent refusal at run start and in the migration) raised the two unchecked rollbacks. tests (spec-review: the check and the gate interact) raised the untested refused commit and the github-only check tests. All four fixed with tests in 1640e95cb.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-02T17:12:42+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: repin.apply's rollback git checkout is unchecked, yet it reports the pipeline was put back

apply checks the checkout's return code; on failure it names the paths still moved and git's stderr and says how to restore them (test_a_refused_commit_with_a_failed_restore_says_so).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-02T17:12:42+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: pin.repin's rollback writes are unguarded, so an OSError masks the FrPinError and escapes as a traceback

Each restore is guarded; restores that fail are named in the FrPinError, which keeps the original cause (test_a_failed_restore_names_the_files_left_moved).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-02T17:12:42+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: no test for the refused repin commit in fr run start, where the files must be restored (R7)

test_a_refused_repin_commit_restores_the_pipeline_and_refuses_start: a refused commit leaves the pipeline byte-identical and clean, makes no repin commit, and start exits 2.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-02T17:12:42+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: the R8 check-at-HEAD test covers only github-actions, not gitea or gitlab, nor the unpinned-and-shallow wording

Parametrized over the three CI types' committed fixtures, asserting both defects in one error, plus a case where one current and one stale pipeline flag only the stale one.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved-2 created=2026-12-02T18:52:10+00:00 phase=1 state=open resolves=p1-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1930 -->
### p1-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1930] · resolves p1-r7: UNPINNED_INSTALL refuses an install line with flags or a trailing command, which needs a manual edit (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1930.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved-2 created=2026-12-02T18:52:18+00:00 phase=1 state=open resolves=p1-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1931 -->
### p1-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1931] · resolves p1-r8: GitLab extends:/anchor inheritance of GIT_DEPTH is not followed (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1931.
