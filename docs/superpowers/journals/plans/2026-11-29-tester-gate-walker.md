<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-tester-gate-walker

<!-- fr:journal kind=decision scope=plan id=p1-ops-env-lint-in-self-review created=2026-11-29T21:47:38+00:00 phase=1 -->
### p1-ops-env-lint-in-self-review · decision · An op env the spec does not declare is refused by plan self-review, not fr.ops.lint (phase 1)

`fr.ops.lint` only judges print-only commands and never reads the spec, so the R2
check "an env the spec does not declare" lives beside the other spec-aware checks
in `fr.plan_review.checks._ops_env_issues`. The refusal of env on a pre-merge op is
in the op model's validator, as planned.

<!-- fr:journal kind=decision scope=plan id=p1-ops-env-hop-refuses-env-at-two created=2026-11-29T21:47:38+00:00 phase=1 -->
### p1-ops-env-hop-refuses-env-at-two · decision · The ops 2 -> 3 hop refuses a version-2 file carrying env, as the 1 -> 2 hop does for none (phase 1)

`fr.artifacts.ops_env` is stamp-only but refuses (byte-identical) a version-2
ops.yaml whose op carries `env:`, and `validate_ops` needs stamp 3 for `env:`: the
shape `fr.artifacts.ops_none` uses for `none:`. The spec 2 -> 3 hop
(`fr.artifacts.spec_instances`) is plainly stamp-only.

<!-- fr:journal kind=discovery scope=plan id=p1-step-gate-is-an-instance-string created=2026-11-29T21:47:38+00:00 phase=1 -->
### p1-step-gate-is-an-instance-string · discovery · Step.gate and effective_step_gate now carry instance strings (phase 1)

`fr.spec.Step.gate` is `str | None` (an instance, `tester@staging`), and
`fr.ops.testplan.steps_gated` matches the instance exactly, so a bare `tester`
selects only unscoped steps. `Exit.envs` carries the spec's declared environments;
`fr.ops.holds._gated_steps` runs `check_step_instances` and may raise
`TestPlanInstanceError` (a ValueError) to its callers (`fr gate pass`, the DevOps
stage), which do not yet catch it by name: later phases own that UX.
`fr.verification.exit.is_post_merge_gate` is the base-gate test for an instance;
`SpecVerification.envs` and `Section.envs` hold the declared order.

<!-- fr:journal kind=finding scope=plan id=p1-env-named-passed-is-ambiguous created=2026-11-29T21:47:38+00:00 phase=1 state=open review_scope=in -->
### p1-env-named-passed-is-ambiguous · finding [open] (reviewer: in scope) · An environment whose name ends in -passed makes its gate label ambiguous (phase 1)

`fr.labels._gate_instances` always strips a trailing `-passed`, so for an
environment named e.g. `x-passed` the label `gate:tester@x-passed` reads as
tester@x passed. R1's grammar (`[a-z][a-z0-9-]*`, at most 31) admits such a name.
Either `fr.gates.parse_envs` refuses a name ending in `-passed` (an amendment to R1)
or the ambiguity is accepted; not decided in phase 1.

<!-- fr:journal kind=finding scope=plan id=p1-brainstorming-skill-stamps-spec-two created=2026-11-29T21:47:38+00:00 phase=1 state=open review_scope=in -->
### p1-brainstorming-skill-stamps-spec-two · finding [open] (reviewer: in scope) · fr-brainstorming still tells authors to stamp a new spec fr_schema 2 (phase 1)

The spec kind is now at 3, but `plugins/super-fr/skills/fr-brainstorming/SKILL.md`
(pinned by `tests/unit/test_spec_requirements_prose.py`) says `fr_schema: 2`, so a
new spec is born stale and migrated by the next fr command. Moving it needs the
skill, its OpenCode and Hermes mirrors and the pin test changed together.

<!-- fr:journal kind=finding scope=plan id=p1-verification-set-refuses-instances created=2026-11-29T21:47:38+00:00 phase=1 state=open review_scope=in -->
### p1-verification-set-refuses-instances · finding [open] (reviewer: in scope) · fr verification set still refuses a gate instance (phase 1)

`fr.verification.spec_section.rewrite_section` checks `gate in GATE_NAMES`, so
`fr verification set --gate tester@staging` is refused although the parser now
accepts the line. Not among phase 1's tasks.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-29T21:47:38+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the section parser gained two small helpers (_envs, _gate_value) as it grew in the green step; nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-29T21:47:38+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

testplan.py was rewritten whole in the green step and spec.py's _step only gained one pointer; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-29T21:47:38+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

the promotion moved into one loader helper (plan_op_instances) in the green step; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-11-29T21:47:38+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

held_gates, passed_gates and pre_merge_held already share one scan (_gate_instances) written in the green step
