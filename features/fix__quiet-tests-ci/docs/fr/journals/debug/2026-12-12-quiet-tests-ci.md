<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-quiet-tests-ci

<!-- fr:journal kind=repro scope=debug id=repro-batch created=2026-12-12T21:13:22+00:00 -->
### repro-batch · repro · What each of the four issues still does on main at v9.2.1

Checked on ba91a34ec (9.2.1).
- #1993: both named tests pass, on the host whose quiet worktrees exist (234 passed over the five files of this batch).
- #1965: the idle guard's child fr, started with no FR_* variable at all, reads version 9.2.1 and transition.refusing() True.
- #1966: true. The validator test asserts exit 0 and the absence of a branch and a worktree; a child fr that crashes gives the same three answers.
- #1974: true. PR #1754 is red on docs-check and two test shards; no hand edit has been pushed to it.
