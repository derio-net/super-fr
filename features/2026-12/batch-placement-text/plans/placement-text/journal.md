<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-placement-text--placement-text

<!-- fr:journal kind=decision scope=plan id=p1-order-refusal-takes-the-pr created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-order-refusal-takes-the-pr · decision · order_refusal takes pr beside planless, so its printed gate pass can be run (phase 1)

The spec gives `labels.order_refusal` and `pass_gate` a `planless` flag. `order_refusal`
also takes `pr`: without it the printed `fr gate pass --pr <n> ...` has a placeholder
and a test cannot run it. `gate_cmd` passes both, and `pass_gate` passes its own `pr`.
The wording comes from `run/followup.ops_post_route`. `after_merge_route` (super-fr#2248),
`tester/post.py` and `order_refusal` all use it.

<!-- fr:journal kind=decision scope=plan id=p1-moved-owner-is-no-branch created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-moved-owner-is-no-branch · decision · An old `moved/<slug>` owner is no branch in the conversion check's branch comparison (phase 1)

The old layout writes `moved/<slug>` for a feature that no run named. `join.MOVED` says
that branch never existed. The conversion takes such a plan into the feature whose run
names its spec (`test_a_cursor_no_reader_can_read_is_searched_as_it_is[names the spec]`),
so the plan gains a branch. Read literally, R17 would refuse that conversion. The check
reads the moved owner as no branch. It reports nothing when the conversion gives the plan
no branch either, and it lists a new branch under `expected` with the reason. The
existing test now checks the never-started line on its own and also expects the new
expected line.

<!-- fr:journal kind=finding scope=plan id=p1-r17-moved-owner-gap created=2026-12-25T14:47:05+00:00 phase=1 state=fixed review_scope=in -->
### p1-r17-moved-owner-gap · finding [fixed] (reviewer: in scope) · R17 does not cover the move's placeholder branch, which existing conversions change (phase 1)

R17 says the check reports every open plan whose branch the conversion lost, gained or
changed. `waits` plans carry the old placeholder owner `moved/<slug>`, and the
conversion either drops it or replaces it with the branch of the run that names the
spec. Both are deliberate and already covered by tests. Reporting them would refuse
every conversion of a repo that the first move left with such features. They are
handled as decision p1-moved-owner-is-no-branch describes: no difference, or one
`expected` line.

<!-- fr:journal kind=decision scope=plan id=p1-r18-compares-last-activity created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-r18-compares-last-activity · decision · R18's expected date is compared with the plan's last activity on the converted side (phase 1)

For a plan that is stale on both sides with another last activity and the same branch,
the check reads the newest last commit, on the old branch, of the files the plan's old
directory still holds. It lists the difference as expected only when that date equals
the converted side's `last_activity`. A branch commit newer than the converted
directory's date therefore stays a difference. This is a false difference that stops
the conversion, never a missed one.

<!-- fr:journal kind=decision scope=plan id=p1-callers-outside-the-plan created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-callers-outside-the-plan · decision · Tests and pages outside the plan's files changed because their callers changed (phase 1)

- `tests/unit/test_placement_plan_paths.py` asserted the quiet brief's
  `fr archive --branch`.
- `tests/unit/test_scaffold_config_target.py` listed an empty `profiles:` as an error
  (R19 makes it no profiles; the list case replaces it).
- `tests/unit/test_isolation_host_setting.py` read stderr through capfd. CliRunner
  captures stderr, so its `not in` could never fail; it now reads the result's output.
- The R10 CLI flow is in `tests/unit/test_closeout_outcome.py`, beside the outcome
  tests it builds on. `test_closeout_owed.py` covers owed artifacts, not owed entries.
- The three-entry debt case is in `tests/unit/test_debt_owed.py`.
- `_tracker_note` keeps `fr archive --issues` as its default, for the caller
  `archive_issue_args`.
- `docs/ops.md` and `docs/tester-gate.md` now describe the unreadable-spec refusal and
  the planless refusals. The other covering pages are stamped in
  `.docs-reviews/feat-batch-placement-text.yaml`.

<!-- fr:journal kind=decision scope=plan id=p1-printed-walk-runs-in-process created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-printed-walk-runs-in-process · decision · The printed `fr tester gate --run <id> --yes` is run through the CLI with a fake forge (phase 1)

The test runs the printed command through the CLI. Its forge, its prompt and its
`HostCheckout` (a subprocess that would pass the gate) are replaced with in-process
fakes. The run gets a PR URL in its `deliver` record, because `_delivering` records none.

<!-- fr:journal kind=discovery scope=plan id=p1-quiet-outcome-needs-a-checkout-for-the-feature created=2026-12-25T14:47:05+00:00 phase=1 -->
### p1-quiet-outcome-needs-a-checkout-for-the-feature · discovery · The hold's `fr closeout outcome` must run from a checkout that acts for the feature (phase 1)

Under quiet, `fr closeout feature` holds and prints
`fr closeout outcome --run <id> --step <n> ...`. That command refuses in the base clone
on the default branch, saying the feature's workspace is gone and naming
`fr isolation up --branch <b>`. The test checks out the feature branch before it runs
the printed outcome, as `test_a_walkers_outcome_after_the_merge_lands_after_the_merge`
does. The brief's line on the held case says to record what the hold names, then run
the same command again.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

The change replaced literals with SWITCH_SOURCE and rewrote help texts; nothing was left to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

One block of branch_closeout_brief was rewritten in place and _tracker_note gained the command it names; there was no second copy to fold.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

ops_post_route is now the one wording that after_merge_route, tester/post.py and order_refusal share; the cleanup was part of the change.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

owed_superseded is the one reader that open_owed_ids, owed_filed_as and plan_filing share; nothing else repeated it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

install_parts replaced UNPINNED_INSTALL, and repin replaces only the two groups; the only cleanup was typing the GitLab depth reader, done in T8.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

The branch mapping moved out of compute into open_plan_branches, which both callers use; nothing was left behind.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

declared_profiles and profile_names each replaced repeated inline code; nothing else repeated them.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t8 created=2026-12-25T14:47:05+00:00 phase=1 -->
### no-refactor-p1-t8 · discovery · no-refactor-because P1.T8 (phase 1)

The refactor pass typed the GitLab depth reader, removed a per-test type: ignore and shortened long lines; the rest of the diff held no repeated wording.

<!-- fr:journal kind=finding scope=plan id=earlier-1 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-1 · finding [open] (reviewer: in scope) · The migration appended its tag comment inside multi-line YAML scalars (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-2 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-2 · finding [open] (reviewer: in scope) · extends resolution had no memo or depth limit (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-3 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-3 · finding [open] (reviewer: in scope) · The conversion check listed any new branch of a moved/ plan as expected (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-4 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-4 · finding [open] (reviewer: in scope) · R18 compared with last_activity instead of the converted directory's date (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-5 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-5 · finding [open] (reviewer: in scope) · The quiet brief of a branch did not say that fr closeout feature files findings (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-6 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-6 · finding [open] (reviewer: in scope) · A GitLab depth edit that failed its version check left the file changed (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-7 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-7 · finding [open] (reviewer: in scope) · Resolving a superseded owed entry was accepted (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-8 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-8 · finding [open] (reviewer: in scope) · InstallParts.url and InstallParts.comment were never read (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=finding scope=plan id=earlier-9 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### earlier-9 · finding [open] (reviewer: in scope) · Named edge cases of R5, R13 to R15, R17 and R18 had no test (phase 1)

Raised by PlacementTextReview on an earlier version of this branch.

<!-- fr:journal kind=review scope=plan id=phase-1-review-1 created=2026-12-25T15:49:53+00:00 phase=1 -->
### phase-1-review-1 · review · First independent review of phase 1: 11 findings, 9 in scope (phase 1)

PlacementTextReview reproduced each defect. The nine in scope are earlier-1 to earlier-9, fixed with tests. The two out of scope were raised again by the second review as p1-r8, p1-r9 and p1-r10. It suggested the errors and tests lenses.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The superseded refusal in record/apply.py permanently blocks `fr closeout outcome --ran --supersede` when a later owed entry of the step has another id (phase 1)

owed_superseded groups by key, closeout_cmd._owed_to_discharge picks by id. Reproduced with an owed entry deploy-owed that carries the step's key: every later outcome call is refused; main accepts it.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · `_checked` refuses a folded scalar whose install line is last, alone or its own paragraph, which main pins correctly (phase 1)

consumer_pipeline.py _same_text: only a literal block is compared line by line.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · An edit to a merged template drops the variables a job got through a merge-key list, and `_checked` passes it (R16) (phase 1)

consumer_pipeline.py. With `<<: [*base, *vars]`, a variables: added to the base replaces the one of vars.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · `_built_on` aborts the debt comparison or reports a false difference on a malformed or non-mapping `_meta.yaml` (phase 1)

placement/convert_check.py _built_on.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · `_built_on` matches a branch name as a substring of an unreadable cursor, so a wrong branch is listed as unread (phase 1)

placement/convert_check.py _built_on: feat/oth is found in feat/other.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · An install line with a quoted flag value before the URL is refused, against R13 and outside R14's list of refusals (phase 1)

artifacts/pipeline_text.py _FLAGS: --python "3.12".

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Three test docstrings tell the change's history instead of the rule (phase 1)

test_run_closeout.py, test_ops_prose.py, test_status_cmd.py.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=out -->
### p1-r8 · finding [open] (reviewer: out of scope) · An install line in GitLab's `default:` gets a `variables:` block there, which GitLab does not accept (phase 1)

artifacts/pipeline_text.py _gitlab_jobs takes default for a job. The same on main.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=out -->
### p1-r9 · finding [open] (reviewer: out of scope) · A column-0 list (hidden anchor or global before_script) is taken for a job, so the pipeline is always refused (phase 1)

artifacts/pipeline_text.py _gitlab_jobs. main writes broken YAML here.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=out -->
### p1-r10 · finding [open] (reviewer: out of scope) · The help of `fr run start --no-fetch` names only origin/fr although origin/fr-config is read too (phase 1)

commands/run_cmd.py, the option and the docstring beside it. Older than this change.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-25T15:49:53+00:00 phase=1 state=open review_scope=out -->
### p1-r11 · finding [open] (reviewer: out of scope) · `repin` moves only the last of two pinned URLs on one line and leaves the first at the old commit (phase 1)

acceptance/pin.py repin. The same on main.

<!-- fr:journal kind=review scope=plan id=phase-1-review-2 created=2026-12-25T15:49:53+00:00 phase=1 -->
### phase-1-review-2 · review · Second independent review of phase 1: not ready, 11 findings, 7 in scope (phase 1)

PlacementTextReview2 reviewed the fixes of the first review and the whole diff. Raised p1-r1 to p1-r7 in scope, open, and p1-r8 to p1-r11 not caused by this change. The review fails until the seven are fixed.

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-25T15:49:53+00:00 phase=1 lens=errors step=review-phase -->
### lens-errors-1 · lens · text edits and the conversion check reported success on output that was wrong (phase 1)

<!-- fr:journal kind=finding scope=plan id=earlier-1-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-1 -->
### earlier-1-resolved · finding [fixed] · resolves earlier-1: The migration appended its tag comment inside multi-line YAML scalars (phase 1)

The old and the new text are compared as YAML nodes before the write (3f573f7d51).

<!-- fr:journal kind=finding scope=plan id=earlier-2-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-2 -->
### earlier-2-resolved · finding [fixed] · resolves earlier-2: extends resolution had no memo or depth limit (phase 1)

Each job is read once, over an explicit stack (733a7f4ebb).

<!-- fr:journal kind=finding scope=plan id=earlier-3-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-3 -->
### earlier-3-resolved · finding [fixed] · resolves earlier-3: The conversion check listed any new branch of a moved/ plan as expected (phase 1)

Expected only when a run of the old side on that branch names the spec (2c5df76197).

<!-- fr:journal kind=finding scope=plan id=earlier-4-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-4 -->
### earlier-4-resolved · finding [fixed] · resolves earlier-4: R18 compared with last_activity instead of the converted directory's date (phase 1)

The directory's own date is compared (2c5df76197).

<!-- fr:journal kind=finding scope=plan id=earlier-5-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-5 -->
### earlier-5-resolved · finding [fixed] · resolves earlier-5: The quiet brief of a branch did not say that fr closeout feature files findings (phase 1)

It says so, or that they stay recorded with no tracker (9b334ef06a).

<!-- fr:journal kind=finding scope=plan id=earlier-6-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-6 -->
### earlier-6-resolved · finding [fixed] · resolves earlier-6: A GitLab depth edit that failed its version check left the file changed (phase 1)

The new text must read as version 2 before it is written (3f573f7d51).

<!-- fr:journal kind=finding scope=plan id=earlier-7-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-7 -->
### earlier-7-resolved · finding [fixed] · resolves earlier-7: Resolving a superseded owed entry was accepted (phase 1)

The record engine refuses it and names the later entry (04deabcc78).

<!-- fr:journal kind=finding scope=plan id=earlier-8-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-8 -->
### earlier-8-resolved · finding [fixed] · resolves earlier-8: InstallParts.url and InstallParts.comment were never read (phase 1)

Both are gone (3f573f7d51).

<!-- fr:journal kind=finding scope=plan id=earlier-9-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=fixed resolves=earlier-9 -->
### earlier-9-resolved · finding [fixed] · resolves earlier-9: Named edge cases of R5, R13 to R15, R17 and R18 had no test (phase 1)

Each has one, in the commits of the fixes.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=open resolves=p1-r8 out_of_scope=true -->
### p1-r8-resolved · finding [out-of-scope] · resolves p1-r8: An install line in GitLab's `default:` gets a `variables:` block there, which GitLab does not accept (phase 1)

The reviewer judged that this change did not cause it: main behaves the same or worse.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=open resolves=p1-r9 out_of_scope=true -->
### p1-r9-resolved · finding [out-of-scope] · resolves p1-r9: A column-0 list (hidden anchor or global before_script) is taken for a job, so the pipeline is always refused (phase 1)

The reviewer judged that this change did not cause it: main behaves the same or worse.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=open resolves=p1-r10 out_of_scope=true -->
### p1-r10-resolved · finding [out-of-scope] · resolves p1-r10: The help of `fr run start --no-fetch` names only origin/fr although origin/fr-config is read too (phase 1)

The reviewer judged that this change did not cause it: main behaves the same or worse.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-25T15:49:53+00:00 phase=1 state=open resolves=p1-r11 out_of_scope=true -->
### p1-r11-resolved · finding [out-of-scope] · resolves p1-r11: `repin` moves only the last of two pinned URLs on one line and leaves the first at the old commit (phase 1)

The reviewer judged that this change did not cause it: main behaves the same or worse.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-25T16:57:30+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · an outcome no longer discharges an owed step whose key carries a spec name fr does not know; main did, and nothing says so (phase 1)

commands/closeout_cmd.py _owed_to_discharge: main found the entry by its id, this change by its key alone.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-25T16:57:30+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · a step owed under both the old and the new spec name keeps the earlier entry open after its discharge (phase 1)

journal/model.py owed_superseded groups by the literal key.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-25T16:57:30+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · a shared before_script install demands full history of unrelated jobs: overwrites an explicit GIT_DEPTH or refuses and stops every fr command (phase 1)

artifacts/pipeline_text.py _read_gitlab and _gitlab_jobs.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-25T16:57:30+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · in a GitLab file with a spec: header the depth edit silently hides the variables a job gets through a merge key (phase 1)

artifacts/consumer_pipeline.py: the lines alone are read there, and _keeps_variables is skipped.

<!-- fr:journal kind=review scope=plan id=phase-1-review-3 created=2026-12-25T16:57:30+00:00 phase=1 -->
### phase-1-review-3 · review · Third independent review of phase 1: close, 4 findings, all in scope (phase 1)

PlacementTextReview3 checked the fixes of p1-r1 to p1-r11, each with a test that fails without it, and ran 59 pipeline shapes through main and this branch. Raised p1-r12 to p1-r15. The review fails until they are fixed.

<!-- fr:journal kind=decision scope=plan id=out-of-scope-fixed-here created=2026-12-25T16:57:30+00:00 phase=1 -->
### out-of-scope-fixed-here · decision · The operator has p1-r8 to p1-r11 fixed in this pull request (phase 1)

Asked once, after the four were on record: fix all four here, the help text alone, or none. Answer: fix all four here.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The superseded refusal in record/apply.py permanently blocks `fr closeout outcome --ran --supersede` when a later owed entry of the step has another id (phase 1)

An outcome discharges the open owed entries of its step, whatever their id (dd25af3eea and the commit for p1-r12).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: `_checked` refuses a folded scalar whose install line is last, alone or its own paragraph, which main pins correctly (phase 1)

A folded block is compared line by line (a77b70b9a4).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: An edit to a merged template drops the variables a job got through a merge-key list, and `_checked` passes it (R16) (phase 1)

An edit after which a job lacks a variable it had is refused (7a871c418b).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: `_built_on` aborts the debt comparison or reports a false difference on a malformed or non-mapping `_meta.yaml` (phase 1)

It is "cannot be told" for that plan alone (6c2173fcf7).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: `_built_on` matches a branch name as a substring of an unreadable cursor, so a wrong branch is listed as unread (phase 1)

The whole name is matched (6c2173fcf7).

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: An install line with a quoted flag value before the URL is refused, against R13 and outside R14's list of refusals (phase 1)

Closed quoted words are allowed among the flags (a77b70b9a4).

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Three test docstrings tell the change's history instead of the rule (phase 1)

The docstrings state the rule (e45e7eb9c3).

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved-2 created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r8 answered_by=operator -->
### p1-r8-resolved-2 · finding [fixed] · resolves p1-r8: An install line in GitLab's `default:` gets a `variables:` block there, which GitLab does not accept (phase 1)

default: is no job; the depth goes into the jobs (bb7e27a63e).

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved-2 created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r9 answered_by=operator -->
### p1-r9-resolved-2 · finding [fixed] · resolves p1-r9: A column-0 list (hidden anchor or global before_script) is taken for a job, so the pipeline is always refused (phase 1)

A list and a GitLab keyword are no jobs (bb7e27a63e).

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved-2 created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r10 answered_by=operator -->
### p1-r10-resolved-2 · finding [fixed] · resolves p1-r10: The help of `fr run start --no-fetch` names only origin/fr although origin/fr-config is read too (phase 1)

The help and the docstring name both branches (6322ea3c89).

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved-2 created=2026-12-25T16:57:30+00:00 phase=1 state=fixed resolves=p1-r11 answered_by=operator -->
### p1-r11-resolved-2 · finding [fixed] · resolves p1-r11: `repin` moves only the last of two pinned URLs on one line and leaves the first at the old commit (phase 1)

repin moves the commit of every fr URL on the line (2922f78bf1).

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-25T17:07:46+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · a step owed again after a spec rename is discharged but its issue stays open where no PR carries the close, and fr debt drops it (phase 1)

commands/journal_cmd.py discharge_filed checks the issue marker against the later entry's key; the issue holds the earlier one.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-25T17:07:46+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · _CALLS_FR misses jobs that run fr by path, in backticks, through the shared before_script or !reference, and by extends, merge, alias or one line in line mode; they stay shallow with no warning (phase 1)

artifacts/pipeline_text.py. Such a job fails loudly in a shallow clone, but nothing says so beforehand.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-25T17:07:46+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · a job whose own script replaces its parent's still counts as running fr, so its explicit GIT_DEPTH is overwritten or the migration refused (phase 1)

artifacts/pipeline_text.py _read_gitlab.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-25T17:07:46+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · spec.md and shape.md still describe grouping by key alone, discharge of the latest entry only, and no limit to jobs that run fr (phase 1)

The spec's Design and the delivered shape.

<!-- fr:journal kind=review scope=plan id=phase-1-review-4 created=2026-12-25T17:07:46+00:00 phase=1 -->
### phase-1-review-4 · review · Fourth independent review of phase 1: close, 4 findings, all in scope (phase 1)

PlacementTextReview4, dispatched moments before this unit was reissued, checked the fixes of p1-r12 to p1-r15 and found nothing new in the rest of the branch. Raised p1-r16 to p1-r19. The review fails until they are fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-25T17:07:46+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: an outcome no longer discharges an owed step whose key carries a spec name fr does not know; main did, and nothing says so (phase 1)

The id of an outcome names its step, whatever its key holds (90e17a8ee1).

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-25T17:07:46+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: a step owed under both the old and the new spec name keeps the earlier entry open after its discharge (phase 1)

Entries of one step are grouped under both names, and an outcome discharges every open one (90e17a8ee1).

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-25T17:07:46+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: a shared before_script install demands full history of unrelated jobs: overwrites an explicit GIT_DEPTH or refuses and stops every fr command (phase 1)

Jobs that do not run fr are left alone (a02d7dfff1); p1-r17 narrows the rule further.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-25T17:07:46+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: in a GitLab file with a spec: header the depth edit silently hides the variables a job gets through a merge key (phase 1)

Where only the lines are read, a job with a merge key and no variables of its own is refused (a02d7dfff1).

<!-- fr:journal kind=review scope=plan id=phase-1-review-5 created=2026-12-25T17:22:20+00:00 phase=1 -->
### phase-1-review-5 · review · Fifth independent review of phase 1: ready, no findings (phase 1)

PlacementTextReview5 checked the fixes of p1-r16 to p1-r19 and read the final state of the pipeline, journal, close-out and conversion-check code against the spec. It raised nothing. Three inputs it calls theoretical, all in a GitLab file with a spec: header that is read by lines alone, are left as they are.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-25T17:22:20+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: a step owed again after a spec rename is discharged but its issue stays open where no PR carries the close, and fr debt drops it (phase 1)

The issue is closed when its marker holds the key of any owed entry of the step.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-25T17:22:20+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: _CALLS_FR misses jobs that run fr by path, in backticks, through the shared before_script or !reference, and by extends, merge, alias or one line in line mode; they stay shallow with no warning (phase 1)

fr no longer guesses which jobs run it: a shared install asks full history of acceptance-report alone, and the reference page says what to do for another job.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-25T17:22:20+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: a job whose own script replaces its parent's still counts as running fr, so its explicit GIT_DEPTH is overwritten or the migration refused (phase 1)

Gone with the guess of p1-r17.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-25T17:22:20+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: spec.md and shape.md still describe grouping by key alone, discharge of the latest entry only, and no limit to jobs that run fr (phase 1)

The spec's Design and the shape say what the code does.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/tester-gate.md:46-49 says fr gate pass names the ops-post route when ops-post comes first; open tester steps are refused first (gate_cmd.py:694) and unscoped gates get no order check (labels.py:449)

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/tester-gate.md:142,170-172 tell every reader to record with fr closeout outcome, which exits 2 for a planless fix and contradicts lines 39-49

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · docs/reference/acceptance-matrix.md:349-356 omits that an unquoted or single-quoted fr URL and uvx --from are refused by the migration

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/reference/acceptance-matrix.md:368-369 says a GitLab file with unreadable job variables is refused; it is accepted when no job lacks full history

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-docs-accuracy-r5 · finding [open] (reviewer: out of scope) · docs/explainers/01-fr-goal.md:1402 says fr ops gate stage 2 merges the pull request; it never merges (ops/gate.py:1820) and docs/ops.md:387 says so

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-docs-accuracy-r6 · finding [open] (reviewer: out of scope) · docs/ops.md:739-742 says a superseding outcome resolves the owed entry and closes its issue; under quiet and stealth after the merge it does neither (closeout_cmd.py:191-206)

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · docs/gate-backfill.md:265-266 says --ran --supersede leaves the step owed until someone resolves it; that command resolves the entry itself (closeout_cmd.py:191-195,247-250)

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · docs/reference/acceptance-matrix.md:312-315 defines version 1 as naming a branch; a commit pin with no version comment is also version 1 and gets replaced

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-docs-accuracy-r9 · finding [open] (reviewer: out of scope) · consumer_pipeline.py:58-63 refusals advise init --refresh-ci to rewrite the pipeline, which never rewrites .gitlab-ci.yml and is refused under quiet and stealth

Raised by PlacementTextLensDocs, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · The migration's new check is skipped without a word for a GitLab file with a `spec:`/`---` header: it reports "migrated" while the pin comment swallows `&& fr acceptance check` or GIT_DEPTH is written twice

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · migrated_text returns "nothing to do" for a job that is still shallow (two `variables:` blocks), so the migration fails with only "reads as consumer-pipeline 1, not 2" and the check sends the reader back to it

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Two migration refusals drop the cause they hold: "would still lack a pin or full history" names no job, and "variables cannot be read" gives no YAML error or line

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · With three owed entries of a step, the superseded refusal calls the middle entry "the latest" and says to resolve it, which is then refused too

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · When an earlier owed entry of a step was filed as its own issue, a discharge closes only the later issue and nothing says the earlier one is still open

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-25T17:29:23+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · A report job that takes its install through `!reference` stays shallow while the migrated pipeline reads as version 2

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-25T17:29:23+00:00 state=open review_scope=out -->
### l-errors-r7 · finding [open] (reviewer: out of scope) · Malformed YAML in .fr/profiles.yaml escapes `fr init scaffold` as a raw parser error that never names the file (the call was unguarded before this change)

Raised by PlacementTextLensErrors, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-25T17:29:23+00:00 -->
### lens-review-1 · review · First lens review: docs-accuracy and errors, 16 findings, 10 in scope

PlacementTextLensDocs raised l-docs-accuracy-r1 to r9, PlacementTextLensErrors l-errors-r1 to r7. The review fails until the ten in scope are fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-docs-accuracy-r5 out_of_scope=true -->
### l-docs-accuracy-r5-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r5: docs/explainers/01-fr-goal.md:1402 says fr ops gate stage 2 merges the pull request; it never merges (ops/gate.py:1820) and docs/ops.md:387 says so

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-docs-accuracy-r6 out_of_scope=true -->
### l-docs-accuracy-r6-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r6: docs/ops.md:739-742 says a superseding outcome resolves the owed entry and closes its issue; under quiet and stealth after the merge it does neither (closeout_cmd.py:191-206)

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-docs-accuracy-r7 out_of_scope=true -->
### l-docs-accuracy-r7-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r7: docs/gate-backfill.md:265-266 says --ran --supersede leaves the step owed until someone resolves it; that command resolves the entry itself (closeout_cmd.py:191-195,247-250)

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-docs-accuracy-r8 out_of_scope=true -->
### l-docs-accuracy-r8-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r8: docs/reference/acceptance-matrix.md:312-315 defines version 1 as naming a branch; a commit pin with no version comment is also version 1 and gets replaced

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-docs-accuracy-r9 out_of_scope=true -->
### l-docs-accuracy-r9-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r9: consumer_pipeline.py:58-63 refusals advise init --refresh-ci to rewrite the pipeline, which never rewrites .gitlab-ci.yml and is refused under quiet and stealth

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-25T17:29:23+00:00 state=open resolves=l-errors-r7 out_of_scope=true -->
### l-errors-r7-resolved · finding [out-of-scope] · resolves l-errors-r7: Malformed YAML in .fr/profiles.yaml escapes `fr init scaffold` as a raw parser error that never names the file (the call was unguarded before this change)

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-25T18:10:01+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · consumer_pipeline.py:63-72 refusals advise `fr acceptance init --refresh-ci`, which the CLI-entry migration gate refuses with the same failure unless FR_SKIP_MIGRATION=1 is set

Raised by PlacementTextLensDocs2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-25T18:10:01+00:00 state=open review_scope=out -->
### l-docs-accuracy-r11 · finding [open] (reviewer: out of scope) · acceptance/check.py:302 crashes `fr acceptance check` with an AttributeError when acceptance-report.yml has `on: push` or `on: [push, pull_request]`

Raised by PlacementTextLensDocs2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-25T18:10:01+00:00 state=open review_scope=out -->
### l-docs-accuracy-r12 · finding [open] (reviewer: out of scope) · docs/tester-gate.md:114-128,152-168 describe seven stages, a housekeeping PR and the answers `dev` and `retry` for every walk; a planless fix's walk has none of them (tester/post.py:45,410-500)

Raised by PlacementTextLensDocs2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-25T18:10:01+00:00 state=open review_scope=out -->
### l-docs-accuracy-r13 · finding [open] (reviewer: out of scope) · docs/ops.md:118 gives a planless `fr gate pass` without the required --notes (and without --yes), so it fails as written

Raised by PlacementTextLensDocs2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-25T18:10:01+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A job that extends the shared install with `!reference [default, before_script]` now counts as installing fr: its explicit GIT_DEPTH is overwritten, or the migration is refused and blocks fr commands (p1-r14 again, through the fix of l-errors-r6)

Raised by PlacementTextLensErrors2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-25T18:10:01+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · The refusal for a job with two `variables:` blocks names the job but not the repeated key, and advises block form for a job already in block form

Raised by PlacementTextLensErrors2, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-25T18:10:01+00:00 state=open review_scope=out -->
### l-errors-r10 · finding [open] (reviewer: out of scope) · The migration refusal recommends `fr acceptance init --refresh-ci`, which the same refusal blocks unless FR_SKIP_MIGRATION=1 is set; the base commit does the same

Raised by PlacementTextLensErrors2, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-2 created=2026-12-25T18:10:01+00:00 -->
### lens-review-2 · review · Second lens review: docs-accuracy and errors, 7 findings, 3 in scope

PlacementTextLensDocs2 raised l-docs-accuracy-r10 to r13, PlacementTextLensErrors2 l-errors-r8 to r10. The fixes of the first round hold but for what l-docs-accuracy-r10, l-errors-r8 and l-errors-r9 say. The review fails until those are fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-25T18:10:01+00:00 state=open resolves=l-docs-accuracy-r11 out_of_scope=true -->
### l-docs-accuracy-r11-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r11: acceptance/check.py:302 crashes `fr acceptance check` with an AttributeError when acceptance-report.yml has `on: push` or `on: [push, pull_request]`

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-25T18:10:01+00:00 state=open resolves=l-docs-accuracy-r12 out_of_scope=true -->
### l-docs-accuracy-r12-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r12: docs/tester-gate.md:114-128,152-168 describe seven stages, a housekeeping PR and the answers `dev` and `retry` for every walk; a planless fix's walk has none of them (tester/post.py:45,410-500)

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-25T18:10:01+00:00 state=open resolves=l-docs-accuracy-r13 out_of_scope=true -->
### l-docs-accuracy-r13-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r13: docs/ops.md:118 gives a planless `fr gate pass` without the required --notes (and without --yes), so it fails as written

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-25T18:10:01+00:00 state=open resolves=l-errors-r10 out_of_scope=true -->
### l-errors-r10-resolved · finding [out-of-scope] · resolves l-errors-r10: The migration refusal recommends `fr acceptance init --refresh-ci`, which the same refusal blocks unless FR_SKIP_MIGRATION=1 is set; the base commit does the same

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-docs-accuracy-r14 · finding [open] (reviewer: in scope) · pipeline_text.py:635-642: acceptance-report that extends a template adding to the shared install with !reference stays shallow while the pipeline is migrated to and reads as version 2 (regression of 419a1753d7)

Raised by PlacementTextLensDocs3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-docs-accuracy-r15 · finding [open] (reviewer: in scope) · docs/reference/acceptance-matrix.md:323-328 says a !reference to the shared before_script does not count in a report job with its own before_script; pipeline_text.py:637-639 counts it and gives the depth

Raised by PlacementTextLensDocs3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r16 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-docs-accuracy-r16 · finding [open] (reviewer: in scope) · a YAML alias to the shared before_script still makes an unrelated job count: its GIT_DEPTH is overwritten or the migration refused (pipeline_text.py:556-581), against acceptance-matrix.md:330-332

Raised by PlacementTextLensDocs3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r17 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-docs-accuracy-r17 · finding [open] (reviewer: in scope) · docs/tester-gate.md:4-6,79-95,116-118,139-145 leave a planless walk with a close-out, an artifact pin and a git.push question that it does not have (tester/post.py:405-406,489-495; tester_cmd.py:65-66)

Raised by PlacementTextLensDocs3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · A report job that extends a template whose before_script adds to the shared install by !reference gets no GIT_DEPTH, and the migration reports success at version 2 (regression of the l-errors-r8 fix)

Raised by PlacementTextLensErrors3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-errors-r12 · finding [open] (reviewer: in scope) · A job that repeats the shared before_script through a YAML alias still counts as installing fr: its own GIT_DEPTH is overwritten, or the migration is refused and blocks fr commands (l-errors-r8 through an alias)

Raised by PlacementTextLensErrors3, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13 created=2026-12-25T18:33:22+00:00 state=open review_scope=in -->
### l-errors-r13 · finding [open] (reviewer: in scope) · Two tests of this feature fail at HEAD: test_gate_pass_order.py:281 and test_printed_commands_run.py:401 patch gate_cmd.client_for_url, which the merged main replaced with client_for_target

Raised by PlacementTextLensErrors3, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-3 created=2026-12-25T18:33:22+00:00 -->
### lens-review-3 · review · Third lens review: docs-accuracy and errors, 7 findings in scope

PlacementTextLensDocs3 raised l-docs-accuracy-r14 to r17, PlacementTextLensErrors3 l-errors-r11 to r13. The other fixes of the second round hold. The review fails until the seven are fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r18 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-docs-accuracy-r18 · finding [open] (reviewer: in scope) · pipeline_text.py:448 still counts a job that writes the shared install line out by hand: its GIT_DEPTH is overwritten or the migration refused, against the settled rule "however it repeats it"; acceptance-matrix.md:322 documents the code, not the rule

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r19 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-docs-accuracy-r19 · finding [open] (reviewer: in scope) · docs/tester-gate.md:121 tells every planless reader to close out with `fr closeout feature`, which exits 2 under the repo placement (closeout.py:1680-1684)

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r20 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-docs-accuracy-r20 · finding [open] (reviewer: in scope) · docs/tester-gate.md:74,117-121 sends a stealth planless reader to a paragraph on repo and quiet only and never says that nothing can pass there (tester/post.py:346-351, docs/ops.md:122)

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r21 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-docs-accuracy-r21 · finding [open] (reviewer: in scope) · docs/reference/acceptance-matrix.md:325-327 says the report job does not run the shared install under `inherit: default: false` or when a template has another before_script; a job that repeats it itself does and gets the depth (pipeline_text.py:632-637)

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r22 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-docs-accuracy-r22 · finding [open] (reviewer: in scope) · docs/reference/acceptance-matrix.md:333-334 says a job that extends an installing template gets its depth; acceptance-report with its own GIT_DEPTH stays shallow while the file reads as version 2 (pipeline_text.py:631-642)

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r23 created=2026-12-25T18:47:37+00:00 state=open review_scope=out -->
### l-docs-accuracy-r23 · finding [open] (reviewer: out of scope) · tester/post.py:347-351 tells a stealth planless walk to "deliver it again", which publishes nothing under stealth; fr gate pass says so (gate_cmd.py:838-839)

Raised by PlacementTextLensDocs4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r14 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-errors-r14 · finding [open] (reviewer: in scope) · acceptance-report that extends a template with its own fr install stays shallow when its own GIT_DEPTH (or a later template's) wins, while the migration reports success at version 2 and acceptance-matrix.md:333-334 says it gets the template's depth

Raised by PlacementTextLensErrors4, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r15 created=2026-12-25T18:47:37+00:00 state=open review_scope=in -->
### l-errors-r15 · finding [open] (reviewer: in scope) · docs/tester-gate.md:121 tells every planless reader to close out with `fr closeout feature`, which refuses under the repo placement the same paragraph covers

Raised by PlacementTextLensErrors4, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-4 created=2026-12-25T18:47:37+00:00 -->
### lens-review-4 · review · Fourth lens review: docs-accuracy and errors, 8 findings, 7 in scope

PlacementTextLensDocs4 raised l-docs-accuracy-r18 to r23, PlacementTextLensErrors4 l-errors-r14 and r15. The fixes of the third round hold but for the close-out sentence. The review fails until the seven in scope are fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r23-resolved created=2026-12-25T18:47:37+00:00 state=open resolves=l-docs-accuracy-r23 out_of_scope=true -->
### l-docs-accuracy-r23-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r23: tester/post.py:347-351 tells a stealth planless walk to "deliver it again", which publishes nothing under stealth; fr gate pass says so (gate_cmd.py:838-839)

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r24 created=2026-12-25T19:31:55+00:00 state=open review_scope=in -->
### l-docs-accuracy-r24 · finding [open] (reviewer: in scope) · docs/tester-gate.md:120-121 says `fr pickup --run <id>` prints how to close out a planless fix under repo; for a fix that also has ops it prints the DevOps brief with no close-out step (pickup_cmd.py:151-152, run/closeout.py:880-881), while `fr pickup --branch <branch>` prints it

Raised by PlacementTextLensDocs5, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r25 created=2026-12-25T19:31:55+00:00 state=open review_scope=in -->
### l-docs-accuracy-r25 · finding [open] (reviewer: in scope) · docs/tester-gate.md:122-123 says no tester step of a planless fix can pass under stealth; its pre-merge steps (lines 30-37) can, because they are checked against the local receipt and not the PR (tester/pre.py:114-136, run/followup.py:363-368)

Raised by PlacementTextLensDocs5, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r26 created=2026-12-25T19:31:55+00:00 state=open review_scope=out -->
### l-docs-accuracy-r26 · finding [open] (reviewer: out of scope) · docs/tester-gate.md:60-61 says the preview lists the gate instances on the PR; a planless preview shows only its one tester instance, or exits 2 when an ops-post instance is owed first (tester/post.py:363-370,445-467); text and behaviour are older than this change

Raised by PlacementTextLensDocs5, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r16 created=2026-12-25T19:31:55+00:00 state=open review_scope=in -->
### l-errors-r16 · finding [open] (reviewer: in scope) · docs/tester-gate.md says `fr pickup --run <id>` prints how to close out a planless fix under repo after the last gate; with an ops-post gate it prints the DevOps brief again and no close-out command (pickup_cmd.py devops_gated, run/closeout.py:880-881), while `fr pickup --branch <branch>` does print it

Raised by PlacementTextLensErrors5, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-5 created=2026-12-25T19:31:55+00:00 -->
### lens-review-5 · review · Fifth lens review: docs-accuracy and errors, 4 findings, 3 in scope

PlacementTextLensDocs5 raised l-docs-accuracy-r24 to r26, PlacementTextLensErrors5 l-errors-r16, the same point as l-docs-accuracy-r24. The code fixes of the fourth round hold. What is left is wording in docs/tester-gate.md.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r26-resolved created=2026-12-25T19:31:55+00:00 state=open resolves=l-docs-accuracy-r26 out_of_scope=true -->
### l-docs-accuracy-r26-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r26: docs/tester-gate.md:60-61 says the preview lists the gate instances on the PR; a planless preview shows only its one tester instance, or exits 2 when an ops-post instance is owed first (tester/post.py:363-370,445-467); text and behaviour are older than this change

The reviewer judged that this change did not cause it: the text or the behaviour is older.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r27 created=2026-12-25T19:56:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r27 · finding [open] (reviewer: in scope) · docs/tester-gate.md:166-167 says a planless walk takes `stop` and (179-180) asks again on a wrong answer; the pre-merge walk of lines 30-37 does neither: `stop` exits 2 with a validation error and the answers already confirmed are lost (tester/pre.py:47,210-234)

Raised by PlacementTextLensDocs6, which reproduced it or names the lines.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r28 created=2026-12-25T19:56:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r28 · finding [open] (reviewer: in scope) · docs/tester-gate.md:358-376 tells every reader to run `fr ops gate` first, that the last walker archives, and to use --reset-step; a planless fix is refused both commands and archives nothing (ops_gate_cmd.py:642-649, tester_cmd.py:65-66), against lines 48-50 and 119-126

Raised by PlacementTextLensDocs6, which reproduced it or names the lines.

<!-- fr:journal kind=review scope=plan id=lens-review-6 created=2026-12-25T19:56:33+00:00 -->
### lens-review-6 · review · Sixth lens review: errors clean, docs-accuracy with 2 wording findings

PlacementTextLensDocs6 raised l-docs-accuracy-r27 and r28, PlacementTextLensErrors6 nothing. The fixes of the fifth round hold. What is left is two sentences in docs/tester-gate.md.

<!-- fr:journal kind=review scope=plan id=lens-review-7 created=2026-12-25T20:21:07+00:00 -->
### lens-review-7 · review · Seventh lens review: docs-accuracy and errors, no findings

PlacementTextLensDocs7 and PlacementTextLensErrors7 checked the last fixes on the merged head and raised nothing.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/tester-gate.md:46-49 says fr gate pass names the ops-post route when ops-post comes first; open tester steps are refused first (gate_cmd.py:694) and unscoped gates get no order check (labels.py:449)

The page credits the walk, not fr gate pass, with naming the ops-post route.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/tester-gate.md:142,170-172 tell every reader to record with fr closeout outcome, which exits 2 for a planless fix and contradicts lines 39-49

The page says how a planless walk records and is rerun.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: docs/reference/acceptance-matrix.md:349-356 omits that an unquoted or single-quoted fr URL and uvx --from are refused by the migration

The page names the quoting and the command an install line must have.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/reference/acceptance-matrix.md:368-369 says a GitLab file with unreadable job variables is refused; it is accepted when no job lacks full history

The page says the refusal needs a job that lacks full history.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: consumer_pipeline.py:63-72 refusals advise `fr acceptance init --refresh-ci`, which the CLI-entry migration gate refuses with the same failure unless FR_SKIP_MIGRATION=1 is set

The refusal prints FR_SKIP_MIGRATION=1 before the command.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r14 -->
### l-docs-accuracy-r14-resolved · finding [fixed] · resolves l-docs-accuracy-r14: pipeline_text.py:635-642: acceptance-report that extends a template adding to the shared install with !reference stays shallow while the pipeline is migrated to and reads as version 2 (regression of 419a1753d7)

The report job counts for every install it runs, a template's included; tested.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r15 -->
### l-docs-accuracy-r15-resolved · finding [fixed] · resolves l-docs-accuracy-r15: docs/reference/acceptance-matrix.md:323-328 says a !reference to the shared before_script does not count in a report job with its own before_script; pipeline_text.py:637-639 counts it and gives the depth

The page says which before_script runs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r16-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r16 -->
### l-docs-accuracy-r16-resolved · finding [fixed] · resolves l-docs-accuracy-r16: a YAML alias to the shared before_script still makes an unrelated job count: its GIT_DEPTH is overwritten or the migration refused (pipeline_text.py:556-581), against acceptance-matrix.md:330-332

A line of the shared before_script that an alias brings does not count for another job; tested.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r17-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r17 -->
### l-docs-accuracy-r17-resolved · finding [fixed] · resolves l-docs-accuracy-r17: docs/tester-gate.md:4-6,79-95,116-118,139-145 leave a planless walk with a close-out, an artifact pin and a git.push question that it does not have (tester/post.py:405-406,489-495; tester_cmd.py:65-66)

The page says that a planless walk keeps no pin, asks no push question and closes nothing out.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r18-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r18 -->
### l-docs-accuracy-r18-resolved · finding [fixed] · resolves l-docs-accuracy-r18: pipeline_text.py:448 still counts a job that writes the shared install line out by hand: its GIT_DEPTH is overwritten or the migration refused, against the settled rule "however it repeats it"; acceptance-matrix.md:322 documents the code, not the rule

Decided and written on the page: a job that writes the line out in its own block counts, as before this change.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r19-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r19 -->
### l-docs-accuracy-r19-resolved · finding [fixed] · resolves l-docs-accuracy-r19: docs/tester-gate.md:121 tells every planless reader to close out with `fr closeout feature`, which exits 2 under the repo placement (closeout.py:1680-1684)

The page names the close-out per placement.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r20-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r20 -->
### l-docs-accuracy-r20-resolved · finding [fixed] · resolves l-docs-accuracy-r20: docs/tester-gate.md:74,117-121 sends a stealth planless reader to a paragraph on repo and quiet only and never says that nothing can pass there (tester/post.py:346-351, docs/ops.md:122)

The page says no post-merge instance of a planless fix can pass under stealth.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r21-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r21 -->
### l-docs-accuracy-r21-resolved · finding [fixed] · resolves l-docs-accuracy-r21: docs/reference/acceptance-matrix.md:325-327 says the report job does not run the shared install under `inherit: default: false` or when a template has another before_script; a job that repeats it itself does and gets the depth (pipeline_text.py:632-637)

The page says the nearest before_script runs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r22-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r22 -->
### l-docs-accuracy-r22-resolved · finding [fixed] · resolves l-docs-accuracy-r22: docs/reference/acceptance-matrix.md:333-334 says a job that extends an installing template gets its depth; acceptance-report with its own GIT_DEPTH stays shallow while the file reads as version 2 (pipeline_text.py:631-642)

The report job is given the depth when its own hides the template's; tested. The page says so for other jobs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r24-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r24 -->
### l-docs-accuracy-r24-resolved · finding [fixed] · resolves l-docs-accuracy-r24: docs/tester-gate.md:120-121 says `fr pickup --run <id>` prints how to close out a planless fix under repo; for a fix that also has ops it prints the DevOps brief with no close-out step (pickup_cmd.py:151-152, run/closeout.py:880-881), while `fr pickup --branch <branch>` prints it

The page names fr pickup --branch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r25-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r25 -->
### l-docs-accuracy-r25-resolved · finding [fixed] · resolves l-docs-accuracy-r25: docs/tester-gate.md:122-123 says no tester step of a planless fix can pass under stealth; its pre-merge steps (lines 30-37) can, because they are checked against the local receipt and not the PR (tester/pre.py:114-136, run/followup.py:363-368)

The sentence is about post-merge instances only.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r27-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r27 -->
### l-docs-accuracy-r27-resolved · finding [fixed] · resolves l-docs-accuracy-r27: docs/tester-gate.md:166-167 says a planless walk takes `stop` and (179-180) asks again on a wrong answer; the pre-merge walk of lines 30-37 does neither: `stop` exits 2 with a validation error and the answers already confirmed are lost (tester/pre.py:47,210-234)

The page says what ends the pre-merge walk and that nothing is recorded then.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r28-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r28 -->
### l-docs-accuracy-r28-resolved · finding [fixed] · resolves l-docs-accuracy-r28: docs/tester-gate.md:358-376 tells every reader to run `fr ops gate` first, that the last walker archives, and to use --reset-step; a planless fix is refused both commands and archives nothing (ops_gate_cmd.py:642-649, tester_cmd.py:65-66), against lines 48-50 and 119-126

The page says which sections are not about a planless fix.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: The migration's new check is skipped without a word for a GitLab file with a `spec:`/`---` header: it reports "migrated" while the pin comment swallows `&& fr acceptance check` or GIT_DEPTH is written twice

A spec: header is split off and the pipeline after it is checked as YAML; a text that is no YAML is refused; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: migrated_text returns "nothing to do" for a job that is still shallow (two `variables:` blocks), so the migration fails with only "reads as consumer-pipeline 1, not 2" and the check sends the reader back to it

Nothing-to-do needs version 2; else the job is named; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Two migration refusals drop the cause they hold: "would still lack a pin or full history" names no job, and "variables cannot be read" gives no YAML error or line

The refusals name the job, the line or the YAML error; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: With three owed entries of a step, the superseded refusal calls the middle entry "the latest" and says to resolve it, which is then refused too

Both refusals follow the chain to the latest entry; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: When an earlier owed entry of a step was filed as its own issue, a discharge closes only the later issue and nothing says the earlier one is still open

A discharge closes, or names, every issue the step was filed as; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: A report job that takes its install through `!reference` stays shallow while the migrated pipeline reads as version 2

!reference is resolved; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A job that extends the shared install with `!reference [default, before_script]` now counts as installing fr: its explicit GIT_DEPTH is overwritten, or the migration is refused and blocks fr commands (p1-r14 again, through the fix of l-errors-r6)

A !reference to the shared before_script does not count for another job; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: The refusal for a job with two `variables:` blocks names the job but not the repeated key, and advises block form for a job already in block form

The refusal names the key that is written twice and its line; tested.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: A report job that extends a template whose before_script adds to the shared install by !reference gets no GIT_DEPTH, and the migration reports success at version 2 (regression of the l-errors-r8 fix)

As l-docs-accuracy-r14.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r12 -->
### l-errors-r12-resolved · finding [fixed] · resolves l-errors-r12: A job that repeats the shared before_script through a YAML alias still counts as installing fr: its own GIT_DEPTH is overwritten, or the migration is refused and blocks fr commands (l-errors-r8 through an alias)

As l-docs-accuracy-r16.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r13 -->
### l-errors-r13-resolved · finding [fixed] · resolves l-errors-r13: Two tests of this feature fail at HEAD: test_gate_pass_order.py:281 and test_printed_commands_run.py:401 patch gate_cmd.client_for_url, which the merged main replaced with client_for_target

Both tests patch client_for_target.

<!-- fr:journal kind=finding scope=plan id=l-errors-r14-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r14 -->
### l-errors-r14-resolved · finding [fixed] · resolves l-errors-r14: acceptance-report that extends a template with its own fr install stays shallow when its own GIT_DEPTH (or a later template's) wins, while the migration reports success at version 2 and acceptance-matrix.md:333-334 says it gets the template's depth

As l-docs-accuracy-r22.

<!-- fr:journal kind=finding scope=plan id=l-errors-r15-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r15 -->
### l-errors-r15-resolved · finding [fixed] · resolves l-errors-r15: docs/tester-gate.md:121 tells every planless reader to close out with `fr closeout feature`, which refuses under the repo placement the same paragraph covers

As l-docs-accuracy-r19.

<!-- fr:journal kind=finding scope=plan id=l-errors-r16-resolved created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r16 -->
### l-errors-r16-resolved · finding [fixed] · resolves l-errors-r16: docs/tester-gate.md says `fr pickup --run <id>` prints how to close out a planless fix under repo after the last gate; with an ops-post gate it prints the DevOps brief again and no close-out command (pickup_cmd.py devops_gated, run/closeout.py:880-881), while `fr pickup --branch <branch>` does print it

As l-docs-accuracy-r24.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r5 answered_by=operator -->
### l-docs-accuracy-r5-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r5: docs/explainers/01-fr-goal.md:1402 says fr ops gate stage 2 merges the pull request; it never merges (ops/gate.py:1820) and docs/ops.md:387 says so

The page says the stage passes gate:ops-pre and never merges. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r6 answered_by=operator -->
### l-docs-accuracy-r6-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r6: docs/ops.md:739-742 says a superseding outcome resolves the owed entry and closes its issue; under quiet and stealth after the merge it does neither (closeout_cmd.py:191-206)

The page says what happens after the merge under quiet and stealth. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r7 answered_by=operator -->
### l-docs-accuracy-r7-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r7: docs/gate-backfill.md:265-266 says --ran --supersede leaves the step owed until someone resolves it; that command resolves the entry itself (closeout_cmd.py:191-195,247-250)

The page says the command resolves the entry, and when it does not. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r8 answered_by=operator -->
### l-docs-accuracy-r8-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r8: docs/reference/acceptance-matrix.md:312-315 defines version 1 as naming a branch; a commit pin with no version comment is also version 1 and gets replaced

The page says a commit without a release comment is version 1 and is replaced. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r9 answered_by=operator -->
### l-docs-accuracy-r9-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r9: consumer_pipeline.py:58-63 refusals advise init --refresh-ci to rewrite the pipeline, which never rewrites .gitlab-ci.yml and is refused under quiet and stealth

The refusal says what the command does on each forge, and under which placement. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r11 answered_by=operator -->
### l-docs-accuracy-r11-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r11: acceptance/check.py:302 crashes `fr acceptance check` with an AttributeError when acceptance-report.yml has `on: push` or `on: [push, pull_request]`

A trigger without a path filter is read; tested. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r12 answered_by=operator -->
### l-docs-accuracy-r12-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r12: docs/tester-gate.md:114-128,152-168 describe seven stages, a housekeeping PR and the answers `dev` and `retry` for every walk; a planless fix's walk has none of them (tester/post.py:45,410-500)

Both sections say what holds for a planless fix. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r13 answered_by=operator -->
### l-docs-accuracy-r13-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r13: docs/ops.md:118 gives a planless `fr gate pass` without the required --notes (and without --yes), so it fails as written

The command has --notes and --yes. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r23-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r23 answered_by=operator -->
### l-docs-accuracy-r23-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r23: tester/post.py:347-351 tells a stealth planless walk to "deliver it again", which publishes nothing under stealth; fr gate pass says so (gate_cmd.py:838-839)

The walk says that nothing is published under stealth; tested. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r26-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-docs-accuracy-r26 answered_by=operator -->
### l-docs-accuracy-r26-resolved-2 · finding [fixed] · resolves l-docs-accuracy-r26: docs/tester-gate.md:60-61 says the preview lists the gate instances on the PR; a planless preview shows only its one tester instance, or exits 2 when an ops-post instance is owed first (tester/post.py:363-370,445-467); text and behaviour are older than this change

The page says what the preview of a planless fix shows. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r7 answered_by=operator -->
### l-errors-r7-resolved-2 · finding [fixed] · resolves l-errors-r7: Malformed YAML in .fr/profiles.yaml escapes `fr init scaffold` as a raw parser error that never names the file (the call was unguarded before this change)

The refusal names the file and the cause, and nothing is written; tested. The operator chose to fix it in this pull request.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved-2 created=2026-12-25T20:21:07+00:00 state=fixed resolves=l-errors-r10 answered_by=operator -->
### l-errors-r10-resolved-2 · finding [fixed] · resolves l-errors-r10: The migration refusal recommends `fr acceptance init --refresh-ci`, which the same refusal blocks unless FR_SKIP_MIGRATION=1 is set; the base commit does the same

As l-docs-accuracy-r10. The operator chose to fix it in this pull request.
