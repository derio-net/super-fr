<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-landing-evidence--landing-evidence

<!-- fr:journal kind=discovery scope=plan id=p1-fr-push-log-reaches-the-creation created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-fr-push-log-reaches-the-creation · discovery · The fr branch's push log reaches back to its creation (phase 1)

Followed with `per_page=100` on 2026-12-26, the activity log of this repository's
`fr` branch held 1422 entries on 15 pages: 1421 `push` and, as the very last entry,
one `branch_creation` (2026-12-11T14:34:30Z, `before` forty zeros). Every entry's
`before` is the `after` of the one below it, no two entries share a second, and the
last page carries only a `rel="prev"` link. At about 100 pushes a day the log of a
busy `fr` branch outgrows `ACTIVITY_PAGE_CAP` (30 pages of 100) in about a month, so
a merged PR's commit must be kept on the first pass after it lands (R5).

<!-- fr:journal kind=decision scope=plan id=p1-baseline-record-feature-is-the-id-at-the-commit created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-baseline-record-feature-is-the-id-at-the-commit · decision · The kept record names the feature by its id at the landing commit; the ledger maps it to the tip (phase 1)

`find_baseline` reads the feature and the run at the landing commit itself (it must,
to check a kept record against "what is read at the commit", R5), so the record's
`feature` is the id at that commit, which never changes. `gated_rows_at(baseline=)`
maps it to the tip's id through `PlacementView.feature_at_tip` (the same id for a clean
commit, `formerly` for an old-layout one, narrowed by the old spec when one old
directory became several features), and a missing or ambiguous match is a
`TriageError`. So `LedgerRead` carries no feature id: nothing downstream needs it.

<!-- fr:journal kind=decision scope=plan id=p1-push-log-errors-split-final-and-passing created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-push-log-errors-split-final-and-passing · decision · pushlog.py defines its two errors; the client raises the final one, the driver maps forge failures to the other (phase 1)

`PushLogCutError` (the log cannot be followed back: final) and `PushLogReadError` (the
read failed: may pass) live in `fr.placement.pushlog`, which imports nothing but
`timestamps.parse_aware`; `fr.ghclient` raises the cut one from the shared page walk,
and `fr.triage.baseline.push_log` turns `GhError` and `UnsupportedForgeOperation` into
the read one. The reader thus knows no client, and every forge failure is a reason that
may pass, never kept (R4, R5).

<!-- fr:journal kind=decision scope=plan id=p1-landing-mixin created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-landing-mixin · decision · The driver's landing reads are a mixin of their own, wave_driver_landing.py (phase 1)

`wave_driver_execute.py` is at 997 of the layering test's 1000 lines and
`batch_drive.py` at its budget, so `_landing`, `_push_log` and `_keep_baselines` are
`LandingMixin`; `run_pass` gains one call to `_keep_baselines` right after the snapshot
(with `--yes`), and the write goes through a new `DriverPorts.save_baselines`. The
loose route no longer shares one read of every cursor at the tip: each PR's cursor is
read at its own landing, and `gated_rows_at` lost its `texts` parameter.

<!-- fr:journal kind=finding scope=plan id=p1-fragment-check-needs-origin-fr created=2026-12-26T10:32:24+00:00 phase=1 state=open review_scope=in -->
### p1-fragment-check-needs-origin-fr · finding [open] (reviewer: in scope) · The change fragment is committed in the fr worktree but not pushed, so check-change-fragment still fails here (phase 1)

`features/2026-12/batch-landing-evidence/change.yaml` is committed on the local `fr`
branch (ad17dccddb). `scripts/check-change-fragment.py origin/main` reads `origin/fr`,
so it passes only once the orchestrator pushes `fr`; this executor may not push.

<!-- fr:journal kind=discovery scope=plan id=p1-old-layout-dir-splits-by-spec created=2026-12-26T10:32:24+00:00 phase=1 -->
### p1-old-layout-dir-splits-by-spec · discovery · One old-layout feature directory can convert into several features, one per spec (phase 1)

