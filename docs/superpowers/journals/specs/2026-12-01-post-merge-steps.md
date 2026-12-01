<!-- fr:journal-schema=4 -->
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
