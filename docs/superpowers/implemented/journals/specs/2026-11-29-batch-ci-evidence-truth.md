<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-ci-evidence-truth

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T19:08:25+00:00 input=true -->
### operator-brief · discovery · Batch ci-evidence-truth brief (5 issues, one PR)

/fr-goal batch ci-evidence-truth — derio-net/super-fr, 5 issues delivered as ONE pull request.
Batch title: Run and acceptance evidence read the right commit: deliver waits on HEAD's CI,
acceptance check on a behind branch, review blocks off-phase.
- #1752 deliver's tests: ci judges a superseded run on an older commit as failing while HEAD's
  run is still going (run/ci_evidence.py _ci_sha). Seen live on #1749.
- #1773 acceptance check: on a branch behind main, rows folded from main are resolved against
  the branch's tree and fail; the PR run passes, so it blocks only the push check.
- #1692 a reviewer's fenced review-findings block is validated only for phase targets, so the
  skill's d-r<k> block is unchecked (run_cmd.py ~2689-2717).
- #1637 no cap on repeated exit-75 re-runs (fr pr / settle wait); spec section E chose unbounded.
- #1599 fr-goal has no honest round-2 trigger when a round-1 answer reopens the scope
  (record/model.py:353, run_cmd.py:6887); add an answer-reopened-scope trigger checked against
  the transcript; touches the record kind.
Delivery rules: branch feat/batch-ci-evidence-truth; draft PR as soon as the spec is committed,
with one `Closes derio-net/super-fr#<n>` line per member; no member issue as a phase
tracking_issue; the wave driver owns mergeability and CI (no fr pr settle loop); never add
approved-fr. Batches closeout-across-release and test-flakes may conflict; the one landing
second resolves the queue's hand-back.

<!-- fr:journal kind=decision scope=spec id=q1-superseded-run-fix created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q1-superseded-run-fix · decision · #1752: fix on the fr side only

Operator chose: in fr.run.ci_evidence, never walk past a same-tree commit whose CI is still running, and read a gate whose workflow run concluded cancelled as superseded. ci.yml unchanged. (R1-R4)

<!-- fr:journal kind=decision scope=spec id=q2-behind-branch-rows created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q2-behind-branch-rows · decision · #1773: skip merged-elsewhere rows with one warning

Operator chose: rows no working-tree fragment defines are left out of ref resolution on a branch behind the default ref, with one warning naming the count and the merge fix. (R5-R7)

<!-- fr:journal kind=decision scope=spec id=q3-review-block-scope created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q3-review-block-scope · decision · #1692: debug and spec reviews owe a checked review-findings block

Operator chose debug + spec-review (not the recommended debug only): fr-spec-reviewer also ends its return with a fenced block of s<k> ids, an agents kind change. (R8-R10)

<!-- fr:journal kind=decision scope=spec id=q4-settle-pending-cap created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q4-settle-pending-cap · decision · #1637: an enforced cap on fr pr settle exit-75 re-runs

Operator chose an enforced cap in fr (not the recommended prose cap): settle records the first exit-75 time per repo, PR and head in the host cache and exits 2 past the cap. The 45-minute bound is the spec author's call. (R11-R13)

<!-- fr:journal kind=decision scope=spec id=q5-reopened-scope-proof created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q5-reopened-scope-proof · decision · #1599: answer-reopened-scope needs a free-text round-1 answer

Operator chose: accepted only when a round-1 answer is not one of its question's offered labels, read from the transcript; the reason names that question; unreadable transcript -> claimed. (R14-R17)

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-11-29T19:08:25+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI tests, no walk, no post-merge gate

Operator chose: CI unit and integration tests prove every row (each row `none`), strategy none, no gate, no post-merge Test Plan rows.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-29T19:08:25+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · evidence verdicts hinge on edge cases (cancelled runs, behind branches, free-text answers): pin each with a test

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R5's per-row skip misses refs that main's amendments add to rows the branch does define

check: codebase
target: spec
evidence: acceptance/fold.py:370-377, 381-416, 419

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R2 marks a successful gate inside a cancelled run as superseded, which then reads as stranded

check: codebase
target: spec
evidence: run/ci_evidence.py:455-458, 559-573

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Widening findings_witness and review_findings_brief to every dispatched reviewer also catches lens-review

check: codebase
target: spec
evidence: defaults/workflows/fr-goal.yaml:236; run/evidence/target.py:130-131; commands/run_cmd.py:666-674

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Flat-step briefs never call review_findings_brief, so the spec and debug briefs would not get the rule

check: codebase
target: spec
evidence: run/brief.py:111-134, 775, 828-838

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The spec-target journal filter includes earlier reviews' s<k> findings

check: codebase
target: spec
evidence: run/evidence/target.py:170; run/evidence/review.py:278-282

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The settle cap is keyed on a PR number the verdict does not carry, and ignores the SettlePending exit 75

check: codebase
target: spec
evidence: settle/model.py:88-99; commands/pr_cmd.py:285, 291-297

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R12 lets the cap's own exit 2 clear the record, so the count starts again

check: codebase
target: spec
evidence: settle/instructions.py:17-23

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The record 12 -> 13 bump misses RECORD_SCHEMA_VERSION, the v12 guard and the refusal text

