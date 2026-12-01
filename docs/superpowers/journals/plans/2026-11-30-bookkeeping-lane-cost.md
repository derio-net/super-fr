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
