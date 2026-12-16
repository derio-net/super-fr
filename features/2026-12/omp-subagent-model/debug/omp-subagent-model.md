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

<!-- fr:journal kind=ruled-out scope=debug id=d37913558679 created=2026-12-16T14:04:29+00:00 -->
### d37913558679 · ruled-out · isolation down leaving the sentinel is not omp-specific

isolation_cmd.down passes root = the resolved --repo (default: the cwd) to clear_workspace_sentinels, which compares it with the sentinel's repo_root (the base clone toplevel). Run from inside the workspace, root is the worktree path, so no sentinel matches and none is cleared. Reproduced with a scratch copy of test_sentinel_liveness::test_down_through_the_real_cli_retires_the_sentinel run with cwd=worktree and no --repo: the sentinel survives. Every harness hits it, so it is filed as its own issue, not fixed here.

<!-- fr:journal kind=decision scope=debug id=9feca0b17453 created=2026-12-16T14:19:37+00:00 decided_by=agent -->
### 9feca0b17453 · decision · An unbound omp session is not asked for a subagent's model: omp keeps its own

Same rule as session_stop since #2058: the binding alone names the workspace (session_start binds a session that starts in one), an unbound session's directory holds no run fr dispatched from, and reading a binding file costs no git call, so the handler stays inside its budget. A subagent that spawns uses its nearest bound ancestor's binding. Pinned by packages/fr-omp-extension/test/session.test.ts 'an unbound session is never asked, in the base clone or in a workspace'.

<!-- fr:journal kind=finding scope=debug id=omp-spawn-bound-workspace created=2026-12-16T14:21:26+00:00 state=fixed -->
### omp-spawn-bound-workspace · finding [fixed] · before_subagent_spawn asks fr run dispatch-model in the session's bound workspace

