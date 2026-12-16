<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-subagent-model--omp-subagent-model

<!-- fr:journal kind=repro scope=debug id=f968c1157980 created=2026-12-16T14:01:32+00:00 -->
### f968c1157980 · repro · omp: a mechanical-tier fr-phase-executor ran on the session's model, and fr run status recorded the tier's

Walk3 of #2041 (omp 19.7.0, fr 9.4.5, evidence redacted). Session bound to the feature workspace by `fr isolation attach --harness omp`; the session's own cwd is the base clone on main. In the workspace `fr run dispatch-model --agent fr-phase-executor --json` answers {"model": "anthropic/claude-haiku-4-5"}; in a clone of the same repo on main it answers {"model": null}. The executor's child transcript: session_init.resolvedModel anthropic/claude-opus-5-5, all 11 assistant messages provider anthropic, model claude-opus-5-5. `fr run status` shows the attempt as (omp, anthropic/claude-haiku-4-5): the claim's --model and the tier binding, never the model observed.

<!-- fr:journal kind=root-cause scope=debug id=b47299c60764 created=2026-12-16T14:02:35+00:00 -->
### b47299c60764 · root-cause · before_subagent_spawn asks fr in the session's cwd, the base clone on main, where no run is open

packages/fr-omp-extension/src/index.ts before_subagent_spawn calls spawnModelFor(event.agent, cwdOr(ctx), askModel). omp never moves the session directory (its bash runs in it, and fr's shell gate forbids working in the base clone), so the ask runs in the base clone on the default branch and fr answers {"model": null}; spawn-model.ts reads that as 'set nothing' and omp keeps the session model. #2058 fixed the same defect class for session_stop by reading the session binding (boundWorktree(sid)).
