<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-idle-and-answers--omp-idle-and-answers

<!-- fr:journal kind=repro scope=debug id=repro-idle created=2026-12-16T10:37:14+00:00 -->
### repro-idle · repro · omp: an idle run is not held at stop

gh2041 walk 2026-12-16 (omp 19.7.0, fr 9.4.2), evidence walk1/07: a probe run idle at spec-review (`fr run check --idle` in its worktree exits 3), the main session's turn ends, no fr nudge arrives, the stop goes through. In the base clone on main the same check answers {"idle": false, "reason": "no-run"}.

<!-- fr:journal kind=repro scope=debug id=repro-ask created=2026-12-16T10:37:33+00:00 -->
### repro-ask · repro · omp: an answer given through omp's ask tool is not an answered round

Evidence walk1/06 and walk2/03: round 1 of a brainstorm gate was asked with omp's `ask` and answered at 09:50:30Z; `fr run resolve --step brainstorm` refuses with 'no answered question in this session's transcript since the gate blocked'. The session's only `attribution: user` message is the opening prompt, before the gate.

<!-- fr:journal kind=repro scope=debug id=repro-doc created=2026-12-16T10:37:53+00:00 -->
### repro-doc · repro · docs/omp.md: a pin before resolve is not stripped, omp refuses the call first

Evidence walk1/02 call 6: `export FR_HARNESS_FR=... FR_HARNESS=omp; resolve ...` written by the model is refused by omp's pending-preview check ('does not finalize the pending ast_edit preview') before the extension's tool_call rewrite runs. The preview stays pending; a plain resend of `resolve ...` applies it.

<!-- fr:journal kind=root-cause scope=debug id=rc-idle created=2026-12-16T10:38:42+00:00 -->
### rc-idle · root-cause · session_stop asks fr in the session's cwd, which on omp is the base clone; the session's binding is never read

packages/fr-omp-extension/src/index.ts session_stop calls idleNudgeFor(checkIdle, cwdOr(ctx), ...). omp's bash never moves the session directory and fr's shell gate forbids working in the base clone, so cwd is the base clone on main and `fr run check --idle` (no run id) reads only main's runs: no-run. The Claude Code Stop hook reads ~/.cache/fr/sessions/<session-id>.json's `worktree` instead (NOT the payload cwd: 'an orchestrator sits in the base clone'). The walk session's binding file existed and named the workspace, so the hook's rule would have found the run.

<!-- fr:journal kind=root-cause scope=debug id=rc-ask created=2026-12-16T10:38:57+00:00 -->
### rc-ask · root-cause · OmpSession.answered_rounds counts only attribution:user messages; omp's ask answer is a toolResult

fr.run.observed.OmpSession.answered_rounds reads omp_store.OmpFile.user_messages(), which keeps role:user + attribution:user. omp 19.7.0 records an `ask` round as an assistant toolCall (name ask, arguments {i, html}), a tool_execution_start custom record and a toolResult (toolName ask, isError false, details.answers[] of {name, question, answer}); no user message. So no answered round exists for the gate. OMP_OPERATOR_ROUND_NOTE and docs/omp.md state the old assumption ('ask record never captured').

<!-- fr:journal kind=root-cause scope=debug id=rc-doc created=2026-12-16T10:39:16+00:00 -->
### rc-doc · root-cause · docs/omp.md claims a pinned resolve is un-pinned by the extension; omp's pending-preview check runs first

index.ts does strip a model-written pin from a whole resolve/reject/propose command, but on omp 19.7.0 the pending-preview check refuses the call before the extension's tool_call handler runs (walk1/02 call 6). The strip therefore never helps the pending-preview case; the session is not wedged and a plain resend finalizes. No code change follows from the evidence: the doc is corrected.

<!-- fr:journal kind=finding scope=debug id=f-idle created=2026-12-16T10:58:46+00:00 state=fixed -->
### f-idle · finding [fixed] · omp session_stop asks fr in the session's bound workspace

fr-harness-core/src/binding.ts boundWorktree(sid) reads ${FR_SESSIONS_DIR:-$HOME/.cache/fr/sessions}/<sid>.json's `worktree` (only while it is a directory), as fr-run-idle-guard.sh does; fr-omp-extension's idleDirectory uses it, else the session cwd only when markerValid(cwd), else asks nothing. Pinned by packages/fr-omp-extension/test/session.test.ts 'a bound session in the base clone is asked about its workspace…' (red before: asked in the base clone) and the unbound/foreign/gone binding cases; core: test/binding.test.ts. Bundle rebuilt, --check clean.

<!-- fr:journal kind=finding scope=debug id=f-ask created=2026-12-16T10:59:02+00:00 state=fixed -->
### f-ask · finding [fixed] · an answered omp ask is an answered round; a declined or cancelled one is not

omp_store.ask_answers is an allowlist (ask result, not isError, details.answers list, non-blank string answer); OmpSession.answered_rounds runs the shared round rule (telemetry.question_rounds_at, todo neutral) over ask calls and merges typed-message rounds by start time. Question text = each answered legend only (security review: hidden form HTML must not carry an announcement or request id). Fixture tests/fixtures/omp/ask/ask-round.jsonl taken from the walk's session store (thinking dropped, no third-party identity present); tests/unit/test_run_observed_omp_ask.py (red before on the captured round).

<!-- fr:journal kind=finding scope=debug id=f-doc created=2026-12-16T10:59:22+00:00 state=fixed -->
### f-doc · finding [fixed] · docs/omp.md says what omp really does with a pinned resolve

The pin bullet now says omp refuses a pinned resolve/reject while a preview is pending, before the extension sees it, and that a plain resend finalizes; no code change (the evidence shows no wedge). The operator-gate bullet, the idle-guard bullet, the not-proven list, parity.yaml's omp notes and fr-goal's omp question clause now state the ask rule.
