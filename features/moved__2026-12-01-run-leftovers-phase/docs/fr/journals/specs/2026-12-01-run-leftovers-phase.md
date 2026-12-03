<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-run-leftovers-phase

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-01T20:38:58+00:00 input=true -->
### brief · discovery · Operator brief: /fr-goal for derio-net/super-fr#1893

Goal as typed: Implement derio-net/super-fr#1893: stop a run's own leftovers from becoming follow-up issues. Two parts. (1) A structural gate: a finding the reviewer tagged in scope, and a run's own follow-up/discovery about its own change, cannot end as out-of-scope or be filed at archive without answered_by: operator; enforce it at journal-check and deliver, not in prose. (2) A generated leftovers phase: before lens-review, fr writes the run's open in-scope findings and self-follow-ups into one extra plan phase and inserts an implement-phase + review-phase pair for it (reuse the reshape machinery, the phase executor and the reviewer unchanged); bounded at one (its own review cannot spawn another); over the run's proportionality budget, the run asks the operator once (grow, or hand it to a follow-up batch) instead of filing silently. Reviewers stay read-only. Start from packages/fr/src/fr/archive_followups.py, packages/fr/src/fr/journal/model.py, fr-goal SKILL.md section 6, fr/run and the fr-goal workflow manifest. A workflow-shape change needs its artifact migration (run kind). A separate origins classification of issues filed since 2026-11-14 is running elsewhere; its numbers will be added to the issue as a comment, so do not re-derive them. Do not merge and never add approved-fr.

Issue #1893 "Leftovers become follow-ups: gate in-scope filing and fix them in a generated leftovers phase": fr-goal's rule (§6) is already right (in scope = wrong, incomplete or worse than needed, fixed; out of scope = true but not caused by this change, filed), yet a run's own leftovers routinely become backlog. Origins 2026-09-22 → 2026-11-14, 306 pipeline-found issues: leftover 116 (median lag 0 d), new-feature defect 69 (0 d), latent 78 (18.5 d), gap 29 (0 d), regression 4 (0 d). Leftovers leak through archive_followups (files every open/out-of-scope finding) three ways: reclassification of a reviewer's in tag, the run's own follow-up notes (e.g. followup-stealth-devcontainer → #1887), never-resolved findings. Proposal: (1) gate — in-scope and self follow-ups cannot end out-of-scope/filed without answered_by: operator, enforced at journal-check and deliver; (2) a generated leftovers phase before lens-review, implement-phase + review-phase, executor and reviewer unchanged, bounded at one, over the proportionality budget ask the operator once (grow or hand to a follow-up batch); (3) reviewers stay read-only. Acceptance: no delivery with an in-scope finding filed/reclassified unless the operator answered; a run with in-scope open ends gets one generated leftovers phase and delivers with none filed; the origins share of same-day leftover/new-feature issues drops after it ships.

<!-- fr:journal kind=decision scope=spec id=q1-phase-home created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q1-phase-home · decision · Leftovers phase is appended to the plan inside the implement group (no manifest step)

Round 1 q1, operator chose the recommended option: when the implement group has nothing pending, fr appends one phase file; the group dispatches it. No workflow-shape change, so no run-kind migration.

<!-- fr:journal kind=decision scope=spec id=q2-self-followup created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q2-self-followup · decision · Run-authored = finding id outside every reviewer grammar

Round 1 q2, recommended: only a dispatched reviewer's out tag (p<N>-r<k>, l-<lens>-r<k>, s<k>) is independent; any other finding the run authored is treated as in scope.

<!-- fr:journal kind=decision scope=spec id=q3-budget created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q3-budget · decision · Ask only when the diff is already above 2x the summed estimate

Round 1 q3, recommended: reuse fr plan proportionality's size check; unreadable size asks (fail toward the operator).

<!-- fr:journal kind=decision scope=spec id=q4-handoff created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q4-handoff · decision · Hand-off files ONE grouped follow-up issue

