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
