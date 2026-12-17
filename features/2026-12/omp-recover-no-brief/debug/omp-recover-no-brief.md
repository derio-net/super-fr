<!-- fr:journal-schema=5 -->
# Journal: 2026-12-omp-recover-no-brief--omp-recover-no-brief

<!-- fr:journal kind=repro scope=debug id=2cbace2e3977 created=2026-12-16T23:31:03+00:00 -->
### 2cbace2e3977 · repro · omp --recover under hc launches omp --restore with the HOLD brief; omp 19.7.0 refuses it

Walk (issue #2077): `fr triage batch replace hc-omp --recover --harness omp ...` fails at submission-uncertain; the new terminal shows `Error: --restore takes no prompt: the session goes on with its interrupted turn.` and sits at a shell. `omp --help` (19.7.0, read on this host): `--restore` resumes as --resume does, then goes on with what the last process left unfinished. Code: `hc_replacement.Recovery.prepare` sets `brief = omp.brief(target)`, which is the HOLD for a recovery_hold target; `Recovery.execute` builds `hc_session.launch_line(..., brief, resume=True)` -> `omp --restore <id> --model m -- "$p"`. Same shape in `Operation.prepare`/`_launch` (in-place) when the previous descriptor carries recovery_hold (a recovered omp replaced in place).

<!-- fr:journal kind=hypothesis scope=debug id=61af6aa19175 created=2026-12-16T23:31:26+00:00 -->
### 61af6aa19175 · hypothesis · the HOLD must be submitted after the restore takes input, as classic herdr recovery does

Classic `replacement.Operation._target_execution`: launch `--restore` with no brief, observe, target-ready, then `omp.wait_input` and submit the HOLD. hc's Recovery.execute and Operation._launch put it on the launch line instead. Tests in test_hc_replacement.py encode the bug (assert argv ends `--`, BRIEF for omp); the fake omp stub accepts any argv, unlike omp 19.7.0.

<!-- fr:journal kind=root-cause scope=debug id=87d7dd131d6c created=2026-12-16T23:34:19+00:00 -->
### 87d7dd131d6c · root-cause · hc omp restore paths put the HOLD on --restore's argv, which omp 19.7.0 refuses

Recovery.execute (launch_line with the brief, resume=True) and Operation._launch (brief_line for a recovery_hold omp) both launch `omp --restore <id> --model m -- "$p"`. omp exits with `--restore takes no prompt`, the shell returns, and wait_turn_started times out: submission-uncertain, --repair owed. Reproduced in test_hc_replacement.py once the fake omp refuses a prompt on --restore as omp 19.7.0 does (9 tests red with the walk's exact error).

<!-- fr:journal kind=discovery scope=debug id=ba3bed082452 created=2026-12-16T23:34:41+00:00 -->
### ba3bed082452 · discovery · repair aborts the held state, but the aborted target terminal blocks the next --recover

With the old launch, replacement_pending finds the intent (allocated); reconcile sees a shell in front; activate(success=False) aborts target and intent and sends nothing. But the new terminal stays live with label fr_item=<item>, so the next Recovery._no_live_item refuses (`the source is not positively absent`). Same for the wrong-shell refusal path. Fix: the abort removes the terminal fr opened once it re-reads it as a shell in front under the item label.

<!-- fr:journal kind=finding scope=debug id=d-fix-1 created=2026-12-16T23:37:36+00:00 state=fixed -->
### d-fix-1 · finding [fixed] · omp restore carries no prompt; the HOLD goes once omp takes input; an aborted recovery's shell terminal is removed

Fix 948d868538: hc_session.launch_argv/launch_line refuse a brief on an omp --restore (RESTORE_NO_PROMPT); new hc_session.wait_running; hc_replacement.Operation._restore_omp (shared by in-place _launch and Recovery.execute) confirms omp in front on its session (idle or working) -> target-ready, then submission-started, wait_ready up to omp.INPUT_TIMEOUT, hc send --if idle -> uptake-confirmed; any failure after submission-started is submission-uncertain. Recovery.activate(success=False) with a confirmed shell removes the target terminal after recording the abort. Tests (failing first, fake omp refuses a prompt with --restore as 19.7.0 does): test_an_omp_recovery_restores_with_no_prompt_then_sends_the_hold, ..._resumes_its_turn_..., ..._never_takes_input_..., test_a_recovered_omp_replaced_in_place_..., test_omp_is_never_given_a_prompt_on_restore, test_the_state_the_old_omp_recovery_left_is_repaired_then_recovered (old launch reproduced verbatim in _old_execute).

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T23:42:08+00:00 -->
### review-1 · review · independent code review of the fix (feature-dev:code-reviewer), two in-scope findings

Reviewer read hc_replacement, hc_session, the tests and the doc against omp.py, recovery.py, replacement.py, hc_restart.py, hc_runner.py and triage_batch_cmd.py. Found the checkpoint order, HOLD safety (send only after wait_ready, --if idle, done re-read), the repair of the old held state and the removal guard sound. Raised d-r1 and d-r2.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T23:42:08+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · _remove_aborted_target refuses to finish when kill succeeded but rm failed (terminal finished, not shell-in-front)

Reviewer's claim. Handle a finished terminal with only hc rm, as hc_runner.close does.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T23:42:08+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · doc says a replacement sends no brief, but an in-place replacement of a recovered omp sends the HOLD

docs/herdr-control-sessions.md, omp sessions section.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T23:42:08+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: _remove_aborted_target refuses to finish when kill succeeded but rm failed (terminal finished, not shell-in-front)

f149965c8c treats a finished terminal that keeps the item's label as owing only `hc rm`. Traced further, a retried CLI --repair never reaches activate (the intent is already aborted, and _discover refuses a recorded target that is no longer live), so the branch guards the race of a shell that exits between reconcile and removal. What matters to the operator is pinned by test_an_abort_whose_removal_hc_refuses_names_it_and_a_new_recovery_still_runs. When hc rm fails, the abort is recorded and the error names `hc rm <t>`. The killed terminal reads finished, and a new --recover runs.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T23:42:08+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: doc says a replacement sends no brief, but an in-place replacement of a recovered omp sends the HOLD

f149965c8c rewords the omp sessions paragraph. A restart sends no brief. A replacement sends none unless the session is a recovered one, which gets the HOLD again. Under herdr-core the HOLD goes with hc send --if idle.

<!-- fr:journal kind=finding scope=debug id=t8-r1 created=2026-12-17T00:14:00+00:00 state=fixed review_scope=in -->
### t8-r1 · finding [fixed] (reviewer: in scope) · an omp HOLD wait that runs out (or a send hc refuses before typing) left submission-uncertain, which every --repair refused

Orchestrator review (t8) of 58aac044. Fix: 

<!-- fr:journal kind=finding scope=debug id=t8-r2 created=2026-12-17T00:14:21+00:00 state=fixed review_scope=in -->
### t8-r2 · finding [fixed] (reviewer: in scope) · the done path sent the HOLD unguarded after re-reading status only; an exited omp with hc still reporting done would have its shell typed into; HerdrCoreRunner.message had the same pattern

Orchestrator review (t8) of 58aac044. Fix: 

<!-- fr:journal kind=finding scope=debug id=t8-r3 created=2026-12-17T00:14:42+00:00 state=fixed review_scope=in -->
### t8-r3 · finding [fixed] (reviewer: in scope) · the page did not say a failed kill/rm after an abort is cleaned up by hand

Orchestrator review (t8) of 58aac044. Fix: 

<!-- fr:journal kind=finding scope=debug id=t8-r4 created=2026-12-17T00:15:03+00:00 state=fixed review_scope=in -->
### t8-r4 · finding [fixed] (reviewer: in scope) · the PR body did not say the repair also removes claude/opencode aborted shell terminals

Orchestrator review (t8) of 58aac044. Fix: 

<!-- fr:journal kind=decision scope=debug id=t8-r5 created=2026-12-17T00:15:23+00:00 -->
### t8-r5 · decision · the HOLD goes only after the resumed omp turn ends: kept

t8 R5: documented design (as classic herdr); left as is.
