<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ops-replay--batch-ops-replay

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-24T20:42:19+00:00 -->
### repro · repro · All three members fail on main (e28aeaaeb8, v11.5.0)

Failing tests, dev container: 5 failed, 46 passed.
- #2012: test_ops_gate_records.py::test_stage_3s_rebase_never_brings_back_a_commit_main_reverted. Squash merge, main merged into ops by hand, main reverts its commit: the replay holds that commit again.
- #1959: test_triage_state_ref.py::test_push_ref_cas_tells_a_failed_connection_from_a_refusal (3 cases). DNS failure, refused connection and timeout all raise PushRefusedError.
- #2035: test_triage_state_ref.py::test_commit_tree_from_paths_keeps_every_name_exactly. hash-object --stdin-paths splits a name at its newline.

<!-- fr:journal kind=ruled-out scope=debug id=one-cause created=2026-12-24T20:42:33+00:00 -->
### one-cause · ruled-out · One shared root cause for the three members

Ruled out. They share the file triage/gitseam.py and nothing else: rebase_onto, push_ref_cas and hash_paths/commit_tree_from_paths are separate functions with no common call or datum.

<!-- fr:journal kind=root-cause scope=debug id=causes created=2026-12-24T20:42:46+00:00 -->
### causes · root-cause · Three independent causes, one per member

- #2012: Worktree.rebase_onto bounds the replay by one commit. After a squash merge the cut stays the bound because main does not hold it, so main's own commits, brought in by the hand merge, lie after the bound and are replayed. The right set is HEAD minus the cut minus the new base.
- #1959: push_ref_cas maps every failure that is not a stale lease to PushRefusedError. push_leased already tells TransientPushError apart. is_transport_failure as it stands also reads an HTTP 403 or an SSH permission denial as transport, because git ends those with 'hung up' or 'Could not read from remote'.
- #2035: hash_paths writes one path per line to --stdin-paths, and commit_tree_from_paths writes newline records to --index-info without -z, where a leading quote also reads as C-quoting.

<!-- fr:journal kind=decision scope=debug id=scope-three-causes created=2026-12-24T20:47:54+00:00 -->
### scope-three-causes · decision · Fix all three independent causes in this one PR; no follow-up steps

Asked once at cause confirmation, as the batch rules require when there is more than one cause. Answer given in the session: all three in one PR, and no pre-merge or post-landing step. fr could not match the answer to this session's transcript, so the entry carries no answered_by claim.

<!-- fr:journal kind=finding scope=debug id=fix-three-causes created=2026-12-24T20:58:50+00:00 state=open review_scope=in -->
### fix-three-causes · finding [open] (reviewer: in scope) · All three causes fixed in triage/gitseam.py, each pinned by a test that failed first

- #2012: Worktree.rebase_onto replays onto the new base from a commit whose parents are the cut and the new base, so only commits neither holds are replayed. git's skip of patch-identical commits keeps a cherry-pick of a reverted commit out too.
- #1959: push_ref_cas raises TransientPushError for a failed connection, through the same mapping push_leased uses. A denial (HTTP 4xx, SSH permission, authentication) is looked for first and stays PushRefusedError. The callers say "did not confirm" for a failed connection; push_state raises StateRefPushFailed, still a warning at command end.
- #2035: hash_paths passes each path as an argument, commit_tree_from_paths uses NUL-ended index records.
Tests: 2512 passed, 2 skipped over the ops gate, queue, triage state, epic root, stealth and tripwire files; the epic root file again after its new test, 25 passed; ruff and mypy clean.

<!-- fr:journal kind=finding scope=debug id=fix-three-causes-resolved created=2026-12-24T20:58:50+00:00 state=fixed resolves=fix-three-causes -->
### fix-three-causes-resolved · finding [fixed] · resolves fix-three-causes: All three causes fixed in triage/gitseam.py, each pinned by a test that failed first

Fixed in the product commit of this branch; the failing-first tests pass.

<!-- fr:journal kind=finding scope=debug id=earlier-review-1 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-1 · finding [open] (reviewer: in scope) · (d-r1 of an earlier review) rebase_onto silently drops evidence whose patch matches a main commit since the fork

--no-reapply-cherry-picks compares patches with main's commits: a toggle, a picked-then-reverted commit and a whitespace-only difference each lost evidence.

<!-- fr:journal kind=finding scope=debug id=earlier-review-2 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-2 · finding [open] (reviewer: in scope) · (d-r2 of an earlier review) rebase.rebaseMerges=true replays the PR's own commits after a squash and a hand merge

A regression of the synthetic bound for an operator with that git setting.

<!-- fr:journal kind=finding scope=debug id=earlier-review-3 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-3 · finding [open] (reviewer: in scope) · (d-r3 of an earlier review) SSH policy denials are classified as a lost connection

A read-only key, an archived repo or a GitLab denial ends with 'Could not read from remote repository', which the transport pattern matched.

<!-- fr:journal kind=finding scope=debug id=earlier-review-4 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-4 · finding [open] (reviewer: in scope) · (d-r4 of an earlier review) Common connection failures are still classified as refusals

Proxy DNS, empty reply, CONNECT 502, GnuTLS and HTTP/2 stream errors.

<!-- fr:journal kind=finding scope=debug id=earlier-review-5 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-5 · finding [open] (reviewer: in scope) · (d-r5 of an earlier review) fr triage queue add/remove still says the state ref refused the write for a dead connection