packages/fr-omp-extension/src/index.ts: spawnWorkspace(sid) (own binding, else nearest bound ancestor's) replaces cwdOr(ctx); bundle plugins/super-fr/hooks/pre/fr-omp.js rebuilt. Failing first: session.test.ts 'a bound session in the base clone is asked about its workspace, and the executor spawns on fr's model' (asked [fr-phase-executor, base] before the fix), plus the unbound, foreign, reaped-binding and subagent cases.

<!-- fr:journal kind=finding scope=debug id=omp-observed-subagent-model created=2026-12-16T14:23:29+00:00 state=fixed -->
### omp-observed-subagent-model · finding [fixed] · fr run resolve records the model an omp child's own file says ran

fr.run.omp_store.ran_model (last real assistant message, provider/model) and an omp branch in fr.run.telemetry.subagent_model, found through observed_session(...).child(agent). gh#637's observed_model rule then replaces the claim and warns against the binding. Failing first: tests/unit/test_run_observed_omp_model.py, incl. test_resolve_records_the_observed_model_over_the_claim_and_says_so (model stayed anthropic/claude-haiku-4-5 before the fix).

<!-- fr:journal kind=finding scope=debug id=omp-docs-walk3 created=2026-12-16T14:25:47+00:00 state=fixed -->
### omp-docs-walk3 · finding [fixed] · docs and skills no longer say a cancelled ask and the omp idle hold were never seen

docs/omp.md (answers; Phases and subagents), fr-goal SKILL (questions clause, §6 idle guard), fr-init SKILL, parity.yaml, omp_store.ask_answers docstring. The captured cancel is pinned: tests/fixtures/omp/ask/ask-cancel.jsonl and test_run_observed_omp_ask.py::test_the_captured_cancel_is_no_answer. Mirrors synced (sync-opencode, sync-hermes).

<!-- fr:journal kind=finding scope=debug id=omp-sentinel-down-filed created=2026-12-16T14:27:10+00:00 state=fixed -->
### omp-sentinel-down-filed · finding [fixed] · isolation down from inside a workspace leaves the sentinel: filed as #2060

Not omp-specific (the cwd is compared with the sentinel's base-clone repo_root on every harness), so filed per the brief: https://github.com/derio-net/super-fr/issues/2060 (Part of #1934).

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T14:32:49+00:00 -->
### review-1 · review · One reviewer over the fix (spawn model, observed omp model, docs): five findings

feature-dev:code-reviewer over git diff 24531f0fbd..HEAD, confined to the worktree, the omp extension, fr.run's observed/telemetry/omp_store and the walk3 evidence. Raised d-r1..d-r5.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T14:32:49+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · docs/omp.md still said no live omp session ran the subagent surfaces, contradicting walk3 and the page's reviewed line

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T14:32:49+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · docs/omp.md said fr prints both models whenever the file differs; brief.py warns only on a model-family difference

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-16T14:32:49+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · before_subagent_spawn drops the cwd fallback: a session started in a valid workspace whose async attach failed now gets no model

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-16T14:32:49+00:00 state=open review_scope=out -->
### d-r4 · finding [open] (reviewer: out of scope) · omp_store.child_file catches only OSError around Path.resolve; a NUL in parentSession raises ValueError out of subagent_model

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-16T14:32:49+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · no omp end-to-end test through observed_model (warning and model replacement)

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T14:32:49+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: docs/omp.md still said no live omp session ran the subagent surfaces, contradicting walk3 and the page's reviewed line

docs/omp.md now names what walk3 ran live (gates, idle hold, ask round and cancel, a task executor) and that the model fix has not run live yet (commit 0647685629).

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T14:32:49+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: docs/omp.md said fr prints both models whenever the file differs; brief.py warns only on a model-family difference

docs/omp.md now says fr prints both models when their family differs, as brief.observed_model does (commit 0647685629).

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-16T14:32:49+00:00 state=refuted resolves=d-r3 -->
### d-r3-resolved · finding [refuted] · resolves d-r3: before_subagent_spawn drops the cwd fallback: a session started in a valid workspace whose async attach failed now gets no model

Deliberate and pinned (session.test.ts 'an unbound session is never asked, in the base clone or in a workspace'). A cwd fallback needs markerValid's git calls in the spawn handler, which #2058's review (d-r3 there) rejected for session_stop for the same budget reason; the two handlers keep one rule. On omp the session's directory is the base clone in practice, and a session that starts in a workspace is bound by session_start before any model turn can spawn (the reviewer found no race). A bind that fails silently harms session_stop equally; that is session_start's concern, not this fix's.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-16T14:32:49+00:00 state=open resolves=d-r4 out_of_scope=true -->
### d-r4-resolved · finding [out-of-scope] · resolves d-r4: omp_store.child_file catches only OSError around Path.resolve; a NUL in parentSession raises ValueError out of subagent_model

Pre-existing in omp_store.child_file (OSError-only catch around Path.resolve); the session file is omp-written. Filed with fr journal file.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-16T14:32:49+00:00 state=refuted resolves=d-r5 -->
### d-r5-resolved · finding [refuted] · resolves d-r5: no omp end-to-end test through observed_model (warning and model replacement)

tests/unit/test_run_observed_omp_model.py::test_resolve_records_the_observed_model_over_the_claim_and_says_so drives fr.run.brief.observed_model on omp over the captured layout with the walk3 attempt (agent, session, tier, bound and claimed model) and asserts the replacement and the family-mismatch warning; it failed before the fix.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved-2 created=2026-12-16T14:34:49+00:00 state=open resolves=d-r4 tracked_by=https://github.com/derio-net/super-fr/issues/2061 -->
### d-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2061] · resolves d-r4: omp_store.child_file catches only OSError around Path.resolve; a NUL in parentSession raises ValueError out of subagent_model

Filed at deliver as https://github.com/derio-net/super-fr/issues/2061.

<!-- fr:journal kind=finding scope=debug id=t8-r1 created=2026-12-16T15:04:20+00:00 state=fixed review_scope=in -->
### t8-r1 · finding [fixed] (reviewer: in scope) · ran_model dropped the provider of a model id that holds a slash (openrouter/anthropic/...)

From t8's independent review of #2062. omp_store.ran_model now joins provider/model whenever the message names a provider. Failing first: test_run_observed_omp_model.py::test_a_model_id_with_a_slash_keeps_its_provider.

<!-- fr:journal kind=finding scope=debug id=t8-r2 created=2026-12-16T15:04:52+00:00 state=fixed review_scope=in -->
### t8-r2 · finding [fixed] (reviewer: in scope) · ran_model counted an aborted or errored assistant record that served nothing as the model that ran

From t8's review. omp_store._served_nothing skips stopReason aborted|error and a usage of zero tokens (walk3 07-ask-cancel-records.jsonl captured one). Failing first: test_an_aborted_or_errored_answer_is_no_model_that_ran[aborted|error], test_an_answer_with_no_tokens_served_is_no_model_that_ran.

<!-- fr:journal kind=finding scope=debug id=t8-r3 created=2026-12-16T15:05:22+00:00 state=fixed review_scope=in -->
### t8-r3 · finding [fixed] (reviewer: in scope) · a NUL in a child's parentSession raised ValueError out of subagent_model into fr run resolve

From t8's review. telemetry._omp_subagent_model catches OSError and ValueError and reads the child as unobservable; #2061 stays open for omp_store.child_file itself. Failing first: test_a_nul_in_the_childs_parent_never_raises_out_of_resolve.
