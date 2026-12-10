<!-- fr:journal-schema=5 -->
# Journal: 2026-11-30-bookkeeping-lane-cost

<!-- fr:journal kind=decision scope=plan id=p1-reused-no-head-tree created=2026-12-01T09:47:22+00:00 phase=1 -->
### p1-reused-no-head-tree · decision · reused_run takes no head_tree_of, and the first run on identical inputs decides (phase 1)

R23's reused run must run on this run's own head sha, so R11's head-code-tree check
holds by identity: `reused_run` drops the plan's `head_tree_of` parameter rather
than read a tree it already knows. Walking this PR's completed ci.yml runs on that
sha newest first, cancelled and skipped runs are passed over, and the first whose
notice records this merge tree decides: reused only when it is a trusted (full or
light, equal code tree, green ci-ok) green run, else nothing. A red run with an
unreadable or two-token notice blocks (its inputs cannot be ruled out), and any
unreadable record on that head reuses nothing (fail closed). A red run's notice is
read through `_ci_ok_record(..., any_conclusion=True)`, a separate lazy mapping, so
the bookkeeping search keeps never reading a failed ci-ok's annotations.

<!-- fr:journal kind=decision scope=plan id=p1-audit-plugin-register created=2026-12-01T09:47:22+00:00 phase=1 -->
### p1-audit-plugin-register · decision · the audit's hooks are registered as a plugin, not re-exported from conftest (phase 1)