A sandbox feature root of the old layout that held two specs converted into two clean
features, both naming the same old directory in `formerly.features`. So the tip's
feature of a landing commit in the old layout is matched by the old directory and, when
that names several, by the old spec too (`PlacementView.feature_at_tip`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Read baseline.py, the BaselineRecord model and save_baselines after green: save_baselines is the same three-line sibling of save_queues over the shared _rewrite, find_baseline's kept and found paths already share _held and _read_at, and the one-record-per-PR rule lives once in the Judgements validator, which the writer's own re-validation reuses. Nothing was duplicated to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Read gated_rows_at, read_cursors, _snapshot, _append_outcomes and _recorded_rows after green: the commit a read is made at is decided once, by runview.commit_for, the feature id once at the top of gated_rows_at, and the formerly lookup lives once in PlacementView.feature_at_tip. The texts parameter of gated_rows_at lost its last caller in T4 and was removed there.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-26T10:32:24+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Docs and the change fragment only, no code: the four pages each say the new behaviour once in the section the plan names, and AGENTS.md says it in the one ledger paragraph and the schema list.

<!-- fr:journal kind=finding scope=plan id=le-rev-1 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-1 · finding [open] (reviewer: in scope) · A back-dated later amendment in the run's own fragment marks another feature's gated row walked despite the baseline (phase 1)

ledger._recorded_rows folded the run's own feature frozen by commit date.

<!-- fr:journal kind=finding scope=plan id=le-rev-2 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-2 · finding [open] (reviewer: in scope) · A temporary git or view read failure at the landing commit is kept as a final reason and holds the gate for ever (phase 1)

baseline._read_at turned every SettingsError into a kept reason.

<!-- fr:journal kind=finding scope=plan id=le-rev-3 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-3 · finding [open] (reviewer: in scope) · An empty merge commit or head raises an uncaught ValidationError, and the loose route calls _landing outside its try (phase 1)

BaselineRecord needs a non-empty head and merge commit.

<!-- fr:journal kind=finding scope=plan id=le-rev-4 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-4 · finding [open] (reviewer: in scope) · test_triage_ledger_quiet.py still calls _read with three arguments and fails with a TypeError (phase 1)

A caller of a changed signature that the fast tier did not reach.

<!-- fr:journal kind=finding scope=plan id=le-rev-5 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-5 · finding [open] (reviewer: in scope) · Two runs on one branch become a final unknown, so a batch PR that was judged before is now held for ever (phase 1)

baseline._read_at asked for exactly one run on the branch.

<!-- fr:journal kind=finding scope=plan id=le-rev-6 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-6 · finding [open] (reviewer: in scope) · gated_rows_at ignores the baseline's run, so under repo a reused branch is judged by another run's rows (phase 1)

The run was kept in the record and never used.

<!-- fr:journal kind=finding scope=plan id=le-rev-7 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-7 · finding [open] (reviewer: in scope) · An empty or malformed push log counts as final, and an object body raises an uncaught KeyError (phase 1)

A log that lags was kept as one that never reaches back.

<!-- fr:journal kind=finding scope=plan id=le-rev-8 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-8 · finding [open] (reviewer: in scope) · A baseline found for a batch PR is not kept when its repository's gated list was unread or cut (phase 1)

_keep_baselines kept only PRs in facts.gated_prs.

<!-- fr:journal kind=finding scope=plan id=le-rev-9 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-9 · finding [open] (reviewer: in scope) · Later own-feature rows still leak into the answer or make the ledger unreadable, because the filter reads only the tip (phase 1)

_own_rows looked at the tip's fragments alone.

<!-- fr:journal kind=finding scope=plan id=le-rev-10 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-10 · finding [open] (reviewer: in scope) · No test runs the real _landing, and the stealth, repo, kept-record and two-match cases are missing (phase 1)

Every driver test replaced the function that joins the parts.

<!-- fr:journal kind=finding scope=plan id=le-rev-11 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-11 · finding [open] (reviewer: in scope) · The held message omits --notes and --run, and names a command that stealth always refuses (phase 1)

The printed command did not run as printed.

<!-- fr:journal kind=finding scope=plan id=le-rev-12 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-12 · finding [open] (reviewer: in scope) · The lagging-log reason contains the tip's sha, so the once-only report repeats as fr moves (phase 1)

The once-only key is the whole message.

<!-- fr:journal kind=finding scope=plan id=le-rev-13 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-13 · finding [open] (reviewer: in scope) · An unknown baseline hides the report of a mistyped gate label (phase 1)

gate_actions returned before it.

<!-- fr:journal kind=finding scope=plan id=le-rev-14 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-14 · finding [open] (reviewer: in scope) · Every held PR costs an extra pr_view on every pass, even with a kept record (phase 1)

The merged head and merge commit never change after the merge.

<!-- fr:journal kind=finding scope=plan id=le-rev-15 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-15 · finding [open] (reviewer: in scope) · Under repo the loose route no longer shares one cursor read, and its test was deleted (phase 1)

The spec drops the sharing only under quiet and stealth.

<!-- fr:journal kind=finding scope=plan id=le-rev-16 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-16 · finding [open] (reviewer: in scope) · The fr-triage skill's schema sentence lost a comma between the queues and queue_requests lists (phase 1)

A slip of this change.

<!-- fr:journal kind=finding scope=plan id=le-rev-17 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-17 · finding [open] (reviewer: in scope) · The fold pins only the fragments, so a back-dated edit of the run's own spec still changes which gate holds a row (phase 1)

Admission read the run's own spec and cursors at a commit chosen by dates.

<!-- fr:journal kind=finding scope=plan id=le-rev-18 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-18 · finding [open] (reviewer: in scope) · Pins replace the first freeze of an adopted feature instead of its adoption commit, and are ignored for a feature whose merge cannot be told (phase 1)

The order of amendments was wrong and later rows leaked in.

<!-- fr:journal kind=finding scope=plan id=le-rev-19 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-19 · finding [open] (reviewer: in scope) · landed_run ignores the PR recorded in a step's emitted.pr (phase 1)

Two such runs were held for good and a run that delivered another PR was accepted.

<!-- fr:journal kind=finding scope=plan id=le-rev-20 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-20 · finding [open] (reviewer: in scope) · Under stealth a failed read names a fr gate pass command that stealth always refuses (phase 1)

by_hand was not set on the failed reads.

<!-- fr:journal kind=finding scope=plan id=le-rev-21 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-21 · finding [open] (reviewer: in scope) · Records of still gated PRs are dropped or never kept when the PR is also filed under an issue (phase 1)

_keep_baselines read labels from the first collected copy, which often has none. Caused by the fix of a tripwire in the round before.

<!-- fr:journal kind=finding scope=plan id=le-rev-22 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-22 · finding [open] (reviewer: in scope) · The test for le-rev-17's unsafe direction passes on the unfixed commit (phase 1)

Its other feature had no spec and the edit named an unknown strategy.

<!-- fr:journal kind=finding scope=plan id=le-rev-23 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-23 · finding [open] (reviewer: in scope) · The fold-pins test for a merge that cannot be told never reaches that case (phase 1)

It passed with the fix removed.

<!-- fr:journal kind=finding scope=plan id=le-rev-24 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-24 · finding [open] (reviewer: in scope) · Under the REST client the gated copy has no head branch, so the landing is saved as never knowable and the gate is held for good (phase 1)

RealGhRestClient.list_merged_prs_by_label gives an empty headRefName.

<!-- fr:journal kind=finding scope=plan id=le-rev-25 created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### le-rev-25 · finding [open] (reviewer: in scope) · A kept reason drops the run names, so from the second pass the printed fr gate pass lacks --run and is refused (phase 1)

BaselineRecord kept only the reason.

<!-- fr:journal kind=finding scope=plan id=p1-fork-landing created=2026-12-26T13:52:08+00:00 phase=1 state=open review_scope=in -->
### p1-fork-landing · finding [open] (reviewer: in scope) · Under the REST client a merged PR from a fork reaches the landing path by its branch name (phase 1)

Its list gives isCrossRepository false for every PR, and the landing path trusted the branch name. Found by the driver of this run while le-rev-24 was fixed.

<!-- fr:journal kind=finding scope=plan id=le-rev-26 created=2026-12-26T13:52:08+00:00 phase=2 state=open review_scope=in -->
### le-rev-26 · finding [open] (reviewer: in scope) · fr-exit-gates.md still says a PR outside a batch needs exactly one run on its branch (phase 2)

The driver takes the run whose cursor records the PR, else the branch's only run. Phase 2 edits the same section, so it is fixed there.

<!-- fr:journal kind=finding scope=plan id=le-rev-27 created=2026-12-26T13:52:08+00:00 phase=2 state=open review_scope=in -->
### le-rev-27 · finding [open] (reviewer: in scope) · The pr/repo run selection in gated_rows_at and _run_text is unreachable, its docstring is false, and the #2052 regression test guards only that dead branch (phase 2)

Phase 2 changes gated_rows_at again, so the branch goes there and the test moves to landed_run.

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-26T13:52:08+00:00 phase=1 lens=tests step=review-phase -->
### lens-tests-1 · lens · The regression suite is the only verification of this change, and phase 1's driver tests first stubbed the function that joins the parts (phase 1)

<!-- fr:journal kind=decision scope=plan id=p1-another-id-holds created=2026-12-26T13:52:08+00:00 phase=1 -->
### p1-another-id-holds · decision · A landing from the old layout whose feature has another id at the tip is held (phase 1)

The spec matches a feature of an old-layout landing through `formerly`. The ledger does that, and reads on
when the id is the same at both, which is what the branch's conversion gives. When the match has another
id, the fold cannot read that feature's fragments at the landing under its present name, so the ledger is
unreadable and the gate is held with that reason. This repository has no gated PR from before the
conversion of `fr` that a push log can still place, so building the second path would serve nobody.

<!-- fr:journal kind=review scope=plan id=phase-1-review created=2026-12-26T13:52:08+00:00 phase=1 -->
### phase-1-review · review · Independent review of phase 1: eight reviewers, 27 findings, all in scope; 25 fixed, two small ones go to phase 2 (phase 1)

The ids are those of the reviewers with le-rev- for p1-r. A fresh reviewer read each fixed state: le-rev-1 to le-rev-25, all fixed, then le-rev-26 and le-rev-27 (a page, dead code), which phase 2 fixes, then none. Each was checked against the code and reproduced or read there before it was fixed,
with a test each. After the first round the 248 test files of triage, the fold, the gates, the ops and the GitHub clients passed
together (7416 passed); each later fix was followed by the files around it.

<!-- fr:journal kind=finding scope=plan id=le-rev-1-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-1 -->
### le-rev-1-resolved · finding [fixed] · resolves le-rev-1: A back-dated later amendment in the run's own fragment marks another feature's gated row walked despite the baseline (phase 1)

The fold takes the run's own feature at the landing commit (pins). test_a_back_dated_amendment_of_another_features_row_in_the_own_fragment_counts_nothing

<!-- fr:journal kind=finding scope=plan id=le-rev-2-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-2 -->
### le-rev-2-resolved · finding [fixed] · resolves le-rev-2: A temporary git or view read failure at the landing commit is kept as a final reason and holds the gate for ever (phase 1)

Only a fact read successfully from the commit is final. test_a_failed_read_at_the_landing_commit_may_pass_and_is_not_kept

<!-- fr:journal kind=finding scope=plan id=le-rev-3-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-3 -->
### le-rev-3-resolved · finding [fixed] · resolves le-rev-3: An empty merge commit or head raises an uncaught ValidationError, and the loose route calls _landing outside its try (phase 1)

An empty head or merge commit is a reason that may pass; the loose call is inside the try. test_a_pr_view_that_fails_or_names_nothing_is_a_reason_that_may_pass

<!-- fr:journal kind=finding scope=plan id=le-rev-4-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-4 -->
### le-rev-4-resolved · finding [fixed] · resolves le-rev-4: test_triage_ledger_quiet.py still calls _read with three arguments and fails with a TypeError (phase 1)

The test runs through the real _landing. test_the_drivers_loose_ledger_reads_the_quiet_row_and_holds_without_origin_fr

<!-- fr:journal kind=finding scope=plan id=le-rev-5-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-5 -->
### le-rev-5-resolved · finding [fixed] · resolves le-rev-5: Two runs on one branch become a final unknown, so a batch PR that was judged before is now held for ever (phase 1)

baseline.landed_run picks the run that records the PR, else the only one. test_the_run_of_a_branch_with_two_is_the_one_that_records_the_pr

<!-- fr:journal kind=finding scope=plan id=le-rev-6-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-6 -->
### le-rev-6-resolved · finding [fixed] · resolves le-rev-6: gated_rows_at ignores the baseline's run, so under repo a reused branch is judged by another run's rows (phase 1)

The cursor read is the baseline's run. test_under_repo_a_branch_used_again_reads_the_run_that_landed

<!-- fr:journal kind=finding scope=plan id=le-rev-7-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-7 -->
### le-rev-7-resolved · finding [fixed] · resolves le-rev-7: An empty or malformed push log counts as final, and an object body raises an uncaught KeyError (phase 1)

A cut is final only once the log holds the fetched tip; a malformed page is a failed read. test_a_cut_is_final_only_when_the_log_holds_the_fetched_tip

<!-- fr:journal kind=finding scope=plan id=le-rev-8-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-8 -->
### le-rev-8-resolved · finding [fixed] · resolves le-rev-8: A baseline found for a batch PR is not kept when its repository's gated list was unread or cut (phase 1)

test_a_landing_found_while_the_gated_list_was_unread_is_kept

<!-- fr:journal kind=finding scope=plan id=le-rev-9-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-9 -->
### le-rev-9-resolved · finding [fixed] · resolves le-rev-9: Later own-feature rows still leak into the answer or make the ledger unreadable, because the filter reads only the tip (phase 1)

The filter is gone with the pin of le-rev-1. test_a_back_dated_own_row_that_a_later_commit_drops_is_not_read

<!-- fr:journal kind=finding scope=plan id=le-rev-10-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-10 -->
### le-rev-10-resolved · finding [fixed] · resolves le-rev-10: No test runs the real _landing, and the stealth, repo, kept-record and two-match cases are missing (phase 1)

tests/unit/test_triage_landing_routes.py runs both routes through the real mixin under quiet, stealth and repo.

<!-- fr:journal kind=finding scope=plan id=le-rev-11-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-11 -->
### le-rev-11-resolved · finding [fixed] · resolves le-rev-11: The held message omits --notes and --run, and names a command that stealth always refuses (phase 1)

test_the_held_reports_pass_command_takes_only_options_fr_gate_pass_has

<!-- fr:journal kind=finding scope=plan id=le-rev-12-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-12 -->
### le-rev-12-resolved · finding [fixed] · resolves le-rev-12: The lagging-log reason contains the tip's sha, so the once-only report repeats as fr moves (phase 1)

test_the_lagging_reason_names_no_sha_that_moves

<!-- fr:journal kind=finding scope=plan id=le-rev-13-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-13 -->
### le-rev-13-resolved · finding [fixed] · resolves le-rev-13: An unknown baseline hides the report of a mistyped gate label (phase 1)

test_a_mistyped_gate_label_is_reported_while_the_landing_is_unknown

<!-- fr:journal kind=finding scope=plan id=le-rev-14-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-14 -->
### le-rev-14-resolved · finding [fixed] · resolves le-rev-14: Every held PR costs an extra pr_view on every pass, even with a kept record (phase 1)

Remembered for the life of the process. test_a_merged_head_is_asked_of_the_forge_once_in_a_process

<!-- fr:journal kind=finding scope=plan id=le-rev-15-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-15 -->
### le-rev-15-resolved · finding [fixed] · resolves le-rev-15: Under repo the loose route no longer shares one cursor read, and its test was deleted (phase 1)

Shared again under repo. test_two_loose_prs_of_a_repo_placement_read_its_cursors_once_per_pass

<!-- fr:journal kind=finding scope=plan id=le-rev-16-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-16 -->
### le-rev-16-resolved · finding [fixed] · resolves le-rev-16: The fr-triage skill's schema sentence lost a comma between the queues and queue_requests lists (phase 1)

The comma is back and both mirrors are synced.

<!-- fr:journal kind=finding scope=plan id=p1-fragment-check-needs-origin-fr-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=p1-fragment-check-needs-origin-fr -->
### p1-fragment-check-needs-origin-fr-resolved · finding [fixed] · resolves p1-fragment-check-needs-origin-fr: The change fragment is committed in the fr worktree but not pushed, so check-change-fragment still fails here (phase 1)

fr is pushed; check-change-fragment passes.

<!-- fr:journal kind=finding scope=plan id=le-rev-17-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-17 -->
### le-rev-17-resolved · finding [fixed] · resolves le-rev-17: The fold pins only the fragments, so a back-dated edit of the run's own spec still changes which gate holds a row (phase 1)

The pin lives where the layout answers frozen_commits, so rows, spec and cursors follow it. test_a_back_dated_spec_edit_cannot_make_a_row_only_its_gate_holds_read_walked

<!-- fr:journal kind=finding scope=plan id=le-rev-18-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-18 -->
### le-rev-18-resolved · finding [fixed] · resolves le-rev-18: Pins replace the first freeze of an adopted feature instead of its adoption commit, and are ignored for a feature whose merge cannot be told (phase 1)

tests/unit/test_fold_pins.py, both cases.

<!-- fr:journal kind=finding scope=plan id=le-rev-19-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-19 -->
### le-rev-19-resolved · finding [fixed] · resolves le-rev-19: landed_run ignores the PR recorded in a step's emitted.pr (phase 1)

test_a_pr_a_step_emitted_is_the_runs_too

<!-- fr:journal kind=finding scope=plan id=le-rev-20-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-20 -->
### le-rev-20-resolved · finding [fixed] · resolves le-rev-20: Under stealth a failed read names a fr gate pass command that stealth always refuses (phase 1)

test_under_stealth_a_failed_read_names_the_walker_alone

<!-- fr:journal kind=finding scope=plan id=le-rev-21-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-21 -->
### le-rev-21-resolved · finding [fixed] · resolves le-rev-21: Records of still gated PRs are dropped or never kept when the PR is also filed under an issue (phase 1)

test_a_gated_pr_also_filed_under_an_issue_keeps_its_landing, over real Facts with two copies.

<!-- fr:journal kind=finding scope=plan id=le-rev-22-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-22 -->
### le-rev-22-resolved · finding [fixed] · resolves le-rev-22: The test for le-rev-17's unsafe direction passes on the unfixed commit (phase 1)

The scenario is corrected and shown to fail with the pin removed.

<!-- fr:journal kind=finding scope=plan id=le-rev-23-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-23 -->
### le-rev-23-resolved · finding [fixed] · resolves le-rev-23: The fold-pins test for a merge that cannot be told never reaches that case (phase 1)

The test asserts the notice of that case and fails with the condition removed.

<!-- fr:journal kind=finding scope=plan id=le-rev-24-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-24 -->
### le-rev-24-resolved · finding [fixed] · resolves le-rev-24: Under the REST client the gated copy has no head branch, so the landing is saved as never knowable and the gate is held for good (phase 1)

The branch comes from pr_view; an empty one is a reason that may pass. test_a_gated_copy_with_no_head_branch_still_finds_the_landing

<!-- fr:journal kind=finding scope=plan id=le-rev-25-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=le-rev-25 -->
### le-rev-25-resolved · finding [fixed] · resolves le-rev-25: A kept reason drops the run names, so from the second pass the printed fr gate pass lacks --run and is refused (phase 1)

BaselineRecord.runs. test_two_passes_over_a_two_run_branch_say_the_same_gate_held_line

<!-- fr:journal kind=finding scope=plan id=p1-fork-landing-resolved created=2026-12-26T13:52:08+00:00 phase=1 state=fixed resolves=p1-fork-landing -->
### p1-fork-landing-resolved · finding [fixed] · resolves p1-fork-landing: Under the REST client a merged PR from a fork reaches the landing path by its branch name (phase 1)

test_a_pr_from_another_repository_is_a_reason_that_may_pass

<!-- fr:journal kind=decision scope=plan id=p2-evidence-reader-in-baseline created=2026-12-26T15:11:26+00:00 phase=2 -->
### p2-evidence-reader-in-baseline · decision · What a landing holds is read by baseline.landed_evidence; the walk part is acceptance.walks.view_walks, shared with the DevOps pin (phase 2)

`landed_evidence(checkout, view, baseline, branch=, spec=, plan=)` answers `Evidence(walks,
outcomes, op_entries)`. Under quiet and stealth the walks come from `view_walks` over the view
moved to the baseline commit (`replace(view, ref=commit)`, so an old-layout commit is read
through its conversion), every feature's fragments with `after-merge/` included and an
unreadable `after-merge/` fragment skipped; `ops/placement._pin_walks` now calls the same
function and keeps its own refusal. Under `repo` the fragments and journals are read at the
merge commit. Journals: the run's own spec and plan journals at the commit (live and archived,
by `view.snapshot`), then its feature's `after-merge/` ones (`view.ledger`). Every failure is a
`TriageError`, so the ledger is unreadable and the gate held with the reason.

