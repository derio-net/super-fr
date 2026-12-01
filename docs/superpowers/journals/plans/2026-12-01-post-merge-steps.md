<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-post-merge-steps

<!-- fr:journal kind=discovery scope=plan id=p1-live-spec-history-page-ux created=2026-12-01T19:53:56+00:00 phase=1 -->
### p1-live-spec-history-page-ux · discovery · The live spec 2026-11-30-history-page-ux-design.md holds the #1831 `## Rollout` command the new check refuses (phase 1)

Running `post_merge_prose` over every spec in the tree finds the motivating case in the
still-live `docs/superpowers/specs/2026-11-30-history-page-ux-design.md` (its run has
delivered; the spec's Out of scope keeps its text). Archived specs and journals also
match (e.g. `## 4. Rollout` with `fr migrate artifacts --yes`), but nothing checks
them: the refusal fires only at brainstorm, spec-review and deliver of a run's own spec.
This run's own spec passes the check.

<!-- fr:journal kind=discovery scope=plan id=p1-forge-quiet-test-stub created=2026-12-01T19:53:56+00:00 phase=1 -->
### p1-forge-quiet-test-stub · discovery · test_forge_quiet_pr_body's fake state has no steps, so it now stubs deliver_prose_gate (phase 1)

`deliver_prose_gate` reads `run_spec(state)`, which needs `state.steps`. The quiet
minimal-body test calls `deliver_pr_gate` with a SimpleNamespace state that has none, and
stubs every gate it does not exercise; it now stubs this one too, the same way.

<!-- fr:journal kind=discovery scope=plan id=p1-unreadable-spec created=2026-12-01T19:53:56+00:00 phase=1 -->
### p1-unreadable-spec · discovery · spec_prose_refusal returns None for an unreadable or undecodable spec, as fr.shape.spec_shape_problem does (phase 1)

The fast tier caught `test_exit_label_sync_points.py::test_p2_r1_a_run_with_no_pr_says_nothing_even_for_an_undecodable_spec`:
reading an undecodable spec raised at spec-review. The prose check now leaves an
unreadable spec to the steps' other validators, like the design-shape check, and
`deliver_prose_gate` relies on that instead of its own `is_file()` test.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T19:53:56+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Two call sites: one widened condition in run_cmd (at its budget, 4111 lines) and one small deliver_prose_gate in deliver.py; nothing duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T19:53:56+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

handwritten_after_merge reuses _prose_lines for fences and the marker, and builds its allowed set from fr's heading constants (a new HEADING_TESTS replaces the retyped '## Tests' in the render); nothing left to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T19:53:56+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Prose and generated mirrors only; the regenerations are the scripts' output, not hand edits.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T19:57:01+00:00 phase=1 state=open review_scope=out -->
### p1-r1 · finding [open] (reviewer: out of scope) · docs/ops.md describes the driver's landed import (R8-R12) before phase 2 implements it (phase 1)

Reviewer: the docs/ops.md section describes R8-R12 (phase 2) before it exists; harmless if phase 2 lands in the same PR, wrong if phase 1 ships alone.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-01T19:57:01+00:00 phase=1 -->
### review-p1 · review · phase 1 review (independent reviewer): no defects; 1 finding (refuted) (phase 1)

Reviewer checked R1-R7 against the diff 7de4754a2^..e02b7ab25: prose.py section semantics, live specs (only the merged 2026-11-30-history-page-ux spec, the motivating case, is refused; this spec is not), run_cmd.py at its budget, deliver ordering, PR-body word list and allowed headings by constant, the agents kind 8->9 recipe and mirrors, harness-neutral wording. 133 targeted tests passed. Raised p1-r1.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T19:57:01+00:00 phase=1 state=refuted resolves=p1-r1 -->
### p1-r1-resolved · finding [refuted] · resolves p1-r1: docs/ops.md describes the driver's landed import (R8-R12) before phase 2 implements it (phase 1)

Phase 1 never ships alone: both phases are delivered in this one PR (batch post-merge-steps, PR #1889), and phase 2 implements exactly the import docs/ops.md describes. Phase 2's docs step re-checks that paragraph against the implemented behaviour.

<!-- fr:journal kind=discovery scope=plan id=p2-ops-md-matches created=2026-12-01T20:24:12+00:00 phase=2 -->
### p2-ops-md-matches · discovery · docs/ops.md's landed-import paragraph already matches what phase 2 implements (phase 2)

Checked p1-r1: the page says the driver reads the paths a landing changed under its export path and imports them into its state, which is what _import_landed does; left unedited (its covered paths did not change).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T20:24:12+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

landed_state_paths is one small pure function reusing state_sync's DURABLE_FILES/DURABLE_DIRS; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T20:24:12+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

_import_landed is one linear method with a single try/finally and one say helper; nothing duplicated.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-01T20:24:12+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

One mixin base change and one call line; nothing to clean.
