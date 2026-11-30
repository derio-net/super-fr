<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-truth

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-11-30T09:22:53+00:00 lens=errors step=plan -->
### lens-errors-1 · lens · R8-R10 add a retry loop whose discharge and give-up paths can loop or stall silently

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T09:22:53+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the herdr and eject fixes rest on faked herdr CLI and fake messengers; tests must prove skip-at-eject and owe-before-eject

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T09:40:08+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

cap_occupants is step 4's comprehension moved verbatim; nothing else to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T09:44:23+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The R2 executor test reached R36 only by patching cap_occupants to empty (phase 1)

No test drove the executor over real R36-exempt PRs, as P1.T3.S1 and the driver-cap-one-rule row ask; one assertion checked a string that no longer exists.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T09:44:23+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · views.next_up kept a third in-flight count without R36 (phase 1)

next_up's 'the in-flight cap holds it (N of M)' tallied IN_FLIGHT stages itself although the plan's occupants were at hand; it also left out the batches the pass starts.

<!-- fr:journal kind=lens scope=plan id=lens-tests-2 created=2026-11-30T09:44:23+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-2 · lens · the R2 executor test first reached its result by patching a collaborator (phase 1)

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-30T09:44:23+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 2 findings, both fixed (phase 1)

Independent reviewer (feature-dev:code-reviewer) over spec R1/R2, plan phase 1 and the code: R1 and R2 met, no correctness bug; p1-r1 (test gap) and p1-r2 (board count) in scope. Both verified against the code and fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T09:44:23+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The R2 executor test reached R36 only by patching cap_occupants to empty (phase 1)

The executor test now runs the real planner over the real R36 snapshot against a world of four live batches at a cap of 4; it fails under the old LIVE_STAGES count (checked) and passes now.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T09:44:23+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: views.next_up kept a third in-flight count without R36 (phase 1)

next_up reads len(plan.occupants) + the batches the pass starts; test_next_up_carries_tier_size_dependencies_and_the_reason pins '(3 of 3 in flight)' (it read '0 of 3' before).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T09:52:26+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

takes_message replaced four scattered idle/done tests in one pass; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T09:52:26+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

a one-condition change in _whose_move; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T10:01:03+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Rows driver-done-takes-handback and driver-red-after-deliver stayed not-implemented with no levels (phase 2)

The phase added the tests that verify them; the acceptance rule wants the move in the same PR.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T10:01:03+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · _hand_back and _hand_back_archive docstrings still said only an idle session is messaged (phase 2)

Both now also message a done session (R3).

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T10:01:03+00:00 phase=2 state=open review_scope=out -->
### p2-r3 · finding [open] (reviewer: out of scope) · needs_you turned the new mid-run red warn into a failing-ci Need that says the run owns it (phase 2)

needs_you turned the new mid-run red warn into a failing-ci Need whose text says the run owns it; reviewer: a failing-ci Need for an un-handed-back red PR predates this change.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T10:01:03+00:00 phase=2 state=open review_scope=out -->
### p2-r4 · finding [open] (reviewer: out of scope) · drift.py re-homes only status == idle, so a done session is never re-homed (phase 2)

Same idle/done misread as spec-review s9; a restart policy, not a hand-back path, untouched by this change.

<!-- fr:journal kind=lens scope=plan id=lens-docs-accuracy-1 created=2026-11-30T10:01:03+00:00 phase=2 lens=docs-accuracy step=review-phase -->
### lens-docs-accuracy-1 · lens · the phase edits fr-wave-driver.md claims about session states and red hand-back timing (phase 2)

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-30T10:01:03+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 4 findings (2 in fixed, 2 out) (phase 2)

Independent reviewer (feature-dev:code-reviewer) over spec R3-R5, plan phase 2 and the code: no blocking defect; traced the said-once key across passes through WaveDriver.warned. p2-r1..r3 fixed, p2-r4 out of scope (same as s9).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T10:01:03+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Rows driver-done-takes-handback and driver-red-after-deliver stayed not-implemented with no levels (phase 2)

