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

<!-- fr:journal kind=finding scope=plan id=lv-1 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-1 · finding [open] (reviewer: in scope) · Pages and refusals did not say what the queue, the session closing and the move do (rounds 1 and 2)

Corrected on the driver, triage and herdr pages, in the skill and in the move's refusal.

<!-- fr:journal kind=finding scope=plan id=lv-2 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-2 · finding [open] (reviewer: in scope) · A runner that cannot be told, or a failed read behind a merge-ref proof, was lost (round 1)

Said once, and tried again. Cases `proof unread` and `trust rules unread` of the retry test.

<!-- fr:journal kind=finding scope=plan id=lv-3 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-3 · finding [open] (reviewer: in scope) · A failed read of an operator entry's PR spent the change that woke the driver (round 2)

`_queue_entry_failed` notes the repo. Case `entry unread`.

<!-- fr:journal kind=finding scope=plan id=lv-4 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-4 · finding [open] (reviewer: in scope) · A landed operator entry whose PR could not be read counted as merged, or as unmerged on resume (rounds 2 and 8)

Its number is taken from the record. Two tests in `test_queue_errors.py`.

<!-- fr:journal kind=finding scope=plan id=lv-5 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-5 · finding [open] (reviewer: in scope) · The wrapper around the patch-id reader dropped the succession check, so an approval stood where it was voided before (round 3)

`_NotedPatchIds` keeps `clean_since`. `test_the_drivers_patch_id_reader_keeps_the_succession_check`.

<!-- fr:journal kind=finding scope=plan id=lv-6 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-6 · finding [open] (reviewer: in scope) · A batch PR whose approval fr refused to record still entered the queue (round 4)

The snapshot asks the rule that records it. main landed the same fix as `first_refusal`, which the merge kept, with a test for an unread push record.

<!-- fr:journal kind=finding scope=plan id=lv-7 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-7 · finding [open] (reviewer: in scope) · Other failed reads an approval or a landing waits on were not tried again (rounds 4 and 5)

Label events and permissions, succession, lineage, gates, cursor, login and settings are noted. The spec's list is closed.

<!-- fr:journal kind=finding scope=plan id=lv-8 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-8 · finding [open] (reviewer: in scope) · Below the quota floor every pass read all live repos again (rounds 5 and 6)

`essential_at` stands for the full pass there, with or without one on record. `test_pass_kinds`.

<!-- fr:journal kind=finding scope=plan id=lv-9 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-9 · finding [open] (reviewer: in scope) · An unread `ci none` was told as a wrong setting (rounds 5 and 15)

The hold says it cannot tell, with the cause; another refusal of the block stands on its own. `test_an_unread_ci_none_is_never_told_as_a_wrong_setting`.

<!-- fr:journal kind=finding scope=plan id=lv-10 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-10 · finding [open] (reviewer: in scope) · A failed read behind a planless fix read as `no plan`, was kept, or ended the pass (rounds 6 to 10)

It is an unread cursor with its cause, never kept. Four cases in `test_triage_planless_debug.py`.

<!-- fr:journal kind=finding scope=plan id=lv-11 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-11 · finding [open] (reviewer: in scope) · A slot the forge never received failed every pass, and then blamed a workflow (rounds 12 to 23)

It is pending; the probe counts it as no change; the Need names the push, its wait starts at a late push, and one slot git cannot read hides nothing done for another. `test_the_need_for_a_slot_the_forge_never_received_names_the_push`.

<!-- fr:journal kind=finding scope=plan id=lv-12 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-12 · finding [open] (reviewer: in scope) · Texts said when a retry comes, what `ask` holds, what wakes the driver and what adopt does, and were wrong (rounds 3 to 24)

Corrected in the pages, the skill and its mirrors, the settings help, messages and docstrings.

<!-- fr:journal kind=finding scope=plan id=lv-13 created=2026-12-25T16:55:31+00:00 state=open review_scope=in -->
### lv-13 · finding [open] (reviewer: in scope) · A change to how a carried planless fix is re-read was wrong (round 11)

Taken out again; the older defect it was for is lv-out-2.

<!-- fr:journal kind=finding scope=plan id=lv-out-1 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### lv-out-1 · finding [open] (reviewer: out of scope) · A git timeout while settings are read gives the defaults, so the driver can push in a repo set to `git.push: ask`

