<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-isolation-reaping--batch-isolation-reaping

<!-- fr:journal kind=repro scope=debug id=repro-red created=2026-12-24T23:30:08+00:00 -->
### repro-red · repro · All four defects reproduce on origin/main 0b7a364c9

Real-git tests, 7 failures, one per shape. #2022: commit, land, down, up, gc => merged-by-content/reaped (also with a PR merged before the reopen). #2023: gc with the lock held => [] and no report, so the command prints 'gc: no isolation workspaces.'. #1818: ff-landing, merge base, --no-ff relanding, revert of A => missing=[] (the same with a --no-ff first landing). #2060: down --branch and down --all from inside the worktree leave the sentinel.

<!-- fr:journal kind=root-cause scope=debug id=rc-2022 created=2026-12-24T23:30:24+00:00 -->
### rc-2022 · root-cause · #2022: the content check never asks when the landed work was made

GcSweeper._merged_by_content accepts tip_made_on_branch for any reflog entry, however old. The branch and its reflog outlive 'down', so the evidence of finished work belongs to the previous workspace. The PR path already compares with created_at (_merged_before, gh#844) and then falls through to this check, which does not.

<!-- fr:journal kind=root-cause scope=debug id=rc-2023 created=2026-12-24T23:30:42+00:00 -->
### rc-2023 · root-cause · #2023: a busy gc lock is returned as an empty list

GcSweeper.gc maps BlockingIOError to [], the same value as a host with no workspaces; report is never called, so text and JSON output both read as empty.

<!-- fr:journal kind=root-cause scope=debug id=rc-2060 created=2026-12-24T23:31:23+00:00 -->
### rc-2060 · root-cause · #2060: down matches sentinels against the caller's cwd

down passes _resolve_repo(cwd) to clear_workspace_sentinels, and down --all to clear_repo_sentinels. A sentinel names the base clone, so from inside the worktree nothing matches.

<!-- fr:journal kind=root-cause scope=debug id=rc-1818 created=2026-12-24T23:31:48+00:00 -->
### rc-1818 · root-cause · #1818: _landing_fork stops at a merged base commit that already holds an earlier landing

The walk's fork B came into the branch by a merge and contains the first landing (ff or --no-ff). _fork_point consults start only when the walk ends at the tip, so B..T omits the first landing's changes and their revert is judged by nobody.

<!-- fr:journal kind=decision scope=debug id=four-causes created=2026-12-24T23:37:56+00:00 decided_by=operator -->
### four-causes · decision · Fix all four causes in this one PR; no follow-up work

Investigation found four independent root causes, not one. The operator chose: fix all four in one PR; nothing to change or check before merge or after landing.