triage_queue_cmd._write catches every TriageError and claims nothing changed, when the push may have landed.

<!-- fr:journal kind=finding scope=debug id=earlier-review-6 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-6 · finding [open] (reviewer: in scope) · (d-r6 of an earlier review) Stealth and triage messages claim an outcome that is unknown

'the step is NOT recorded' and 'was not pushed' are asserted when the remote could not be read again.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-24T21:22:03+00:00 state=open review_scope=out -->
### d-r7 · finding [open] (reviewer: out of scope) · Evidence that exists only in a hand merge commit is silently lost by the stage-3 rebase

If the operator adds evidence while committing a hand merge of main into the ops branch, the linear rebase drops the merge with that content and reports success. The old rebase did the same. Suggested fix: refuse when a merge in the replay range differs from its automatic merge (git show --remerge-diff).

<!-- fr:journal kind=finding scope=debug id=earlier-review-8 created=2026-12-24T21:22:03+00:00 state=open review_scope=in -->
### earlier-review-8 · finding [open] (reviewer: in scope) · (d-r8 of an earlier review) Some dead SSH connections read as a refusal and would halt the merge queue

Raised by the second review: with 'Could not read from remote repository' gone from the transport pattern, a keepalive timeout or 'Host is down' became a refusal, a regression of the d-r3 fix.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-24T21:22:03+00:00 -->
### review-1 · review · Three independent reviews; the last, at the final head, raises nothing in scope

OpsReplayReview raised d-r1 to d-r7 at b54e299dc2. OpsReplayReview2 at ad9cb1c7a4 raised d-r8 and found d-r4 and d-r6 only partly fixed. OpsReplayReview3 at 68465fe03c found every in-scope finding fixed. d-r7 still holds and is out of scope: main has the same defect.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-24T21:22:03+00:00 state=open resolves=d-r7 out_of_scope=true -->
### d-r7-resolved · finding [out-of-scope] · resolves d-r7: Evidence that exists only in a hand merge commit is silently lost by the stage-3 rebase

Not caused by this change: main's rebase is linear too and loses the same content. To be filed as an issue of its own.

<!-- fr:journal kind=finding scope=debug id=earlier-review-1-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-1 -->
### earlier-review-1-resolved · finding [fixed] · resolves earlier-review-1: (d-r1 of an earlier review) rebase_onto silently drops evidence whose patch matches a main commit since the fork

The rebase passes --reapply-cherry-picks. test_stage_3s_rebase_keeps_evidence_main_once_had_too covers the picked-then-reverted case.

<!-- fr:journal kind=finding scope=debug id=earlier-review-2-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-2 -->
### earlier-review-2-resolved · finding [fixed] · resolves earlier-review-2: (d-r2 of an earlier review) rebase.rebaseMerges=true replays the PR's own commits after a squash and a hand merge

The rebase passes --no-rebase-merges; the gh#2012 test now runs with rebase.rebaseMerges=true.

<!-- fr:journal kind=finding scope=debug id=earlier-review-3-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-3 -->
### earlier-review-3-resolved · finding [fixed] · resolves earlier-review-3: (d-r3 of an earlier review) SSH policy denials are classified as a lost connection

A denial is looked for first: the server's own capital 'ERROR: ' line, 4xx, permission, authentication and host key words. The denials are test cases.

<!-- fr:journal kind=finding scope=debug id=earlier-review-4-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-4 -->
### earlier-review-4-resolved · finding [fixed] · resolves earlier-review-4: (d-r4 of an earlier review) Common connection failures are still classified as refusals

The lines git wraps every curl failure in ('unable to access', 'RPC failed; curl N') count as transport, whatever curl says, unless a denial is in them. A proxy's 403 or 407 stays a refusal. Each is a test case.

<!-- fr:journal kind=finding scope=debug id=earlier-review-5-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-5 -->
### earlier-review-5-resolved · finding [fixed] · resolves earlier-review-5: (d-r5 of an earlier review) fr triage queue add/remove still says the state ref refused the write for a dead connection

_write tells the two apart and sends the operator to fr triage state fetch and queue list; pinned by a test.

<!-- fr:journal kind=finding scope=debug id=earlier-review-6-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-6 -->
### earlier-review-6-resolved · finding [fixed] · resolves earlier-review-6: (d-r6 of an earlier review) Stealth and triage messages claim an outcome that is unknown

Stealth, close-out, the triage warning and the driver's lease line no longer state an outcome that is unknown; the lease release has its own 'unconfirmed' outcome.

<!-- fr:journal kind=finding scope=debug id=earlier-review-8-resolved created=2026-12-24T21:22:03+00:00 state=fixed resolves=earlier-review-8 -->
### earlier-review-8-resolved · finding [fixed] · resolves earlier-review-8: (d-r8 of an earlier review) Some dead SSH connections read as a refusal and would halt the merge queue

'Could not read from remote repository' counts as transport again, behind the denials; both cases are tests.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved-2 created=2026-12-24T21:23:00+00:00 state=open resolves=d-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2225 -->
### d-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2225] · resolves d-r7: Evidence that exists only in a hand merge commit is silently lost by the stage-3 rebase

Filed at deliver as https://github.com/derio-net/super-fr/issues/2225.