`settings/load.py` `load_settings` answers any `GitUnavailableError` with the default settings, a timeout included. `refuse_unattended_under_ask` catches only `SettingsError`, so one slow git call turns the hold off for that pass, with no message. Raise `SettingsError` when git is installed and did not answer, and keep the defaults for a missing git only.

<!-- fr:journal kind=finding scope=plan id=lv-out-2 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### lv-out-2 · finding [open] (reviewer: out of scope) · The triage driver loses or repeats the cause of some failures, and some texts about it are out of date

Found by the lens review of the driver fixes, none caused by it.

Code:
1. `approval.settle_approvals` and `operator_entries._preapprove`: the once-only keys hold no cause, so a first failed read silences the real refusal at the same head.
2. `triage_batch_cmd.patch_id_reader` and `lineage_reads` drop git's words, so a held approval never says why.
3. `ci_none.ci_none_at` resolves the services leniently, so a `.fr/profiles.yaml` that does not parse reads as `not ci none` and the queue advises `ci: push`.
4. `collect._ledger_reads`: a carried planless fix whose re-read fails is stored as `no plan` and names `fr ops gate`.
5. A workflow override that is not UTF-8 raises past `read_cursor` and ends the pass.
6. `wave_driver_execute`: a repeated `gate-held`, `eject-handback` or `gate-pass` prints its detail on every pass, though the pages say once.
7. `queue_exec` landing lines promise `next pass`, false after ten tries; the `ask` hold advises setting both settings to auto, which stealth refuses.
8. `Driver.owns_checkout` and the `switch` argument are reached by no driver.

Texts:
1. fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and `ops/prose.py` give a state import to the driver; no driver does it.
2. `herdr-control-sessions.md` and the triage skill name close-out sessions the driver no longer starts.
3. `fr-wave-driver.md` and the triage skill leave gated pull requests out of the exceptions of the early conflict try.
4. `merge-protection.md` says an admission covers title and body only; it covers outside comments too.
5. The `SessionMessenger` docstring in `fr_dispatch/protocols.py` states the older hand-back rule.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-docs-accuracy-r1 · finding [open] (reviewer: out of scope) · fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and ops/prose.py give a step that changes only the driver's state to the driver, while docs/ops.md:145 gives the state import to the operator and no driver code does it

fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and ops/prose.py give a step that changes only the driver's state to the driver, while docs/ops.md:145 gives the state import to the operator and no driver code does it

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-docs-accuracy-r2 · finding [open] (reviewer: out of scope) · docs/herdr-control-sessions.md:255 and fr-triage SKILL.md:105 say the driver starts close-out sessions, but a close-out runs in process and starts none

docs/herdr-control-sessions.md:255 and fr-triage SKILL.md:105 say the driver starts close-out sessions, but a close-out runs in process and starts none

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-docs-accuracy-r3 · finding [open] (reviewer: out of scope) · docs/explainers/fr-wave-driver.md:664 and fr-triage SKILL.md:102 say every conflicting open batch PR outside the queue is tried early, but batch_drive.py:1284-1288 leaves out gated PRs on the waiting list

docs/explainers/fr-wave-driver.md:664 and fr-triage SKILL.md:102 say every conflicting open batch PR outside the queue is tried early, but batch_drive.py:1284-1288 leaves out gated PRs on the waiting list

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-errors-r1 · finding [open] (reviewer: out of scope) · approval.py:380,387: the once-only keys of a refused approval hold no cause, so a first failed read silences the real refusal (labeller lacks write) at the same head

approval.py:380,387: the once-only keys of a refused approval hold no cause, so a first failed read silences the real refusal (labeller lacks write) at the same head

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-errors-r2 · finding [open] (reviewer: out of scope) · operator_entries.py:304,309: the preapproval refusal keys hold no cause, and line 304 no PR number, so a later cause or another PR's refusal is never said

operator_entries.py:304,309: the preapproval refusal keys hold no cause, and line 304 no PR number, so a later cause or another PR's refusal is never said

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-25T16:55:31+00:00 state=open review_scope=out -->
### l-errors-r3 · finding [open] (reviewer: out of scope) · triage_batch_cmd.py:407,420,432: a GitError behind a patch-id or succession read is dropped, so the approval is held without git's reason

