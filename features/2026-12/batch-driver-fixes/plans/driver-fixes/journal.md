<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-driver-fixes--driver-fixes

<!-- fr:journal kind=discovery scope=plan id=p1-row-evidence created=2026-12-25T07:51:53+00:00 phase=1 -->
### p1-row-evidence · discovery · The tests that prove each of the six acceptance rows (phase 1)

All are unit tests that CI runs.

- finished-batch-closes-conflict-sessions: tests/unit/test_triage_batch_conflict.py `test_fresh_sessions_*`; tests/unit/test_triage_batch_drive_cmd.py `test_a_finished_batchs_conflict_sessions_are_closed_where_they_were_started`, `test_a_busy_conflict_session_stays_open_and_is_tried_again`, `test_only_live_conflict_sessions_of_a_finished_batch_are_named`, `test_a_conflict_session_whose_runner_cannot_be_told_skips_only_itself`.
- drift-rehomes-done-sessions: tests/unit/test_triage_drift.py `test_a_drifted_session_is_rehomed_only_when_it_takes_a_message`.
- issue-citations-are-not-paths: tests/unit/test_wave_overlap.py `test_cited_paths_leaves_out_what_names_no_file`, `test_two_batches_that_mention_one_repo_share_only_the_file_both_name`.
- unrelated-scope-never-blocks-a-move: tests/unit/test_placement_move_blockers.py `test_which_cached_scopes_cover_a_repo`, `test_an_unrelated_scope_never_blocks_a_move`, `test_a_scope_that_covers_or_may_cover_still_refuses_unread`, `test_a_gone_state_repo_names_every_scope_that_recorded_it_and_how_to_retire_it`, `test_a_gone_state_repo_the_product_declares_names_the_setting`, `test_the_adopt_quiet_inventory_holds_only_covering_scopes_state_repos`.
- queue-change-wakes-the-driver: tests/unit/test_release_train_drive.py `test_a_restarted_drive_retries_the_release_the_operator_just_retried`, `test_a_queue_verb_acts_on_the_next_pass`, `test_a_retry_that_cannot_be_read_keeps_the_drive_until_it_is_the_operators`, `test_a_repo_whose_queue_cannot_run_spends_its_change`, `test_a_retry_the_program_answers_with_nothing_owed_is_read_once`; tests/unit/test_triage_pacer.py `test_a_queue_mark_is_spent_only_by_a_pass_that_read_its_repo`; tests/unit/test_triage_probe.py `test_a_queue_mark_moves_with_any_event_or_request_of_the_repo_in_this_scope`.
- train-result-wakes-the-driver: tests/unit/test_release_train_drive.py `test_the_first_pass_after_a_trains_result_lands_it_or_hands_it_back`, `test_after_a_pass_that_writes_queue_events_one_more_reads_and_the_next_is_quiet`; tests/unit/test_triage_probe.py `test_a_trains_tips_are_its_standing_slots_and_their_members_heads`, `test_the_probe_set_adds_a_trains_tips_it_does_not_probe_already`; tests/unit/test_triage_pacer.py `test_an_open_trains_repo_is_read_once_a_slots_checks_changed`, `test_the_board_watch_gets_neither_marks_nor_tips`.

<!-- fr:journal kind=decision scope=plan id=p1-owed-from-the-pass-state created=2026-12-25T07:51:53+00:00 phase=1 -->
### p1-owed-from-the-pass-state · decision · Whether a release retry is owed is judged on the judgements the pass loaded, not on the marks it planned on (phase 1)

`_settled` compares the marks of the judgements the pass loaded after its collect with the marks in `pacing.json`. A retry written between the plan and that load, for a repo the pass carried, is then owed too. With the marks of the plan it would look spent and the drive could end. `record_summary` still stores the marks of the plan, as the spec says.

<!-- fr:journal kind=discovery scope=plan id=p1-landing-costs-two-reads created=2026-12-25T07:51:53+00:00 phase=1 -->
### p1-landing-costs-two-reads · discovery · A landing is followed by two reads, not one, because its read-back is an event (phase 1)

The pass that lands writes `queue_land` and `train_end`. The next one reads, and writes `queue_merged`, so the one after it reads too. Then the passes are quiet. Each read follows a pass that wrote an event, as the spec says; the test pins the sequence.

