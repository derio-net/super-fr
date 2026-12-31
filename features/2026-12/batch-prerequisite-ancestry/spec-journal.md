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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The brief is rendered before the re-proof that produces its landings, and a dry run shows no hold

check: consistency
target: spec
evidence: spec §Design "The dispatch" and §"The brief" (R7, R8, R11); packages/fr/src/fr/triage/batch_dispatch.py:864-879 (render_brief, step 3), :880-882 (item built from the brief), :889-891 (`if not yes` returns after printing the brief), :964 (_claim_for_dispatch)
scope: caused by this change; the order it describes cannot produce the brief R7 promises
The spec puts the second proof "just before the claims", but dispatch_batch renders the brief and builds the work item first, and `batch dispatch` without --yes prints the brief and returns. So the brief cannot name the landings or the `--requires` flags that the proof finds. A dry run by hand (R11) would also print a launch brief for a batch that will be held. Prove before render_brief, render the brief from the proof, and have the dry run print the hold.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A waiver event breaks the readers that take "no events" to mean "never dispatched"

check: codebase
target: spec
evidence: spec §"The waiver" (a `waiver` event on the batch); packages/fr/src/fr/triage/kanban.py:475 and :480-484, packages/fr/src/fr/triage/lanes.py:66, packages/fr/src/fr/triage/history_waves.py:59, packages/fr/src/fr/triage/claim_sync.py:309
scope: caused by this change; the new event kind breaks existing board readers
derive_batch_stage only reads dispatch and cancel events (batch.py:395-405), but column_of and lane_of test `not batch.events`. A proposed batch with only a waiver event skips the waiting/proposed branch. It falls to _COLUMN_OF_STAGE, which has no "proposed", and lands in "closing-out". The history end and the claim timestamps also start reading the waiver as the batch's last event. The spec must say how these readers ignore the waiver: they read lifecycle events, or the waiver is kept outside `events`.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Waivers and obsolete have to reach the driver's dead check and the ops-post rule, not only meets_dependency

check: consistency
target: spec
evidence: spec R9, R10, §"The proof" ("meets_dependency stops accepting obsolete and takes whether the prerequisite is waived"); packages/fr/src/fr/triage/batch_drive.py:1296-1304 (dead check on UNSATISFIABLE before meets_dependency); packages/fr/src/fr/triage/batch.py:449-452 (UNSATISFIABLE lacks obsolete), :495-496 (dependency_why is "" for any stage but merged), :536 (dependency_state)
scope: caused by this change; the waiver and obsolete rules as written cannot be built from the one function the spec changes
R9 accepts a waiver for cancelled, abandoned, partial and left-scope prerequisites. But drive_pass blocks on UNSATISFIABLE before it calls meets_dependency, so a waived prerequisite at those stages still blocks. R9 also says a waiver never lifts an ops-post hold, yet dependency_why only judges stage `merged`. A waived `partial` prerequisite, whose PR merged and may owe ops-post, would then pass. Also, obsolete is not in UNSATISFIABLE, so dependency_state reports an unwaived obsolete prerequisite as "waiting", not blocked as R10 says. State the dead-check, ops-post and UNSATISFIABLE changes.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Five other callers of meets_dependency / dependency_state change meaning and are not covered

check: codebase
target: spec
evidence: packages/fr/src/fr/triage/placement_gate.py:151-161, packages/fr/src/fr/triage/replay.py:106-112 ("merged, or obsolete"), packages/fr/src/fr/triage/views.py:886-889, packages/fr/src/fr/triage/kanban.py:476, :621, :734, packages/fr/src/fr/commands/triage_batch_cmd.py:623; packages/fr/src/fr/triage/batch.py:527 (dependency_state(dep_id, batches, facts))
scope: caused by this change; dropping obsolete and adding waived changes what each of these reports
The spec changes the signature and meaning of meets_dependency, but only batch.py and batch_drive.py are named. dependency_state takes only the prerequisite's id, so it cannot read a waiver, which lives on the dependent. Without a change, `batch list`, the kanban dependency pills and hints, the refused-repo blocking chain and the replay timeline all disagree with the driver. For example, replay now draws a "waiting" span for historical batches that came after an obsolete one. Name each caller and what it passes for `waived`.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The Next-up list renders offline, with no proofs read, and would call a held batch "starts next"

