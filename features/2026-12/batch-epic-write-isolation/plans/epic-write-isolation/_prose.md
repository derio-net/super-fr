# Epic writes beside other sessions' unpublished work

One phase. The writer, the moved space it reads through, the owner's later push and the published
reads are one change: without the reads, a decision that was just recorded would look lost.

Order: the temporary worktree, the moved space, the writer, the owner's publication, the reads, then
the scenario and the page. The writer is the risk. Every test of it runs on real git repositories,
under quiet and stealth, and compares the shared worktree's commits, index and files before and after.

Read before starting: the spec, `packages/fr/src/fr/epic/root.py`, `fr/placement/{quiet,stealth,own,merged,unconverted}.py`,
`fr/git_policy/{push,vouch,boundaries}.py` and `tests/unit/epic_root_repos.py`.

Never test on this host's real `fr` worktree: other sessions' unpublished commits are in it.
