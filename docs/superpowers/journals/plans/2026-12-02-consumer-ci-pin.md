<!-- fr:journal-schema=4 -->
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
