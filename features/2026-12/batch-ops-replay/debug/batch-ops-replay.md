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