<!-- fr:journal kind=decision scope=plan id=p2-owed-is-the-latest-entry-still-owed created=2026-12-26T15:11:26+00:00 phase=2 -->
### p2-owed-is-the-latest-entry-still-owed · decision · An outcome still owed at the landing is the latest entry of a step whose effective kind there is not discovery (phase 2)

The spec-journal ids are excluded except, for each Test Plan step, the latest outcome entry
when `fold_step_outcomes` at the baseline reads it owed (`effective_step_entries`). So a later
resolution record of that entry, or a later `test-plan-step-<n>-<k>`, counts; an owed entry
settled before the landing is excluded with its settlement. Op evidence has no owed case: a
later op record is always a new entry, so every plan-journal id at the baseline is excluded.

<!-- fr:journal kind=discovery scope=plan id=p2-awaiting-row-covered-by-the-quiet-pass-case created=2026-12-26T15:11:26+00:00 phase=2 -->
### p2-awaiting-row-covered-by-the-quiet-pass-case · discovery · The quiet pass case goes through Exit.awaiting, so a walk after the landing that waits for its own gate's label still passes (phase 2)

A walk recorded in the run's own `after-merge/` waits for `gate:tester-passed`; with the ledger
reading `exit_.gated_rows` instead of `exit_.awaiting.get(...)` the quiet cases of
`test_the_same_person_recording_both_after_the_landing_passes_it` and
`test_an_outcome_owed_at_the_landing_and_settled_after_it_passes` fail (checked by mutation),
so they cover that path with the exclusion in place.

