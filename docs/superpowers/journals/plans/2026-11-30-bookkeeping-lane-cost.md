<!-- fr:journal-schema=4 -->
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
