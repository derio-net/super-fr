<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-release-train-finishes--release-train-finishes

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T20:00:36+00:00 -->
### repro-1 · repro · On v11.1.0 a tagged candidate never gets its final, and the drive exits with its release in CI

Synthetic: `tests/integration/test_owed_release.py` (real release program, private remote) prints `is tagged: nothing to release` on a tip tagged v4.24.0-rc.1 with no gate waiting. `tests/unit/test_release_train_drive.py` (real paced loop and queue executor) prints `built slot-1 release` then `pending 0, closing 0` and exits 0. Both committed red in 73dbdda490, before the fix.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-1 created=2026-12-22T20:00:54+00:00 -->
### ruled-1 · ruled-out · Not the release program

`release_program.decide` already answers `final` for a candidate tip with nothing waiting and `none` while a gate waits (`test_the_rule_decides_final_candidate_or_none`). It was never run.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-2 created=2026-12-22T20:01:07+00:00 -->
### ruled-2 · ruled-out · Not that an open release train is never counted

`operator_work` counts `QueuePlan.releasing`, so a pass that starts with the train in CI is not done. The pass that builds the train plans before the program is asked, so its count is 0.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T20:01:22+00:00 -->
### cause-1 · root-cause · The driver decides that no release work is left from facts read before the release program ran