<!-- fr:journal kind=finding scope=plan id=p2-rows-unwalked-by-the-exclusion-plan-no-gate-held created=2026-12-26T15:11:26+00:00 phase=2 state=open review_scope=in -->
### p2-rows-unwalked-by-the-exclusion-plan-no-gate-held · finding [open] (reviewer: in scope) · A gate whose rows read walked only before the merge now plans no gate-held line, only awaiting-live labels (phase 2)

With the exclusion such rows read not walked, and `pr_gates.gate_actions` plans nothing for a
gate with an unwalked row (as for any gate still waiting for its walk): the blockers that name
the rows and steps are in `LedgerRead.blockers`, and the open issues get `fr:awaiting-live`,
but no `gate-held` line is printed. The spec's "What the operator sees" says such a gate "is
reported as held, with the rows and steps it still needs"; the plan's steps change no
`pr_gates` code, so this phase left it. Reporting it would need `gate_actions` to tell a row
walked before the landing from one never walked (a flag on `GatedRow`).

<!-- fr:journal kind=finding scope=plan id=p2-rows-unwalked-by-the-exclusion-plan-no-gate-held-resolved created=2026-12-26T15:11:26+00:00 phase=2 state=fixed resolves=p2-rows-unwalked-by-the-exclusion-plan-no-gate-held -->
### p2-rows-unwalked-by-the-exclusion-plan-no-gate-held-resolved · finding [fixed] · resolves p2-rows-unwalked-by-the-exclusion-plan-no-gate-held: A gate whose rows read walked only before the merge now plans no gate-held line, only awaiting-live labels (phase 2)

`GatedRow.walked_before` (set only by a read with a landing baseline) marks a row that would
read walked but for what the landing held; `pr_gates.gate_actions` plans one `gate-held`
naming those rows, the blockers and the walker when every row of the gate is walked or
walked only before, and stays silent when one was never walked. Tests:
test_triage_pr_gates.py::test_rows_walked_only_before_the_landing_plan_one_gate_held_naming_them,
::test_a_row_never_walked_keeps_a_gate_with_rows_walked_before_silent, and on both routes
and every landing test_triage_landing_gates.py::test_a_walk_and_an_outcome_the_pr_brought_hold_the_gate
and ::test_a_row_never_walked_plans_nothing (commit e8e57a5b17).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-26T15:11:26+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

