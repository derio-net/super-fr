<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-post-merge-steps

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-01T15:21:20+00:00 input=true -->
### brief · discovery · Batch post-merge-steps: super-fr#1848 and super-fr#1849

Batch `post-merge-steps` (title: Post-merge steps are ops or done by the driver, never prose), delivered as one PR on feat/batch-post-merge-steps, closing derio-net/super-fr#1848 and #1849.

#1848 — fr-goal: a post-merge operator step may live only in ops.yaml, never in Rollout or PR-body prose. #1831's spec put `fr triage state import --from docs/triage --repo derio-net/super-fr --only history --only architecture --only authored-src` under `## Rollout` and its PR body repeated it under a hand-written `## After merge (operator)` heading; the PR merged without it. It recurs (#1831, #1784, #1696). fr already has the carrier: a plan's ops.yaml op with phase post-merge adds a devops gate. Nothing makes an author use it: the spec template's Rollout is free text and the reviewer does not flag commands; pr_body.py renders no after-merge section and deliver refuses only missing sections. Wanted: (1) a post-merge operator step lives only in ops.yaml or a manual-operation step block; (2) deliver refuses a live PR body carrying an after-merge/operator-action section fr did not render, and a spec whose Rollout (or any section) gives the operator a command after merge, naming ops.yaml and fr ops; (3) the PR body's after-merge section is rendered from the plan's post-merge ops; (4) the spec reviewer checks the same at spec-review; (5) fr-goal/fr-debugging prose says where such a step goes.

#1849 — triage: the driver imports landed docs/triage/<scope> paths into its state after a landing. A landing that changes `<export path>/<scope>/` needs `fr triage state import --only ...` on the driver's host (#1831). Wanted: after a landing (beside post_merge), when the landed diff touches `<export path>/<scope>/…` for a scope this driver drives, the driver imports exactly those paths (--only semantics: copied over a newer state file, removed when the repo lacks it) before its next export can refuse them, and reports what it imported. A path another scope exported (exported-by) is left alone. A step that needs a human stays an ops.yaml op.

<!-- fr:journal kind=decision scope=spec id=q1-spec-scope created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q1-spec-scope · decision · Spec check: commands in heading-named post-merge sections

Operator chose: a command (fenced line or command-like span, fr.ops.gap heuristic) inside any section whose heading names rollout / after merge / post-merge / deploy / operator steps is refused; ## Test Plan and ## Verification are exempt. Alternatives declined: phrase-triggered any-section search; banning ## Rollout outright.

<!-- fr:journal kind=decision scope=spec id=q2-no-escape created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q2-no-escape · decision · No escape line for the spec check

Operator chose: no escape — the step moves into ops.yaml or the command leaves that section; the refusal names ops.yaml and fr ops. Declined: a `rollout: none — <reason>` Verification line.

<!-- fr:journal kind=decision scope=spec id=q3-pr-body created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q3-pr-body · decision · PR body: headings and bold lead-ins naming an after-merge step are refused

Operator chose: any Markdown heading or a line starting with a bold label whose text names after merge / post-merge / operator action / rollout, other than fr's rendered headings, is refused at deliver. Declined: headings only.

<!-- fr:journal kind=decision scope=spec id=q4-landings created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q4-landings · decision · Driver imports after every landing but its own export PR

Operator chose: batch PRs, close-outs, archive, housekeeping and operator entries all trigger the import; the driver's own per-wave export PR is skipped because importing it back could overwrite state changed since the export. Declined: batch PRs only.

<!-- fr:journal kind=decision scope=spec id=q5-crash-backstop created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q5-crash-backstop · decision · A missed import is caught by the existing drift stop

Operator chose: import runs right after the landing inside the pass and is reported; if missed, the next export's drift stop refuses with a Need naming fr triage state import. No judgements schema change. Declined: a recorded owed-import event (schema 17).

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-12-01T15:21:20+00:00 decided_by=operator -->
### q6-verification · decision · Verified by CI tests; gate developer (holds nothing)

Operator chose: CI unit/integration tests prove both halves; the run's gate is developer, which holds nothing after merge. Declined: a candidate walk with per-row scenarios; a tester-gated post-merge row. (The run keeps the shape's default candidate strategy for its smoke walk; every row is `none`, verified by CI.)

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The spec fails its own R1 check: the H1 title and the ### A heading name post-merge, and their fences count as commands

