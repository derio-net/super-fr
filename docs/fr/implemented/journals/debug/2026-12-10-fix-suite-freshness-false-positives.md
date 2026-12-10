<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-fix-suite-freshness-false-positives

<!-- fr:journal kind=repro scope=debug id=dd71706b6be7 created=2026-12-10T19:57:33+00:00 -->
### dd71706b6be7 · repro · Ignored cache churn and old-root artifacts read as code changes after a suite log

Fixtures in tests/unit/test_run_suite_reuse.py. (1) .codegraph/ tracks only a pattern .gitignore (*.db, *.db-wal, *.db-shm); after the log, creating and removing WAL/SHM moves the directory's mtime, and newest_code_mtime counts every directory holding a tracked code path, so the log reads stale. (2) is_code_path('docs/superpowers/runs/example.yaml') is True on rc3 (prefixes are docs/fr/ and docs/acceptance/ only), so an old-root artifact or a byte-identical root rename moves code_tree and newest_code_mtime.

<!-- fr:journal kind=root-cause scope=debug id=fb2098138fba created=2026-12-10T19:57:36+00:00 -->
### fb2098138fba · root-cause · Directory mtime is attributed to code even when only ignored entries changed; FR_ARTIFACT_PREFIXES lost the old root at the R47 rename

(1) newest_code_mtime stats each tracked file's parent directory, whose mtime records any create/unlink/rename in it, ignored entries included; nothing attributes the event. (2) FR_ARTIFACT_PREFIXES derives from KIND_DIRS['superpowers'], which moved to docs/fr at quiet-cutover R47; OLD_ARTIFACT_ROOT (docs/superpowers) stayed fr's (OWNED_TREES) but fell out of the code-tree exclusion.

<!-- fr:journal kind=finding scope=debug id=fix-freshness created=2026-12-10T20:01:43+00:00 state=fixed -->
### fix-freshness · finding [fixed] · Freshness attributes ambiguous directory mtimes to entries; old root is an artifact prefix again

code_tree.py: _dirs_holding_ignored, ctime for entries of such dirs, _deleted_code_paths widened (vs HEAD and base..HEAD history); FR_ARTIFACT_PREFIXES += OLD_ARTIFACT_ROOT/ (ci_lane mirrored). Pinned by tests/unit/test_run_suite_reuse.py: test_ignored_cache_churn_after_the_log_is_not_a_code_change, test_deliver_accepts_a_log_after_ignored_cache_churn_and_refuses_a_real_edit, test_the_old_artifact_root_is_not_code, test_a_byte_identical_artifact_root_rename_keeps_the_code_tree, plus rename/backdate/untracked/deletion/edit/no-base guards.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-10T20:04:17+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · New untracked subdirectory (or deleted untracked file) under a dir holding ignored entries is invisible on the deliver path

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-10T20:04:21+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Adding OLD_ARTIFACT_ROOT to FR_ARTIFACT_PREFIXES makes _quiet_product_artifacts newly refuse old-root files under quiet/stealth

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-10T20:04:24+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · _deleted_code_paths uses git log without -m, so deletions made inside merge commits are not named

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-10T20:04:28+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Tests rely on a 10 ms real-clock margin and omit a nested-untracked-dir case; ctime-only bumps are an untested false-positive source

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-10T20:04:31+00:00 state=open review_scope=out -->
### d-r5 · finding [open] (reviewer: out of scope) · A branch-committed deletion before the suite still counts its parent dir mtime, so cache churn there still gives the original false positive

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-10T20:08:29+00:00 -->
### review-1 · review · Independent review of the suite-freshness fix (846c7b9c4): five findings, d-r1..d-r5

One reviewer (feature-dev:code-reviewer), read-only, briefed with the diff, the callers and the hard requirements, not the author's reasoning. Confirmed: ci_lane hash parity, ls-files/log -z parsing, rename-in via ctime, deletions vs base/HEAD/branch, no-base strictness. Raised d-r1..d-r4 in scope, d-r5 out of scope.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-10T20:08:29+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: New untracked subdirectory (or deleted untracked file) under a dir holding ignored entries is invisible on the deliver path