Read view_walks, _pin_walks and landed_evidence after green: the DevOps pin and the ledger now share one walk reader with its one after-merge exception, and each caller only turns AcceptanceError into its own refusal; the journal reads share _journal_at. The one later change, branching on PlacementView instead of the placement name, came from mypy and is in the T2 refactor commit.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-26T15:11:26+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

Docs, AGENTS.md and the change fragment only, no code: each page says the new rule once, in the paragraph that already says what the driver reads at the landing.

<!-- fr:journal kind=finding scope=plan id=le-rev2-1 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-1 · finding [open] (reviewer: in scope) · A row set back to failing or walk-owed after a later walk still reads walked, so the gate passes by itself (phase 2)

The exclusion ignored the row's status altogether.

<!-- fr:journal kind=finding scope=plan id=le-rev2-2 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-2 · finding [open] (reviewer: in scope) · Under repo, journals below the old artifact root at the merge commit are not read, so their evidence is not excluded (phase 2)

Only the present root was looked up.

<!-- fr:journal kind=finding scope=plan id=le-rev2-3 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-3 · finding [open] (reviewer: in scope) · Under repo, a walk from before the landing counts again when its row was renamed since (phase 2)

Exclusions were looked up by the row's present id.

<!-- fr:journal kind=finding scope=plan id=le-rev2-4 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-4 · finding [open] (reviewer: in scope) · The report says no recorded outcome for a step whose outcome was left out because it predates the merge (phase 2)

The operator was not told why.

<!-- fr:journal kind=finding scope=plan id=le-rev2-5 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-5 · finding [open] (reviewer: in scope) · Under repo, journals are looked up at the merge commit by the tip's spec and plan names, so a rename lets old evidence count (phase 2)

The names must come from the landing's own cursor.

<!-- fr:journal kind=finding scope=plan id=le-rev2-6 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-6 · finding [open] (reviewer: in scope) · The report replaces the journal unreadable reason with recorded only before the PR merged (phase 2)

Every step with an outcome at the landing was reworded.

<!-- fr:journal kind=finding scope=plan id=le-rev2-7 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-7 · finding [open] (reviewer: in scope) · A row walked on some of its harnesses after the merge is reported as walked only before it (phase 2)

The flag did not ask whether leaving walks out changed the answer.

<!-- fr:journal kind=finding scope=plan id=le-rev2-8 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-8 · finding [open] (reviewer: in scope) · Such a row then held the gate with no report (phase 2)

The fix of le-rev2-7 dropped the report and its test pinned the silence.

<!-- fr:journal kind=finding scope=plan id=le-rev2-9 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-9 · finding [open] (reviewer: in scope) · The same silence when the landing holds one of the row's walks (phase 2)

The fix of le-rev2-8 covered only rows with no walk from the landing.

<!-- fr:journal kind=finding scope=plan id=le-rev2-10 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-10 · finding [open] (reviewer: in scope) · The report says walked only before the PR merged when one harness was walked after it (phase 2)

The wording was not true in every case.

<!-- fr:journal kind=finding scope=plan id=le-rev2-11 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-11 · finding [open] (reviewer: in scope) · A pre-merge op's evidence is excluded, so an ops-post gate passed by rows is held for good (phase 2)

That evidence belongs before the merge.

<!-- fr:journal kind=finding scope=plan id=le-rev2-12 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-12 · finding [open] (reviewer: in scope) · The n/a that deliver records for a Nothing to walk step is excluded, so the driver asks for a walk nobody owes (phase 2)

The delivered spec itself declares the step empty.

<!-- fr:journal kind=finding scope=plan id=le-rev2-13 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-13 · finding [open] (reviewer: in scope) · Under repo that n/a closes whatever step has its number at the tip (phase 2)

A step changed into a real check passed unwalked.

<!-- fr:journal kind=finding scope=plan id=le-rev2-14 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-14 · finding [open] (reviewer: in scope) · Ops unreadable at the landing stop every gate of the PR, with a random temporary path in the warning (phase 2)

One instance's failure must not stop another's, and the once-only report is keyed on its text.

<!-- fr:journal kind=finding scope=plan id=le-rev2-15 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-15 · finding [open] (reviewer: in scope) · The delivered spec and plan are not looked up below the old artifact root (phase 2)

Both exceptions of R7 were lost for such a landing.

<!-- fr:journal kind=finding scope=plan id=le-rev2-16 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-16 · finding [open] (reviewer: in scope) · The same-step check ignores the gate tag and the pointers (phase 2)

Under repo an n/a closed a step that a gate now owns.

<!-- fr:journal kind=finding scope=plan id=le-rev2-17 created=2026-12-26T17:33:43+00:00 phase=2 state=open review_scope=in -->
### le-rev2-17 · finding [open] (reviewer: in scope) · A journal below the old root is dropped when the merge commit also has one at the present root (phase 2)

Both must be read.

<!-- fr:journal kind=decision scope=plan id=p2-what-counts-although-recorded-before created=2026-12-26T17:33:43+00:00 phase=2 -->
### p2-what-counts-although-recorded-before · decision · Two things recorded before the merge still count: a pre-merge op's evidence and the n/a of a declared Nothing to walk (phase 2)

The operator's rule leaves out evidence already present at the landing. Review showed two records that are
no evidence a post-merge gate asks for: an op of phase pre-merge must be closed before the merge, and
`deliver` records the n/a of a step that the delivered spec declares empty. Leaving them out held gates for
good, with nothing for the operator to walk. R7 of the spec now names both.

<!-- fr:journal kind=decision scope=plan id=p2-renumbered-steps-wording created=2026-12-26T17:33:43+00:00 phase=2 -->
### p2-renumbered-steps-wording · decision · Under repo, renumbering Test Plan steps after the merge can name the wrong step in a held report (phase 2)

The decision is by entry id and stays right; only the wording can be off. The driver serves quiet and
stealth repositories, where the spec is read as it landed, so this is left as it is.

<!-- fr:journal kind=review scope=plan id=phase-2-review created=2026-12-26T17:33:43+00:00 phase=2 -->
### phase-2-review · review · Independent review of phase 2: eight reviewers, 17 findings, all in scope, all fixed; the last raised none (phase 2)

The ids are those of the reviewers with le-rev2- for p2-r. A fresh reviewer read each fixed state. Each finding
was reproduced over sandbox repositories and fixed test first; a table of 15 cases in
test_what_a_row_of_two_harnesses_gives_the_gate says for a row what passes, what is held and what is silent.
le-rev-26 and le-rev-27, filed by phase 1's review, are fixed here.

<!-- fr:journal kind=finding scope=plan id=le-rev-26-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev-26 -->
### le-rev-26-resolved · finding [fixed] · resolves le-rev-26: fr-exit-gates.md still says a PR outside a batch needs exactly one run on its branch (phase 2)

docs/explainers/fr-exit-gates.md names the run whose cursor records the PR, else the branch's only run.

