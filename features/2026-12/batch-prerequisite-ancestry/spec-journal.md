<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-prerequisite-ancestry

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-30T12:26:54+00:00 input=true -->
### operator-brief · discovery · Batch prerequisite-ancestry: verify prerequisite landings in the actual worker checkout (super-fr#2351)

Batch `prerequisite-ancestry` of derio-net/super-fr: 1 issue, delivered as ONE pull request, branch `feat/batch-prerequisite-ancestry`.

Batch title: Verify prerequisite landings in the actual worker checkout

super-fr#2351, Wave driver: verify prerequisite merges in the worker checkout before automatic dependent dispatch. The wave driver checks stage and ops-post in meets_dependency, not the actual worker checkout. A new workspace can fall back to local HEAD in _cold_start_base. A reused branch can predate a required landing. Note: Wave 40: require proof for every prerequisite in the actual worker branch before starting dependent work. Exercise fan-in, stale or unreachable refs, obsolete without a landing, and restart without duplicate dispatch. Preserve standalone isolation and prior gate holds.

Why these belong together: Make automatic dependent dispatch safe across fresh, reused and resumed workers. Verify all landing commits, not just forge state. Preserve ops-post holds, unrelated work and standalone isolation. Test the wave 40 dependency shapes in an isolated fixture only, never on live batches. Coordinate changes to driver selection and handoff with #2337. Leave the PR draft; do not approve or merge.

Issue text, required behaviour:
- Let the operator select an entire dependency graph once. As each prerequisite lands and existing gate requirements are satisfied, automatically release eligible dependents, independently of unrelated work. No manual driver reselection or routine merge of main should be needed.
- Resolve the actual landing commit on the intended target for every declared prerequisite. Verify the default branch contains it and prove that the actual worker branch contains it before any dependent implementation starts. Use the landed result, not the original PR head (squash/rebase, merge commits, release trains). Cover fresh, reused and resumed workspaces and the handoff to the runner, not just the driver clone.
- Fail closed on missing or ambiguous evidence, unreachable or stale refs, a stale workspace, or an obsolete/closed prerequisite with no proven landing. No silent local HEAD fallback. Preserve existing gate holds; do not overwrite local work or force-update a branch. Make an intentional waiver or removal of a prerequisite explicit.
- Show the blocking dependency, expected landing, actual checkout or missing evidence, and recovery action on the board and in driver output. Recheck after recovery and restart, launch exactly once, and do not consume a worker slot indefinitely or block unrelated batches.

Issue text, acceptance: Exercise a chain and a fan-in, out-of-order merges, outstanding ops-post, a later unrelated main advance, fetch failure with stale local HEAD, stale existing checkout, obsolete without a landing, and driver restart before and after the proof. Show a dependent starts automatically only from a revision containing all required landings. Verify the checkout actually used by the worker, including when a remote runner cannot supply proof. Preserve ordinary standalone isolation behaviour and existing queue gates. Distinct from #2337. Do not change live wave 40 gates or dispatch other batches during verification.

<!-- fr:journal kind=decision scope=spec id=q1-proof-both created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q1-proof-both · decision · The proof is made by the driver before launch and again by the worker's fr isolation up / fr run start

Answer to question 1: both.

<!-- fr:journal kind=decision scope=spec id=q2-remote-origin-main created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q2-remote-origin-main · decision · On a remote runner the driver checks only origin/main; a prerequisite missing there makes the batch wait

Answer to question 2, free text: "the driver should only check origin/main, which is always available. If the prerequisites are missing there, the batch waits."
Neither offered option. The driver does not hold remote batches as such and does not look at the remote checkout. The worker's own check of question 1 still travels in the brief (`fr isolation up --requires`).

<!-- fr:journal kind=decision scope=spec id=q3-recorded-waiver created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q3-recorded-waiver · decision · A recorded waiver with a reason, beside removal by batch edit; it never lifts an ops-post hold

Answer to question 3: event.

<!-- fr:journal kind=decision scope=spec id=q4-never-touch created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q4-never-touch · decision · An existing branch or workspace that lacks a landing is never changed; the batch is held with the recovery command

Answer to question 4: hold.

<!-- fr:journal kind=decision scope=spec id=q5-leave-in-flight created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q5-leave-in-flight · decision · Batches dispatched before this ships are left alone; only batches with a recorded requirement are checked later

Answer to question 5: leave.

<!-- fr:journal kind=decision scope=spec id=q6-candidate created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### q6-candidate · decision · Verified by the candidate strategy with throwaway repositories and a stub runner; no post-merge step and no gate

Answer to question 6: candidate-none. No live batch is dispatched or changed.

<!-- fr:journal kind=decision scope=spec id=record-in-git-config created=2026-12-30T12:26:54+00:00 decided_by=operator -->
### record-in-git-config · decision · The required landings live in the clone's git configuration of the branch

Decided by the agent. The record must exist before any workspace does, be seen by every worktree and a devcontainer, and go with the branch. A new state file would need its own cleanup.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-30T12:26:54+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · The change is a fail-closed proof: a swallowed git or forge failure would start a worker from the wrong tree
