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
