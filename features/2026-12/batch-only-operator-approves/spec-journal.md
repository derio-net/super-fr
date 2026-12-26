<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-only-operator-approves

<!-- fr:journal kind=finding scope=spec id=ooa-hold-label-removed created=2026-12-26T09:16:20+00:00 state=open review_scope=out -->
### ooa-hold-label-removed · finding [open] (reviewer: out of scope) · Removing a held gate's label by hand opens the gate with no pass

super-fr#2006 asks that a post-merge pass label also has the fr:gate-pass comment. That does not cover the other way round: a session that removes `gate:tester` or `gate:ops-post` from a merged PR leaves no hold and no pass, so `fr.labels.release_holds` and `gate_held` read nothing held, the release stops waiting and the batch closes out. Only a run that published typed obligations (schema 2) still holds. Confirmed by reading main at bcf91c3ff8. fr itself tells a write-access holder to remove a label by hand in one case (`pass_spelling`, an environment name too long for a label). The decisions of 2026-12-22 name hand-added approval and pass labels, not removals.

<!-- fr:journal kind=finding scope=spec id=ooa-fold-pass-label created=2026-12-26T09:16:28+00:00 state=open review_scope=out -->
### ooa-fold-pass-label · finding [open] (reviewer: out of scope) · The acceptance matrix takes a gate's pass label without fr's comment

fr.acceptance.ledger_fold (`_labels_of`, `_missing`) lets an amendment that clears a gated row count once the merged PR carries `gate:<g>-passed`, with no check of who added the label or whether fr commented. super-fr#2006 and the decisions of 2026-12-22 name the release and gate readers (ops_pre_pass.py, release_forge.py), not the matrix. The fold reads merged PRs in bulk, so the check costs two more forge reads per gated feature. Confirmed by reading main at bcf91c3ff8.

<!-- fr:journal kind=discovery scope=spec id=ooa-guard-reach created=2026-12-26T09:16:36+00:00 -->
### ooa-guard-reach · discovery · Where the shell guard for approvals acts is not decided

The decisions of 2026-12-22 say a harness shell refuses `gh pr merge`, `gh pr ready` and hand-added approval or pass labels. They also say this guard is the same kind as the isolation guard, which acts only while a pipeline is live, and that the daily cost is that a session can no longer label or merge when asked. The two readings differ for a session with no pipeline (an orchestrator or triage session in the base clone, or a consumer repo that merges by hand through its agent).

<!-- fr:journal kind=discovery scope=spec id=ooa-brief created=2026-12-26T11:11:19+00:00 input=true -->
### ooa-brief · discovery · Operator's brief: batch only-operator-approves

Batch `only-operator-approves` of derio-net/super-fr: 2 issues (super-fr#1798, super-fr#2006), delivered as ONE pull request. Batch title: Only the operator can approve a merge.

super-fr#1798: Merge gate: a session's own identity can still approve a merge (#1129/#1194 remainder). Every session shares the operator's forge identity, so a label from any session approves. Push-after-approval is already voided by patch-id pinning; what is left is the identity, the never-filed merge-gate design (signed approvals, second identity, credential injection) and a tripwire for ready/merge instructions.

super-fr#2006: Restrict who can push to the fr branch. The forge reports `fr` unprotected with no effective branch rules. Decide deletion, force-push and writer policy without blocking legitimate concurrent appends.

Why these belong together: PRs 2 and 6 of the plan, in one PR. A reviewed approvers: list in .fr/triage.yaml; only a label by a listed login approves, and the adder is checked on every pass; --preapproved counts only while an approver's preapproved-fr label is on the PR; without the list the behaviour stays as it is. The tripwire and a harness shell guard also cover gh pr ready, gh pr merge and hand-added approval or pass labels. #2006: a post-merge pass label also needs the fr:gate-pass comment, except with forge.comments off. The login switch itself happens after this is released and is not part of this PR. The design is decided: read the operator decisions of 2026-12-22 and do not reopen them. Line numbers are from v11.1.0, so confirm each defect on main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of filing them. Ask the operator only for a real product decision, in one round, after the finding is on record. pytest -n 4 at most, one run at a time; CI is the suite evidence. New sessions on Opus only. Change no login, token, role or ruleset. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=decision scope=spec id=ooa-d1-guard-sessions created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d1-guard-sessions · decision · The shell guard refuses only sessions that work on a run

Decider: operator, round 1 question 1 and round 2 question 1. Round 1: the orchestrator's job will be to merge if asked; this belongs with Stations vs Solo; he might agree on Solo, but an Orchestrator station must be able to merge if asked, the permission may have to be codified, and forbidding it directly is not the intended way. Round 2: only sessions working on a run are refused; an orchestrator session can merge when asked; super-fr#1730 gets a note that the station needs this permission written down. This narrows the decision of 2026-12-22 that every harness shell refuses.

<!-- fr:journal kind=decision scope=spec id=ooa-d2-gaps created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d2-gaps · decision · Both related gaps are fixed in this PR

Decider: operator, round 1 question 2 (fix-both): the guard also refuses removing a post-merge gate's label, and the acceptance matrix applies the same pass-label rule as the release.

<!-- fr:journal kind=decision scope=spec id=ooa-d3-verification created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d3-verification · decision · Verified before the merge only, by scripted scenarios

Decider: operator, round 1 question 3 (candidate): scenarios install this build and run it against a fake forge with two logins. No tester gate; the operator checks the real thing when he switches the logins.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T11:11:19+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides who may approve a merge and which evidence opens a gate

<!-- fr:journal kind=finding scope=spec id=ooa-hold-label-removed-resolved created=2026-12-26T11:11:19+00:00 state=fixed resolves=ooa-hold-label-removed answered_by=operator -->
### ooa-hold-label-removed-resolved · finding [fixed] · resolves ooa-hold-label-removed: Removing a held gate's label by hand opens the gate with no pass

The operator chose to fix it here. R9 refuses the removal in a session that works on a run, and the docs state the rest.

<!-- fr:journal kind=finding scope=spec id=ooa-fold-pass-label-resolved created=2026-12-26T11:11:19+00:00 state=fixed resolves=ooa-fold-pass-label answered_by=operator -->
### ooa-fold-pass-label-resolved · finding [fixed] · resolves ooa-fold-pass-label: The acceptance matrix takes a gate's pass label without fr's comment

The operator chose to fix it here. R8 covers the acceptance matrix.

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-12-26T11:12:28+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: answer-reopened-scope — claimed (fr cannot read the offered options). The free-text answer to question 1 rejected refusing every agent session and asked that an orchestrator be able to merge when asked, which reopened whom the shell guard applies to.