<!-- fr:journal kind=finding scope=plan id=le-rev-27-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev-27 -->
### le-rev-27-resolved · finding [fixed] · resolves le-rev-27: The pr/repo run selection in gated_rows_at and _run_text is unreachable, its docstring is false, and the #2052 regression test guards only that dead branch (phase 2)

pr and repo are gone from gated_rows_at and _run_text; the #2052 test guards landed_run and read_cursors.

<!-- fr:journal kind=finding scope=plan id=le-rev2-1-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-1 -->
### le-rev2-1-resolved · finding [fixed] · resolves le-rev2-1: A row set back to failing or walk-owed after a later walk still reads walked, so the gate passes by itself (phase 2)

test_a_row_taken_back_after_its_later_walk_holds_the_gate

<!-- fr:journal kind=finding scope=plan id=le-rev2-2-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-2 -->
### le-rev2-2-resolved · finding [fixed] · resolves le-rev2-2: Under repo, journals below the old artifact root at the merge commit are not read, so their evidence is not excluded (phase 2)

test_a_landing_below_the_old_root_holds_what_it_brought_after_the_rename

<!-- fr:journal kind=finding scope=plan id=le-rev2-3-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-3 -->
### le-rev2-3-resolved · finding [fixed] · resolves le-rev2-3: Under repo, a walk from before the landing counts again when its row was renamed since (phase 2)

test_a_walk_from_before_the_landing_counts_nothing_on_a_renamed_row

<!-- fr:journal kind=finding scope=plan id=le-rev2-4-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-4 -->
### le-rev2-4-resolved · finding [fixed] · resolves le-rev2-4: The report says no recorded outcome for a step whose outcome was left out because it predates the merge (phase 2)

test_an_outcome_recorded_only_before_the_merge_is_named_so

<!-- fr:journal kind=finding scope=plan id=le-rev2-5-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-5 -->
### le-rev2-5-resolved · finding [fixed] · resolves le-rev2-5: Under repo, journals are looked up at the merge commit by the tip's spec and plan names, so a rename lets old evidence count (phase 2)

test_an_outcome_from_before_the_landing_counts_nothing_once_the_spec_is_renamed, and the plan's twin

<!-- fr:journal kind=finding scope=plan id=le-rev2-6-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-6 -->
### le-rev2-6-resolved · finding [fixed] · resolves le-rev2-6: The report replaces the journal unreadable reason with recorded only before the PR merged (phase 2)

test_an_unreadable_journal_is_said_so_not_recorded_before_the_merge

<!-- fr:journal kind=finding scope=plan id=le-rev2-7-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-7 -->
### le-rev2-7-resolved · finding [fixed] · resolves le-rev2-7: A row walked on some of its harnesses after the merge is reported as walked only before it (phase 2)

test_left_out_on_a_row_of_two_harnesses

<!-- fr:journal kind=finding scope=plan id=le-rev2-8-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-8 -->
### le-rev2-8-resolved · finding [fixed] · resolves le-rev2-8: Such a row then held the gate with no report (phase 2)

test_a_row_walked_after_the_merge_on_one_of_two_harnesses_is_reported_held

<!-- fr:journal kind=finding scope=plan id=le-rev2-9-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-9 -->
### le-rev2-9-resolved · finding [fixed] · resolves le-rev2-9: The same silence when the landing holds one of the row's walks (phase 2)

test_left_out_on_a_row_of_two_harnesses, the two added cases

<!-- fr:journal kind=finding scope=plan id=le-rev2-10-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-10 -->
### le-rev2-10-resolved · finding [fixed] · resolves le-rev2-10: The report says walked only before the PR merged when one harness was walked after it (phase 2)

One wording that is true in every case, asserted in the table test.

<!-- fr:journal kind=finding scope=plan id=le-rev2-11-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-11 -->
### le-rev2-11-resolved · finding [fixed] · resolves le-rev2-11: A pre-merge op's evidence is excluded, so an ops-post gate passed by rows is held for good (phase 2)

test_a_pre_merge_ops_evidence_from_before_the_landing_counts

<!-- fr:journal kind=finding scope=plan id=le-rev2-12-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-12 -->
### le-rev2-12-resolved · finding [fixed] · resolves le-rev2-12: The n/a that deliver records for a Nothing to walk step is excluded, so the driver asks for a walk nobody owes (phase 2)

test_the_na_of_a_step_that_declares_nothing_to_walk_counts_from_before_the_landing

<!-- fr:journal kind=finding scope=plan id=le-rev2-13-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-13 -->
### le-rev2-13-resolved · finding [fixed] · resolves le-rev2-13: Under repo that n/a closes whatever step has its number at the tip (phase 2)

test_the_na_counts_only_for_the_same_step_judged_now

<!-- fr:journal kind=finding scope=plan id=le-rev2-14-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-14 -->
### le-rev2-14-resolved · finding [fixed] · resolves le-rev2-14: Ops unreadable at the landing stop every gate of the PR, with a random temporary path in the warning (phase 2)

test_ops_unreadable_at_the_landing_stop_only_the_ops_gate_and_say_so_alike

<!-- fr:journal kind=finding scope=plan id=le-rev2-15-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-15 -->
### le-rev2-15-resolved · finding [fixed] · resolves le-rev2-15: The delivered spec and plan are not looked up below the old artifact root (phase 2)

The landing is copied once under the present root's names; the old-root test covers every kind.

<!-- fr:journal kind=finding scope=plan id=le-rev2-16-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-16 -->
### le-rev2-16-resolved · finding [fixed] · resolves le-rev2-16: The same-step check ignores the gate tag and the pointers (phase 2)

Steps are compared whole. The tagged case of test_the_na_counts_only_for_the_same_step_judged_now

<!-- fr:journal kind=finding scope=plan id=le-rev2-17-resolved created=2026-12-26T17:33:43+00:00 phase=2 state=fixed resolves=le-rev2-17 -->
### le-rev2-17-resolved · finding [fixed] · resolves le-rev2-17: A journal below the old root is dropped when the merge commit also has one at the present root (phase 2)

test_a_journal_below_the_old_root_beside_one_at_the_present_root_is_read_too

<!-- fr:journal kind=finding scope=plan id=le-lens-1 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-1 · finding [open] (reviewer: in scope) · The exit-gates page says the driver makes the check fr gate pass makes, but the driver now leaves out evidence from before the merge

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-2 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-2 · finding [open] (reviewer: in scope) · The fr-triage skill and the index page still give the old rule for an automatic pass

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-3 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-3 · finding [open] (reviewer: in scope) · Three pages advise fr gate pass for an unknown landing also under stealth, where it is refused

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-4 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-4 · finding [open] (reviewer: in scope) · The writer-trust page says a rewritten fr branch may give the logged commit other text

Round 1, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-5 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-5 · finding [open] (reviewer: in scope) · Under stealth an unreadable origin makes the driver read the product repository's push log, and the wrong reason is kept

Round 1, errors.

<!-- fr:journal kind=finding scope=plan id=le-lens-6 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-6 · finding [open] (reviewer: in scope) · What cannot be read at the landing holds the gate for good, blamed on the default branch and with no way out

Round 1, errors, docs-accuracy (round 2).

<!-- fr:journal kind=finding scope=plan id=le-lens-7 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-7 · finding [open] (reviewer: in scope) · A git that times out is reported as a missing commit