triage_batch_cmd.py:407,420,432: a GitError behind a patch-id or succession read is dropped, so the approval is held without git's reason

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-25T16:55:31+00:00 -->
### lens-review-1 · review · Lens review of the driver fixes: docs-accuracy and errors

Twenty-five rounds, two lenses each. The last pair found nothing this change causes.

```review-lens
lens: docs-accuracy
examined: .docs-reviews/feat-batch-driver-fixes.yaml, AGENTS.md, docs/cloud-setup.md, docs/explainers/01-fr-goal.md, docs/explainers/fr-debugging.md, docs/explainers/fr-isolation.md, docs/explainers/fr-triage.md, docs/explainers/fr-wave-driver.md, docs/explainers/index.md, docs/herdr-control-sessions.md, docs/merge-protection.md, docs/ops.md, plugins/super-fr/skills/fr-triage/SKILL.md, scripts/site/figures/wave-of-batches.narrow.svg, scripts/site/figures/wave-of-batches.svg, packages/fr/src/fr/commands/triage_batch_cmd.py, packages/fr/src/fr/commands/triage_cmd.py, packages/fr/src/fr/commands/triage_kanban_cmd.py, packages/fr/src/fr/git_policy/writer.py, packages/fr/src/fr/settings/model.py, packages/fr/src/fr/triage/batch.py, packages/fr/src/fr/triage/batch_drive.py, packages/fr/src/fr/triage/drift.py, packages/fr/src/fr/triage/handback_rules.py, packages/fr/src/fr/triage/move_blockers.py, packages/fr/src/fr/triage/pacing.py, packages/fr/src/fr/triage/pacing_state.py, packages/fr/src/fr/triage/probe.py, packages/fr/src/fr/triage/queue_exec.py, packages/fr/src/fr/triage/wave_driver_execute.py, packages/fr/src/fr/triage/wave_driver_queue.py, packages/fr/src/fr/triage/wave_driver_reads.py, packages/fr/src/fr/triage/wave_driver_recovery.py, packages/fr/src/fr/triage/wave_queue.py, tests/unit/test_tripwire_drive_pass_boundary.py
```
```review-findings
l-docs-accuracy-r1 | out | fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and ops/prose.py give a step that changes only the driver's state to the driver, while docs/ops.md:145 gives the state import to the operator and no driver code does it
l-docs-accuracy-r2 | out | docs/herdr-control-sessions.md:255 and fr-triage SKILL.md:105 say the driver starts close-out sessions, but a close-out runs in process and starts none
l-docs-accuracy-r3 | out | docs/explainers/fr-wave-driver.md:664 and fr-triage SKILL.md:102 say every conflicting open batch PR outside the queue is tried early, but batch_drive.py:1284-1288 leaves out gated PRs on the waiting list
```

```review-lens
lens: errors
examined: packages/fr/src/fr/commands/triage_batch_cmd.py, packages/fr/src/fr/commands/triage_cmd.py, packages/fr/src/fr/commands/triage_kanban_cmd.py, packages/fr/src/fr/gh.py, packages/fr/src/fr/ghclient.py, packages/fr/src/fr/git_policy/sites.py, packages/fr/src/fr/git_policy/writer.py, packages/fr/src/fr/settings/model.py, packages/fr/src/fr/triage/batch.py, packages/fr/src/fr/triage/batch_closeout.py, packages/fr/src/fr/triage/batch_drive.py, packages/fr/src/fr/triage/checkouts.py, packages/fr/src/fr/triage/cursor.py, packages/fr/src/fr/triage/drift.py, packages/fr/src/fr/triage/handback_rules.py, packages/fr/src/fr/triage/label_trust.py, packages/fr/src/fr/triage/model.py, packages/fr/src/fr/triage/move_blockers.py, packages/fr/src/fr/triage/operator_entries.py, packages/fr/src/fr/triage/pacing.py, packages/fr/src/fr/triage/pacing_state.py, packages/fr/src/fr/triage/probe.py, packages/fr/src/fr/triage/queue_exec.py, packages/fr/src/fr/triage/queue_facts.py, packages/fr/src/fr/triage/wave_driver.py, packages/fr/src/fr/triage/wave_driver_archive.py, packages/fr/src/fr/triage/wave_driver_execute.py, packages/fr/src/fr/triage/wave_driver_ports.py, packages/fr/src/fr/triage/wave_driver_queue.py, packages/fr/src/fr/triage/wave_driver_reach.py, packages/fr/src/fr/triage/wave_driver_reads.py, packages/fr/src/fr/triage/wave_driver_recovery.py, packages/fr/src/fr/triage/wave_driver_snapshot.py, packages/fr/src/fr/triage/wave_overlap.py, packages/fr/src/fr/triage/wave_queue.py, docs/explainers/fr-wave-driver.md, docs/explainers/fr-triage.md, tests/integration/test_queue_errors.py, tests/integration/test_queue_resume.py, tests/unit/test_label_trust.py, tests/unit/test_queue_exec.py, tests/unit/test_real_ghrestclient.py
```
```review-findings
l-errors-r1 | out | approval.py:380,387: the once-only keys of a refused approval hold no cause, so a first failed read silences the real refusal (labeller lacks write) at the same head
l-errors-r2 | out | operator_entries.py:304,309: the preapproval refusal keys hold no cause, and line 304 no PR number, so a later cause or another PR's refusal is never said
l-errors-r3 | out | triage_batch_cmd.py:407,420,432: a GitError behind a patch-id or succession read is dropped, so the approval is held without git's reason
```