<!-- fr:journal kind=finding scope=plan id=p1-dotted-paths created=2026-12-25T07:51:53+00:00 phase=1 state=fixed review_scope=in -->
### p1-dotted-paths · finding [fixed] (reviewer: in scope) · cited_paths cut the leading dot of a cited path (phase 1)

`.github/workflows/ci.yaml` came out as `github/workflows/ci.yaml`, so it never matched the same file in a pull request. Only the full stop at the end and a leading `./` are cut now. A case of `test_cited_paths_leaves_out_what_names_no_file` covers it.

<!-- fr:journal kind=finding scope=plan id=p1-waiting-landing-quiet created=2026-12-25T07:51:53+00:00 phase=1 state=open review_scope=out -->
### p1-waiting-landing-quiet · finding [open] (reviewer: out of scope) · A landing of a pull request train that must be tried again waits for the next pass that reads (phase 1)

Read in the code, not reproduced. When the landing push fails for a passing reason, or waits for a required check to report on the default branch's rule, the slot's checks do not change and at most one queue event is written. The passes after it can be quiet, so the next try can be up to 15 minutes away (`FULL_EVERY`). The same holds for `queue.check_wait_minutes`, which is judged only by a pass that reads. A release-only train is not affected: its repo is read on every pass (`releasing_repos`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-25T07:51:53+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

one condition now calls the shared rule, so there is nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-25T07:51:53+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

texts and checks only, no code

<!-- fr:journal kind=finding scope=plan id=rv-1 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-1 · finding [open] (reviewer: in scope) · A pull request train's landing or build that must be retried goes quiet for up to 15 minutes (phase 1)

DriverFixesPhase1Review, as p1-r1. Shown on the real loop: tries at 12:00 and 12:16, six quiet passes between.

<!-- fr:journal kind=finding scope=plan id=rv-2 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-2 · finding [open] (reviewer: in scope) · cited_paths keeps a leading ellipsis, so `...docs/x.md` no longer matches `docs/x.md` (phase 1)

DriverFixesPhase1Review, as p1-r2. A regression from the p1-dotted-paths fix.

<!-- fr:journal kind=finding scope=plan id=rv-3 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-3 · finding [open] (reviewer: in scope) · No test protects closing the collected close-out's session (gh#1494) in the rewritten _sessions (phase 1)

DriverFixesPhase1Review, as p1-r3, by mutation.

<!-- fr:journal kind=finding scope=plan id=rv-5 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-5 · finding [open] (reviewer: in scope) · A slot push that fails again in `resume` is not tried again (phase 1)

DriverFixesPhase1Recheck, as p1-r1. The first fix was a flag on the executor, which `resume` never set.

<!-- fr:journal kind=finding scope=plan id=rv-6 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-6 · finding [open] (reviewer: in scope) · A build that can never succeed is tried on every pass, for ever (phase 1)

DriverFixesPhase1Recheck, as p1-r2: 40 builds in 40 passes.

<!-- fr:journal kind=finding scope=plan id=rv-7 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-7 · finding [open] (reviewer: in scope) · A landing paused by `gate` until the next pass goes quiet (phase 1)

DriverFixesPhase1Recheck, as p1-r3.

<!-- fr:journal kind=finding scope=plan id=rv-8 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-8 · finding [open] (reviewer: in scope) · A retry is lost when the repo has no queue record yet (phase 1)

DriverFixesPhase1Recheck, as p1-r4: the retry was stored as a missing mark.

<!-- fr:journal kind=finding scope=plan id=rv-9 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-9 · finding [open] (reviewer: in scope) · A pass that only carries a repo resets its try count (phase 1)

DriverFixesPhase1Final, as p1-r1: read on 57 of 90 passes in a two-repo scope.

<!-- fr:journal kind=finding scope=plan id=rv-10 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-10 · finding [open] (reviewer: in scope) · The try count lives in memory, so the cloud driver has no bound (phase 1)

DriverFixesPhase1Final, as p1-r2: 30 tries in 30 passes.

<!-- fr:journal kind=finding scope=plan id=rv-11 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-11 · finding [open] (reviewer: in scope) · A failed post_merge or read-back with nothing to land, and an unreadable default branch, are not noted (phase 1)

DriverFixesPhase1Final, as p1-r3.

<!-- fr:journal kind=finding scope=plan id=rv-12 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-12 · finding [open] (reviewer: in scope) · The journal's p1-waiting-landing-quiet is open and out of scope although R14a fixes it (phase 1)

DriverFixesPhase1Final, as p1-r4.

<!-- fr:journal kind=finding scope=plan id=rv-13 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-13 · finding [open] (reviewer: in scope) · A trial counts as work to try again, so a cloud driver reads a healthy waiting queue ten passes in a row (phase 1)

DriverFixesPhase1Close, as p1-r1.

<!-- fr:journal kind=finding scope=plan id=rv-14 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-14 · finding [open] (reviewer: in scope) · A failed read of the configuration branch's rules is not tried again (phase 1)

DriverFixesPhase1Close, as p1-r2.

<!-- fr:journal kind=finding scope=plan id=rv-15 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-15 · finding [open] (reviewer: in scope) · The driver's page says a trial git could not run is tried again on the next pass (phase 1)

DriverFixesPhase1Seal, as p1-r1.

<!-- fr:journal kind=finding scope=plan id=rv-16 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-16 · finding [open] (reviewer: in scope) · cited_paths turns `./...` into an empty path (phase 1)

DriverFixesPhase1Verdict, as p1-r5: `go test ./...` in two issues made an overlap line that names no file.

<!-- fr:journal kind=finding scope=plan id=rv-4 created=2026-12-25T09:52:52+00:00 phase=1 state=open review_scope=in -->
### rv-4 · finding [open] (reviewer: in scope) · Below the quota floor, a quiet pass promoted to partial does not hold dispatches (phase 1)

DriverFixesPhase1Review, as p1-r4, which it tagged out of scope because main promotes the same way for closing, deadline and releasing repos. Taken into this change: queue marks and retries wake such passes far more often. A batch held for the quota could be dispatched below the floor.

<!-- fr:journal kind=discovery scope=plan id=p1-retry-evidence created=2026-12-25T09:52:52+00:00 phase=1 -->
### p1-retry-evidence · discovery · The tests that prove R14a, beside those p1-row-evidence names for train-result-wakes-the-driver (phase 1)

tests/unit/test_release_train_drive.py `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`, `test_queue_work_that_never_goes_through_ends_in_the_full_passes`, `test_a_trial_that_nothing_runs_is_no_work_to_try_again`; tests/unit/test_triage_pacer.py `test_the_tries_of_a_queues_work_are_counted_until_its_mark_changes`.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-25T09:52:52+00:00 phase=1 -->
### review-p1 · review · Phase 1 reviewed at the final head: no finding; sixteen earlier ones fixed (phase 1)

Nine fresh reviewers on Opus. The step was issued again after each round of fixes, so the findings of the earlier ones are rv-1 to rv-16. DriverFixesPhase1Merged reviewed the head with origin/main v11.7.0 merged and DriverFixesPhase1Floor the delivered head after one more fix (rv-4); both raised nothing. Most rounds were about one thing, R14a: when queue work that did not go through is tried again, and how often.

<!-- fr:journal kind=finding scope=plan id=rv-1-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-1 -->
### rv-1-resolved · finding [fixed] · resolves rv-1: A pull request train's landing or build that must be retried goes quiet for up to 15 minutes (phase 1)

R14a: a repo whose queue work did not go through is read on the next pass. Test: `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-2-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-2 -->
### rv-2-resolved · finding [fixed] · resolves rv-2: cited_paths keeps a leading ellipsis, so `...docs/x.md` no longer matches `docs/x.md` (phase 1)

`_LEAD` drops it. Two cases in `test_cited_paths_leaves_out_what_names_no_file`.

<!-- fr:journal kind=finding scope=plan id=rv-3-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-3 -->
### rv-3-resolved · finding [fixed] · resolves rv-3: No test protects closing the collected close-out's session (gh#1494) in the rewritten _sessions (phase 1)

`test_a_finished_batchs_collected_closeout_session_is_closed`.

<!-- fr:journal kind=finding scope=plan id=rv-5-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-5 -->
### rv-5-resolved · finding [fixed] · resolves rv-5: A slot push that fails again in `resume` is not tried again (phase 1)

`_queue_resume` notes the repo. Case `not pushed` of `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-6-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-6 -->
### rv-6-resolved · finding [fixed] · resolves rv-6: A build that can never succeed is tried on every pass, for ever (phase 1)

`QUEUE_TRIES`: ten passes in a row, then the full passes. Test: `test_queue_work_that_never_goes_through_ends_in_the_full_passes`.

<!-- fr:journal kind=finding scope=plan id=rv-7-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-7 -->
### rv-7-resolved · finding [fixed] · resolves rv-7: A landing paused by `gate` until the next pass goes quiet (phase 1)

`_queue_gate` notes planned work before the pass may hold it. Case `paused` of `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-8-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-8 -->
### rv-8-resolved · finding [fixed] · resolves rv-8: A retry is lost when the repo has no queue record yet (phase 1)

`retrying` in pacing.json names the repo. Case `not authorized, no record` of `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-9-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-9 -->
### rv-9-resolved · finding [fixed] · resolves rv-9: A pass that only carries a repo resets its try count (phase 1)

The count of a repo the pass did not read stands. Test: `test_the_tries_of_a_queues_work_are_counted_until_its_mark_changes`.

<!-- fr:journal kind=finding scope=plan id=rv-10-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-10 -->
### rv-10-resolved · finding [fixed] · resolves rv-10: The try count lives in memory, so the cloud driver has no bound (phase 1)

The mark and the count are in pacing.json. Same test, a new process per pass.

<!-- fr:journal kind=finding scope=plan id=rv-11-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-11 -->
### rv-11-resolved · finding [fixed] · resolves rv-11: A failed post_merge or read-back with nothing to land, and an unreadable default branch, are not noted (phase 1)

Both are noted. Cases `read-back` and `default branch unread` of `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-12-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-12 -->
### rv-12-resolved · finding [fixed] · resolves rv-12: The journal's p1-waiting-landing-quiet is open and out of scope although R14a fixes it (phase 1)

Closed by this record, and p1-retry-evidence names the tests.

<!-- fr:journal kind=finding scope=plan id=rv-13-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-13 -->
### rv-13-resolved · finding [fixed] · resolves rv-13: A trial counts as work to try again, so a cloud driver reads a healthy waiting queue ten passes in a row (phase 1)

`queue-trial` is no such work. Test: `test_a_trial_that_nothing_runs_is_no_work_to_try_again`.

<!-- fr:journal kind=finding scope=plan id=rv-14-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-14 -->
### rv-14-resolved · finding [fixed] · resolves rv-14: A failed read of the configuration branch's rules is not tried again (phase 1)

`_queue_refusal` notes the repo. Case `rules unread` of `test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass`.

<!-- fr:journal kind=finding scope=plan id=rv-15-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-15 -->
### rv-15-resolved · finding [fixed] · resolves rv-15: The driver's page says a trial git could not run is tried again on the next pass (phase 1)

The sentence says a later pass that reads the repo, within 15 minutes.

<!-- fr:journal kind=finding scope=plan id=rv-4-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-4 -->
### rv-4-resolved · finding [fixed] · resolves rv-4: Below the quota floor, a quiet pass promoted to partial does not hold dispatches (phase 1)

`plan_pass` makes it an essential-only pass, which holds its dispatches. `test_a_repo_whose_queue_mark_changed_is_read_whatever_the_pass` checks the hold.

<!-- fr:journal kind=finding scope=plan id=p1-waiting-landing-quiet-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=p1-waiting-landing-quiet -->
### p1-waiting-landing-quiet-resolved · finding [fixed] · resolves p1-waiting-landing-quiet: A landing of a pull request train that must be tried again waits for the next pass that reads (phase 1)

The same defect as rv-1, which the reviewer tagged in scope; fixed by R14a.

<!-- fr:journal kind=finding scope=plan id=rv-16-resolved created=2026-12-25T09:52:52+00:00 phase=1 state=fixed resolves=rv-16 -->
### rv-16-resolved · finding [fixed] · resolves rv-16: cited_paths turns `./...` into an empty path (phase 1)

A token of dots and slashes alone names nothing and is dropped. Two cases in `test_cited_paths_leaves_out_what_names_no_file`.
