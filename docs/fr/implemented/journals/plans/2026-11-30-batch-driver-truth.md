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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md named only at-step and unreadable cursors as waiting, and said every waiting red only waits

fr-wave-driver.md named only at-step and unreadable cursors as waiting, and said every waiting red only waits

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md said the cap warning names the plan's count

fr-wave-driver.md said the cap warning names the plan's count

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md said the owed retry stops once the session had a hand-back

fr-wave-driver.md said the owed retry stops once the session had a hand-back

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · herdr-control-sessions.md said a restart restores the name only when the agent has none

herdr-control-sessions.md said a restart restores the name only when the agent has none

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a red PR at a step whose session is absent got no hand-back and no Need

a red PR at a step whose session is absent got no hand-back and no Need

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · the owed retry printed its failure once whatever the cause; the Need did not say what is in the way

the owed retry printed its failure once whatever the cause; the Need did not say what is in the way

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · _restore_name could raise out of restart() and reported an unlisted pane as clean ok

_restore_name could raise out of restart() and reported an unlisted pane as clean ok

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · no driver-level test ran a real eject through owe -> queue_eject -> hand-back

no driver-level test ran a real eject through owe -> queue_eject -> hand-back

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · the conflict-reason owed retry had no end-to-end test

the conflict-reason owed retry had no end-to-end test

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · nothing pinned that an unreadable-cursor red stays a failing-ci Need

nothing pinned that an unreadable-cursor red stays a failing-ci Need

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · test_cap_occupants_is_importable asserted nothing the import did not

test_cap_occupants_is_importable asserted nothing the import did not

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · owe raising before queue_eject was untested

owe raising before queue_eject was untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-11-30T10:55:06+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · _restore_name edge paths untested

_restore_name edge paths untested

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-11-30T10:55:06+00:00 -->
### review-lenses · review · lens review: docs-accuracy 4, errors 3, tests 6 findings, all in scope and fixed

One dispatched reviewer per lens over the diff from ad9a7454 and the shape file; none found the shape contradicting the diff. All 13 findings fixed: docs in 37df7360f, code/tests in 0315db46c and 42356e74f; affected subset 5901 passed, 1 skipped.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-wave-driver.md named only at-step and unreadable cursors as waiting, and said every waiting red only waits

Pages now say at-step is the run's (no Need) and an unreadable/no-clone/stale cursor waits but stays a failing-ci Need (37df7360f).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md said the cap warning names the plan's count

Page now says it gives its own running count, the cap and the batches the plan counted (37df7360f).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-wave-driver.md said the owed retry stops once the session had a hand-back

Page now says any recorded hand-back of the same kind at that head, whatever it delivered, or a head move (37df7360f).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: herdr-control-sessions.md said a restart restores the name only when the agent has none

Page now says whenever herdr lists it under another name or none, and nothing when no agent is listed; later the unlisted case became a note (37df7360f, 42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a red PR at a step whose session is absent got no hand-back and no Need

red_actions takes the session status: at-step + absent takes the red hand-back path (needs_you, red-pr Need); the driver now fills Snapshot.session_status for failing/owed PRs under --yes, the board falls back to a recorded delivered:none. test_a_red_pr_mid_run_whose_session_is_gone_is_handed_back_and_needs_you (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: the owed retry printed its failure once whatever the cause; the Need did not say what is in the way

Said-once key includes the line, so a new cause prints; the handback-owed Need names the session's status when known. test_a_retry_says_one_cause_once_and_a_new_cause_again, test_the_handback_owed_need_names_the_sessions_status_when_known (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: _restore_name could raise out of restart() and reported an unlisted pane as clean ok

Guarded listing as the runner's _list_agents, any exception becomes the note, an unlisted pane is a note; restart() never raises. test_a_listing_that_names_no_pane_is_a_note_and_never_a_raise (0315db46c).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: no driver-level test ran a real eject through owe -> queue_eject -> hand-back

test_a_real_red_eject_owes_then_ejects_then_hands_back_and_the_next_pass_owes_nothing drives the real QueueExecutor._eject with the driver's real QueuePorts (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: the conflict-reason owed retry had no end-to-end test

test_an_owed_conflict_handback_is_retried_with_the_conflict_brief_onto_its_slot (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: nothing pinned that an unreadable-cursor red stays a failing-ci Need

test_only_a_red_pr_mid_run_leaves_the_board_without_a_failing_ci_need and test_a_red_pr_whose_cursor_was_read_at_another_head_stays_a_need (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: test_cap_occupants_is_importable asserted nothing the import did not

Deleted (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: owe raising before queue_eject was untested

test_an_owe_that_raises_stops_the_eject_before_anything_is_recorded_or_sent pins: the error propagates, nothing recorded or sent (42356e74f).

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-11-30T10:55:06+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: _restore_name edge paths untested

test_a_plan_with_no_name_sends_no_rename, the parametrised listing cases, and test_a_refused_rename_reaches_the_summary_through_restart_idle with the real restart (0315db46c).

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved-2 created=2026-11-30T10:56:03+00:00 state=open resolves=p2-r4 tracked_by=derio-net/super-fr#1827 -->
### p2-r4-resolved-2 · finding [deferred → derio-net/super-fr#1827] · resolves p2-r4: drift.py re-homes only status == idle, so a done session is never re-homed

Same defect as spec-review s9 (drift re-homes only idle sessions, so a done one is never re-homed); tracked by #1827.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved-2 created=2026-11-30T11:15:24+00:00 state=fixed resolves=p2-r3 answered_by=operator -->
### p2-r3-resolved-2 · finding [fixed] · resolves p2-r3: needs_you turned the new mid-run red warn into a failing-ci Need that says the run owns it

Operator authorized: fixed in this branch (bcf: views.needs_you skips a red warn whose run is at a step via handback_plan.run_owns_red); proven by test_a_red_pr_mid_run_is_no_need_and_no_hand_back.