<!-- fr:journal kind=finding scope=plan id=lv-1-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-1 -->
### lv-1-resolved · finding [fixed] · resolves lv-1: Pages and refusals did not say what the queue, the session closing and the move do (rounds 1 and 2)

Corrected on the driver, triage and herdr pages, in the skill and in the move's refusal.

<!-- fr:journal kind=finding scope=plan id=lv-2-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-2 -->
### lv-2-resolved · finding [fixed] · resolves lv-2: A runner that cannot be told, or a failed read behind a merge-ref proof, was lost (round 1)

Said once, and tried again. Cases `proof unread` and `trust rules unread` of the retry test.

<!-- fr:journal kind=finding scope=plan id=lv-3-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-3 -->
### lv-3-resolved · finding [fixed] · resolves lv-3: A failed read of an operator entry's PR spent the change that woke the driver (round 2)

`_queue_entry_failed` notes the repo. Case `entry unread`.

<!-- fr:journal kind=finding scope=plan id=lv-4-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-4 -->
### lv-4-resolved · finding [fixed] · resolves lv-4: A landed operator entry whose PR could not be read counted as merged, or as unmerged on resume (rounds 2 and 8)

Its number is taken from the record. Two tests in `test_queue_errors.py`.

<!-- fr:journal kind=finding scope=plan id=lv-5-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-5 -->
### lv-5-resolved · finding [fixed] · resolves lv-5: The wrapper around the patch-id reader dropped the succession check, so an approval stood where it was voided before (round 3)

`_NotedPatchIds` keeps `clean_since`. `test_the_drivers_patch_id_reader_keeps_the_succession_check`.

<!-- fr:journal kind=finding scope=plan id=lv-6-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-6 -->
### lv-6-resolved · finding [fixed] · resolves lv-6: A batch PR whose approval fr refused to record still entered the queue (round 4)

The snapshot asks the rule that records it. main landed the same fix as `first_refusal`, which the merge kept, with a test for an unread push record.

<!-- fr:journal kind=finding scope=plan id=lv-7-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-7 -->
### lv-7-resolved · finding [fixed] · resolves lv-7: Other failed reads an approval or a landing waits on were not tried again (rounds 4 and 5)

Label events and permissions, succession, lineage, gates, cursor, login and settings are noted. The spec's list is closed.

<!-- fr:journal kind=finding scope=plan id=lv-8-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-8 -->
### lv-8-resolved · finding [fixed] · resolves lv-8: Below the quota floor every pass read all live repos again (rounds 5 and 6)

`essential_at` stands for the full pass there, with or without one on record. `test_pass_kinds`.

<!-- fr:journal kind=finding scope=plan id=lv-9-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-9 -->
### lv-9-resolved · finding [fixed] · resolves lv-9: An unread `ci none` was told as a wrong setting (rounds 5 and 15)

The hold says it cannot tell, with the cause; another refusal of the block stands on its own. `test_an_unread_ci_none_is_never_told_as_a_wrong_setting`.

