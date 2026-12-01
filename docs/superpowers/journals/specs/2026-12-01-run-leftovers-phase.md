<!-- fr:journal-schema=4 -->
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
