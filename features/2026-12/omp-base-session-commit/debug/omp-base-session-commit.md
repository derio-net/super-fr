<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-base-session-commit--omp-base-session-commit

<!-- fr:journal kind=repro scope=debug id=base-session created=2026-12-23T23:21:06+00:00 -->
### base-session · repro · Selective commit refused after creating a chart from the base checkout (#2208)

Operator-supplied walk, omp 19.8.12 with fr 11.1.3, disposable local origin: start omp at base, load fr-brainstorming, enter fr-wayfinding and create a worktree. The chart passes offline checks there but eval with commit.draft(repo=<absolute worktree>) is refused. Same-id --resume with --cwd still uses base. A new omp session in the existing worktree selectively committed the reviewed, previously untracked chart; D1 was already journaled.

<!-- fr:journal kind=hypothesis scope=debug id=cwd-not-target created=2026-12-23T23:21:23+00:00 -->
### cwd-not-target · hypothesis · Workspace binding and commit target do not move the session

The tool_call handler uses ctx.cwd before eval runs. Compare its code refusal with the selective commit target and the two skills: the missing recovery may be specific to the session directory rather than the worktree or chart.

<!-- fr:journal kind=root-cause scope=debug id=missing-handoff created=2026-12-23T23:21:41+00:00 -->
### missing-handoff · root-cause · The base-session refusal gives shell advice, not an omp handoff

The extension passes the session directory and the literal tool name to the shell guard, not the eval code or commit target. That is intentional. The generic refusal and isolation and wayfinding skills omit the switch to a new session in the existing valid worktree. A shell cd or repo argument cannot relocate eval, and the reported same-id resume retained base. A new session must review prior edits explicitly and cannot inherit an open operator answer.