Round 1, errors.

<!-- fr:journal kind=finding scope=plan id=le-lens-8 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-8 · finding [open] (reviewer: in scope) · A forge error whose text changes repeats the once-only report on every pass

Round 1, errors.

<!-- fr:journal kind=finding scope=plan id=le-lens-9 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-9 · finding [open] (reviewer: in scope) · A walk another feature recorded before the landing passes the gate when its fragment was edited in between

Round 1, security.

<!-- fr:journal kind=finding scope=plan id=le-lens-10 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-10 · finding [open] (reviewer: in scope) · A stealth tracking URL's credentials reach the held report and the driver log

Round 1, security.

<!-- fr:journal kind=finding scope=plan id=le-lens-11 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-11 · finding [open] (reviewer: in scope) · The landing cursor's spec path is not checked, so a file outside the snapshot is read

Round 1, security.

<!-- fr:journal kind=finding scope=plan id=le-lens-12 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-12 · finding [open] (reviewer: in scope) · The batch route remembers a failed landing read until a tip moves

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-13 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-13 · finding [open] (reviewer: in scope) · Ten stated guards have no test that fails when they are removed (l-tests-r2 to r11)

Round 1, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-14 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-14 · finding [open] (reviewer: in scope) · The once-only key is the exception type alone, so a lasting failure after a passing one is never reported

Round 2, errors.

<!-- fr:journal kind=finding scope=plan id=le-lens-15 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-15 · finding [open] (reviewer: in scope) · Every fragment version of fr is read again for each loose PR on each pass, about 1.8 s each

Round 2, security.

<!-- fr:journal kind=finding scope=plan id=le-lens-16 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-16 · finding [open] (reviewer: in scope) · The wave-driver page says an ops-held gate is never reported, but with an unknown landing it is

Round 2, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-17 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-17 · finding [open] (reviewer: in scope) · A sentence still promises the pass by hand, and then the walker alone, under every placement

Round 2, docs-accuracy, errors (round 3).

<!-- fr:journal kind=finding scope=plan id=le-lens-18 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-18 · finding [open] (reviewer: in scope) · Under stealth the report names a walker whose pass is refused there

Round 2, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-19 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-19 · finding [open] (reviewer: in scope) · No route test edits the run cursor after the landing

Round 2, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-20 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-20 · finding [open] (reviewer: in scope) · Op evidence recorded after the merge is never read under quiet or stealth

Round 2, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-21 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-21 · finding [open] (reviewer: in scope) · The after-merge plan journal is the feature's first, not the run's plan's, so a sibling plan's evidence passes a gate

Round 3, all four.

<!-- fr:journal kind=finding scope=plan id=le-lens-22 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-22 · finding [open] (reviewer: in scope) · An ops-post gate whose ops cannot be read is held with no report, or with one that names a refused command under stealth

Round 3, errors, docs-accuracy, security, tests (round 4).

<!-- fr:journal kind=finding scope=plan id=le-lens-23 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-23 · finding [open] (reviewer: in scope) · The pages say fr writes no label under stealth, but the driver can pass a gate there from outside the workspace

Round 3, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-24 created=2026-12-27T00:07:54+00:00 state=open review_scope=out -->
### le-lens-24 · finding [open] (reviewer: out of scope) · Inside a stealth workspace the driver's refused pass ends the whole pass

Round 3, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-25 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-25 · finding [open] (reviewer: in scope) · No test reads two landings of one repository

Round 3, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-26 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-26 · finding [open] (reviewer: in scope) · No test breaks a file at the default branch's tip under repo

Round 3, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-27 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-27 · finding [open] (reviewer: in scope) · A plan or spec name with a dot reads the wrong after-merge journal or none

Round 4, errors, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-28 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-28 · finding [open] (reviewer: in scope) · In a stealth workspace the refused label ends the pass, and the refused gate pass is said on every pass

Round 4, errors, docs-accuracy, security, tests.

<!-- fr:journal kind=finding scope=plan id=le-lens-29 created=2026-12-27T00:07:54+00:00 state=open review_scope=out -->
### le-lens-29 · finding [open] (reviewer: out of scope) · The pages do not say that the driver passes no gate a run published as typed obligations

Round 4, docs-accuracy.

<!-- fr:journal kind=finding scope=plan id=le-lens-30 created=2026-12-27T00:07:54+00:00 state=open review_scope=out -->
### le-lens-30 · finding [open] (reviewer: out of scope) · In a stealth workspace a refused claim write ends the pass before its gates

Round 4, author of the fixes.

<!-- fr:journal kind=finding scope=plan id=le-lens-31 created=2026-12-27T00:07:54+00:00 state=open review_scope=in -->
### le-lens-31 · finding [open] (reviewer: in scope) · A healthy fix with no plan is reported as having unreadable operations, with a command that refuses it

Round 5, security.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-27T00:07:54+00:00 -->
### lens-review-1 · review · Lens review: 57 findings over five rounds, all fixed; none in the sixth

The lenses docs-accuracy, errors, security and tests, each with a fresh reviewer in every round: 22 findings, 9, 10, 15, 1, then none. Several reviewers often found the same fault, so the 57 are 31 entries here (le-lens-<n>); fr matches reviewer ids with the last round only. main was merged before the fourth round.

<!-- fr:journal kind=finding scope=plan id=le-lens-1-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-1 -->
### le-lens-1-resolved · finding [fixed] · resolves le-lens-1: The exit-gates page says the driver makes the check fr gate pass makes, but the driver now leaves out evidence from before the merge

The page says which of the two is stricter.

<!-- fr:journal kind=finding scope=plan id=le-lens-2-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-2 -->
### le-lens-2-resolved · finding [fixed] · resolves le-lens-2: The fr-triage skill and the index page still give the old rule for an automatic pass

Both say that the evidence must come from after the merge, with the two exceptions.

<!-- fr:journal kind=finding scope=plan id=le-lens-3-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-3 -->
### le-lens-3-resolved · finding [fixed] · resolves le-lens-3: Three pages advise fr gate pass for an unknown landing also under stealth, where it is refused

The way out is stated per placement.

<!-- fr:journal kind=finding scope=plan id=le-lens-4-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-4 -->
### le-lens-4-resolved · finding [fixed] · resolves le-lens-4: The writer-trust page says a rewritten fr branch may give the logged commit other text

It now says that the landing becomes unknown and the gate is held.

<!-- fr:journal kind=finding scope=plan id=le-lens-5-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-5 -->
### le-lens-5-resolved · finding [fixed] · resolves le-lens-5: Under stealth an unreadable origin makes the driver read the product repository's push log, and the wrong reason is kept

test_under_stealth_an_unreadable_origin_reads_no_log_and_keeps_nothing

<!-- fr:journal kind=finding scope=plan id=le-lens-6-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-6 -->
### le-lens-6-resolved · finding [fixed] · resolves le-lens-6: What cannot be read at the landing holds the gate for good, blamed on the default branch and with no way out

Fixed by rule in the second round: every read at the landing raises LandingReadError. A parametrized test over the kinds, both routes.

<!-- fr:journal kind=finding scope=plan id=le-lens-7-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-7 -->
### le-lens-7-resolved · finding [fixed] · resolves le-lens-7: A git that times out is reported as a missing commit