<!-- fr:journal kind=finding scope=plan id=lv-10-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-10 -->
### lv-10-resolved · finding [fixed] · resolves lv-10: A failed read behind a planless fix read as `no plan`, was kept, or ended the pass (rounds 6 to 10)

It is an unread cursor with its cause, never kept. Four cases in `test_triage_planless_debug.py`.

<!-- fr:journal kind=finding scope=plan id=lv-11-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-11 -->
### lv-11-resolved · finding [fixed] · resolves lv-11: A slot the forge never received failed every pass, and then blamed a workflow (rounds 12 to 23)

It is pending; the probe counts it as no change; the Need names the push, its wait starts at a late push, and one slot git cannot read hides nothing done for another. `test_the_need_for_a_slot_the_forge_never_received_names_the_push`.

<!-- fr:journal kind=finding scope=plan id=lv-12-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-12 -->
### lv-12-resolved · finding [fixed] · resolves lv-12: Texts said when a retry comes, what `ask` holds, what wakes the driver and what adopt does, and were wrong (rounds 3 to 24)

Corrected in the pages, the skill and its mirrors, the settings help, messages and docstrings.

<!-- fr:journal kind=finding scope=plan id=lv-13-resolved created=2026-12-25T16:55:31+00:00 state=fixed resolves=lv-13 -->
### lv-13-resolved · finding [fixed] · resolves lv-13: A change to how a carried planless fix is re-read was wrong (round 11)

Taken out again; the older defect it was for is lv-out-2.

<!-- fr:journal kind=finding scope=plan id=lv-out-1-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=lv-out-1 out_of_scope=true -->
### lv-out-1-resolved · finding [out-of-scope] · resolves lv-out-1: A git timeout while settings are read gives the defaults, so the driver can push in a repo set to `git.push: ask`

Older than this change and outside its eight issues; filed as a follow-up.

<!-- fr:journal kind=finding scope=plan id=lv-out-2-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=lv-out-2 out_of_scope=true -->
### lv-out-2-resolved · finding [out-of-scope] · resolves lv-out-2: The triage driver loses or repeats the cause of some failures, and some texts about it are out of date

Older than this change and outside its eight issues; filed as a follow-up.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-docs-accuracy-r1 out_of_scope=true -->
### l-docs-accuracy-r1-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r1: fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and ops/prose.py give a step that changes only the driver's state to the driver, while docs/ops.md:145 gives the state import to the operator and no driver code does it

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-docs-accuracy-r2 out_of_scope=true -->
### l-docs-accuracy-r2-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r2: docs/herdr-control-sessions.md:255 and fr-triage SKILL.md:105 say the driver starts close-out sessions, but a close-out runs in process and starts none

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-docs-accuracy-r3 out_of_scope=true -->
### l-docs-accuracy-r3-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r3: docs/explainers/fr-wave-driver.md:664 and fr-triage SKILL.md:102 say every conflicting open batch PR outside the queue is tried early, but batch_drive.py:1284-1288 leaves out gated PRs on the waiting list

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-errors-r1 out_of_scope=true -->
### l-errors-r1-resolved · finding [out-of-scope] · resolves l-errors-r1: approval.py:380,387: the once-only keys of a refused approval hold no cause, so a first failed read silences the real refusal (labeller lacks write) at the same head

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-errors-r2 out_of_scope=true -->
### l-errors-r2-resolved · finding [out-of-scope] · resolves l-errors-r2: operator_entries.py:304,309: the preapproval refusal keys hold no cause, and line 304 no PR number, so a later cause or another PR's refusal is never said

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-25T16:55:31+00:00 state=open resolves=l-errors-r3 out_of_scope=true -->
### l-errors-r3-resolved · finding [out-of-scope] · resolves l-errors-r3: triage_batch_cmd.py:407,420,432: a GitError behind a patch-id or succession read is dropped, so the approval is held without git's reason

Older than this change; tracked with lv-out-2.

<!-- fr:journal kind=finding scope=plan id=lv-out-1-resolved-2 created=2026-12-25T16:58:04+00:00 state=open resolves=lv-out-1 out_of_scope=true answered_by=operator -->
### lv-out-1-resolved-2 · finding [out-of-scope] · resolves lv-out-1: A git timeout while settings are read gives the defaults, so the driver can push in a repo set to `git.push: ask`

