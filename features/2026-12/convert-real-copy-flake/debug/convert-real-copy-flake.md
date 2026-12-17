<!-- fr:journal-schema=6 -->
# Journal: 2026-12-convert-real-copy-flake--convert-real-copy-flake

<!-- fr:journal kind=repro scope=debug id=9e040cf01a9f created=2026-12-17T15:19:39+00:00 -->
### 9e040cf01a9f · repro · fr-branch-convert-real-copy fails 'is under stale' for 9 moved__ plans (release run 50078840539) and 'clones of the copy' on tmp_pack (CI 49976100485)

Release run 50078840539 (2026-12-17 14:42Z): fr placement convert's own check refused 9 plans, 'debt: the plan <X> is under stale', all moved__ features of old tip a9fe7c6c89. Unit repro: tests/unit/test_placement_convert_check.py::test_a_plan_dated_otherwise_is_no_difference_whatever_the_clock_says (old side dates the open plan 13 days before now, new side 15) fails with the same line.

<!-- fr:journal kind=root-cause scope=debug id=77ab3d6964fd created=2026-12-17T15:19:50+00:00 -->
### 77ab3d6964fd · root-cause · (a) convert_check compares the stale bucket at the wall clock while the conversion dates frozen features at their freeze commit, not fr's later move commit

Old branch: features/moved__2026-12-02-test-flakes/docs/fr/plans/... last touched by the move to quiet, 2026-12-03T15:12:39Z. Conversion (by design, convert.py docstring): one commit per feature dated as the old commit its files froze at, 2026-12-02T08:23:21Z (seen on the real converted origin/fr). debt.engine stale = no activity for 14 days; convert_check._debts computed both sides at datetime.now(), so from 12-16T08:23Z to 12-17T15:12Z the plans were stale after and not before. The release ran at 14:42Z, inside the window; main CI's run passed at the same minute only by its own timing/refs. Not a conversion defect: which plans CAN be stale (in progress or unmerged) is what the conversion decides; the hour they cross 14 days is the clock's.

<!-- fr:journal kind=root-cause scope=debug id=rc-b created=2026-12-17T15:23:45+00:00 -->
### rc-b · root-cause · (b) the bare copy's own detached git maintenance repacks it while the scenario hardlink-clones it

CI 49976100485: 'fatal: hardlink different from source at .../old/copy/.git/objects/pack/tmp_pack_*' from git clone "$ORIGIN" old/copy. git >= 2.45.1 refuses a hardlinked file whose stat changed during a local clone; tmp_pack_* is a pack being written in $ORIGIN. GIT_TRACE2 shows each 'git -C $ORIGIN fetch' spawns 'git maintenance run --auto --quiet --detach' (git 2.53 here); on a copy of this whole repo plus every remote branch it can repack in the background while the clones run. Fix: gc.auto 0 and maintenance.auto false in the copy before its first fetch.

<!-- fr:journal kind=finding scope=debug id=fix-a created=2026-12-17T15:25:45+00:00 state=fixed review_scope=in -->
### fix-a · finding [fixed] (reviewer: in scope) · convert_check compares debt as of a time past every date, and refuses a plan only one side can date