Two places, both named by the issues; the operator confirmed fixing both here. (1) `waits_for_tag` stops on any tag at the base, a candidate included, so the program is not asked (#2175). (2) The work count comes from the plan: a train built, or not built on an error, during the pass counts 0, and one landing or ending counted 0 before its outcome was known (#2181). With quota pacing the next pass would also carry the unchanged repo unread, plan no queue for it and end the drive.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T20:01:37+00:00 state=fixed -->
### fix-1 · finding [fixed] · Only a final tag stops early, and an unfinished release train is work

`waits_for_tag` stops on a final tag only. `QueueExecutor.releasing` reports what the pass built or failed to build; the settled summary counts it, and an open train counts until the next pass has seen what came of it. `pacing.json` keeps the repos concerned (`releasing`), and `releasing_repos` adds those whose record holds an open train or an unblocked ask, so the next pass reads them. A blocked release is a Need: the drive ends with exit 3.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-22T21:11:51+00:00 -->
### review-1 · review · Six independent reviews; the last, on the delivered code, found no defect this change causes

ReleaseTrainReview, ReleaseTrainRecheck, ReleaseTrainFinal, ReleaseTrainClose, ReleaseTrainHead and ReleaseTrainDelivered, each a fresh reviewer on Opus, raised d-r1 to d-r14. d-r1 to d-r13 are fixed. ReleaseTrainHead and ReleaseTrainDelivered both reviewed 47254f71fc, the head under review: the first raised nothing, the second d-r14, out of scope. Both judged the empty follow-up declaration right. The journal holds d-r1 to d-r13 as rv-1 to rv-13, since the review step was reissued after their fixes.

<!-- fr:journal kind=finding scope=debug id=rv-1 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-1 · finding [open] (reviewer: in scope) · One failed git fetch drops the repo's queue plan, so the drive still exits 0 with its release train in CI or not built

From ReleaseTrainReview, which returned it as d-r1 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-2 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-2 · finding [open] (reviewer: in scope) · A permanent release-program refusal counts as releasing on every pass, so the drive polls forever

From ReleaseTrainReview, which returned it as d-r2 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-3 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-3 · finding [open] (reviewer: in scope) · fr docs check fails: fr-triage.md and herdr-control-sessions.md cover changed files

From ReleaseTrainReview, which returned it as d-r3 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-4 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-4 · finding [open] (reviewer: in scope) · Permanent release failures outside the program's answer are marked pending, so the drive polls forever

From ReleaseTrainRecheck, which returned it as d-r4 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-5 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-5 · finding [open] (reviewer: in scope) · One failed PR or label read at an RC-tagged tip is reported as no release is owed

From ReleaseTrainRecheck, which returned it as d-r5 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-6 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-6 · finding [open] (reviewer: in scope) · A permanent operator-only queue hold counts an asked release as pending

From ReleaseTrainRecheck, which returned it as d-r6 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-7 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-7 · finding [open] (reviewer: in scope) · An open release-only train that cannot land is counted pending with no limit

From ReleaseTrainFinal, which returned it as d-r7 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-8 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-8 · finding [open] (reviewer: in scope) · The d-r5 check raises on every none with an unknown gate state

From ReleaseTrainFinal, which returned it as d-r8 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-9 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-9 · finding [open] (reviewer: in scope) · A transient queue hold on the first pass drops the planned release-train action

From ReleaseTrainFinal, which returned it as d-r9 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-10 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-10 · finding [open] (reviewer: in scope) · releasing_repos ignores queue scope, and the open/asked tests seed a foreign scope id

From ReleaseTrainFinal, which returned it as d-r10 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-11 created=2026-12-22T21:11:51+00:00 state=open review_scope=out -->
### rv-11 · finding [open] (reviewer: out of scope) · read_slots takes build times only from queue_built events, so a release-only train never raises the Need for a check that did not report

From ReleaseTrainFinal, which returned it as d-r11 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-12 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-12 · finding [open] (reviewer: in scope) · An open release-only train on which no check reports polls forever when the repo names no required checks

From ReleaseTrainClose, which returned it as d-r12 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=rv-13 created=2026-12-22T21:11:51+00:00 state=open review_scope=in -->
### rv-13 · finding [open] (reviewer: in scope) · The scope test passes with releasing_repos ignoring the scope

From ReleaseTrainClose, which returned it as d-r13 before the review step was reissued on the fixed code.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-22T21:11:51+00:00 state=open review_scope=out -->
### d-r14 · finding [open] (reviewer: out of scope) · After `fr triage queue release --retry`, a drive restarted within 15 minutes of its last full pass exits 0 without retrying the release

From ReleaseTrainDelivered, shown with a throwaway test on the fake drive. A plain `--retry` clears the block and leaves neither an open train nor an asked version, so `releasing_repos` (`probe.py`) does not select the repo. With an unchanged forge and a full pass under 15 minutes old, the paced pass carries the repo unread, plans no queue for it and the drive reads as done. `origin/main` carries the repo the same way. Workaround: wait 15 minutes, or ask with `--version X.Y.Z`. Fix: select a record whose last release event is an unanswered retry.

<!-- fr:journal kind=finding scope=debug id=rv-1-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-1 -->
### rv-1-resolved · finding [fixed] · resolves rv-1: One failed git fetch drops the repo's queue plan, so the drive still exits 0 with its release train in CI or not built

A release owed before a pass that could not read the repo stays pending (`_settled`), and `pacing.json` keeps the repo. Test: `test_a_repo_whose_queue_could_not_run_still_owes_its_release`.

<!-- fr:journal kind=finding scope=debug id=rv-2-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-2 -->
### rv-2-resolved · finding [fixed] · resolves rv-2: A permanent release-program refusal counts as releasing on every pass, so the drive polls forever

`RELEASE_TRIES`: ten completed passes in a row without the release make it the operator's, exit 3. Test: `test_a_release_that_is_never_built_ends_the_drive_as_the_operators`.

<!-- fr:journal kind=finding scope=debug id=rv-3-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-3 -->
### rv-3-resolved · finding [fixed] · resolves rv-3: fr docs check fails: fr-triage.md and herdr-control-sessions.md cover changed files

Stamped; `fr docs check` reports 37 pages current.

<!-- fr:journal kind=finding scope=debug id=rv-4-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-4 -->
### rv-4-resolved · finding [fixed] · resolves rv-4: Permanent release failures outside the program's answer are marked pending, so the drive polls forever

One rule for every cause, `RELEASE_TRIES`, in place of sorting failures into kinds.

<!-- fr:journal kind=finding scope=debug id=rv-5-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-5 -->
### rv-5-resolved · finding [fixed] · resolves rv-5: One failed PR or label read at an RC-tagged tip is reported as no release is owed

An unknown gate state with no release made is an error, tried again. Test: `test_a_gate_state_that_could_not_be_read_is_no_answer`.

<!-- fr:journal kind=finding scope=debug id=rv-6-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-6 -->
### rv-6-resolved · finding [fixed] · resolves rv-6: A permanent operator-only queue hold counts an asked release as pending

Counted toward `RELEASE_TRIES`. Test: `test_a_release_whose_queue_stays_held_ends_the_drive_as_the_operators`.

<!-- fr:journal kind=finding scope=debug id=rv-7-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-7 -->
### rv-7-resolved · finding [fixed] · resolves rv-7: An open release-only train that cannot land is counted pending with no limit

A paused landing (`QueuePlan.release_held`) and a check that never reports count toward `RELEASE_TRIES`. Test: `test_an_open_train_that_cannot_land_ends_the_drive_as_the_operators`.

<!-- fr:journal kind=finding scope=debug id=rv-8-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-8 -->
### rv-8-resolved · finding [fixed] · resolves rv-8: The d-r5 check raises on every none with an unknown gate state

Only when a candidate newer than the last final exists (`_candidate_owed`). Test: `test_an_unread_gate_state_holds_nothing_when_no_candidate_waits_for_its_final`.

<!-- fr:journal kind=finding scope=debug id=rv-9-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-9 -->
### rv-9-resolved · finding [fixed] · resolves rv-9: A transient queue hold on the first pass drops the planned release-train action

`held_plan` marks the plan `release_held`. Test: `test_a_hold_on_the_first_pass_does_not_end_the_drive_before_it_asks`. Accepted: a clone fetch failing on a drive's very first pass, with nothing recorded as owed, still ends it, since a clone missing on this host reads the same.

<!-- fr:journal kind=finding scope=debug id=rv-10-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-10 -->
### rv-10-resolved · finding [fixed] · resolves rv-10: releasing_repos ignores queue scope, and the open/asked tests seed a foreign scope id

It reads `latest_record` of this scope; the tests seed the host's own scope id.

<!-- fr:journal kind=finding scope=debug id=rv-11-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-11 -->
### rv-11-resolved · finding [fixed] · resolves rv-11: read_slots takes build times only from queue_built events, so a release-only train never raises the Need for a check that did not report

Fixed here because the operator chose it in the question put to them on 2026-12-22: d-r7 depends on it. Test: `test_a_release_only_train_no_check_reports_on_is_a_need_once_overdue`.

<!-- fr:journal kind=finding scope=debug id=rv-12-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-12 -->
### rv-12-resolved · finding [fixed] · resolves rv-12: An open release-only train on which no check reports polls forever when the repo names no required checks

`read_slots` raises a Need for it once overdue; the same test covers both cases.

<!-- fr:journal kind=finding scope=debug id=rv-13-resolved created=2026-12-22T21:11:51+00:00 state=fixed resolves=rv-13 -->
### rv-13-resolved · finding [fixed] · resolves rv-13: The scope test passes with releasing_repos ignoring the scope

Replaced by `test_only_this_scopes_open_train_keeps_a_pass_from_being_quiet`.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-22T21:11:51+00:00 state=open resolves=d-r14 out_of_scope=true -->
### d-r14-resolved · finding [out-of-scope] · resolves d-r14: After `fr triage queue release --retry`, a drive restarted within 15 minutes of its last full pass exits 0 without retrying the release

Held before this change (the carried repo is quota pacing's); a separate defect, to be filed.

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved-2 created=2026-12-22T21:13:27+00:00 state=open resolves=d-r14 tracked_by=https://github.com/derio-net/super-fr/issues/2194 -->
### d-r14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2194] · resolves d-r14: After `fr triage queue release --retry`, a drive restarted within 15 minutes of its last full pass exits 0 without retrying the release

Filed at deliver as https://github.com/derio-net/super-fr/issues/2194.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-22T23:11:05+00:00 -->
### review-2 · review · The diff merged with main v11.1.2, reviewed again, raised nothing

ReleaseTrainMerged, a fresh reviewer on Opus, reviewed de77058ac3: origin/main 7e1b27b28a merged, with conflicts on four reviewed stamps only. It confirmed that the merge kept both sides and that the fix works with the changes of #2174, raised no finding, and judged the empty follow-up declaration right. 868 focused tests passed on the merged tree.
