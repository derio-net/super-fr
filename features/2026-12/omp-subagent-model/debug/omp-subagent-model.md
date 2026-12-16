<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-subagent-model--omp-subagent-model

<!-- fr:journal kind=repro scope=debug id=f968c1157980 created=2026-12-16T14:01:32+00:00 -->
### f968c1157980 · repro · omp: a mechanical-tier fr-phase-executor ran on the session's model, and fr run status recorded the tier's

Walk3 of #2041 (omp 19.7.0, fr 9.4.5, evidence redacted). Session bound to the feature workspace by `fr isolation attach --harness omp`; the session's own cwd is the base clone on main. In the workspace `fr run dispatch-model --agent fr-phase-executor --json` answers {"model": "anthropic/claude-haiku-4-5"}; in a clone of the same repo on main it answers {"model": null}. The executor's child transcript: session_init.resolvedModel anthropic/claude-opus-5-5, all 11 assistant messages provider anthropic, model claude-opus-5-5. `fr run status` shows the attempt as (omp, anthropic/claude-haiku-4-5): the claim's --model and the tier binding, never the model observed.