driver-done-takes-handback, driver-red-after-deliver (and phase 1's driver-cap-one-rule) moved to ci with their test refs via fr acceptance set-status.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T10:01:03+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: _hand_back and _hand_back_archive docstrings still said only an idle session is messaged (phase 2)

Both docstrings now say the session is messaged when it takes a message (idle or done, R3).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T10:01:03+00:00 phase=2 state=open resolves=p2-r3 out_of_scope=true -->
### p2-r3-resolved · finding [out-of-scope] · resolves p2-r3: needs_you turned the new mid-run red warn into a failing-ci Need that says the run owns it (phase 2)

Kept out of scope as tagged (the failing-ci Need for an un-handed-back red PR predates this change). This change nonetheless stops the R5 mid-run warn it added from becoming a self-contradicting Need: views.needs_you skips a red warn whose run is at a step (handback_plan.run_owns_red), proven by test_a_red_pr_mid_run_is_no_need_and_no_hand_back.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T10:01:03+00:00 phase=2 state=open resolves=p2-r4 out_of_scope=true -->
### p2-r4-resolved · finding [out-of-scope] · resolves p2-r4: drift.py re-homes only status == idle, so a done session is never re-homed (phase 2)

Version-drift re-homing is a restart policy outside the hand-back paths this change touches; filed with s9 at deliver.

<!-- fr:journal kind=discovery scope=plan id=p3-owed-is-the-only-sender-for-a-green-pr created=2026-11-30T10:22:26+00:00 phase=3 -->
### p3-owed-is-the-only-sender-for-a-green-pr · discovery · A queue red eject is about the combination, so the PR itself is green (phase 3)

The ordinary red path only fires on a red PR, so for a combination-red eject the owed hand-back is the only thing that asks the session. The retry test seeds a green PR with an owed red event for that reason.

<!-- fr:journal kind=discovery scope=plan id=p3-docs-triage-judgements-stays-14 created=2026-11-30T10:22:26+00:00 phase=3 -->
### p3-docs-triage-judgements-stays-14 · discovery · docs/triage/derio-net--super-fr/judgements.yaml keeps schema 14 (phase 3)

It is this repo's own durable triage copy and still loads (reads 1-15); only the engine rewrites it, so it was left alone.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T10:22:26+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

message gained one helper (_agent_pane) and lost a duplicated prompt line; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-30T10:22:26+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

one small helper (_restore_name) added after the resume poll; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-30T10:22:26+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

a new event type and a schema bump; the pins moved to 15 in the same step, nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-30T10:22:26+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

owe is one optional port and one call in _eject; nothing left to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-30T10:35:24+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · eject-handback _act always reported acted and a line every pass (phase 3)

_queue_hand_back dropped the did flag from _conflict/_recover and turned an empty line into 'handed to the red recovery', so --once / drive pass exited 0 while a hand-back merely waited.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-30T10:35:24+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · R7's 'name not restored' never reached the operator (phase 3)

restart_idle built an ok PaneLine with an empty detail and render hid ok details; the summary only counted ok lines.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-30T10:35:24+00:00 phase=3 -->
### review-p3 · review · phase 3 review: 2 findings, both fixed (phase 3)

Independent reviewer (feature-dev:code-reviewer) over spec R6-R11 and R10a, plan phase 3 and the code: R6-R11 hold (owe before queue_eject, skip/operator/non-batch owe nothing, matching-kind discharge, no double hand-back, schema 15 gate and pins, budgets and layering). p3-r1 and p3-r2 in scope and fixed. Also taken from below its bar: owed_handback judges only the latest owed event (R10), and the _start_named docstring no longer says messages go by name.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-30T10:35:24+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: eject-handback _act always reported acted and a line every pass (phase 3)

_queue_hand_back_did returns (line, did); the retry returns that did and keeps an empty line empty; a retry that sent nothing is said once per owed head; the eject detail is no longer doubled. test_a_retry_that_sends_nothing_is_no_action proves --once exits 3 (fails under the old always-acted code).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-30T10:35:24+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: R7's 'name not restored' never reached the operator (phase 3)

PaneLine gains a note rendered on every verdict; restart_idle carries a non-plain restart reason into it; the summary adds 'N name(s) not restored'. test_a_restart_that_lost_the_name_says_so_in_its_line_and_summary.
