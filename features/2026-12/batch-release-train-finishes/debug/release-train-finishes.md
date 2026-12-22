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
