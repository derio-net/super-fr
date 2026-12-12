<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-quiet-gate-container

<!-- fr:journal kind=repro scope=debug id=repro-batch created=2026-12-12T21:07:59+00:00 -->
### repro-batch · repro · All five issues still hold on main at 8ff879329 (read in code, after #1996)

#1990/#1978: under placement repo fr.ops.gate._act keeps nothing when a stage stops (keep_partial returns on a None artifact checkout), and op and trust entries are written by record_op/grant_trust with no commit. #1991: POST_CREATE sets no credential helper. #1992: _forget_own_stale_entry clears only the entry at the caller's own path. #2001: attest, prove and apply only append to the journal; devcontainer up mounts the fr worktree only. Throwaway container check (gh 2.96.0): plain 'gh auth setup-git' with no token exits 1 and sets nothing; with --hostname github.com --force it exits 0 and 'git credential fill' then answers from GH_TOKEN; 'git commit' there fails with 'Author identity unknown' unless the repo's own config has an identity.

<!-- fr:journal kind=root-cause scope=debug id=rc-uncommitted created=2026-12-12T21:08:10+00:00 -->
### rc-uncommitted · root-cause · Op and trust records are written by one process and committed by another, only when a stage finishes (#1990, #1978, half of #2001)

fr ops apply/attest/prove/trust append to the plan journal and return; the gate commits at finish. Anything in between (a later op that wants a clean tree, the stage-3 rebase, require_clean at the next stage) sees a dirty tree. Fix at the writer: each record is committed when written, and quiet container evidence is pushed. Backstop in the gate: commit before each apply and when a stage stops, under repo too.

<!-- fr:journal kind=root-cause scope=debug id=rc-credential created=2026-12-12T21:08:21+00:00 -->
### rc-credential · root-cause · The scaffolded profile never points git at gh, so GH_TOKEN in the container does not reach git push (#1991)

<!-- fr:journal kind=root-cause scope=debug id=rc-home-path created=2026-12-12T21:08:31+00:00 -->
### rc-home-path · root-cause · The quiet worktree path derives from HOME, which differs between host and container, while registrations live in the shared git dir (#1992, other half of #2001)

#1992: the container registers fr at its own HOME and the host only forgets an entry at its own path. #2001: config_space derives fr-config from HOME, nothing mounts it, and a missing file reads as no configuration.

<!-- fr:journal kind=ruled-out scope=debug id=ro-global-prune created=2026-12-12T21:08:42+00:00 -->
### ro-global-prune · ruled-out · git worktree prune, or forgetting an unreachable entry from inside a container

pr1431-n1: the container cannot see the host's worktrees, so a path missing there may be live on the host. Only the host (no container evidence) may forget, and only a registration of fr's own quiet path shape for that branch.

<!-- fr:journal kind=finding scope=debug id=fix-records created=2026-12-12T21:38:27+00:00 state=fixed -->
### fix-records · finding [fixed] · Every op, proof and trust record is committed by the command that writes it; the gate commits what is left before an op, before its rebase and on a stop (#1990, #1978, #2001)

fr/ops/record_commit.py plus placement_writes.keep_partial under repo. A journal dirty before the write is never committed (it would launder a stray edit past require_clean). Under quiet only a post-merge record is pushed. Tests: test_ops_records_committed.py, test_ops_gate_records.py.

<!-- fr:journal kind=finding scope=debug id=fix-rebase-twice created=2026-12-12T21:38:41+00:00 state=fixed -->
### fix-rebase-twice · finding [fixed] · Stage 3 can run its rebase again after it stopped: it replayed the default branch's own commits, which conflict once the branch moved on

Found while fixing #1978: rebase --onto main <pinned PR head> the second time replays main's commits since that head. Worktree.rebase_onto now starts from the merge base with the new base when the pin no longer bounds the branch. A recorded push that the branch still holds no longer refuses when a record was committed on top. Tests: test_ops_gate_records.py.

<!-- fr:journal kind=finding scope=debug id=fix-credentials created=2026-12-12T21:38:55+00:00 state=fixed -->
### fix-credentials · finding [fixed] · An ops profile's postCreate points git at gh; .devcontainer/ops regenerated (#1991)

gh auth setup-git --hostname <host> --force || true, before the install, GitHub only. Plain setup-git (the issue's proposal) exits 1 and sets nothing when no token is present at create time, so the forced form is used. Tests: test_ops_profile.py.

<!-- fr:journal kind=finding scope=debug id=fix-home-paths created=2026-12-12T21:39:09+00:00 state=fixed -->
### fix-home-paths · finding [fixed] · The host drops a quiet worktree entry a container registered at its own home (#1992); a gate container mounts and reads fr-config beside the fr worktree (#2001)

quiet._forget_unreachable_holder: never in a container, never a locked entry, never a path that is not .cache/fr/worktrees/<this repo>/<branch>. acts_for.mount_args and recorded.recorded_config. Mounted read-write: the devcontainer CLI's --mount has no readonly option, and the container already holds the shared git dir read-write. Tests: test_placement_quiet_prune.py, test_isolation_artifact_mount.py.