Round 1 q4, recommended: each carried finding deferred to that issue with answered_by operator.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q5-verification · decision · Strategy candidate with a scenario; no post-merge gate

Round 1 q5, recommended.

<!-- fr:journal kind=decision scope=spec id=q6-origins-kpi created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q6-origins-kpi · decision · The origins share is a goal, not a row

Round 1 q6, recommended: measured later by fr-origins; no row, no Test Plan line.

<!-- fr:journal kind=decision scope=spec id=q7-inflight created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### q7-inflight · decision · The gate applies to every run from this fr on

Round 1 q7, recommended: in-flight runs get the phase if their group is open, else are refused until fixed or answered.

<!-- fr:journal kind=decision scope=spec id=r2q1-ask-record created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### r2q1-ask-record · decision · The grow/hand-off ask reuses the git-policy request-id pattern

Round 2 q1: operator chose option 1, noting it means fr-goal is no longer fire-and-forget. Recorded in the spec: the ask fires only above budget, so a run inside its estimate stays unattended.

<!-- fr:journal kind=decision scope=spec id=r2q2-lens-leftovers created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### r2q2-lens-leftovers · decision · Lens leftovers return the run for a second (lens) leftovers phase, then deliver gates

Round 2 q2, operator's free-text answer: lenses find many leftovers; they should reject and give the run back for a second leftovers phase; when it comes back and lenses still find leftovers, gate at deliver. Spec R10: one bounded rewind to implement, journal-check and lens-review re-run.

<!-- fr:journal kind=decision scope=spec id=r2q3-debugging created=2026-12-01T20:38:58+00:00 decided_by=operator -->
### r2q3-debugging · decision · fr-debugging gets the deliver gate, no phase

