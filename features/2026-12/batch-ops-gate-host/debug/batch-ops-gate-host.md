<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ops-gate-host--batch-ops-gate-host

<!-- fr:journal kind=repro scope=debug id=repro-all created=2026-12-25T10:39:09+00:00 -->
### repro-all · repro · All six defects reproduce at d4de945588

Throwaway script against the worktree. #2094: a checkout declaring forge gitlab at gitlab.example.invalid, origin group/sub/project: ops_gate_cmd._forge gives RealGhClient, client_for(root) gives RealGlabClient. #2204: with profiles_config raising, ops_profiles answers [] and in_ops_profile False with container evidence. #2211: ops.yaml of 300,000 list items took 3.5 s before the 1,000,000 character refusal. #2225: a file added only in a hand merge commit is gone after Worktree.rebase_onto, which reports success. #1899 and #2195: read in the source (Gate.remote defaults to None and approve_remote returns; run_cmd and closeout print no --gate).