The operator: file it as its own issue; other commands depend on that fallback.

<!-- fr:journal kind=finding scope=plan id=lv-out-2-resolved-2 created=2026-12-25T16:58:14+00:00 state=open resolves=lv-out-2 out_of_scope=true answered_by=operator -->
### lv-out-2-resolved-2 · finding [out-of-scope] · resolves lv-out-2: The triage driver loses or repeats the cause of some failures, and some texts about it are out of date

The operator: file them as one follow-up issue.

<!-- fr:journal kind=finding scope=plan id=lv-out-1-resolved-3 created=2026-12-25T16:58:41+00:00 state=open resolves=lv-out-1 tracked_by=https://github.com/derio-net/super-fr/issues/2253 -->
### lv-out-1-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2253] · resolves lv-out-1: A git timeout while settings are read gives the defaults, so the driver can push in a repo set to `git.push: ask`

Filed at deliver as https://github.com/derio-net/super-fr/issues/2253.

<!-- fr:journal kind=finding scope=plan id=lv-out-2-resolved-3 created=2026-12-25T16:58:41+00:00 state=open resolves=lv-out-2 tracked_by=https://github.com/derio-net/super-fr/issues/2254 -->
### lv-out-2-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2254] · resolves lv-out-2: The triage driver loses or repeats the cause of some failures, and some texts about it are out of date

Filed at deliver as https://github.com/derio-net/super-fr/issues/2254.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved-2 created=2026-12-25T16:59:00+00:00 state=open resolves=l-docs-accuracy-r1 tracked_by=derio-net/super-fr#2254 -->
### l-docs-accuracy-r1-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-docs-accuracy-r1: fr-goal, fr-debugging, fr-brainstorming, fr-spec-reviewer and ops/prose.py give a step that changes only the driver's state to the driver, while docs/ops.md:145 gives the state import to the operator and no driver code does it

One of the items of #2254, which the operator chose to file as one issue.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved-2 created=2026-12-25T16:59:12+00:00 state=open resolves=l-docs-accuracy-r2 tracked_by=derio-net/super-fr#2254 -->
### l-docs-accuracy-r2-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-docs-accuracy-r2: docs/herdr-control-sessions.md:255 and fr-triage SKILL.md:105 say the driver starts close-out sessions, but a close-out runs in process and starts none

One of the items of #2254, which the operator chose to file as one issue.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved-2 created=2026-12-25T16:59:25+00:00 state=open resolves=l-docs-accuracy-r3 tracked_by=derio-net/super-fr#2254 -->
### l-docs-accuracy-r3-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-docs-accuracy-r3: docs/explainers/fr-wave-driver.md:664 and fr-triage SKILL.md:102 say every conflicting open batch PR outside the queue is tried early, but batch_drive.py:1284-1288 leaves out gated PRs on the waiting list

One of the items of #2254, which the operator chose to file as one issue.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved-2 created=2026-12-25T16:59:38+00:00 state=open resolves=l-errors-r1 tracked_by=derio-net/super-fr#2254 -->
### l-errors-r1-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-errors-r1: approval.py:380,387: the once-only keys of a refused approval hold no cause, so a first failed read silences the real refusal (labeller lacks write) at the same head

One of the items of #2254, which the operator chose to file as one issue.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved-2 created=2026-12-25T16:59:54+00:00 state=open resolves=l-errors-r2 tracked_by=derio-net/super-fr#2254 -->
### l-errors-r2-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-errors-r2: operator_entries.py:304,309: the preapproval refusal keys hold no cause, and line 304 no PR number, so a later cause or another PR's refusal is never said

One of the items of #2254, which the operator chose to file as one issue.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved-2 created=2026-12-25T17:00:08+00:00 state=open resolves=l-errors-r3 tracked_by=derio-net/super-fr#2254 -->
### l-errors-r3-resolved-2 · finding [deferred → derio-net/super-fr#2254] · resolves l-errors-r3: triage_batch_cmd.py:407,420,432: a GitError behind a patch-id or succession read is dropped, so the approval is held without git's reason

One of the items of #2254, which the operator chose to file as one issue.