Fix: only ## and deeper headings are sections, and only untagged or shell-tagged fences hold commands; heading A reworded.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · In a mixed landing, the base..main diff imports the export entry's paths, which R9 forbids

Fix: diff each remaining entry (entry.parent..entry.commit); export entries are told by Landing.ref.kind == export, stable across passes.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · _import_landed needs main, but QueuePorts.landed and _queue_landed do not carry it

Fix: the landed commit is the last landing's commit; no port change.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · A non-durable or absent path makes import_state(only=...) raise and the whole import is lost

Fix: landed_state_paths keeps only DURABLE_FILES / DURABLE_DIRS paths; a path absent from both the snapshot and the state is dropped before the call.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · run_cmd.py has 2 lines left under its module budget

Fix: spec_prose_refusal lives in fr/ops/prose.py; _refuse_spec_shape's one condition also asks it (plus one import line).

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Adding a mixin breaks the test pinning WaveDriver's seven bases, and AGENTS.md

Fix: QueueMixin inherits LandedImportMixin so WaveDriver's bases stay seven; the layering test's mixin list gains the new module.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R4's PR-body word list adds deploy/deployment beyond the operator's q3 list

Fix: R4 has its own list (after merge, post-merge, operator action, rollout and spellings), PR_BODY_STEP_WORDS.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Docs-currency pages for wave_driver*.py and the skills are missing from scope

Fix: §D names fr-wave-driver.md for the landed import and every other covering page fr docs check names (edit or reviewed stamp).

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-01T15:26:44+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The Design shape leaves out generated agent copies, mirrors, registry and the layering test

Fix: the shape now draws them.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-01T15:26:44+00:00 -->
### spec-review-1 · review · independent spec review (fr-spec-reviewer): 9 findings, all in scope

Reviewer verified the named code (gap.py:70,106; pr_body.py:88-98,140,169,535,1201,1594; deliver.py:248-393; run_cmd.py:1157-1192; queue_exec.py:581-591,1887-1893; state_sync.py:68-85,723-748; gitseam.py:813,1133,1278; test_triage_driver_layering.py) and raised s1-s9, each fixed in the spec.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-01T15:26:44+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · the driver import catches every failure as a warning; each must be visible and leave no partial state

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-01T15:26:44+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · R8-R11 rest on a fake checkout; check its diff/snapshot behaviour against gitseam and state_sync._select

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-01T15:26:44+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · one rule stated in the spec check, PR-body check and reviewer prose; word lists and allowed headings defined once

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The spec fails its own R1 check: the H1 title and the ### A heading name post-merge, and their fences count as commands

R1 and §A: title excluded, fence rule limited to untagged/shell fences, heading A reworded.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: In a mixed landing, the base..main diff imports the export entry's paths, which R9 forbids

R8, R9, §E step 2-3: per-entry diff; export told by ref.kind.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: _import_landed needs main, but QueuePorts.landed and _queue_landed do not carry it

§E: landed commit = last landing's commit; no port change.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: A non-durable or absent path makes import_state(only=...) raise and the whole import is lost

R8, §E steps 4 and 6: durable-only paths; absent-on-both dropped.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: run_cmd.py has 2 lines left under its module budget

§B: no new function in run_cmd.py; condition widened.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Adding a mixin breaks the test pinning WaveDriver's seven bases, and AGENTS.md

§E: QueueMixin(LandedImportMixin); layering test list updated.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R4's PR-body word list adds deploy/deployment beyond the operator's q3 list

R4 and §C: PR_BODY_STEP_WORDS per q3.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Docs-currency pages for wave_driver*.py and the skills are missing from scope

§D: docs pages named.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-01T15:26:44+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The Design shape leaves out generated agent copies, mirrors, registry and the layering test

Design shape redrawn.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T15:26:46+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  driver-imports-landed-state: none
  post-merge-step-guidance: none
  pr-body-after-merge-refused: none
  spec-post-merge-prose-refused: none
row_kinds:
  driver-imports-landed-state: none
  post-merge-step-guidance: none
  pr-body-after-merge-refused: none
  spec-post-merge-prose-refused: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-post-merge-steps-p2 created=2026-12-01T15:29:07+00:00 -->
### phase-split-2026-12-01-post-merge-steps-p2 · decision · ask: super-fr#1849 (the driver's landed import) is its own independently reviewable ask
