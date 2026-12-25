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
