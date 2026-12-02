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