check: codebase
target: spec
evidence: record/model.py:69, 411-414; artifacts/record_lens.py:41-58; run/provenance.py:335-337

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · OpenCode multi-select answers are JSON text, so the free-text rule accepts them wrongly; the labels come from tool input

check: codebase
target: spec
evidence: run/observed.py:239-261; run/telemetry.py:725-787, 812-831

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · Design shape leaves out files the Design changes

check: codebase
target: spec
evidence: Design shape vs Design B, C, E

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-29T19:18:52+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · 'The existing tests: ci wait' is 15 minutes in code; the 45 minutes is the skill's bound

check: codebase
target: spec
evidence: run/ci_evidence.py:48; fr-goal SKILL.md:88

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-29T19:18:52+00:00 -->
### spec-review · review · independent spec review: 11 findings

fr-spec-reviewer checked the spec against decisions q1-q6 (all honoured), the codebase (file:line for every named file and helper) and itself. 11 findings, all in scope, all fixed in the spec.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T19:18:52+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · the settle cache (corrupt file, transient-forge exit 75) and the claimed fallbacks are failure paths that decide a verdict

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R5's per-row skip misses refs that main's amendments add to rows the branch does define

R5/R6 now decide per ref: only refs the working tree's own fold gives a row are resolved (held_refs over fold_texts); Design B test for an add-level amendment merged on main.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R2 marks a successful gate inside a cancelled run as superseded, which then reads as stranded

R2 and _superseded limited to a finished check whose own conclusion is not success; test for a green gate inside a cancelled run.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Widening findings_witness and review_findings_brief to every dispatched reviewer also catches lens-review

R8 and Design C exclude the feature target (lens review) in findings_witness and build_brief; lens-review-unchanged test added.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Flat-step briefs never call review_findings_brief, so the spec and debug briefs would not get the rule

Design C: build_brief spreads review_findings with evidence_target(step, None) when the step names a reviewer and the target is not the feature; brief key-set pin in test_run_cli.py updated.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The spec-target journal filter includes earlier reviews' s<k> findings

R9 and Design C: spec and debug targets count only findings created since the step opened; re-run test added.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The settle cap is keyed on a PR number the verdict does not carry, and ignores the SettlePending exit 75

R11/Design D key on repo+branch+head (no Verdict or --json change); the SettlePending path and refusals touch no record (R12).

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R12 lets the cap's own exit 2 clear the record, so the count starts again

R11/R12: only a verdict exiting 0 or 4 clears; the cap's exit 2 keeps the record, every later call exits 2; test added.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The record 12 -> 13 bump misses RECORD_SCHEMA_VERSION, the v12 guard and the refusal text

Design E names RECORD_SCHEMA_VERSION 12 -> 13, a guard_v12_record chained to guard_v11_record in a new record_reopened module, and the provenance fix text naming three triggers.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: OpenCode multi-select answers are JSON text, so the free-text rule accepts them wrongly; the labels come from tool input

Design E: labels read from the call input into RoundEvent and question_rounds (both readers); OpenCode's JSON list answer decoded as a selection; multi-select tests for both harnesses.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: Design shape leaves out files the Design changes

Design shape redrawn as three blocks including acceptance_cmd.py, observed.py, record/template.py, the new migration module and its import, and the agents-kind files and mirrors.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-29T19:18:52+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: 'The existing tests: ci wait' is 15 minutes in code; the 45 minutes is the skill's bound

Decisions-left section names the fr-goal skill's 45-minute resolve-loop bound as the source, distinct from NO_CI_WAIT_SECONDS.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T19:18:54+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  acceptance-check-behind-branch: none
  ci-evidence-superseded-run: none
  review-block-every-reviewer: none
  round-two-reopened-scope: none
  settle-pending-cap: none
row_kinds:
  acceptance-check-behind-branch: none
  ci-evidence-superseded-run: none
  review-block-every-reviewer: none
  round-two-reopened-scope: none
  settle-pending-cap: none
run_gate: none
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-batch-ci-evidence-truth-p2 created=2026-11-29T19:22:09+00:00 -->
### phase-split-2026-11-29-batch-ci-evidence-truth-p2 · decision · ask: #1692 (R8-R10), the review-evidence gate and the spec reviewer agent, reviewable on its own

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-batch-ci-evidence-truth-p3 created=2026-11-29T19:22:12+00:00 -->
### phase-split-2026-11-29-batch-ci-evidence-truth-p3 · decision · ask: #1637 and #1599 (R11-R17), the settle cap and the record-kind trigger, reviewable apart from phases 1-2

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-batch-ci-evidence-truth-p2 created=2026-11-29T19:22:15+00:00 -->
### tier-2026-11-29-batch-ci-evidence-truth-p2 · decision · hard: changes the review-findings evidence gate every review resolve relies on, plus an agents-kind move

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-batch-ci-evidence-truth-p3 created=2026-11-29T19:22:19+00:00 -->
### tier-2026-11-29-batch-ci-evidence-truth-p3 · decision · hard: a record-kind 12 -> 13 migration every run writes, and a verdict-deciding cap
