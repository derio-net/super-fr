<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-fix-suite-freshness-false-positives

<!-- fr:journal kind=repro scope=debug id=dd71706b6be7 created=2026-12-10T19:57:33+00:00 -->
### dd71706b6be7 · repro · Ignored cache churn and old-root artifacts read as code changes after a suite log

Fixtures in tests/unit/test_run_suite_reuse.py. (1) .codegraph/ tracks only a pattern .gitignore (*.db, *.db-wal, *.db-shm); after the log, creating and removing WAL/SHM moves the directory's mtime, and newest_code_mtime counts every directory holding a tracked code path, so the log reads stale. (2) is_code_path('docs/superpowers/runs/example.yaml') is True on rc3 (prefixes are docs/fr/ and docs/acceptance/ only), so an old-root artifact or a byte-identical root rename moves code_tree and newest_code_mtime.

<!-- fr:journal kind=root-cause scope=debug id=fb2098138fba created=2026-12-10T19:57:36+00:00 -->
### fb2098138fba · root-cause · Directory mtime is attributed to code even when only ignored entries changed; FR_ARTIFACT_PREFIXES lost the old root at the R47 rename

(1) newest_code_mtime stats each tracked file's parent directory, whose mtime records any create/unlink/rename in it, ignored entries included; nothing attributes the event. (2) FR_ARTIFACT_PREFIXES derives from KIND_DIRS['superpowers'], which moved to docs/fr at quiet-cutover R47; OLD_ARTIFACT_ROOT (docs/superpowers) stayed fr's (OWNED_TREES) but fell out of the code-tree exclusion.
