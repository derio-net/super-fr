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