98ce0616d: every untracked, not-ignored code file counts by max(mtime, ctime) once any directory is ambiguous. Test test_a_new_untracked_subdirectory_below_a_directory_holding_ignored_files_is_seen failed before, passes after. An untracked file deleted after the log leaves nothing to stat; it was never part of the delivered tree, and it is stated in the docstring as a limit.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-10T20:08:29+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Adding OLD_ARTIFACT_ROOT to FR_ARTIFACT_PREFIXES makes _quiet_product_artifacts newly refuse old-root files under quiet/stealth

98ce0616d: _quiet_product_artifacts uses ARTIFACT_TREES (the live trees), unchanged from before; test_the_quiet_commit_seam_still_commits_an_old_root_file pins it.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-10T20:08:29+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: _deleted_code_paths uses git log without -m, so deletions made inside merge commits are not named

98ce0616d: git log --first-parent -m. test_a_deletion_a_merge_made_in_a_directory_holding_ignored_files_is_seen fails with neither flag and passes with them.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-10T20:08:29+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Tests rely on a 10 ms real-clock margin and omit a nested-untracked-dir case; ctime-only bumps are an untested false-positive source

98ce0616d: _after_log waits past the next whole second (coarse-timestamp filesystems); nested-untracked and merge-deletion cases added; ctime-only bumps (chmod, xattr) stated as a limit in the docstring: they err toward refusal, never toward a stale log passing.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-10T20:08:29+00:00 state=open resolves=d-r5 out_of_scope=true -->
### d-r5-resolved · finding [out-of-scope] · resolves d-r5: A branch-committed deletion before the suite still counts its parent dir mtime, so cache churn there still gives the original false positive

True and narrow: a directory a code path was deleted from counts by its mtime even when it also holds ignored entries, because the deletion's own time is unknown. This errs toward refusal (the pre-existing behaviour for base deletions), never lets a stale log pass, and is not the reported case. Filed as a follow-up.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved-2 created=2026-12-10T20:08:46+00:00 state=open resolves=d-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1980 -->
### d-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1980] · resolves d-r5: A branch-committed deletion before the suite still counts its parent dir mtime, so cache churn there still gives the original false positive

Filed at deliver as https://github.com/derio-net/super-fr/issues/1980.

<!-- fr:journal kind=decision scope=debug id=3c56259ba2cb created=2026-12-10T20:29:01+00:00 decided_by=operator -->
### 3c56259ba2cb · decision · Fold the main-red installer test fix into this PR

CI on #1979 and on main (since 207744f02) fails test_install_opencode_agents::...no_temp_file_survives_any[success] with a leftover node-compile-cache. Asked the operator: separate PR, fold in, or relax settle-ci. The operator chose to fold a separate commit into #1979.

<!-- fr:journal kind=root-cause scope=debug id=d4932ade0203 created=2026-12-10T20:29:03+00:00 -->
### d4932ade0203 · root-cause · The install temp-file test reached the CI runner's real npm

The sandbox PATH keeps /usr/local/bin; with no devcontainer stub, install.sh step 11 runs npm install -g on the runner, whose newer npm leaves Node's node-compile-cache in TMPDIR. Reproduced locally with an npm stub that does the same.

<!-- fr:journal kind=finding scope=debug id=install-npm-leak created=2026-12-10T20:29:06+00:00 state=fixed -->
### install-npm-leak · finding [fixed] · Install temp-file test stubs devcontainer so step 11 never runs npm

tests/integration/test_install_opencode_agents.py: an npm stub (creates TMPDIR/node-compile-cache) reproduces CI's failure on any host; a devcontainer stub keeps step 11 off npm. Test-only.
