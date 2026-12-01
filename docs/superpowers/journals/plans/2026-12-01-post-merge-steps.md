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
