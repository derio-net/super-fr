<!-- fr:journal-schema=5 -->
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

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-11-29T23:49:51+00:00 phase=1 -->
### p1-review · review · Phase 1 review (gate instances, environments, artifact versions) (phase 1)

Independent reviewer over 6e5e021..a73d68449. The core matches the spec: GateInstance,
the instance order, the environments and instance gate lines, [gate@env] tags, probe
pointers, op env with per-environment promotion, and labels per instance. A spec with no
environments behaves as before. Targeted tests passed (137). Five in-scope findings,
p1-r1..p1-r5, all fixed. The three findings the implementer logged are fixed too.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-29T23:49:51+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · ops stub append_ops hard-codes schema_version 2, writing stale files and lowering a stamp-3 file with env to 2 (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-29T23:49:51+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · load_probes lets yaml.YAMLError escape, so a malformed probes.yaml crashes plan self-review (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-29T23:49:51+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · the -passed rule lived only in is_env; a [tester@x-passed] tag raised a bare ValueError and an op env x-passed passed (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-29T23:49:51+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · validate_spec accepted the instance grammar under fr_schema 2 (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-29T23:49:51+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · Probe.since and timeout used lax coercion in a closed-world model (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-env-named-passed-is-ambiguous-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-env-named-passed-is-ambiguous -->
### p1-env-named-passed-is-ambiguous-resolved · finding [fixed] · resolves p1-env-named-passed-is-ambiguous: An environment whose name ends in -passed makes its gate label ambiguous (phase 1)

fr.gates.is_env refuses an environment name ending in -passed; parse_envs and GateInstance.parse use it, and spec R1 states the rule (995133093, then p1-r3 for the other grammars).

<!-- fr:journal kind=finding scope=plan id=p1-brainstorming-skill-stamps-spec-two-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-brainstorming-skill-stamps-spec-two -->
### p1-brainstorming-skill-stamps-spec-two-resolved · finding [fixed] · resolves p1-brainstorming-skill-stamps-spec-two: fr-brainstorming still tells authors to stamp a new spec fr_schema 2 (phase 1)

fr-brainstorming says fr_schema 3, mirrors regenerated, and the pin test reads the spec kind's current_version so the next bump cannot leave it stale (995133093).

<!-- fr:journal kind=finding scope=plan id=p1-verification-set-refuses-instances-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-verification-set-refuses-instances -->
### p1-verification-set-refuses-instances-resolved · finding [fixed] · resolves p1-verification-set-refuses-instances: fr verification set still refuses a gate instance (phase 1)

rewrite_section accepts a post-merge gate instance whose environment the section declares and refuses an undeclared one (995133093, test_verification_set_writes_a_declared_instance_and_refuses_an_undeclared_one).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: ops stub append_ops hard-codes schema_version 2, writing stale files and lowering a stamp-3 file with env to 2 (phase 1)

append_ops stamps ARTIFACT_KINDS["ops"].current_version and never lowers a higher existing stamp; the help text no longer names 2; test_append_stamps_the_current_version_and_never_lowers_a_stamp.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: load_probes lets yaml.YAMLError escape, so a malformed probes.yaml crashes plan self-review (phase 1)

load_probes reads through fr.yamlio.StrictLoader and re-raises YAML, decode and OS errors as ValueError (a duplicate key too); test_load_probes_reports_bad_yaml_as_a_value_error.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: the -passed rule lived only in is_env; a [tester@x-passed] tag raised a bare ValueError and an op env x-passed passed (phase 1)

check_step_instances re-raises a tag's parse error as TestPlanInstanceError naming the step, and the op model validates env with is_env (ENV_RE stays lookaround-free because pydantic's pattern engine has no lookbehind); two tests in test_ops_testplan.py.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: validate_spec accepted the instance grammar under fr_schema 2 (phase 1)

validate_spec reports environments, an instance gate line or a [gate@env] tag under a stamp below 3 (spec_instances.instance_grammar_problems). The 2->3 hop stays stamp-only, since after it the body is a valid version-3 spec and refusing would only strand the file.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-29T23:49:51+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: Probe.since and timeout used lax coercion in a closed-world model (phase 1)

since is StrictBool and timeout StrictInt | StrictFloat; test_probe_fields_are_strict.

<!-- fr:journal kind=decision scope=plan id=p2-order-check-only-with-an-env created=2026-11-30T08:56:21+00:00 phase=2 -->
### p2-order-check-only-with-an-env · decision · The gate order is checked only when the labels or the instance name an environment (phase 2)

`fr.verification.labels.order_refusal` returns None when neither the PR's held labels nor the
instance being passed is scoped to an environment, so an unscoped `gate:tester` still passes
while `gate:devops` holds (R6a "checked as today"; `test_p4_r9_no_release_command_while_another_gate_still_holds`
and the driver's tester pass beside an unwalked devops row stay green). Once an env-scoped
instance is in play, R3's whole order applies, unscoped instances included. An env no
declared order holds, or an unknown order (envs None), refuses.

<!-- fr:journal kind=decision scope=plan id=p2-pass-gate-reads-labels-when-not-given created=2026-11-30T08:56:21+00:00 phase=2 -->
### p2-pass-gate-reads-labels-when-not-given · decision · pass_gate reads the PR's labels from the forge when the caller gives none (phase 2)

`pass_gate(..., labels=None, envs=None, run=None)` raises `GateOrderRefused` before any write.
`fr gate pass` passes the labels it already viewed; the wave driver passes none, so the check
reads the live labels (one `pr_view` per pass) rather than the facts' copy. The driver's envs
travel from `LedgerRead.envs` (None for NO_RUN) through `GateLedger.envs` to `Action.envs`;
a refused driver pass is reported as `PR #n: gate:<i> not passed: <reason>` and is no failure.

<!-- fr:journal kind=decision scope=plan id=p2-gate-pass-envs-from-default-ref created=2026-11-30T08:56:21+00:00 phase=2 -->
### p2-gate-pass-envs-from-default-ref · decision · fr gate pass reads the run's spec at the default ref with settings.load.read_at_default (phase 2)

`gate_cmd._run_envs` reads the run's spec (or its archive twin) through
`fr.settings.load.read_at_default` and parses its `## Verification` for `envs`. With an
env-scoped label it refuses (exit 2, naming the label) when no run resolves, the spec is not
on the default ref, or the section cannot be read (R6a). The walker named in a refusal is
`fr ops gate --run <id>` for devops and `fr tester gate --run <id>` for tester (the latter
lands in phase 4).

<!-- fr:journal kind=finding scope=plan id=p2-collect-misses-env-only-gate-labels created=2026-11-30T08:56:21+00:00 phase=2 state=open review_scope=in -->
### p2-collect-misses-env-only-gate-labels · finding [open] (reviewer: in scope) · triage collect finds gated PRs by exact label, so a PR labelled only gate:<g>@<env> is never collected (phase 2)

`fr.triage.collect._gated_prs` lists merged PRs per label in `GATE_LABELS`
(`gate:tester`, `gate:devops`), and the forge's by-label query matches names exactly. A PR
whose exit names only env-scoped instances (for example a run gated `tester@prod` alone)
carries no unscoped label, so the board's `gated_prs` and the loose-PR driver route never see
it. `held_gates` itself reads the instance once a PR is found
(`test_collect_keeps_a_merged_pr_an_env_instance_still_holds` covers that half). Fixing the
find needs the label names: either a forge read of the repo's labels (no such method in the
triage `Forge` protocol or `GhClient` yet) or the declared environments of the repo's runs.

<!-- fr:journal kind=finding scope=plan id=p2-unscoped-only-readers-left created=2026-11-30T08:56:21+00:00 phase=2 state=open review_scope=in -->
### p2-unscoped-only-readers-left · finding [open] (reviewer: in scope) · Three readers still name only the unscoped devops/tester gate (phase 2)

Not in phase 2's reader list and left as they were: `fr.ops.gap.ops_gap`
(`"devops" not in exit_gates`, and `command_steps` selects unscoped devops steps only),
`fr.plan_review.checks` (the rows-pointer lint iterates `("devops", "tester")` and promotes
plain `devops` for ops, so an env-scoped row or op is not linted), and `fr.ops.gate`
(stages 4-7 pass `"devops"`/`"tester"`; phase 3 owns the per-instance DevOps stage).
`fr.run.closeout.devops_gated` and `fr.verification.baseline.weakened` were fixed here.

<!-- fr:journal kind=finding scope=plan id=p2-docs-pages-stale created=2026-11-30T08:56:21+00:00 phase=2 state=open review_scope=in -->
### p2-docs-pages-stale · finding [open] (reviewer: in scope) · fr docs check reports the gate-ledger pages stale for this branch (phase 2)

`fr docs check` lists docs/explainers/fr-exit-gates.md, fr-devops-gate.md, fr-triage.md,
docs/gate-backfill.md, docs/ops.md, docs/verification-strategies.md and
docs/reference/{workflow-shapes,dispatch-lifecycle,cli}.md among others: phases 1-2 changed
paths they cover (gate instances, `--gate <instance>`, the order refusal). No page was
edited in this phase; phase 5's operator guide (R23) and the deliver docs gate owe them.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T08:56:21+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

held_gates and pre_merge_held already read instances (phase 1), so most kind readers needed no change; the one that compared names (lanes) now reads GateInstance.base directly, nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T08:56:21+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

each reader moved to fr.gates.is_instance / GateInstance.base in the green step itself, and verification.exit.is_post_merge_gate now delegates to is_instance; nothing duplicated remained

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-11-30T09:08:29+00:00 phase=2 -->
### p2-review · review · Phase 2 review (the gate ledger reads instances, the order check, fr gate pass --gate <instance>) (phase 2)

Independent reviewer over 5d35348..d5f0d951d. The order check sits in pass_gate before any
write, both routes take it, and an all-unscoped PR skips it as R6a asks. The ledger readers
read instances. Targeted tests passed (84). Five in-scope findings, p2-r1..p2-r5, all fixed.
The phase 2 executor died during its final fast-tier run after committing all its work; the
orchestrator resolved its record and ran the gate/ledger tests (1,299 passed) instead.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T09:08:29+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · pass_gate treated unread labels (pr_view labels None) as none, so the driver's order check failed open (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T09:08:29+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · the driver returned did=True on GateOrderRefused, so a refused pass counted as progress every pass (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T09:08:29+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · gate_actions planned passes alphabetically, not in R3 order, and the refusal named --run <id> without the run (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T09:08:29+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · the board lane was tester-first, so with scoped labels it showed a pass command pass_gate refuses (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-30T09:08:29+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · ops_promoted was one bool, so a rows-only devops@env with no op of its own never auto-passed (phase 2)

<!-- fr:journal kind=finding scope=plan id=p3-ops-gate-stages-unscoped created=2026-11-30T09:08:29+00:00 phase=3 state=open review_scope=in -->
### p3-ops-gate-stages-unscoped · finding [open] (reviewer: in scope) · fr.ops.gate stages 4-7 still pass the unscoped devops/tester instances only (carried from p2-unscoped-only-readers-left) (phase 3)

Phase 3's planned scope (the DevOps stage per instance) owns this. Its review must find the
stages walking every devops instance and handing off per tester instance.

<!-- fr:journal kind=finding scope=plan id=p5-docs-pages-stale created=2026-11-30T09:08:29+00:00 phase=5 state=open review_scope=in -->
### p5-docs-pages-stale · finding [open] (reviewer: in scope) · the gate-ledger pages are stale for this branch (carried from p2-docs-pages-stale) (phase 5)

`fr docs check` lists docs/explainers/fr-exit-gates.md, fr-devops-gate.md, fr-triage.md,
docs/gate-backfill.md, docs/ops.md, docs/verification-strategies.md and
docs/reference/{workflow-shapes,dispatch-lifecycle,cli}.md, among others. Phase 5 writes
the operator guide (R23); the pages must describe gate instances, `--gate <instance>`, the
order refusal and the walker before deliver, whose docs gate refuses otherwise.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: pass_gate treated unread labels (pr_view labels None) as none, so the driver's order check failed open (phase 2)

pass_gate raises GateOrderRefused before any write when pr_view returns labels None; test_pass_gate_refuses_when_the_labels_are_unread.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: the driver returned did=True on GateOrderRefused, so a refused pass counted as progress every pass (phase 2)

the driver's GateOrderRefused branch returns did=False and shows the refusal once per PR, instance and reason (self.warned).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: gate_actions planned passes alphabetically, not in R3 order, and the refusal named --run <id> without the run (phase 2)

gate_actions iterates fr.gates.ordered_instances(held, envs); the run id travels LedgerRead -> GateLedger -> Action -> pass_gate(run=); test_gate_actions_plan_in_r3_order_with_the_run_and_only_promoted_devops_skipped.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: the board lane was tester-first, so with scoped labels it showed a pass command pass_gate refuses (phase 2)

gated_pr_lane keeps tester-first for an all-unscoped PR and otherwise orders unscoped first, then per environment devops before tester; test_the_lane_leads_with_the_instance_the_order_lets_pass.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: ops_promoted was one bool, so a rows-only devops@env with no op of its own never auto-passed (phase 2)

Exit.promoted carries plan_op_instances through LedgerRead and GateLedger, and gate_actions skips only those instances (a ledger with the old bool and no set still skips every devops instance).

<!-- fr:journal kind=finding scope=plan id=p2-collect-misses-env-only-gate-labels-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-collect-misses-env-only-gate-labels -->
### p2-collect-misses-env-only-gate-labels-resolved · finding [fixed] · resolves p2-collect-misses-env-only-gate-labels: triage collect finds gated PRs by exact label, so a PR labelled only gate:<g>@<env> is never collected (phase 2)

triage collect reads the repo's gate:<g>@<env> label names (new GhClient.list_label_names, gh CLI and REST) beside the unscoped labels, so a PR held only by an env instance is found (46a7fc3da; test_collect_finds_a_pr_held_only_by_an_env_instance_label, test_rest_client_lists_label_names_by_prefix).

<!-- fr:journal kind=finding scope=plan id=p2-unscoped-only-readers-left-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=fixed resolves=p2-unscoped-only-readers-left -->
### p2-unscoped-only-readers-left-resolved · finding [fixed] · resolves p2-unscoped-only-readers-left: Three readers still name only the unscoped devops/tester gate (phase 2)

fr.ops.gap reads every devops instance (test_command_steps_read_every_devops_instance) and the plan self-review rows-pointer lint iterates every post-merge instance including the ones the ops promote. The third reader, fr.ops.gate's stages, is phase 3's planned scope and is carried as p3-ops-gate-stages-unscoped, which gates phase 3's review.

<!-- fr:journal kind=finding scope=plan id=p2-docs-pages-stale-resolved created=2026-11-30T09:08:29+00:00 phase=2 state=refuted resolves=p2-docs-pages-stale -->
### p2-docs-pages-stale-resolved · finding [refuted] · resolves p2-docs-pages-stale: fr docs check reports the gate-ledger pages stale for this branch (phase 2)

Not a phase 2 defect. The plan gives the operator guide and page updates to phase 5, and deliver's docs gate refuses while any page is stale. The work is carried as p5-docs-pages-stale against phase 5, so it gates that phase's review.

<!-- fr:journal kind=decision scope=plan id=p3-r8-applies-without-envs created=2026-11-30T09:33:59+00:00 phase=3 -->
### p3-r8-applies-without-envs · decision · Stage 8 archives only when no tester instance is held after the last devops instance, in a run with no environment too (phase 3)

R8 states the rule with no environment condition, and its reason (one housekeeping PR
that sees every outcome) holds for an unscoped run as well. So a no-env run whose
`gate:tester` is still held after stage 7 now pushes the ops branch at stage 8 and ends
with `next: fr tester gate --run <id>` (exit 0); the tester walker (phase 4) archives.
"A run with no environment walks exactly as today" is read as the stage order, the
labels and the per-stage output, which are unchanged (unscoped instances record in the
flat `stages` list, no `stages_by_instance` key). Tests and the fr-ops-gate-stage
scenario that expected the archive with gate:tester held now expect the hand-off.

<!-- fr:journal kind=decision scope=plan id=p3-walk-instances created=2026-11-30T09:33:59+00:00 phase=3 -->
### p3-walk-instances · decision · The walk is every instance the exit, the PR's gate labels or a Test Plan step names, plus the unscoped devops and tester when none of their kind is named (phase 3)

`fr.ops.gate.walk_instances` (R3 order via fr.gates.ordered_instances), read once stage 3
is done. Exit.gates holds no step-tag instances, so steps and labels are read too. A
plan's pre-merge op (no env) promotes the unscoped `devops` (R2a), so an env run with
pre-merge ops walks unscoped devops first; that instance owns the pre-merge ops.
"Held" for a tester instance is: not passed (label or this run's pass) and labelled or
still owing (Gate.tester_held).

<!-- fr:journal kind=decision scope=plan id=p3-per-instance-refresh-state created=2026-11-30T09:33:59+00:00 phase=3 -->
### p3-per-instance-refresh-state · decision · Reopened ops and forgotten stages are settled per gate instance (security review of the phase-3 commit) (phase 3)

The coordinator's review found a fail-open: `forgotten` and `reopened` were run-wide,
so walking devops@staging after a refresh cleared stage 6 from `forgotten` and every
reopened op, and devops@prod's stale `gate:devops@prod-passed` label then read passed.
Fix (commit "fix(ops): reopened ops and forgotten stages are settled per gate
instance"): a scoped instance's forgotten stages are `forgotten_scoped` (set by every
`forget`) less `remarked_by_instance[<instance>]` (added by its own `mark`); an older
host state file with only the flat `forgotten` list reads it for every instance. The
unscoped instance keeps the flat list exactly as before. Stage 4 clears only the
reopened ops of its own instance (`_instance_op_ids`; the unscoped instance clears
every reopened op no environment owns), and `_passed` still refuses the label while
any reopened op remains. Tests:
test_ops_gate_instances.py::test_a_refresh_that_reopens_both_instances_keeps_the_second_distrusting_its_label
and ::test_an_old_state_files_forgotten_stages_hold_for_every_instance.

<!-- fr:journal kind=finding scope=plan id=p3-ops-gate-stages-unscoped-resolved created=2026-11-30T09:33:59+00:00 phase=3 state=fixed resolves=p3-ops-gate-stages-unscoped -->
### p3-ops-gate-stages-unscoped-resolved · finding [fixed] · resolves p3-ops-gate-stages-unscoped: fr.ops.gate stages 4-7 still pass the unscoped devops/tester instances only (carried from p2-unscoped-only-readers-left) (phase 3)

fr.ops.gate.run now walks stages 4-6 once per devops instance and stage 7 once per
tester instance in R3 order (walk_instances/_units), recording them per instance in
HostGateState (stages_by_instance); stage 4 applies only the instance's ops, stage 5
its steps and rows, stage 6 passes `--gate <instance>` and reads
`gate:<instance>-passed`, stage 7 passes or hands off `gate:<instance>` naming
`fr tester gate --run <id>`; a held tester instance before the next devops instance
returns GateResult.handoff. Tests: tests/unit/test_ops_gate_instances.py
(test_stage_4_applies_only_the_instances_ops,
test_stops_after_a_devops_instance_when_a_tester_instance_is_next,
test_a_rerun_after_the_tester_pass_resumes_at_stage_4_of_the_next_instance,
test_stage_7_auto_passes_each_tester_instance_that_owns_nothing).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T09:33:59+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the per-instance walk went straight into run's unit list and the stages read gate.instance; the shared helpers (_owed_items, gated_steps, gate_items) already took instances from phases 1-2, so nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-30T09:33:59+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the hand-off is one helper (_handed_off) and stage 7's owed check one (_tester_owes) shared with Gate.tester_held; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-30T09:33:59+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

stage 8's push-only branch reuses Gate.finish's commit and leased publish, and the lease helpers are the only readers/writers of the pushed sha; nothing left to clean

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-11-30T09:53:06+00:00 phase=3 -->
### p3-review · review · Phase 3 review (the DevOps stage per instance, the hand-off, the shared evidence branch) (phase 3)

Independent reviewer over a1ed931..0f2b88bf0. Stages 4-6 run per devops instance and 7 per
tester instance in R3 order, the hand-off returns GateResult.handoff with exit 0, the queue
marker is written once, and both walkers push through the shared lease. The per-instance
refresh fix is fail-closed for new state files. Targeted tests passed (248). Four in-scope
findings, p3-r1..p3-r4, all fixed by the implementer and re-verified by the orchestrator
(ops-gate, closeout, devops and skill tests: 581 passed; ruff and mypy clean).

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-30T09:53:06+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · stage 8 recorded itself done when it only pushed, so a tester instance passed by hand was never archived and devops_brief claimed a housekeeping PR (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-30T09:53:06+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · spec R7 ("no environment walks exactly as today") contradicted the stage-8 hand-off for no-env runs (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-30T09:53:06+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · with an older host state file an unscoped mark(6) cleared the flat forgotten list scoped instances read, so a stale devops@<env>-passed label read passed (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-30T09:53:06+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · tester_held trusted a tester@<env>-passed label after a refresh forgot stage 7 and new tester work was owed (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-30T09:53:06+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: stage 8 recorded itself done when it only pushed, so a tester instance passed by hand was never archived and devops_brief claimed a housekeeping PR (phase 3)

stage 8's push-only branch writes an audit line but no longer records stage 8, so a rerun archives and opens the PR once nothing is held (the plan-dir check keeps it idempotent); devops_brief says finished only once stage 8 is recorded (74434b270, 5f398f648; test_a_hand_passed_tester_instance_is_archived_by_the_next_rerun).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-30T09:53:06+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: spec R7 ("no environment walks exactly as today") contradicted the stage-8 hand-off for no-env runs (phase 3)

spec R7 now states the exception ("except that stage 8 archives only once no instance is held, per R8"), and the Design section says the host state keeps stages 4-6 per scoped devops instance, stage 7 per scoped tester instance, and forgotten stages and reopened ops per instance (698f795fd).

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-30T09:53:06+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: with an older host state file an unscoped mark(6) cleared the flat forgotten list scoped instances read, so a stale devops@<env>-passed label read passed (phase 3)

HostGateState.mark and forget split an older file's flat forgotten list into forgotten_scoped before editing (_split_forgotten); the reviewer's repro is pinned in test_an_old_state_files_forgotten_stages_hold_for_every_instance (179d07ac4).

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-30T09:53:06+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: tester_held trusted a tester@<env>-passed label after a refresh forgot stage 7 and new tester work was owed (phase 3)

Gate.tester_held treats an instance as held while it owes items or its stage 7 is in its forgotten set, before reading the -passed label (5f398f648; test_a_passed_label_does_not_hide_owed_or_forgotten_tester_work).

<!-- fr:journal kind=decision scope=plan id=p4-tester-gate-subclasses-gate created=2026-11-30T10:09:14+00:00 phase=4 -->
### p4-tester-gate-subclasses-gate · decision · TesterGate is a kw_only subclass of fr.ops.gate.Gate, overriding tree, pinned_head and publish (phase 4) (phase 4)

The walker needs the DevOps stage's reads (default branch cross-check, the PR view,
tester_held, _owed_items, _head_exclusions, _ask_rows, _record_outcome), all of which
take a Gate. TesterGate overrides `tree()` (the evidence workspace), `pinned_head()`
(the merged PR's head the forge names, since there is no stage 1 in a tester-only run)
and `publish()` (the shared lease, R8a), so none of those helpers is copied. The
answers grammar is `fr/ops/answers.py`, one table; the DevOps stage offers only its
own keywords through `allowed`. `row_walk_argv`/`_ask_rows` gained a `by` argument so a
tester row walk's note names the Tester gate, not the DevOps stage.

<!-- fr:journal kind=decision scope=plan id=p4-evidence-branch-from-the-base-exit created=2026-11-30T10:09:14+00:00 phase=4 -->
### p4-evidence-branch-from-the-base-exit · decision · The evidence branch is chosen from the base checkout's exit (devops_gated), the instance from the PR's labels (phase 4) (phase 4)

The workspace has to be chosen before it can be read, so the evidence branch (R8) is
`chore/ops-<slug>` when `fr.run.closeout.devops_gated(root, run)` (the exit or a plan op
names a devops instance), else `chore/archive-<plan-slug>`. The next tester instance and
the "an earlier instance is held" refusal (R10) are read from the PR's labels with
R3's order, so those refusals change nothing and bring nothing up.

<!-- fr:journal kind=decision scope=plan id=p4-resume-after-a-pass created=2026-11-30T10:09:14+00:00 phase=4 -->
### p4-resume-after-a-pass · decision · The walker keeps passed and finished instances, so a rerun after a failed push publishes only (phase 4) (phase 4)

HostTesterState records `passed` right after `fr gate pass` and `finished` after the
push. An instance passed but not finished is picked first on the next run and goes
straight to the publish stage, because the PR no longer holds it by label and the
selection would otherwise refuse "holds no tester instance" with the evidence unpushed.

<!-- fr:journal kind=discovery scope=plan id=p4-probe-seam created=2026-11-30T10:09:14+00:00 phase=4 -->
### p4-probe-seam · discovery · Probes and the trust grant are a no-op seam in phase 4 (phase 4) (phase 4)

`TesterGate.probes_granted(steps)` returns False and `walk_steps` says which steps name
probes that do not run; `retry` re-asks with "no probe to run". Phase 5 replaces the
method and adds the snapshot/compare around `_walk_step`. HostTesterState already keeps
the step start time and the snapshot files (R17, R19).

<!-- fr:journal kind=finding scope=plan id=p4-evidence-workspace-not-refreshed created=2026-11-30T10:09:14+00:00 phase=4 state=open review_scope=in -->
### p4-evidence-workspace-not-refreshed · finding [open] (reviewer: in scope) · The walker does not bring the evidence workspace up to the default branch before recording (phase 4) (phase 4)

The DevOps stages 4-7 run fr.ops.refresh (merge the default branch, reopen ops that
changed) before they read; the tester walker reuses a workspace that is only as fresh as
the last walker left it. A freshly cut `chore/archive-<slug>` is current; a reused one
(the second tester instance, a rerun days later) can lag the default branch, which
matters only if a Test Plan step or row was added to the spec since. The check is cheap
to add (a rebase or merge of origin/<default> in `workspace()`), but the merge-conflict
handling belongs with the DevOps stage's refresh and was left out of this phase.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-11-30T10:09:14+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

a new module with one small class; nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-11-30T10:09:14+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

TesterGate is the DevOps stage's Gate with four overrides, so the stage-5 helpers (head exclusions, head walks, owed items, row asks) are shared, not copied; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t3 created=2026-11-30T10:09:14+00:00 phase=4 -->
### no-refactor-p4-t3 · discovery · no-refactor-because P4.T3 (phase 4)

the grammar table move (fr/ops/answers.py) was the green step itself; both walkers read it and nothing else was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t4 created=2026-11-30T10:09:14+00:00 phase=4 -->
### no-refactor-p4-t4 · discovery · no-refactor-because P4.T4 (phase 4)

the command reuses ops_gate_cmd's ports (HostCheckout, forge, prompt); only the wiring is new

<!-- fr:journal kind=review scope=plan id=p4-review created=2026-11-30T10:22:05+00:00 phase=4 -->
### p4-review · review · Phase 4 review (fr tester gate, its state, the shared answers, the close-out brief) (phase 4)

Independent reviewer over 986677f..73e1a7287. The walker previews without --yes, refuses outside a terminal, records only on the evidence branch with the shared lease, excludes the PR head's own outcomes, and the shared answer table leaves the DevOps stage unchanged. Ten in-scope findings, p4-r1..p4-r10, and the implementer's own workspace-refresh finding are fixed in a7915f6df; the orchestrator re-ran the tester, ops-gate, closeout and smoke tests (383 passed) with ruff and mypy clean.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · the merged-housekeeping-PR refusal tested p.get('merged'), a key no GhClient list_prs_by_head record carries, so it never fired (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · the devops case reused the ops workspace without stage 3, so it could record on and push an unrebased PR-head tree (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · host passed/finished never cleared, so an instance held again skipped its walk and pass and only published (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · the walker chose held instances by labels only, unlike Gate.tester_held, so it refused an ops-gate hand-off (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · TestPlanInstanceError and the exit readers' errors escaped _steps and preview as tracebacks (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · the preview judged outcomes with the PR head's own counted and from the base clone, and hid a passed-but-unpublished instance (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · the PR head sha was not fetched, so after the feature branch was deleted the walker refused with an opaque git error (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r8 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r8 · finding [open] (reviewer: in scope) · a wrong-typed known section in the tester state file was read as empty and overwritten (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r9 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r9 · finding [open] (reviewer: in scope) · the unreadable-state message named --reset-step, which refused on that file, and --reset-step wrote without --yes (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r10 created=2026-11-30T10:22:05+00:00 phase=4 state=open review_scope=in -->
### p4-r10 · finding [open] (reviewer: in scope) · missing tests: real forge merged shape, archive once across walkers, order refusal from pass, instance-rule error, pre-stage-3 reuse, reopened instance (phase 4)

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: the merged-housekeeping-PR refusal tested p.get('merged'), a key no GhClient list_prs_by_head record carries, so it never fired (phase 4)

the check reads merged, state == MERGED or mergedAt; test_refuses_when_the_evidence_branchs_pr_merged uses the real record shape and test_a_closed_unmerged_housekeeping_pr_is_not_a_merge pins the negative (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: the devops case reused the ops workspace without stage 3, so it could record on and push an unrebased PR-head tree (phase 4)

a devops workspace is refused unless the ops host state records stage 3, naming fr ops gate --run <id>; test_refuses_an_ops_workspace_the_devops_stage_has_not_rebased (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: host passed/finished never cleared, so an instance held again skipped its walk and pass and only published (phase 4)

pick_instance forgets passed/finished (HostTesterState.forget_instance) for an instance held again or lacking its -passed label; test_an_instance_held_again_is_walked_not_just_published, test_a_passed_record_without_the_label_is_forgotten (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: the walker chose held instances by labels only, unlike Gate.tester_held, so it refused an ops-gate hand-off (phase 4)

held_instances also counts a passed-labelled instance Gate.tester_held holds (owed or forgotten stage 7), for selection and remaining; test_a_passed_label_does_not_cover_a_step_added_since (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: TestPlanInstanceError and the exit readers' errors escaped _steps and preview as tracebacks (phase 4)

WALK_ERRORS adds TestPlanInstanceError, AcceptanceError, SectionError and SettingsError; run() exits 2 and preview raises StageFailed; test_a_step_breaking_the_instance_rule_is_a_refusal_not_a_traceback (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: the preview judged outcomes with the PR head's own counted and from the base clone, and hid a passed-but-unpublished instance (phase 4)

the preview judges head-free when the workspace exists, else says outcomes are not judged yet, and lists an unpublished pass; two preview tests (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: the PR head sha was not fetched, so after the feature branch was deleted the walker refused with an opaque git error (phase 4)

_ensure_head fetches the head sha, then refs/pull/<n>/head, and refuses with a fetch-it-by-hand remedy; test_a_head_missing_from_the_clone_is_fetched_then_refused_with_a_remedy (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r8-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r8 -->
### p4-r8-resolved · finding [fixed] · resolves p4-r8: a wrong-typed known section in the tester state file was read as empty and overwritten (phase 4)

_data() refuses a known key of the wrong type and never overwrites the file; test_a_wrong_typed_known_section_refuses_and_is_never_overwritten (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r9-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r9 -->
### p4-r9-resolved · finding [fixed] · resolves p4-r9: the unreadable-state message named --reset-step, which refused on that file, and --reset-step wrote without --yes (phase 4)

the message names only fix or remove <file>; --reset-step without --yes refuses with exit 2; test_reset_step_without_yes_changes_nothing and two unreadable-file tests (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-r10-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-r10 -->
### p4-r10-resolved · finding [fixed] · resolves p4-r10: missing tests: real forge merged shape, archive once across walkers, order refusal from pass, instance-rule error, pre-stage-3 reuse, reopened instance (phase 4)

each case has a test, including test_the_archive_runs_once_across_both_walkers and test_an_order_refusal_from_the_pass_surfaces_as_exit_2 (a7915f6df).

<!-- fr:journal kind=finding scope=plan id=p4-evidence-workspace-not-refreshed-resolved created=2026-11-30T10:22:05+00:00 phase=4 state=fixed resolves=p4-evidence-workspace-not-refreshed -->
### p4-evidence-workspace-not-refreshed-resolved · finding [fixed] · resolves p4-evidence-workspace-not-refreshed: The walker does not bring the evidence workspace up to the default branch before recording (phase 4) (phase 4)

a reused non-devops evidence workspace fetches the default branch and merges its tip unless already an ancestor, refusing exit 2 naming the paths on a conflict (the devops case requires stage 3, p4-r2); three tests in test_tester_gate.py (a7915f6df).

<!-- fr:journal kind=decision scope=plan id=p5-grant-rechecked-before-every-probe-run created=2026-11-30T10:53:27+00:00 phase=5 -->
### p5-grant-rechecked-before-every-probe-run · decision · The probe trust grant is re-checked against the workspace before every probe run, retries included (phase 5)

A review found a time-of-check/time-of-use gap: the grant was checked once per walk,
and snapshots, the run after `done` and each `retry` ran later with no new check, so a
workspace that moved in between (a refresh, a merge, an edit) could run probe code
nobody granted. `TesterGate.may_run_probes` now calls `fr.tester.trust.still_granted`
before every take_snapshots/run_probes call: no uncommitted path, and the same
fingerprint (probe texts, named files, committed code-tree digest) as the stored grant.
On a mismatch the grant is dropped for the rest of the walk, nothing runs, and the
operator is told to re-run to be asked again; it never prompts mid-step and never runs.
Pinned by `test_a_tree_that_changes_after_the_grant_runs_no_probe_on_retry`.

<!-- fr:journal kind=decision scope=plan id=p5-probe-grant-store-is-its-own created=2026-11-30T10:53:27+00:00 phase=5 -->
### p5-probe-grant-store-is-its-own · decision · The probe grant has its own store root and fingerprint keys, never fr.ops.trust's store (phase 5)

`fr/tester/trust.py` stores `{sha256, ops, granted, tree}` as fr.ops.trust does but under
`FR_TESTER_TRUST_DIR` (default `~/.local/state/fr/tester-trust`), keyed by repo and plan
slug, with keys `probe:<id>`, `file:<path>` and `code:tree`. An ops grant therefore
never loads as a probe grant and the reverse. No journal audit entry is written, since
the walker's workspace is the evidence branch.

<!-- fr:journal kind=discovery scope=plan id=p5-scenario-answers-and-order-refusal created=2026-11-30T10:53:27+00:00 phase=5 -->
### p5-scenario-answers-and-order-refusal · discovery · The tester-gate-walk scenario shows the order refusal only once the earlier evidence is closed (phase 5)

`fr gate pass` checks a run's recorded evidence before the gate order, so a pass of
tester@prod with step 4 unrecorded is refused for the evidence, not the order. The
scenario records step 4 by hand on the feature branch first, after tester@staging
passed, so the refusal that remains names devops@prod. Acceptance levels accept only
unit/api/int/ui, so the scenario sits under `int`.

<!-- fr:journal kind=discovery scope=plan id=p5-acceptance-check-stale-base created=2026-11-30T10:53:27+00:00 phase=5 -->
### p5-acceptance-check-stale-base · discovery · fr acceptance check fails on other features' rows because the branch base is behind origin/main (phase 5)

The check folds fragments over the fetched default ref. Rows of other features (the
epics-architect, queue-overlap-authority, release-app-hardening-2 and retire-plan-ops-tick
rows, and tests their refs name) landed on main after this branch's base, so their specs
and tests do not resolve in this tree. No tgw row is among the errors (only the
expected tgw-live-walk walk-owed warning). It clears once the branch merges main.

<!-- fr:journal kind=finding scope=plan id=p5-docs-pages-stale-resolved created=2026-11-30T10:53:27+00:00 phase=5 state=fixed resolves=p5-docs-pages-stale -->
### p5-docs-pages-stale-resolved · finding [fixed] · resolves p5-docs-pages-stale: the gate-ledger pages are stale for this branch (carried from p2-docs-pages-stale) (phase 5)

Edited to describe the change (gate instances, environments, tags, order refusal, per-instance DevOps stage and hand-off, fr tester gate): docs/tester-gate.md (new), docs/explainers/fr-devops-gate.md, fr-exit-gates.md, fr-triage.md, fr-wave-driver.md, fr-brainstorming-and-plan.md (spec fr_schema 3), docs/verification-strategies.md, docs/gate-backfill.md, docs/reference/workflow-shapes.md and docs/ops.md (sentence lengths only). Stamped still true with a note after reading the page against the code: docs/explainers/index.md, docs/reference/dispatch-lifecycle.md, docs/herdr-control-sessions.md. `fr docs check` is clean; the writing-standard check passes against the pinned blog-craft checkout.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-11-30T10:53:27+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

fr/tester/probes.py is a new module over fr.ops.probe and fr.ops.mask; nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-11-30T10:53:27+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

fr/tester/trust.py reuses fr.ops.trust's fingerprint helpers and store writer; only the store root and the probe fingerprint are new

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t3 created=2026-11-30T10:53:27+00:00 phase=5 -->
### no-refactor-p5-t3 · discovery · no-refactor-because P5.T3 (phase 5)

the scenario is a new file that reuses _common.sh and fr-ops-gate-stage.sh's driver shape; nothing to clean

<!-- fr:journal kind=review scope=plan id=p5-review created=2026-11-30T11:19:22+00:00 phase=5 -->
### p5-review · review · Phase 5 review (probes, the probe trust grant, the scenario, acceptance rows, docs) (phase 5)

Independent reviewer over 2bcc446..9d2f7b442. Every path that runs a probe or snapshot re-checks the grant (fail-closed on dirty paths, a moved tree, a changed set or unreadable git); a probe never decides the verdict; the scenario walks two environments through both walkers in R3 order; every acceptance ref resolves. Six in-scope findings fixed, two out-of-scope ones filed. While verifying, the orchestrator found test_ops_gate_pass's no-probe patch leaking into modules first imported under it (an xdist ordering hazard this branch's new tests exposed) and fixed it (54faf86e0); tester, ops-gate and ops-trust tests: 405 passed twice under -n 4; ruff, mypy and fr docs check clean.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · still_granted and the post-done and pre-snapshot re-checks had no direct tests; only the retry path was pinned (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · probe output was printed raw, so a probe could forge the evidence line with control sequences (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · snapshot stdout was captured and saved unbounded (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · tester-gate.md omitted the confirm-when-done prompt, the silent standing grant and the per-instance re-ask (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r5 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r5 · finding [open] (reviewer: in scope) · tgw-probe-trust and tgw-walker level refs missed the tests proving their clauses (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r6 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=in -->
### p5-r6 · finding [open] (reviewer: in scope) · an OSError while fingerprinting named files crashed the walk instead of declining (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r7 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=out -->
### p5-r7 · finding [open] (reviewer: out of scope) · fr.ops.trust.referenced_files silently drops a symlinked probe file whose target leaves the workspace (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r8 created=2026-11-30T11:19:22+00:00 phase=5 state=open review_scope=out -->
### p5-r8 · finding [open] (reviewer: out of scope) · plan_rel from the run cursor is not validated, so probes.yaml could be read from outside the workspace (phase 5)

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: still_granted and the post-done and pre-snapshot re-checks had no direct tests; only the retry path was pinned (phase 5)

test_tester_trust.py pins still_granted on a real repo (grant, no grant, uncommitted edit, untracked file, new commit, changed set, git unavailable); two gate tests pin the move during the step and before the first probe (da2866f45).

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: probe output was printed raw, so a probe could forge the evidence line with control sequences (phase 5)

fr.ops.mask.strip_control strips C0/C1 except tab and newline inside clip_output, for both walkers; invalid UTF-8 from a probe no longer crashes run_probe_full (errors=replace) (da2866f45; test_control_characters_never_reach_the_screen, test_a_probe_printing_invalid_utf8_does_not_crash_the_walk).

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: snapshot stdout was captured and saved unbounded (phase 5)

a snapshot over SNAPSHOT_MAX (4 MiB) is not saved and its compare reads does not confirm: snapshot too large (da2866f45; test_an_oversized_snapshot_is_not_saved_and_compare_does_not_confirm).

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: tester-gate.md omitted the confirm-when-done prompt, the silent standing grant and the per-instance re-ask (phase 5)

docs/tester-gate.md has one sentence for each; the writing-standard check passes (da2866f45).

<!-- fr:journal kind=finding scope=plan id=p5-r5-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r5 -->
### p5-r5-resolved · finding [fixed] · resolves p5-r5: tgw-probe-trust and tgw-walker level refs missed the tests proving their clauses (phase 5)

the refs were added through fr acceptance set-status, with a strengthened test_no_probe_runs_before_a_grant that asserts no probe runs (6a057b989, 8cdf49b3f).

<!-- fr:journal kind=finding scope=plan id=p5-r6-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=fixed resolves=p5-r6 -->
### p5-r6-resolved · finding [fixed] · resolves p5-r6: an OSError while fingerprinting named files crashed the walk instead of declining (phase 5)

ensure_grant says probes do not run: <file> unreadable and still_granted returns False (da2866f45; test_read_failure_of_a_named_file_says_so_and_runs_nothing).

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=open resolves=p5-r7 out_of_scope=true -->
### p5-r7-resolved · finding [out-of-scope] · resolves p5-r7: fr.ops.trust.referenced_files silently drops a symlinked probe file whose target leaves the workspace (phase 5)

pre-existing in fr.ops.trust, shared with the ops stage since spec 2026-10-22-fr-ops; this change reuses it unchanged. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved created=2026-11-30T11:19:22+00:00 phase=5 state=open resolves=p5-r8 out_of_scope=true -->
### p5-r8-resolved · finding [out-of-scope] · resolves p5-r8: plan_rel from the run cursor is not validated, so probes.yaml could be read from outside the workspace (phase 5)

the ops gate has read plan_rel from the cursor this way since the DevOps stage landed; the tester walker reuses that input and still fingerprints and shows the probe texts, so trust is not bypassed. Filed as a follow-up at deliver.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-11-30T12:16:02+00:00 -->
### lens-review · review · Lens review: docs-accuracy, errors, security, simplicity over the whole diff

Four lens reviewers, one per lens, over 26cb07f6..HEAD with the shape file. 23 in-scope findings: 22 fixed by one fixer in 13 commits (2f499ea40..b82085df2) and one by the orchestrator (5bcde9ae5); none refuted. Three out-of-scope findings are filed as follow-ups at deliver. Checks on the final tree: 2,500 targeted unit tests and 3 scenarios passed; ruff, mypy, fr docs check and fr validate artifacts clean.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · the probe trust prompt and step text printed PR-authored commands raw, so terminal escapes could show a harmless command while bash ran another

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-11-30T12:16:02+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · the wave driver auto-passes a tester instance on rows walked at the default tip, counting walks the merged PR head carried and ignoring the instance's Test Plan steps

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-11-30T12:16:02+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · fr ops trust's describe prints op commands and probes without stripping control characters

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · the tester walker read an unread PR label set as none, forgetting host state and letting _publish archive while instances were held

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · forge errors escaped fr tester gate's run() and preview() as tracebacks

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · tester_cmd called devops_gated unguarded, so SettingsError or OpsLoadError crashed it

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · an unreadable ops carrier promoted only the unscoped devops, so the driver could pass devops@<env> on walked rows with its ops unread

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · a held fr archive in the tester walker still exited 0, marked the instance finished and opened a PR claiming the archive

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · _ensure_head dropped each fetch's error from its refusal

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · a failed snapshot hid its output and was silently re-taken on a later walk

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · still_granted reported every cause as 'workspace or probe set changed'

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · the ops gate preview swallowed a walk_instances failure and showed the default walk

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-11-30T12:16:02+00:00 state=open review_scope=out -->
### l-errors-r10 · finding [open] (reviewer: out of scope) · a malformed gate:<x>@<Env> label is silently not a gate label

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · instance gate/env parsed by hand about ten times; GateInstance.base aliased .gate

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · archive and housekeeping-PR opening written twice

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · one-line lease wrappers and a copied TesterGate.publish

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · TesterGate.instance_walked repeated Gate.instance

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · handoff_command rebuilt walker_command

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · the PR label read was open-coded in five places

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · ops/gate.py run() could not be read in one pass

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · three keys plus an in-place copy for the forgotten stages

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · stage_7's pass note was two near-identical strings

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md said an env-instance PR sits in the lane of its first instance in the pass order

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · tester-gate.md's exit table overstated exit 2 and understated exit 1

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · tester-gate.md's walkthrough left out stage 7 before the hand-off

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-11-30T12:16:02+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · the shape file's sequence diagram called fr ops gate without --yes

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: the probe trust prompt and step text printed PR-authored commands raw, so terminal escapes could show a harmless command while bash ran another

a Probe validator refuses C0/C1 and bidi override/isolate characters in run/snapshot/compare (tab and newline allowed); strip_control also strips bidi and both describe() and the step line print through it (d219b38d1; parametrized load-refusal, forged-describe and stripped-step tests).

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-11-30T12:16:02+00:00 state=open resolves=l-security-r2 out_of_scope=true -->
### l-security-r2-resolved · finding [out-of-scope] · resolves l-security-r2: the wave driver auto-passes a tester instance on rows walked at the default tip, counting walks the merged PR head carried and ignoring the instance's Test Plan steps

the rows-walked auto-pass and its default-tip read predate this change (spec 2026-11-28-tester-gate-auto-pass); this change only lets it name an environment instance. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-11-30T12:16:02+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: fr ops trust's describe prints op commands and probes without stripping control characters

pre-existing in fr.ops.trust (spec 2026-10-22-fr-ops); not touched by this change. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: the tester walker read an unread PR label set as none, forgetting host state and letting _publish archive while instances were held

Gate.labels(fresh) raises StageFailed code 2 for an unread set, used by every label read of both walkers; _publish reads the held set before it commits (3b2d8c45a; host state byte-identical, no archive/PR/push/finish on None at publish).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: forge errors escaped fr tester gate's run() and preview() as tracebacks

FORGE_ERRORS become exit 2 'the forge refused: …' in run() and preview() (777d1dbd3; pr_view and list_prs_by_head tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: tester_cmd called devops_gated unguarded, so SettingsError or OpsLoadError crashed it

EXIT_ERRORS around devops_gated give exit 2 'the run's exit cannot be read' (777d1dbd3; SettingsError and OpsLoadError tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: an unreadable ops carrier promoted only the unscoped devops, so the driver could pass devops@<env> on walked rows with its ops unread

plan_op_promotion returns (instances, unknown) and promotion_unknown travels Exit -> LedgerRead -> GateLedger, so gate_actions skips every devops instance (8adea60e3; gate_actions and run_exit tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: a held fr archive in the tester walker still exited 0, marked the instance finished and opened a PR claiming the archive

one archive_and_publish helper for both walkers; on a hold the tester walker pushes its evidence, opens no PR, leaves the instance unfinished and exits 1 naming the rerun, and the DevOps PR body says the archive is held (3faeed8d4, b82085df2; held-then-rerun, stage-8 body and nothing-to-archive tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: _ensure_head dropped each fetch's error from its refusal

the refusal names each fetch's error (777d1dbd3; the existing test asserts both).

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: a failed snapshot hid its output and was silently re-taken on a later walk

a failed snapshot shows its masked, clipped stderr; .failed and .toolarge markers stop a re-take until --reset-step (a1c156155; failed and oversized snapshot tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: still_granted reported every cause as 'workspace or probe set changed'

grant_problem returns the reason (uncommitted paths, git unreadable, no grant, unreadable grant file, tree moved, set changed) and read_grant names a corrupt file (a1c156155; per-cause and corrupt-file tests).

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: the ops gate preview swallowed a walk_instances failure and showed the default walk

the preview adds 'gate instances unreadable: <why>; --yes refuses' (6bdfce115; tested).

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-11-30T12:16:02+00:00 state=open resolves=l-errors-r10 out_of_scope=true -->
### l-errors-r10-resolved · finding [out-of-scope] · resolves l-errors-r10: a malformed gate:<x>@<Env> label is silently not a gate label

any non-exact gate label was ignored the same way before this change (fr.labels); filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: instance gate/env parsed by hand about ten times; GateInstance.base aliased .gate

gate_of/env_of in fr.gates at every site, .base removed (2f499ea40).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: archive and housekeeping-PR opening written twice

one archive_and_publish helper in fr.ops.gate used by both walkers (3faeed8d4).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: one-line lease wrappers and a copied TesterGate.publish

Gate.branch plus one Gate.publish; the wrappers and the override are gone (7a08deaf1).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: TesterGate.instance_walked repeated Gate.instance

deleted (7a08deaf1).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: handoff_command rebuilt walker_command

uses walker_command (7a08deaf1).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: the PR label read was open-coded in five places

Gate.labels is the one read; _envs catches EXIT_ERRORS (3b2d8c45a).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: ops/gate.py run() could not be read in one pass

run() is _run_units for stages 1-3, walk_instances, then _run_units for the walk; a restart re-enters from the top with the cap, the stage-2 wait and the hand-off kept (2f9d7d3d7).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: three keys plus an in-place copy for the forgotten stages

forgotten_by_instance with a '*' default; an older flat or forgotten_scoped file reads as forgotten for every instance and a wrong-shaped record forgets every stage (58d7ca747; new fail-closed test, the per-instance refresh tests green).

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: stage_7's pass note was two near-identical strings

one f-string (7a08deaf1).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md said an env-instance PR sits in the lane of its first instance in the pass order

the page says unscoped first, environments by name, devops before tester within one (3364ec275).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: tester-gate.md's exit table overstated exit 2 and understated exit 1

2 is a refusal after which earlier records stay; 1 also covers a declined pass, a held archive and the failed commands (3364ec275).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: tester-gate.md's walkthrough left out stage 7 before the hand-off

the example says stage 7 runs for each tester instance before the hand-off (3364ec275).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-11-30T12:16:02+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: the shape file's sequence diagram called fr ops gate without --yes

both fr ops gate calls carry --yes (5bcde9ae5).

<!-- fr:journal kind=finding scope=plan id=p5-r7-resolved-2 created=2026-11-30T12:27:16+00:00 phase=5 state=open resolves=p5-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1828 -->
### p5-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1828] · resolves p5-r7: fr.ops.trust.referenced_files silently drops a symlinked probe file whose target leaves the workspace (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1828.

<!-- fr:journal kind=finding scope=plan id=p5-r8-resolved-2 created=2026-11-30T12:27:24+00:00 phase=5 state=open resolves=p5-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1829 -->
### p5-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1829] · resolves p5-r8: plan_rel from the run cursor is not validated, so probes.yaml could be read from outside the workspace (phase 5)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1829.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved-2 created=2026-11-30T12:27:32+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1830 -->
### l-security-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1830] · resolves l-security-r2: the wave driver auto-passes a tester instance on rows walked at the default tip, counting walks the merged PR head carried and ignoring the instance's Test Plan steps

Filed at deliver as https://github.com/derio-net/super-fr/issues/1830.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-11-30T12:27:40+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1832 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1832] · resolves l-security-r3: fr ops trust's describe prints op commands and probes without stripping control characters

Filed at deliver as https://github.com/derio-net/super-fr/issues/1832.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved-2 created=2026-11-30T12:27:50+00:00 state=open resolves=l-errors-r10 tracked_by=https://github.com/derio-net/super-fr/issues/1833 -->
### l-errors-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1833] · resolves l-errors-r10: a malformed gate:<x>@<Env> label is silently not a gate label

Filed at deliver as https://github.com/derio-net/super-fr/issues/1833.