packages/fr/src/fr/placement/convert_check.py `_EVER`, `_Side.debt()`, `_debts`; the clock `now` removed from `check`, `_made`, `convert`. Tests first: tests/unit/test_placement_convert_check.py::test_a_plan_dated_otherwise_is_no_difference_whatever_the_clock_says (red: 'debt: the plan 2026-12-11-open is under stale', the release run's line) and ::test_a_plan_only_one_side_can_date_is_a_difference.

<!-- fr:journal kind=finding scope=debug id=fix-b created=2026-12-17T15:25:45+00:00 state=fixed review_scope=in -->
### fix-b · finding [fixed] (reviewer: in scope) · the real-copy scenario turns gc.auto and maintenance.auto off in its bare copy before its first fetch

tests/scenarios/fr-branch-convert-real-copy.sh; tripwire tests/unit/test_scenario_real_copy_no_writer.py (red before the two config lines).

<!-- fr:journal kind=discovery scope=debug id=pause-state created=2026-12-17T15:28:44+00:00 -->
### pause-state · discovery · PAUSED for the omp switch at step review: fix committed (d8f3b81b8e, eb0abe5117), review received, resolve not yet applied

Done: debug resolved (fix-a, fix-b fixed). Reviewer returned d-r1 (in, fixed by eb0abe5117 test_a_plan_only_the_conversion_can_date_is_a_difference), d-r2 (in, refute: fragment is features/2026-12/convert-real-copy-flake/change.yaml on fr, written by fr change add), d-r3 (out, pre-existing: check never compares last_activity/run-branch mapping). The review record is written at runs/convert-real-copy-flake/records/review.yaml (evidence reviewer = the reviewer's dispatch id); its resolve was refused only because d-r3 is open: run `fr journal resolve --scope debug --slug 2026-12-convert-real-copy-flake--convert-real-copy-flake --id d-r3 --state out-of-scope --note ...` (note: d-r1..d-r3 entries are in the record, not yet in the journal; the resolve adds them), then resolve review, then deliver (fr push, fr pr create draft, file d-r3 with fr journal file, fr pr settle). Verified: tests/unit/test_placement_convert_{check,refuses,build}.py + test_straggler.py + test_scenario_real_copy_no_writer.py pass (222+); ruff, mypy, fr docs check clean. NOT yet verified: tests/integration/test_scenarios.py::test_fr_branch_convert_real_copy end to end (inside the devcontainer it fails on 'dubious ownership' because the scenario sets HOME; run it on the host from the worktree: uv run pytest -m '' tests/integration/test_scenarios.py::test_fr_branch_convert_real_copy). Fast tier not run yet.

<!-- fr:journal kind=root-cause scope=debug id=rc-c created=2026-12-17T15:38:09+00:00 -->
### rc-c · root-cause · The RC rejects completed plans at their <10.0.0 ceiling; the sweep reclassifies a parse failure as in progress

Release 50078840539 jobs 154394624339 (14:52:33Z) and 154416747423 (15:26:51Z) hit successive checks. Correction to 77ab3d6964fd: the initial nine became eligible for stale only because the 10.0 parser rejected them. Their Dec 3 15:12:39Z move versus earlier freeze dates split them at 14:52; by 15:26 both candidate reads agreed. The outer oracle is v9.2.8, not the installed 9.5.0, and tests/unit/old_answers.py fixes Dec 25 00:00Z, not the job clock.

Replayed with main ab3aa7f17a, old a9fe7c6c89 (v9.2.8 source), converted 25599cc37d01 (same candidate code, varying only parser.INSTALLED_FR_VERSION), offline compute at that fixed instant. Complete unprojected lists as sets: A = 2026-11-27-arch-shared-helpers, 2026-11-27-plan-ops-split, 2026-11-28-alacarte-settings, 2026-11-30-bookkeeping-lane-cost, 2026-11-30-epics-kind-and-verbs, 2026-11-30-history-page-ux, 2026-11-30-queue-followups-2, 2026-12-01-gate-blockers-shared, 2026-12-01-post-merge-steps, 2026-12-01-restart-fresh-sessions, 2026-12-01-run-leftovers-phase, 2026-12-02-consumer-ci-pin, 2026-12-02-test-flakes, 2026-12-07-readers-and-closeout. B = 2026-12-12-fr-branch-layout. S = 2026-12-07-gates-and-queue, 2026-12-07-cleanup-and-default. Before and 9.5.0 after: archivable A+B, stale S. RC and 10.0.0 after: archivable empty, stale A+S; B last changed Dec 15, fewer than 14 days. Manual_open empty throughout. No duplicates or overlap. Individually parsing the 15 old plan folders: all complete at 9.5.0; all rejected on their upper bound at both 10.0.0rc1 and 10.0.0. This explains the 14 changes and one absence without a projection collision or an ops-gate difference.

<!-- fr:journal kind=finding scope=debug id=fix-c created=2026-12-17T15:44:26+00:00 state=fixed review_scope=in -->
### fix-c · finding [fixed] (reviewer: in scope) · Repair cross-feature plan metadata in memory before checking completion

fce906adbf: _feature_sweep passes cross_feature to parse; _as_current runs the registered repairs (quiet-cutover R27). No frozen bytes change; floors, pins, exclusions, malformed constraints and ordinary execution stay gated. Replayed rc-c with the fix: v9.2.8 before, candidate at 9.5.0, 10.0.0rc1 and 10.0.0 after each have exactly A+B archivable, S stale, no manual_open. New RC/final and refusal tests in test_placement_merged_archive.py. 320 focused tests passed. The S4 ops-post path resolves the emitted directory and reads ops.yaml and phase blocks via load_ops, not the strict plan parser; ops stub is a different command. Static trace only.

<!-- fr:journal kind=decision scope=debug id=keep-current-clock created=2026-12-17T15:51:56+00:00 -->
### keep-current-clock · decision · Supersede fix-a: retain the current stale-membership refusal

The RC ceiling failure accounts for both attempts. Date skew determined when the first check exposed it, not whether a completed plan should ever have entered stale. There is no independent reason to replace the current instant. Restored the clock argument and direct bucket comparison (R17); a loss of recent activity with a remaining older date must refuse. Retain the additional one-sided dating refusal for plans both sides already report stale. The scenario and its independent debt projection remain strict.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-17T15:54:47+00:00 -->
### review-1 · review · one reviewer over d8f3b81b8e: 3 findings (d-r1, d-r2 in; d-r3 out)

Far-future comparison judged stricter, not looser; no remaining now= caller; no other clock read in the check path; scenario fix complete for the observed race.

<!-- fr:journal kind=review scope=debug id=review-rc created=2026-12-17T15:54:47+00:00 -->
### review-rc · review · RC delta review (t4v, omp hard): no findings

Reviewed parser, feature sweep and regression tests against eb0abe5117. The registered R27 repair runs on a scratch copy; constraints and schema validation still apply. Ordinary parsing and repo sweeps remain strict.

<!-- fr:journal kind=review scope=debug id=review-final created=2026-12-17T15:54:47+00:00 -->
### review-final · review · ReleaseVerdict reviewed the resumed fix: d-r1 to d-r6

Re-evaluated the previous findings and the R27 read. Restoring current stale membership addresses d-r4. Test the actual bare copy rather than shell text, and keep the fragment consistent with the final behavior.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-17T15:54:47+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · the one-side-can't-date refusal is tested in one direction only

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-17T15:54:47+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · no .changes/ fragment in the worktree for a change under packages/fr/src

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-17T15:54:47+00:00 state=open review_scope=out -->
### d-r3 · finding [open] (reviewer: out of scope) · the check never compares a stale plan's last_activity or its run-branch mapping; a conversion losing a plan's branch while its plan dir still dates it goes unseen (pre-existing)

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-17T15:54:47+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · A far-future comparison hides a plan that loses its recent branch activity but retains an older date.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-17T15:54:47+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The scenario tripwire matched shell source, including commented-out Git configuration.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-17T15:54:47+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · The fragment still described the discarded far-future comparison.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-17T15:54:47+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: the one-side-can't-date refusal is tested in one direction only

tests/unit/test_placement_convert_check.py::test_a_plan_only_the_conversion_can_date_is_a_difference pins the reverse message.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-17T15:54:47+00:00 state=refuted resolves=d-r2 -->
### d-r2-resolved · finding [refuted] · resolves d-r2: no .changes/ fragment in the worktree for a change under packages/fr/src

Under quiet the fragment lives on the fr branch, features/2026-12/convert-real-copy-flake/change.yaml (bump patch), written and pushed by `fr change add`; scripts/changes.py reads it there (spec 2026-12-12-fr-branch-layout R25).

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-17T15:54:47+00:00 state=open resolves=d-r3 out_of_scope=true -->
### d-r3-resolved · finding [out-of-scope] · resolves d-r3: the check never compares a stale plan's last_activity or its run-branch mapping; a conversion losing a plan's branch while its plan dir still dates it goes unseen (pre-existing)

Pre-existing: the conversion check did not compare the plan-to-run branch mapping or exact last activity. The date can legitimately change when files are frozen. Track preservation of branch attribution separately.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-17T15:54:47+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: A far-future comparison hides a plan that loses its recent branch activity but retains an older date.

Restored the original shared clock and bucket comparison. The 13-to-15-day regression requires a stale-membership refusal.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-17T15:54:47+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: The scenario tripwire matched shell source, including commented-out Git configuration.

The scenario initializes its bare origin with init_copy; the test runs that initializer and queries both local Git settings before any fetch.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-17T15:54:47+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: The fragment still described the discarded far-future comparison.

Replaced the patch fragment with the major-upgrade fix and preservation of current debt.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved-2 created=2026-12-17T15:55:35+00:00 state=open resolves=d-r3 tracked_by=https://github.com/derio-net/super-fr/issues/2090 -->
### d-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2090] · resolves d-r3: the check never compares a stale plan's last_activity or its run-branch mapping; a conversion losing a plan's branch while its plan dir still dates it goes unseen (pre-existing)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2090.

<!-- fr:journal kind=discovery scope=debug id=final-evidence created=2026-12-17T16:09:36+00:00 -->
### final-evidence · discovery · RC replay, edge refusals and final real-copy verification

At main ab3aa7f17a, old a9fe7c6c89 and converted 25599cc37d01, offline compute with the RC parser gave identical sorted plan lists at 14:52:33Z, 15:12:39Z and 15:26:51Z Dec 17 (15 archivable, 0 stale, 0 manual). At Dec 25 the raw buckets are 15/2/0 on both sides. Sorted lists also identical for v9.2.8 before versus 9.5, 10.0rc1 and final after at Dec 25. Four red tests (commented constraints on RC and final; malformed phase; missing newer-stamp notice) passed after the repair. Focused tests 374 passed, real Git bare-copy settings passed, docs current. At eb5bd72fea the host test_fr_branch_convert_real_copy passed in 680.42s, bounded --fr-ended tier 1078 passed / 3 skipped. An intermediate run spanning a shell-script edit is discarded; both final scripts pass bash -n. CI is the suite witness.