test_a_git_that_cannot_answer_is_said_so_never_a_missing_commit

<!-- fr:journal kind=finding scope=plan id=le-lens-8-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-8 -->
### le-lens-8-resolved · finding [fixed] · resolves le-lens-8: A forge error whose text changes repeats the once-only report on every pass

Unknown.cause. test_a_reason_whose_text_changes_is_reported_once_across_passes

<!-- fr:journal kind=finding scope=plan id=le-lens-9-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-9 -->
### le-lens-9-resolved · finding [fixed] · resolves le-lens-9: A walk another feature recorded before the landing passes the gate when its fragment was edited in between

test_a_walk_another_feature_recorded_before_the_landing_counts_nothing_once_edited

<!-- fr:journal kind=finding scope=plan id=le-lens-10-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-10 -->
### le-lens-10-resolved · finding [fixed] · resolves le-lens-10: A stealth tracking URL's credentials reach the held report and the driver log

test_a_tracking_remote_on_no_forge_is_named_without_its_credentials

<!-- fr:journal kind=finding scope=plan id=le-lens-11-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-11 -->
### le-lens-11-resolved · finding [fixed] · resolves le-lens-11: The landing cursor's spec path is not checked, so a file outside the snapshot is read

test_a_landing_cursor_whose_spec_is_outside_the_specs_is_unreadable

<!-- fr:journal kind=finding scope=plan id=le-lens-12-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-12 -->
### le-lens-12-resolved · finding [fixed] · resolves le-lens-12: The batch route remembers a failed landing read until a tip moves

test_a_landing_read_that_failed_once_is_read_again

<!-- fr:journal kind=finding scope=plan id=le-lens-13-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-13 -->
### le-lens-13-resolved · finding [fixed] · resolves le-lens-13: Ten stated guards have no test that fails when they are removed (l-tests-r2 to r11)

One test or case each, every one seen to fail on its mutant. They showed that a held gate's report was printed on every pass; fixed.

<!-- fr:journal kind=finding scope=plan id=le-lens-14-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-14 -->
### le-lens-14-resolved · finding [fixed] · resolves le-lens-14: The once-only key is the exception type alone, so a lasting failure after a passing one is never reported

The key holds forge_error_kind too.

<!-- fr:journal kind=finding scope=plan id=le-lens-15-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-15 -->
### le-lens-15-resolved · finding [fixed] · resolves le-lens-15: Every fragment version of fr is read again for each loose PR on each pass, about 1.8 s each

Kept per landing commit, 64 at most.

<!-- fr:journal kind=finding scope=plan id=le-lens-16-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-16 -->
### le-lens-16-resolved · finding [fixed] · resolves le-lens-16: The wave-driver page says an ops-held gate is never reported, but with an unknown landing it is

Reworded.

<!-- fr:journal kind=finding scope=plan id=le-lens-17-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-17 -->
### le-lens-17-resolved · finding [fixed] · resolves le-lens-17: A sentence still promises the pass by hand, and then the walker alone, under every placement

Reworded; the parenthesis is gone.

<!-- fr:journal kind=finding scope=plan id=le-lens-18-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-18 -->
### le-lens-18-resolved · finding [fixed] · resolves le-lens-18: Under stealth the report names a walker whose pass is refused there

The report says that a person changes the label.

<!-- fr:journal kind=finding scope=plan id=le-lens-19-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-19 -->
### le-lens-19-resolved · finding [fixed] · resolves le-lens-19: No route test edits the run cursor after the landing

test_a_cursor_edited_after_the_landing_drops_no_op_the_gate_asks_for

<!-- fr:journal kind=finding scope=plan id=le-lens-20-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-20 -->
### le-lens-20-resolved · finding [fixed] · resolves le-lens-20: Op evidence recorded after the merge is never read under quiet or stealth

test_an_op_closed_after_the_landing_counts

<!-- fr:journal kind=finding scope=plan id=le-lens-21-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-21 -->
### le-lens-21-resolved · finding [fixed] · resolves le-lens-21: The after-merge plan journal is the feature's first, not the run's plan's, so a sibling plan's evidence passes a gate

Read by name, at the tip and at the landing. test_only_the_runs_own_plan_journal_closes_its_op

<!-- fr:journal kind=finding scope=plan id=le-lens-22-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-22 -->
### le-lens-22-resolved · finding [fixed] · resolves le-lens-22: An ops-post gate whose ops cannot be read is held with no report, or with one that names a refused command under stealth

Reported for the unscoped gate, one environment's and the run's own, on each placement; one parametrized test.

<!-- fr:journal kind=finding scope=plan id=le-lens-23-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-23 -->
### le-lens-23-resolved · finding [fixed] · resolves le-lens-23: The pages say fr writes no label under stealth, but the driver can pass a gate there from outside the workspace

The sentences name fr gate pass and the walkers.

<!-- fr:journal kind=finding scope=plan id=le-lens-24-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-24 -->
### le-lens-24-resolved · finding [fixed] · resolves le-lens-24: Inside a stealth workspace the driver's refused pass ends the whole pass

Fixed here, since the brief asks for small findings to be fixed in this PR.

<!-- fr:journal kind=finding scope=plan id=le-lens-25-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-25 -->
### le-lens-25-resolved · finding [fixed] · resolves le-lens-25: No test reads two landings of one repository

test_two_landings_of_one_repository_hold_their_own_walks

<!-- fr:journal kind=finding scope=plan id=le-lens-26-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-26 -->
### le-lens-26-resolved · finding [fixed] · resolves le-lens-26: No test breaks a file at the default branch's tip under repo

test_under_repo_a_spec_broken_at_the_tip_is_the_default_branchs

<!-- fr:journal kind=finding scope=plan id=le-lens-27-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-27 -->
### le-lens-27-resolved · finding [fixed] · resolves le-lens-27: A plan or spec name with a dot reads the wrong after-merge journal or none

Only the kind's own suffix is taken off. Tests with p.2 beside p, and a dotted spec.

<!-- fr:journal kind=finding scope=plan id=le-lens-28-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-28 -->
### le-lens-28-resolved · finding [fixed] · resolves le-lens-28: In a stealth workspace the refused label ends the pass, and the refused gate pass is said on every pass

One helper says each refusal once. Whole two-pass drives with the real policy and guard.

<!-- fr:journal kind=finding scope=plan id=le-lens-29-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-29 -->
### le-lens-29-resolved · finding [fixed] · resolves le-lens-29: The pages do not say that the driver passes no gate a run published as typed obligations

Both pages say it, with the way to pass such a gate.

<!-- fr:journal kind=finding scope=plan id=le-lens-30-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-30 -->
### le-lens-30-resolved · finding [fixed] · resolves le-lens-30: In a stealth workspace a refused claim write ends the pass before its gates

Reported per member. Fixed here for the same reason.

<!-- fr:journal kind=finding scope=plan id=le-lens-31-resolved created=2026-12-27T00:07:54+00:00 state=fixed resolves=le-lens-31 -->
### le-lens-31-resolved · finding [fixed] · resolves le-lens-31: A healthy fix with no plan is reported as having unreadable operations, with a command that refuses it

Nothing is said of it, as before this feature; an unknown landing names the route of each kind of run.
