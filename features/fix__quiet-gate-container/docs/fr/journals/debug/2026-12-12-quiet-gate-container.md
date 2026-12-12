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

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · The host deleted a container's fr worktree entry and reused its admin name, so two trees shared one index and a later container commit reverted host evidence; an unreadable live worktree was dropped too

Found by the independent reviewer, reproduced by running.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · rebase_onto replayed squash-merged PR commits, or conflicted, when main had been merged into the ops branch before stage 3

Reproduced against the branch and the base; the base handled it.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · A push timeout, or a git that cannot answer the identity question, replaced the result of a recorded op with a traceback

Reproduced by fault injection.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · An op that moves the placement exited 2 without saying what ran; the handler written for that case never ran

Reproduced with an op that pushes the quiet switch. The base did the same.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The pin --artifact-pin accepts now lands after stage 1's separately committed op records

Reproduced by calling required_pin on a made history.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · A stealth push refused in the middle of an apply hid the ops that had run

Reproduced by fault injection.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · One failed commit left every later record of the command uncommitted, with a false reason

Reproduced by fault injection.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · False statements in the new prose (a function that does not exist, what is pushed when, what stealth keeps)

Found by reading.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · A relative gitdir was read against the working directory, so a live fr worktree of another home on the same host was detached

Second pass, reproduced with worktree.useRelativePaths.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · apply still hid what ran when the recorder raised anything but a SettingsError

Second pass, reproduced with an op that removes its own plan directory.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-12T22:30:58+00:00 state=open review_scope=out -->
### d-r11 · finding [open] (reviewer: out of scope) · The stage-3 rebase can bring back a commit that main has since reverted, when the PR was squash-merged and main was merged into the ops branch by hand

Second pass, reproduced; the base behaves the same. Suggested fix: replay only the commits that neither the cut nor the new base holds.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-12T22:30:58+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · The d-r9 fix let a container delete the host's live fr entry when git records relative paths

Third pass, reproduced by simulating the mount. The base refused.

<!-- fr:journal kind=review scope=debug id=review-batch created=2026-12-12T22:30:58+00:00 -->
### review-batch · review · One independent adversarial reviewer, three passes over the fix: 12 findings, 11 in scope and 1 out of scope

First pass d-r1 to d-r8, second pass d-r9 to d-r11, third pass d-r12, with reproductions in throwaway repositories. Every in-scope finding is fixed but d-r5, refuted with the reviewer's agreement. The fix of d-r12 came after the last pass: it restores the function to its text on main and is pinned by a test that failed first.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: The host deleted a container's fr worktree entry and reused its admin name, so two trees shared one index and a later container commit reverted host evidence; an unreadable live worktree was dropped too

The entry is detached at its commit and kept, and only a real not-found counts as absent. Tests: test_a_container_that_comes_back_never_shares_the_hosts_worktree, test_a_worktree_this_user_may_not_look_at_keeps_its_branch.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: rebase_onto replayed squash-merged PR commits, or conflicted, when main had been merged into the ops branch before stage 3

The base moves only when the cut is not in HEAD, or the new base holds it. Test: test_stage_3s_rebase_never_replays_a_squashed_pr_after_main_was_merged_in.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: A push timeout, or a git that cannot answer the identity question, replaced the result of a recorded op with a traceback

Every commit or push failure but the stealth one is a stderr line. Tests: test_a_push_that_times_out_never_replaces_the_result, test_a_git_that_cannot_name_its_identity_never_loses_the_result.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: An op that moves the placement exited 2 without saying what ran; the handler written for that case never ran

apply reports the steps and the unrecorded result, exit 2. Recording in such a workspace stays impossible by design (its placement is sticky). Test: test_an_apply_whose_record_is_refused_still_says_what_ran.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-12T22:30:58+00:00 state=refuted resolves=d-r5 -->
### d-r5-resolved · finding [refuted] · resolves d-r5: The pin --artifact-pin accepts now lands after stage 1's separately committed op records

Stage 1 records its pin before it runs or records anything, so this pin is chosen by hand only for a stage that ran before pins existed, whose op records share the ledger entry's commit. After a lost host state the records stop counting, which fails closed. Stepping over op-record commits would let the feature run's own evidence count. The reviewer checked and accepted this; the docstring of required_pin states it.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: A stealth push refused in the middle of an apply hid the ops that had run

Same change and test as d-r4, with StealthPushError.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: One failed commit left every later record of the command uncommitted, with a false reason

The command remembers the exact bytes it left uncommitted and commits them with its next record. Test: test_the_next_record_commits_what_a_failed_commit_left.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: False statements in the new prose (a function that does not exist, what is pushed when, what stealth keeps)

record_commit.py, docs/ops.md and docs/explainers/fr-isolation.md corrected; the reviewer re-read them.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: A relative gitdir was read against the working directory, so a live fr worktree of another home on the same host was detached

The path is joined to the entry. Test: test_a_live_worktree_registered_by_a_relative_path_keeps_its_branch.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: apply still hid what ran when the recorder raised anything but a SettingsError

Any exception of the recorder is reported beside the steps. Test: the ValueError case of test_an_apply_whose_record_is_refused_still_says_what_ran.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-12T22:30:58+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: The d-r9 fix let a container delete the host's live fr entry when git records relative paths

_forget_own_stale_entry is again exactly what main has; only the host-side release reads a relative path from the entry. Test: test_a_container_never_clears_the_hosts_relative_entry.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-12T22:30:58+00:00 state=open resolves=d-r11 out_of_scope=true -->
### d-r11-resolved · finding [out-of-scope] · resolves d-r11: The stage-3 rebase can bring back a commit that main has since reverted, when the PR was squash-merged and main was merged into the ops branch by hand

The base code gives the same result for this history, so this change did not cause it. Filed as its own issue before deliver.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved-2 created=2026-12-12T22:31:32+00:00 state=open resolves=d-r11 tracked_by=https://github.com/derio-net/super-fr/issues/2012 -->
### d-r11-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2012] · resolves d-r11: The stage-3 rebase can bring back a commit that main has since reverted, when the PR was squash-merged and main was merged into the ops branch by hand

Filed at deliver as https://github.com/derio-net/super-fr/issues/2012.
