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

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T11:09:46+00:00 -->
### review-1 · review · independent review of the omp idle and ask fix: five in-scope findings, all fixed

One reviewer (general-purpose agent), read-only over 7f1d3355a6e8..6c70c94273, the walk evidence and this journal. It ran `build-ts.sh omp --check`, both bun suites and the omp pytest modules, all green. It confirmed the binding reader matches fr-run-idle-guard.sh, the question_rounds refactor preserves Claude Code and OpenCode behaviour, the ask reader needs the call's own name and a non-error non-blank answer, the fixture carries no third-party identity, and the pinned-resolve evidence supports a docs-only fix. Findings d-r1..d-r5, all `in`.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T11:09:46+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · omp idle nudge omits the bound workspace; the base-clone session runs `fr run advance` where the run does not live

The Claude Code hook says "run <next> now, in <worktree>"; idleNudge carried no directory.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T11:09:46+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · docs and skill state "a declined or cancelled ask is no answer" as fact, though those records were never captured

A cancel that returned a form's pre-checked defaults with isError false would count; a pre-checked `Approve <id>` would satisfy git_policy.ask.approves.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-16T11:09:46+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · idleDirectory's synchronous markerValid git calls run outside budgetMs

Up to 3 git calls at 5 s each before the bounded idle check, so session_stop could exceed omp's 30 s handler budget.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-16T11:09:46+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · typed operator messages count as rounds beside ask rounds

Chat after an answered ask reads as round 2; a typed message before the ask becomes round 1 with no question text.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-16T11:09:46+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · the fr-goal skill and docs/omp.md dropped the Hermes-style fallback for an omp session where `ask` cannot run

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T11:09:46+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: omp idle nudge omits the bound workspace; the base-clone session runs `fr run advance` where the run does not live

idleNudge takes an optional directory; idleNudgeFor(..., nameDirectory) names it; the omp extension passes true. Pinned by fr-omp-extension test/session.test.ts (the block contains "now, in <workspace>,") and fr-harness-core test/idle.test.ts. Commit 2931bf3f8a.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T11:09:46+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: docs and skill state "a declined or cancelled ask is no answer" as fact, though those records were never captured

docs/omp.md, parity.yaml and the fr-goal skill now say omp's declined or cancelled ask was not captured and that the rule is an allowlist (failed, pending or blank is no answer, pinned by test_run_observed_omp_ask.py), and tell the agent never to pre-check an option of an approving question, so a returned default cannot read as an approval. The live capture of a declined and a cancelled ask belongs to the re-walk the parity note names as owed. Commit 2931bf3f8a.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-16T11:09:46+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: idleDirectory's synchronous markerValid git calls run outside budgetMs

The markerValid fallback is gone; session_stop reads the binding alone (one file read, no git), as fr-run-idle-guard.sh does; session_start binds a session that starts in a workspace. Test "an unbound session is never asked, even in a workspace". Commit 2931bf3f8a.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-16T11:09:46+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: typed operator messages count as rounds beside ask rounds

OmpSession.answered_rounds returns the ask rounds whenever one was answered since the gate; only with none do typed messages count (the non-interactive fallback). Tests test_a_typed_message_before_an_answered_ask_is_no_round_of_its_own, test_chat_after_an_answered_ask_is_no_second_round, test_with_no_answered_ask_a_typed_message_is_still_the_answer. Commit 2931bf3f8a.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-16T11:09:46+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: the fr-goal skill and docs/omp.md dropped the Hermes-style fallback for an omp session where `ask` cannot run

The skill's omp clause and docs/omp.md ("No `ask`") restore the Hermes rule for a session where ask cannot run, with fr counting a user-attributed message only while no ask was answered. Commit 2931bf3f8a.

<!-- fr:journal kind=finding scope=debug id=t8-timedout created=2026-12-16T11:45:21+00:00 state=fixed -->
### t8-timedout · finding [fixed] · a timed-out omp ask counted as the operator's answer (t8 adversarial review, must-fix)

omp 19.7.0's ask.timeout submits the model's pre-checked values as details {answers, timedOut: true}, no isError; ask_answers counted it, so a pre-checked Approve <id> approved a push. Fixed in 3fd1591769: timedOut must be exactly false, details keys allowlisted (answers, notes, timedOut). Tests: test_run_observed_omp_ask.py _timed_out*, _unknown_details_key, test_a_timed_out_approval_never_approves. A project .omp/config.yml sets ask.timeout (omp config get read 15 from one), so a model could turn the timer on; the rule covers it.

<!-- fr:journal kind=finding scope=debug id=t8-nits created=2026-12-16T11:45:35+00:00 state=fixed -->
### t8-nits · finding [fixed] · t8 nits: question-text claim softened, answer-form variants pinned, reopened-scope documented

omp_store.ask_question_texts, docs/omp.md and the fr-goal skill now say omp reports the question from its legend, else other text of the form (no 'never the HTML' claim). Variant tests: cancel as isError, multi-select ', '-joined, 'Other: <text>', Yes/No (a No never approves). docs/omp.md and parity.yaml: option labels are not read, so an answer-reopened-scope round 2 is always taken as claimed on omp.
