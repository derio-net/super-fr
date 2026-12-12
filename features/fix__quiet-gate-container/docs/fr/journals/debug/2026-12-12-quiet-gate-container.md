<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-quiet-gate-container

<!-- fr:journal kind=repro scope=debug id=repro-batch created=2026-12-12T21:07:59+00:00 -->
### repro-batch · repro · All five issues still hold on main at 8ff879329 (read in code, after #1996)

#1990/#1978: under placement repo fr.ops.gate._act keeps nothing when a stage stops (keep_partial returns on a None artifact checkout), and op and trust entries are written by record_op/grant_trust with no commit. #1991: POST_CREATE sets no credential helper. #1992: _forget_own_stale_entry clears only the entry at the caller's own path. #2001: attest, prove and apply only append to the journal; devcontainer up mounts the fr worktree only. Throwaway container check (gh 2.96.0): plain 'gh auth setup-git' with no token exits 1 and sets nothing; with --hostname github.com --force it exits 0 and 'git credential fill' then answers from GH_TOKEN; 'git commit' there fails with 'Author identity unknown' unless the repo's own config has an identity.
