<!-- fr:journal-schema=5 -->
# Journal: 2026-12-10-fix-suite-freshness-false-positives

<!-- fr:journal kind=repro scope=debug id=dd71706b6be7 created=2026-12-10T19:57:33+00:00 -->
### dd71706b6be7 · repro · Ignored cache churn and old-root artifacts read as code changes after a suite log

Fixtures in tests/unit/test_run_suite_reuse.py. (1) .codegraph/ tracks only a pattern .gitignore (*.db, *.db-wal, *.db-shm); after the log, creating and removing WAL/SHM moves the directory's mtime, and newest_code_mtime counts every directory holding a tracked code path, so the log reads stale. (2) is_code_path('docs/superpowers/runs/example.yaml') is True on rc3 (prefixes are docs/fr/ and docs/acceptance/ only), so an old-root artifact or a byte-identical root rename moves code_tree and newest_code_mtime.
