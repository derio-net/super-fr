<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-subagent-model--omp-subagent-model

<!-- fr:journal kind=repro scope=debug id=f968c1157980 created=2026-12-16T14:01:32+00:00 -->
### f968c1157980 · repro · omp: a mechanical-tier fr-phase-executor ran on the session's model, and fr run status recorded the tier's

Walk3 of #2041 (omp 19.7.0, fr 9.4.5, evidence redacted). Session bound to the feature workspace by `fr isolation attach --harness omp`; the session's own cwd is the base clone on main. In the workspace `fr run dispatch-model --agent fr-phase-executor --json` answers {"model": "anthropic/claude-haiku-4-5"}; in a clone of the same repo on main it answers {"model": null}. The executor's child transcript: session_init.resolvedModel anthropic/claude-opus-5-5, all 11 assistant messages provider anthropic, model claude-opus-5-5. `fr run status` shows the attempt as (omp, anthropic/claude-haiku-4-5): the claim's --model and the tier binding, never the model observed.

<!-- fr:journal kind=root-cause scope=debug id=b47299c60764 created=2026-12-16T14:02:35+00:00 -->
### b47299c60764 · root-cause · before_subagent_spawn asks fr in the session's cwd, the base clone on main, where no run is open

packages/fr-omp-extension/src/index.ts before_subagent_spawn calls spawnModelFor(event.agent, cwdOr(ctx), askModel). omp never moves the session directory (its bash runs in it, and fr's shell gate forbids working in the base clone), so the ask runs in the base clone on the default branch and fr answers {"model": null}; spawn-model.ts reads that as 'set nothing' and omp keeps the session model. #2058 fixed the same defect class for session_stop by reading the session binding (boundWorktree(sid)).

<!-- fr:journal kind=discovery scope=debug id=85a7ba6e38ec created=2026-12-16T14:03:08+00:00 -->
### 85a7ba6e38ec · discovery · omp 19.7.0 honours {model} from before_subagent_spawn, as a provider/id pattern

Read from omp's own bundled source (the 19.7.0 binary's embedded JS): ExtensionRunner.emitBeforeSubagentSpawn keeps the last handler answer whose model is not undefined ({model, note}); the task preflight then does modelOverride = na(answer.model, settings), where na splits on commas and ga resolves each pattern: a pattern that is no role alias returns as itself. So 'anthropic/claude-haiku-4-5' becomes modelOverride ['anthropic/claude-haiku-4-5'] and wins over the agent's own model. A {block, reason} answer refuses the spawn; nothing returned keeps omp's choice.

<!-- fr:journal kind=root-cause scope=debug id=8752176d8f60 created=2026-12-16T14:03:40+00:00 -->
### 8752176d8f60 · root-cause · subagent_model observes only Claude Code, so an omp attempt keeps the claimed model

fr.run.brief.observed_model (resolve) replaces an attempt's model with what the child's transcript shows, warning when it differs from the binding (gh#637). Its reader fr.run.telemetry.subagent_model returns None for every harness but Claude Code, so on omp the claim's --model (the tier's) stays as the attempt's model and fr run status shows a model that never ran. fr already finds an omp child's own file (fr.run.observed.OmpSession.child -> OmpFile.child_file).
