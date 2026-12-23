<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-base-session-commit--omp-base-session-commit

<!-- fr:journal kind=repro scope=debug id=base-session created=2026-12-23T23:21:06+00:00 -->
### base-session · repro · Selective commit refused after creating a chart from the base checkout (#2208)

Operator-supplied walk, omp 19.8.12 with fr 11.1.3, disposable local origin: start omp at base, load fr-brainstorming, enter fr-wayfinding and create a worktree. The chart passes offline checks there but eval with commit.draft(repo=<absolute worktree>) is refused. Same-id --resume with --cwd still uses base. A new omp session in the existing worktree selectively committed the reviewed, previously untracked chart; D1 was already journaled.
