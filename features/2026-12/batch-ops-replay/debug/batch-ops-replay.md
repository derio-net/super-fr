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