check: consistency
target: spec
evidence: spec R12, §"What is shown" ("never that the batch is ready"), §"The pass" ("one that is missing though proofs were read is held too"); packages/fr/src/fr/triage/views.py:838-846 (next_up builds drive_snapshot offline and runs drive_pass), :862-865 ("the driver starts it next"), :893 (fallback "the in-flight cap holds it"); packages/fr/src/fr/triage/render.py:1037-1038
scope: caused by this change; the R12 page text is wrong on this path
next_up runs drive_pass on a snapshot with no proofs read. By the spec's own rule that batch is not held, so it appears as "the driver starts it next". A batch that is held through the reads would fall into "the in-flight cap holds it". Neither views.py nor kanban.py's column and hint logic is in the Design or the shape. Say how next_up and the kanban cards get the proof (from read_board's BoardReads), and what they print when it was not read.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Two paths contradict "a refusal creates nothing and changes no existing file"

check: consistency
target: spec
evidence: spec §"The record on the branch" ("The external target checks after `_ensure_branch`, at HEAD"; "A refusal exits 2, creates nothing, changes no existing file"), R8 ("adds to the record and then checks it"); packages/fr/src/fr/isolation/external.py:223-238 (`git switch` / `git switch -c`)
scope: caused by this change; the check is placed after the effect it must prevent
_ensure_branch switches the checkout, changing HEAD and the working tree, or creates a branch with `switch -c`. A check after it can only refuse once that has happened. Check the commit the switch will land on before switching: HEAD, refs/heads/<branch>, or HEAD for -c. Also, `--requires` writes git config before it checks. Say whether that write stays after a refusal (a sticky record) and reword the no-change promise to match.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Line budgets and the layering cap leave no room for the shared-file edits the Design needs

check: codebase
target: spec
evidence: tests/unit/test_tripwire_module_budget.py:66 (local.py 1735; module 1728 lines), :73 (batch_drive.py 1430; module 1429 lines), :62 (triage_batch_cmd.py 2487; module 2466 lines); tests/unit/test_triage_driver_layering.py:20-27 (NAMED, MAX_LINES 1000); packages/fr/src/fr/triage/batch_dispatch.py (997 lines), :7-9 (nothing here "runs a process"); packages/fr/src/fr/triage/wave_driver_execute.py (962 lines, capped at 1000 by the wave_driver*.py glob)
scope: caused by this change; the tripwires fail on the edits it describes
The spec handles only batch_dispatch.py, and moving its brief text out does not make room for the prove, branch, record and hold calls plus the preflight flags. batch_drive.py has 1 line left for the held/blocked actions, local.py 7 for three check points and the fr-start case, and triage_batch_cmd.py 21 for `batch waive` and the replace refusal. wave_driver_execute.py has 38 lines left under its 1000 cap for the hold and restart-exclude handling. batch_dispatch.py's module contract also forbids running git directly, so `git branch` and the config writes need a Checkout or DriverPorts seam. Name what moves out of each module or which budget is raised and why, and add prerequisites.py to NAMED.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The Design shape leaves out modules the Design changes, and its sequence draws the remote path wrong

check: design-shape
target: spec
evidence: spec §"Design shape" vs §Design; packages/fr/src/fr/triage/batch_drive.py:220 (Snapshot), packages/fr/src/fr/triage/wave_driver_snapshot.py (snapshot build), packages/fr/src/fr/triage/batch_adopt.py:162 (adopt_batch), packages/fr/src/fr/triage/wave_driver_execute.py:492 (restart_idle(exclude=)) and :814 (only RunnerDispatchError caught), packages/fr/src/fr/triage/wave_driver_recovery.py:461 (_start_fresh), packages/fr/src/fr/triage/views.py, packages/fr/src/fr/triage/kanban.py, packages/fr/src/fr/triage/gitseam.py
scope: caused by this change; the picture does not match the text
The tree leaves out the snapshot builder, batch_adopt.py, the executor (restart exclusion, and turning a dispatch_batch failure into a hold; today only RunnerDispatchError is caught), recovery's fresh start, the page renderers and the git seam. The sequence diagram records the landings and runs the worker's `up` against the driver's clone unconditionally. The Design records only on a local runner, and a remote worker checks its own clone through `--requires`. Add the files and draw the remote branch.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The named reads cannot tell "merged into another branch" or a shallow history apart, and three callers have no merged-PR reader

check: codebase
target: spec
evidence: spec R4, §"The proof" (`LandingMixin._merged_of`), §"The record" (`missing`: "Only exit 0 of `merge-base --is-ancestor` is a yes"); packages/fr/src/fr/triage/wave_driver_landing.py:77-92 (returns head, merge commit, head ref, head repo; no base); packages/fr/src/fr/real_ghclient.py:805-810 (pr_view has base_ref)
scope: caused by this change; R4's named evidence cases are not detectable with the reads named
_merged_of returns no base_ref, so a PR merged into another branch shows as "not contained" instead of being named. A shallow clone cut below the landing makes merge-base exit 1, so it also reads as "not contained", not as R4's shallow case; check `rev-parse --is-shallow-repository`. _merged_of is a driver mixin method, but `batch dispatch` by hand, `batch adopt` and read_board have no LandingMixin. Name the reader each one passes to `prove`.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R12 asks for "the command or step that recovers it", but no hold kind has a recovery defined

check: consistency
target: spec
evidence: spec R5, R12, §"What is shown" (prints the proof's `why` only); packages/fr/src/fr/real_glabclient.py:438 (merge_commit is "" when the forge names neither a merge nor a squash commit)
scope: caused by this change; R12's recovery text is required but never specified, so the held-dependent-says-why row has nothing to check
For a stale existing branch or workspace (R5, never touched) the spec does not say what the operator runs: merge the default branch in the worktree, delete the branch, or waive. The same is true for a failed fetch, a commit absent from the clone, and a forge that names no merge commit. A GitLab fast-forward merge without squash is one: it would hold its dependents until someone waives them. List the recovery per hold kind.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R14 session paths are only partly designed (adopt, cross-host replace, operator restart)

check: consistency
target: spec
evidence: spec R14, §"Sessions that continue"; packages/fr/src/fr/triage/batch_adopt.py:268-271 and :401 (rename_branch old to new), :597-601 (default-branch adopt); packages/fr/src/fr/commands/triage_batch_cmd.py:1372-1376 (replace --recover --to); packages/fr-herdr/src/fr_herdr/cli.py:114-127 (restart_idle outside the driver)
scope: caused by this change (R14 promises these paths); unsure about the fr-herdr CLI, tagged in scope
Adopt renames the session's branch. The spec does not say whether the record is written after the rename: `git branch -m` carries `branch.<old>.*`, and an earlier `branch.<new>` section would collide. It also does not say what the start is for a default-branch adopt or a session outside an fr workspace, or what happens when no start exists, since adopt "makes no branch of its own". `replace --recover --to <remote runner>` moves the session to a host that has no record, and the spec does not say whether its brief carries `--requires`. The operator's `fr-herdr restart` restarts idle sessions with no R14 check. Cover each path or narrow R14.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The issue's acceptance cases are never written down, so the candidate scenarios are unpinned

check: consistency
target: spec
evidence: spec-journal operator-brief (issue acceptance: chain, fan-in, out-of-order merges, outstanding ops-post, later unrelated main advance, fetch failure with stale local HEAD, stale existing checkout, obsolete without a landing, restart before and after the proof, remote runner without proof, standalone isolation unchanged); spec §Verification, §"Test Plan" ("Nothing to walk"); acceptance.yaml scenarios tests/scenarios/prerequisite-landings.sh, tests/scenarios/isolation-requires.sh
scope: caused by this change; its verification is the only place these cases could be pinned
The candidate rows point at two scenario scripts, but neither the spec nor the rows say which cases they must exercise. Nothing holds a plan to the issue's own acceptance list. Name the cases each scenario covers, in §Verification or in the rows' notes.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-30T12:41:29+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · A crash between `git branch` and the record leaves the driver's branch with no fr-start

check: consistency
target: spec
evidence: spec R13, §"The dispatch" (make the branch, then write the record), §"The record" ("A local branch still at its `fr-start` ... is the driver's new branch"); packages/fr/src/fr/isolation/local.py:1319-1325 (_preserve.restore applies an old branch's records unless new_branch)
scope: caused by this change; the R13 case "after the branch was made" behaves differently from a clean dispatch
If the driver stops after `git branch --no-track` and before `record(..., start=)`, the next pass re-proves and writes the landings, but nothing writes fr-start again. `up` then treats the branch as a reused one: base_sha stays None, and preserved records of an older branch with the same name are applied rather than pointed at. Write fr-start, which git accepts before the branch exists, or say that the next pass's record call writes it.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-30T12:41:29+00:00 -->
### spec-review · review · independent spec review: 13 findings

verified:
- packages/fr/src/fr/triage/batch.py:512 — meets_dependency accepts obsolete, or merged with ops-post passed
- packages/fr/src/fr/isolation/local.py:1505-1552 — _cold_start_base falls back to local HEAD (no origin, unreachable, fetch failed, ref missing, --no-fetch without a ref)
- packages/fr/src/fr/isolation/local.py:1257-1337 — _git_worktree_add: early return for an existing worktree, local/remote/cold actions, _preserve.restore new_branch flag
- packages/fr/src/fr/isolation/local.py:181, packages/fr/src/fr/isolation/hostworktree.py:58 — devcontainer and host-worktree up both call _git_worktree_add
- packages/fr/src/fr/isolation/local.py:277-280 — the devcontainer bind-mounts the git common dir, so it sees branch config
- packages/fr/src/fr/isolation/branchrefs.py:332 — classify_branch reuses a local branch as it is
- packages/fr/src/fr/isolation/external.py:177, :223 — external up and _ensure_branch
- packages/fr/src/fr/run/workspace.py:53-106 — ensure_run_workspace's three cases; case 2 returns without up
- packages/fr/src/fr/triage/wave_driver_landing.py:77 — LandingMixin._merged_of, memoised per process
- packages/fr/src/fr/triage/batch_drive.py:220, :1027 — Snapshot, drive_pass
- packages/fr/src/fr/triage/batch_dispatch.py:747, :98, :105-170 — dispatch_batch, CLOUD_PREFLIGHT_RUNNERS, _cloud_preflight's `fr isolation up` line
- packages/fr/src/fr/triage/batch_dispatch.py:545, :882 — the session's checkout is the driver clone's main worktree
- packages/fr/src/fr/triage/batch_dispatch.py:913-919 — a proposed batch whose branch is already on origin is refused
- packages/fr/src/fr/triage/board_reads.py:179 — read_board
- packages/fr/src/fr/triage/model.py:172 — JUDGEMENTS_SCHEMA is 20
- packages/fr-herdr/src/fr_herdr/runner.py:191, packages/fr-claude-cloud/src/fr_claude_cloud/runner.py:77 — existing_dispatches (the cloud one covers pending dispatches)
- packages/fr-dispatch/src/fr_dispatch/protocols.py:339, packages/fr/src/fr/triage/wave_driver_execute.py:492 — restart_idle(exclude=) exists
- packages/fr/src/fr/triage/wave_driver_recovery.py:461 — _start_fresh
- packages/fr/src/fr/commands/triage_batch_cmd.py:729, :1359, :1700 — batch edit (--after/--no-after), replace, adopt
- packages/fr/src/fr/commands/isolation_cmd.py:341, :348 — up's --base and --no-fetch
- packages/fr/src/fr/triage/queue_exec.py:1291-1298 — land: push lands only by merge commit; gitseam.py:1257-1271 already trusts merge_commit's ancestry on main
- packages/fr/src/fr/gates.py:27 — `developer` is a recorded gate that holds nothing, which agrees with q6
- packages/fr-cncd/src/fr_cncd/runner.py:160 — cncd takes phase units only, so no batch runs there
- decisions q1 to q6 and record-in-git-config — each honoured by R1-R15 and §Design

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-30T12:41:29+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · Exactly-once across restarts, fan-in and each hold kind need tests that pin every stop point

<!-- fr:journal kind=decision scope=spec id=waiver-is-a-field created=2026-12-30T12:41:29+00:00 -->
### waiver-is-a-field · decision · A waiver is a field of the batch, not an event

Decided by the agent after spec review s2: board, lanes and history read a batch without events as never dispatched.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The brief is rendered before the re-proof that produces its landings, and a dry run shows no hold

The proof now comes before the brief is rendered, and a run without --yes reports the hold.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A waiver event breaks the readers that take "no events" to mean "never dispatched"

Waivers are a list on the batch, not an event, so every reader of events is unaffected.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Waivers and obsolete have to reach the driver's dead check and the ops-post rule, not only meets_dependency

One rule, dependency_state, takes the dependent and decides stage, waiver and ops-post, partial included; obsolete joins the unsatisfiable stages.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Five other callers of meets_dependency / dependency_state change meaning and are not covered

Every caller is named and asks dependency_state; an already dispatched dependent keeps an obsolete prerequisite as met, so replay does not change.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The Next-up list renders offline, with no proofs read, and would call a held batch "starts next"

next_up takes BoardReads; the text for a hold and for an unread proof is stated.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Two paths contradict "a refusal creates nothing and changes no existing file"

The external target checks before it switches. R7 states what a refusal leaves alone, R8 that the --requires record stays.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Line budgets and the layering cap leave no room for the shared-file edits the Design needs

A table names what leaves each module at its limit; no budget is raised. The git write goes through gitseam.Checkout.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The Design shape leaves out modules the Design changes, and its sequence draws the remote path wrong

The tree lists every changed module and the sequence separates the local runner's steps.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The named reads cannot tell "merged into another branch" or a shallow history apart, and three callers have no merged-PR reader

prove reads pr_view (merge commit, state, base) from each caller's own client; a shallow clone is asked for by name.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R12 asks for "the command or step that recovers it", but no hold kind has a recovery defined

A table gives each hold kind its recovery.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R14 session paths are only partly designed (adopt, cross-host replace, operator restart)

Adopt's start, order and rename are specified; replace stays in the clone; R14 excludes the operator's own fr-herdr restart.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The issue's acceptance cases are never written down, so the candidate scenarios are unpinned

The Verification section lists the cases each scenario covers.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-30T12:41:29+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: A crash between `git branch` and the record leaves the driver's branch with no fr-start

The record with fr-start is written before the branch is made.

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-prerequisite-ancestry--prerequisite-ancestry-p2 created=2026-12-30T12:44:05+00:00 -->
### phase-split-2026-12-batch-prerequisite-ancestry--prerequisite-ancestry-p2 · decision · ask: the driver's proof, waiver and holds are an ask of their own; phase 1's worker-side check is reviewable alone

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-prerequisite-ancestry--prerequisite-ancestry-p2 created=2026-12-30T12:44:16+00:00 -->
### tier-2026-12-batch-prerequisite-ancestry--prerequisite-ancestry-p2 · decision · the proof gates every dependent dispatch and must stay exactly-once across restarts

<!-- fr:journal kind=decision scope=spec id=review-limit-p2-answered-by-delegate created=2026-12-30T23:51:50+00:00 -->
### review-limit-p2-answered-by-delegate · decision · Phase 2's extra review round was chosen by the operator's orchestrator session, on the operator's delegation

Request review-rounds-feat-batch-prerequisite-ancestry-4d9def8386a6 (open: p2-r24, p2-r25) was answered 'One more round' in the form by the orchestrating agent, not typed by the operator. The delegation was read in that session's transcript: an operator turn of 2026-12-30 22:35 local time says: if session reviewers ask for a 3rd review, you decide based on the context and answer them so they can continue. fr's own record of the form names no delegate; this entry does.

<!-- fr:journal kind=decision scope=spec id=review-limit-lens-answered-by-delegate created=2026-12-31T05:12:29+00:00 -->
### review-limit-lens-answered-by-delegate · decision · The lens review's extra round was chosen by the operator's orchestrator session, on the operator's delegation

Request review-rounds-feat-batch-prerequisite-ancestry-3883372441c5 (open: l-errors-r9, l-docs-accuracy-r13) was answered 'One more round' in the form by the orchestrating agent, which said so itself; the operator did not type it. It rests on the same delegation as review-limit-p2-answered-by-delegate. fr's own record of the form names no delegate; this entry does.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-31T07:46:40+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: every behaviour runs before the merge against throwaway repositories and a stub runner.

Reason: the step declares nothing to walk (recorded at deliver, R10)