tests/conftest.py already defines pytest_collection_modifyitems (the --fr-scope
tier), so re-exporting records_audit's hook of that name would shadow one of them.
`records_audit.register(config)` (called from conftest's pytest_configure)
registers the module as a plugin instead; `install(REPO_ROOT)` runs at conftest
import. The audit's own fixture conftests do the same. A module-level read is
charged in pytest_make_collect_report: the module's collect report fails naming
every unmarked item, and a class it yields inherits the read for its own items.

<!-- fr:journal kind=discovery scope=plan id=p1-readers-beyond-the-audit created=2026-12-01T09:47:22+00:00 phase=1 -->
### p1-readers-beyond-the-audit · discovery · the planned 25 readers were confirmed, and the whole-suite audit named 16 more outside own_artifacts' selection (phase 1)

Running the 13 planned unit modules with the audit live failed exactly 24 tests
(6 parametrised test_iter_paths_of_yields_the_same_files_on_this_repo, 5 in
test_migration_plan_vk_version, 3 in test_dispatch_lint_corpus, one each in the
other ten modules); with test_install_sh's
TestMarketplaceRsyncSkipsLocalState::test_local_state_never_reaches_the_marketplace
(scenario tier, marked by hand per the plan) that is the 25. The two slow readers
carry reads_records(timeout=300).
The fast tier (whole non-scenario suite, since tests/conftest.py changed) named 16
more, in modules the measurement audit never ran because they are not own_artifacts:
tests/integration/test_repo_invariants.py (1, reads an archived spec);
test_pickup_branch.py, test_pickup_cmd.py, test_v2_pickup.py (4, `fr pickup` lists
this checkout's docs/superpowers/runs); test_claude_cloud_status.py (2),
test_triage_nav_pages.py (6), test_triage_render.py (3) (rendering lists this
checkout's docs/acceptance/features). All are now marked; the budget guard stays
green over them. The same run also needed: tests/records_audit.py copied into
test_fr_scope.py's session fixture, test_records_timeout.py marked own_artifacts at
module level (its tripwire), and the docs-check/site-build `if` pins in
test_docs_currency_flows.py and test_pages_workflow.py moved to exclude `reused`.

<!-- fr:journal kind=discovery scope=plan id=p1-audit-cost-owed-from-ci created=2026-12-01T09:47:22+00:00 phase=1 -->
### p1-audit-cost-owed-from-ci · discovery · the audit's shard-duration comparison (Design E) can only come from this PR's CI (phase 1)

Design E asks the implementing phase to compare the full lane's shard durations
with and without the hook and record them in the PR (above 5% is a finding). This
host cannot run the full lane (the fast tier alone takes about an hour on 2
workers); the comparison is owed from this PR's full-lane CI shards against a
recent main run's, at deliver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T09:47:22+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

tests/records_audit.py's hook wrappers typed as Generators (mypy --strict clean), the class-inheritance attribute set with setattr instead of a type-ignore; nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T09:47:22+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

nothing to clean: the timeout hook is one five-line function in records_audit.py and the budget helpers are three small pure functions beside their test

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-01T09:47:22+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

bookkeeping_run's run filter moved into _candidates and its notice check into _notice_of/_trusted_notice, which reused_run shares, so the candidate rules and notice parsing exist once; LANE_RULES stays the one lane table (REUSED one row)

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T09:58:25+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · reused_run returns None when the newest run on identical inputs is a green bookkeeping or reused run, so a reopened event after a reused run gets no reuse (contradicts R23 'any event qualifies') (phase 1)

scripts/ci_lane.py reused_run: the first run recording the merge tree decided, and a green bookkeeping/reused one failed _trusted_notice. Scenario: ready_for_review -> reused (run B); reopened on the same head and base -> B is newest, so no reuse and the bookkeeping jobs ran.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T09:58:25+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · a failed per-candidate read falls through from reused to bookkeeping, but R23 and docs/merge-protection.md say neither lane is chosen; only the list-read failure was tested (phase 1)

scripts/ci_lane.py bookkeeping_lane: a None from _reused_lane (an unreadable newer run) fell through to bookkeeping_run, which skips non-success runs and trusts an older green one.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T09:58:25+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · test_records_audit.py lacked cases for chdir with a relative path, a class-level marker with a module-level read, and an xdist -n session (phase 1)

The cwd join, the class inheritance in tests/records_audit.py and worker behaviour (the lane runs -n 4) were untested.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T09:58:25+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · merge-protection.md omitted that queued and in-progress runs are also passed over by the reused search (phase 1)

docs/merge-protection.md said only cancelled or skipped runs do not count; ci_lane.py also passes over unfinished runs.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-01T09:58:25+00:00 phase=1 -->
### p1-review · review · phase 1 code review: 4 findings, all in scope, all fixed (phase 1)

An independent reviewer read the amendment (R12-R15, R18-R23, Design E), the plan and the code: tests/records_audit.py, conftest, the three records test modules, scripts/ci_lane.py, ci.yml, the workflow and bookkeeping tests, merge-protection.md. It found no path to lane=reused on inputs an earlier green full/light run did not test (same head sha, same full merge tree, ci.yml run of this PR from this repo, a successful ci-ok in a trusted lane with an equal code tree, a two-token notice never reused, newer red runs block, failed reads give no reuse, forks get no token, merge_group/push go full). ci.yml, the per-test timeout scope and the budget guard match the spec. Findings p1-r1..p1-r4 (in scope), each fixed with a test: commits 92f599fa5, c17c12e4e, 211c68c2d.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-01T09:58:25+00:00 phase=1 lens=security step=review-phase -->
### lens-security-1 · lens · phase reviewer suggested a ci-trust pass: the reused lane makes ci-ok green with no job run from forge reads (already in the set via brainstorm) (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T09:58:25+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: reused_run returns None when the newest run on identical inputs is a green bookkeeping or reused run, so a reopened event after a reused run gets no reuse (contradicts R23 'any event qualifies') (phase 1)

reused_run passes over a green bookkeeping/reused run whose notice records this code and merge tree (it rested on an older trusted run, which the walk then reaches); test_a_newer_green_run_that_rested_on_another_is_passed_over[bookkeeping|reused].

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T09:58:25+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: a failed per-candidate read falls through from reused to bookkeeping, but R23 and docs/merge-protection.md say neither lane is chosen; only the list-read failure was tested (phase 1)

An unreadable candidate raises RecordUnreadableError; bookkeeping_lane catches it and chooses neither lane, as R23 says; tests: the two unreadable-record cases now expect the error, test_an_unreadable_candidate_gives_neither_reused_nor_bookkeeping covers classify, and the bookkeeping fixtures give every candidate a readable record as a real forge does.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T09:58:25+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: test_records_audit.py lacked cases for chdir with a relative path, a class-level marker with a module-level read, and an xdist -n session (phase 1)

Added test_a_relative_read_after_a_chdir_is_resolved_against_the_new_cwd, test_a_class_mark_covers_a_module_level_read and test_the_audit_holds_under_xdist_workers (-n 2), all subprocess sessions; the module passes (12 tests).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T09:58:25+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: merge-protection.md omitted that queued and in-progress runs are also passed over by the reused search (phase 1)

docs/merge-protection.md: a cancelled, skipped or unfinished run does not count, and neither does a green bookkeeping or reused run on the same inputs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · merge-protection.md said any failed read gives neither reused nor bookkeeping, but a failed git rev-parse in _reused_lane returned {} and bookkeeping could still be chosen

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · merge-protection.md's 'about 120 worker-seconds' was stale

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · scripts/ci_lane.py's module docstring lacked the reused lane and the three-token record notice

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · the audit's teardown hook skipped the unmarked-read check when a fixture teardown raised

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · the audit's busy/target/hits were process-global: a thread in the hook blinded others, and a leftover thread's read is blamed on the running test

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · RecordUnreadableError folded distinct causes into one vague message

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · the audit cannot see os.stat existence checks; the limit was neither documented nor pinned

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · _ci_ok_record(any_conclusion=True) reading a red run's notice had no test

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · the unreadable-candidate classify test mocked the code it should exercise

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · R22's per-test timeout was pinned by two hard-coded node ids, not a rule

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · the audit did getcwd+realpath on every open of every unmarked test; cost unmeasured

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · reused_run dropped this_run by id, so a re-run of a red run (or a cancelled re-run) could reuse an older green one

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-01T10:17:09+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · the narrowed lane dropped subprocess readers of the records trees the audit cannot see

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-01T10:17:09+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · ci-ok's lane comes from the PR's own ci_lane.py and ci.yml, so any PR whose code runs can print lane=reused or light

See the lens reviewer's return; evidence by file:line there.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-01T10:17:09+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy, errors, security, tests — 15 findings, 14 in scope, all fixed

One reviewer per lens over 5035286e..HEAD with the shape file. security found no path from a fork, an outside event, a forged annotation or a forge state to lane=reused; it found the re-run masking (r1) and the subprocess readers the audit cannot see (r2). Fixes: commits 12feb8848, d3d9f5fbf, 43cff7fca, 6b0b3a401, 6aebf8ac8, 27b8f8524; focused run 510 passed. l-security-r2's grep rejected readers whose verdict a records path cannot move: test_version_surfaces, test_installable, test_tripwire_explainers_fresh, test_triage_yaml_mirrors (git ls-files of other trees), test_ops_artifacts (tags), test_fr_scope and test_scenario_tier_commands (collect-only), test_skills_cmd, and hook and fr/git subprocess tests on tmp repos; the grep cannot prove no other helper reaches the checkout.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: merge-protection.md said any failed read gives neither reused nor bookkeeping, but a failed git rev-parse in _reused_lane returned {} and bookkeeping could still be chosen

Code made to match R23: a git failure in _reused_lane raises RecordUnreadableError; test_a_head_git_cannot_read_as_a_commit_gives_neither_lane (12feb8848, d3d9f5fbf).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: merge-protection.md's 'about 120 worker-seconds' was stale

Page and R21 give the measured 136 worker-seconds for 53 tests (2026-12-01, after every mark), say the budget test prints the sum, and that the sum leaves out collection time (27b8f8524).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: scripts/ci_lane.py's module docstring lacked the reused lane and the three-token record notice

Docstring describes reused (with the re-run rules) and the three-token notice (12feb8848).

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: the audit's teardown hook skipped the unmarked-read check when a fixture teardown raised

The missing-marker message is attached to the teardown's exception (add_note); test_records_audit.py::test_a_teardown_that_raised_still_reports_the_missing_marker (43cff7fca).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: the audit's busy/target/hits were process-global: a thread in the hook blinded others, and a leftover thread's read is blamed on the running test

busy is thread-local; a test's own worker-thread reads stay charged; the leftover-thread limit is stated in the docstring, R20 and merge-protection.md; test_a_thread_inside_the_hook_does_not_blind_another, test_a_read_from_a_tests_own_worker_thread_is_charged (43cff7fca, 27b8f8524).

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: RecordUnreadableError folded distinct causes into one vague message

_ci_ok_record states each cause on stderr and the exception carries it; test_an_unreadable_record_says_its_cause (six causes) (12feb8848, d3d9f5fbf).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: the audit cannot see os.stat existence checks; the limit was neither documented nor pinned

Limit stated (docstring, R20, merge-protection.md) and pinned by test_a_stat_of_a_record_is_not_seen; test_models_hermes_first_run.py marked by hand (43cff7fca, 6aebf8ac8, 27b8f8524).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: _ci_ok_record(any_conclusion=True) reading a red run's notice had no test

test_ci_ok_record_reads_a_red_runs_notice_with_any_conclusion and test_classify_does_not_reuse_past_a_newer_red_run_of_this_merge_tree (d3d9f5fbf).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: the unreadable-candidate classify test mocked the code it should exercise

Rewritten over a real forge (no jobs reply; no ci-lane annotation), asserting bookkeeping alone would trust the older run and classify gives light (d3d9f5fbf).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: R22's per-test timeout was pinned by two hard-coded node ids, not a rule

FR_RECORDS_LIST lists each reader and its timeout; test_records_budget.py's check_timeouts fails a reader whose recorded duration x4 exceeds the job's --timeout without a covering timeout below the job limit; five rule tests (43cff7fca, 6b0b3a401).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: the audit did getcwd+realpath on every open of every unmarked test; cost unmeasured

Fast path on the path text before any getcwd/realpath (about 40 us -> under 1 us per non-record open); the symlink-name limit stated and pinned by test_a_record_reached_by_a_path_naming_neither_tree_is_not_seen; the budget's omission of collection time stated (43cff7fca, 27b8f8524).

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: reused_run dropped this_run by id, so a re-run of a red run (or a cancelled re-run) could reuse an older green one

classify reads GITHUB_RUN_ATTEMPT and never reuses above 1; a cancelled or skipped candidate with run_attempt above 1 blocks reuse; R23, docs and shape updated; test_a_re_run_attempt_never_reuses, test_the_first_attempt_still_reuses, test_a_cancelled_re_run_blocks_reuse (12feb8848, d3d9f5fbf, 27b8f8524).

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-01T10:17:09+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: the narrowed lane dropped subprocess readers of the records trees the audit cannot see

Marked reads_records: test_tripwire_acceptance_report_sync.py, test_tripwire_isolation_marker.py::test_marker_never_tracked, test_tripwire_worktrees_dir.py::test_worktree_dirs_never_tracked (and test_models_hermes_first_run.py for stat); the grep's rejections are listed in the lens review entry; budget still green at 53 tests / 136 s (6aebf8ac8).

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-01T10:17:09+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: ci-ok's lane comes from the PR's own ci_lane.py and ci.yml, so any PR whose code runs can print lane=reused or light

Out of scope: the light lane was equally forgeable before this change; the gate's trust rests on push access and fork-approval settings. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-01T10:21:03+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1876 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1876] · resolves l-security-r3: ci-ok's lane comes from the PR's own ci_lane.py and ci.yml, so any PR whose code runs can print lane=reused or light

Filed at deliver as https://github.com/derio-net/super-fr/issues/1876.

<!-- fr:journal kind=discovery scope=plan id=audit-cost-ci created=2026-12-01T10:42:57+00:00 -->
### audit-cost-ci · discovery · The audit's cost in CI: the PR's 7 shards took 2,516 s, against 2,452 s for the newest fr-queue full run (+2.6%) and 2,385 s for the mean of three (+5.5%)

Design E asked for the full lane's shard durations with and without the records audit. CI run 46627858608 (this PR, 168c223a7): 7 shards, 2,516 s total, slowest 405 s. fr-queue full runs on main's side: 46608962838 2,452 s (max 402), 46550965865 2,320 s (max 384), 46540496737 2,382 s (max 411). The baseline is not controlled: those runs test older code (main gained tests over the 469 commits merged in here), and runner speed varies x0.72-1.40 between runs (AGENTS.md, gh#1428). Against the closest code, +2.6%; the per-open microbenchmark after the fast path (l-tests-r5) shows under 1 us added to a non-record open. Not filed as a finding: the difference is inside runner variance.

<!-- fr:journal kind=discovery scope=plan id=audit-caught-a-cached-reader created=2026-12-01T10:43:00+00:00 -->
### audit-caught-a-cached-reader · discovery · CI's first full run caught an unmarked cached reader the local runs missed: test_dispatch_lint_corpus's lru_cache

Run 46625431277 failed shard 3 at teardown of test_dispatch_lint_corpus.py::test_the_corpus_was_actually_read, which read docs/superpowers/plans through the module's lru_cache first in that worker. That is R20's stated cache limit working as intended: the whole module is now marked (168c223a7), and a scan found no other partially marked module with a shared in-process cache or scoped fixture that reads records.
