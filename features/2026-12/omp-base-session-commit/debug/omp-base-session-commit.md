<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-base-session-commit--omp-base-session-commit

<!-- fr:journal kind=repro scope=debug id=base-session created=2026-12-23T23:21:06+00:00 -->
### base-session · repro · Selective commit refused after creating a chart from the base checkout (#2208)

Operator-supplied walk, omp 19.8.12 with fr 11.1.3, disposable local origin: start omp at base, load fr-brainstorming, enter fr-wayfinding and create a worktree. The chart passes offline checks there but eval with commit.draft(repo=<absolute worktree>) is refused. Same-id --resume with --cwd still uses base. A new omp session in the existing worktree selectively committed the reviewed, previously untracked chart; D1 was already journaled.

<!-- fr:journal kind=hypothesis scope=debug id=cwd-not-target created=2026-12-23T23:21:23+00:00 -->
### cwd-not-target · hypothesis · Workspace binding and commit target do not move the session

The tool_call handler uses ctx.cwd before eval runs. Compare its code refusal with the selective commit target and the two skills: the missing recovery may be specific to the session directory rather than the worktree or chart.
