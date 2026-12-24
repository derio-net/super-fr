<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-isolation-reaping--batch-isolation-reaping

<!-- fr:journal kind=repro scope=debug id=repro-red created=2026-12-24T23:30:08+00:00 -->
### repro-red · repro · All four defects reproduce on origin/main 0b7a364c9

Real-git tests, 7 failures, one per shape. #2022: commit, land, down, up, gc => merged-by-content/reaped (also with a PR merged before the reopen). #2023: gc with the lock held => [] and no report, so the command prints 'gc: no isolation workspaces.'. #1818: ff-landing, merge base, --no-ff relanding, revert of A => missing=[] (the same with a --no-ff first landing). #2060: down --branch and down --all from inside the worktree leave the sentinel.