Round 2 q3, recommended.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-01T20:38:58+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · Gates whose whole point is refusing; every refusal and every bypass needs a pinned test

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-12-01T20:38:58+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: design-risk. Round 1 chose where the leftovers phase lives and how it is triggered; checking those answers against the code (non-interactive advance, lens-review after the phase, fr-debugging's shape) left three decisions only the operator could make.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · implement group usually completes in _resolve_member, which the spec never hooks

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R1 grammars omit fr-debugging's d-r<k>

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · rewind before the open-finding refusal skips lens checks and leaves the dispatch open

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · second lens review ids restart at r1 and collide

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R9 needs the findings gate and adopt to read the marker and the spec journal

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · existing unaccounted gate tells the run to journal-file a leftover

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R2's verification already exists; window misstated

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · self-minted p<N>-r<k> ids evade R1

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R5 at archive strands leftovers of merged runs

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · budget base stated two ways; _size has no number; R8 silent on files/estimate

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · two-answer ask does not fit the binary pattern; lens re-entry

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · rewind hard-codes step ids; shifts cost windows

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-01T20:46:47+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Design shape omits modules and draws no-op edits

Raised by the independent spec reviewer; see its review entry spec-review.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-01T20:46:47+00:00 -->
### spec-review · review · independent spec review: 13 findings, all in scope, all fixed in the spec

Reviewer verified every cited file:line (run_cmd._advance_group/_resolve_member, steps.group_phases/complete_step, journal fold, operator verify, review_return grammars, lenses review, archive_followups, journal file, proportionality _size, git_policy ask, deliver leftovers gate, record apply, liveness.position) and confirmed no artifact kind changes shape. Findings s1-s13 fixed in the spec; two pending rows re-pointed to R1a and R10a.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-01T20:46:47+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · fail-closed paths: unreadable size/estimate/transcript, ask re-entry, the return and its restore on refusal

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-01T20:46:47+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · a cursor return plus a generated phase plus an ask is a lot of mechanism; each piece must be the smallest that meets R6-R13

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: implement group usually completes in _resolve_member, which the spec never hooks

R6 now names every group-completion path (_advance_group, _resolve_member, whole-group resolve) and says the ask refuses the resolve, restoring every byte.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R1 grammars omit fr-debugging's d-r<k>

R1 lists all four existing patterns (FINDING_ID_RE, DEBUG_FINDING_ID_RE, SPEC_FINDING_ID_RE, LENS_FINDING_ID_RE), imported, never re-spelled.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: rewind before the open-finding refusal skips lens checks and leaves the dispatch open

R10 orders it: every evidence check, close the dispatch, then collect/generate/return; it states what happens to the step's state, attempts, evidence and records file.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: second lens review ids restart at r1 and collide

New R10a: the lens return rule numbers after the highest l-<lens>-r<k> in the plan journal; R14 carves it out.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R9 needs the findings gate and adopt to read the marker and the spec journal

R9 says the gate reads the marker's qualified ids across both journals, prints each resolve with its own scope/slug, adopt counts the same, and the reviewer-return check is unchanged.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: existing unaccounted gate tells the run to journal-file a leftover

R4 makes unaccounted() and the PR body's out-of-scope section skip leftovers; record/pr_body.py added to the shape.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R2's verification already exists; window misstated

R2 restated as existing behaviour pinned by tests, with the real window (last out-of-scope record, else the finding); no-op shape rows dropped.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: self-minted p<N>-r<k> ids evade R1

New R1a: where the return is readable, a step's resolve refuses a journaled id in its grammar that no observed block names; unobserved stays advisory.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R5 at archive strands leftovers of merged runs

R5: journal file refuses; archive still files a leftover, marked as an unauthorized leftover, since nothing can be fixed after merge; In-flight paragraph says so.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: budget base stated two ways; _size has no number; R8 silent on files/estimate

R11: remote-tracking default ref, one shared numeric size function; R8: files = union of earlier agentic phases', estimate_lines 0.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: two-answer ask does not fit the binary pattern; lens re-entry

R12: new request kind `leftovers`, the choice is the decision title, the answer must equal `<title> <id>`, the ask refuses the command that reached it and re-running that command acts.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: rewind hard-codes step ids; shifts cost windows

R10 defines the return structurally (the grouped phase step, and every later step up to the step deriving `lenses`); the Design states the cost-window shift and accepts it.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-01T20:46:47+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Design shape omits modules and draws no-op edits

Shape lists _resolve_member/whole-group resolve, pr_body, lenses/review, adopt, ask, review_return/evidence, proportionality; operator.py/apply.py rows dropped; flow shows checks and close before the return.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T20:46:49+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  run-leftovers-budget-ask: none
  run-leftovers-gate: none
  run-leftovers-lens-return: none
  run-leftovers-phase: none
row_kinds:
  run-leftovers-budget-ask: none
  run-leftovers-gate: none
  run-leftovers-lens-return: candidate
  run-leftovers-phase: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-run-leftovers-phase-p2 created=2026-12-01T20:50:04+00:00 -->
### phase-split-2026-12-01-run-leftovers-phase-p2 · decision · ask: the generated leftovers phase, its budget and ask (R6-R9, R11-R13) is an independently reviewable ask

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-run-leftovers-phase-p3 created=2026-12-01T20:50:06+00:00 -->
### phase-split-2026-12-01-run-leftovers-phase-p3 · decision · ask: the lens return and its prose (R10, R10a, R15) is its own ask, and risk-first after the generated phase exists

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-run-leftovers-phase-p1 created=2026-12-01T20:50:08+00:00 -->
### tier-2026-12-01-run-leftovers-phase-p1 · decision · hard: changes the journal-check, deliver and reviewer-return gates every run relies on

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-run-leftovers-phase-p2 created=2026-12-01T20:50:10+00:00 -->
### tier-2026-12-01-run-leftovers-phase-p2 · decision · hard: changes the group-completion path of every run and adds an operator ask that must restore bytes on refusal

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-run-leftovers-phase-p3 created=2026-12-01T20:50:13+00:00 -->
### tier-2026-12-01-run-leftovers-phase-p3 · decision · hard: the first backward move of a run cursor, defined structurally over arbitrary repo shapes
