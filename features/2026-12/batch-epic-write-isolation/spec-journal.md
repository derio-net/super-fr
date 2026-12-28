<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-write-isolation

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-28T17:58:01+00:00 input=true -->
### operator-brief · discovery · Batch epic-write-isolation: record epic decisions without publishing other sessions' work (#2285)

Batch `epic-write-isolation` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Record epic decisions without publishing other sessions' work.

super-fr#2285: Epic writes stall behind unrelated sessions' unpublished commits on the shared fr branch.

Impact: During wayfinding on quiet placement, a wave running on the same host repeatedly prevented us from recording operator decisions. There was no competing edit to the epic. As one batch published its work, another could leave a new local commit, so waiting for a quiet moment is unreliable. A delayed answer risks losing its verifiable session context.

Reproduction: 1. In a disposable quiet repo with an existing epic, let session A record an unrelated feature step locally on the shared `fr` branch, before publication. 2. In a different isolated workspace on the same host, let session B append a discovery with `fr journal add --scope epic ...` or save an edit to a different epic with `fr epic save <slug>`. 3. The command refuses before writing: "the epic root is shared, so fr writes it only on the remote's tip". The proposed remedies require publishing or dropping someone else's work.

Expected: An unrelated, unpublished feature commit must not block an independent epic write, require the operator to push it, or cause the epic command to publish, lose or overwrite another session's pending work. The original session must still be able to publish normally afterward. Keep the epic writer's atomicity and validation guarantees: check against the published tip, protect against stale same-epic saves, handle remote races without duplicate journal entries, and leave no pending epic change on refusal. Preserve unrelated working tree and index contents and normal placement push checks. Cover concurrent local writers, remote movement, and rejected pushes in disposable repos. Review the shared writer's stealth behaviour too; the observed case is quiet.

Batch note: Urgent operator priority: multiple epics are blocked, including fr Operations. Never publish, discard, rewrite or disturb unrelated pending work, including index and working files. Preserve validation, atomicity and ordinary publication afterward. Exercise local concurrency, stale edits, remote races and rejected pushes in disposable repos, and check stealth. Do not manipulate live pending work to unblock it. Leave PR draft; do not approve or merge.

<!-- fr:journal kind=decision scope=spec id=d-same-epic created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-same-epic · decision · Unpublished work refuses an epic write only when it is the same epic

Question 1 (same_epic): what an epic write does when someone's unpublished work touches an epic too. Answer: refuse only when it is the same epic, naming the commit or file; pending work on other epics or features never blocks.

<!-- fr:journal kind=decision scope=spec id=d-reads created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-reads · decision · Epic reads show the published epics while the shared worktree is behind

Question 2 (reads): what check, status, publish and journal render show while others' commits are unpublished. Answer: the published tip, so a decision just recorded is visible at once; pending features still read locally.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-verification · decision · Verified by a candidate walk; no post-merge gate

Question 3 (verify): candidate, a walk of the installed branch over a quiet and a stealth scenario in disposable repos; no post-merge gate.

<!-- fr:journal kind=discovery scope=spec id=boundary-guard created=2026-12-28T17:58:01+00:00 -->
### boundary-guard · discovery · A second guard blocks too: a run's unpublished step boundary

`quiet.fr_worktree_lock` refuses every writer while the tip is a pending boundary (`fr.git_policy.boundaries.protect`). An epic write that appends nothing to the local branch does not need it, so it takes the lock alone.
