<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-root-identity--placement-root-identity

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-19T17:28:56+00:00 -->
### repro · repro · Attached placement reads can raise ValueError (#2122)

Reported: create linked worktrees below a parent whose spelling differs in case from its registered path on a case-insensitive volume. In an attached workspace, run `fr validate artifacts` with merged features on the quiet branch. `_rel` raises instead of reading their history. Detached reads use a snapshot.
