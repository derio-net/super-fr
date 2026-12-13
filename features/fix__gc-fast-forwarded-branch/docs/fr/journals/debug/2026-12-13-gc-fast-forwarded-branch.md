<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-gc-fast-forwarded-branch

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-13T07:44:06+00:00 -->
### repro · repro · gc reads an empty branch fast-forwarded to main as merged by content

A workspace cut at an older main, with no commits, moved to origin/main by merge --ff-only, reset --hard or rebase, is reaped. tests/unit/test_isolation_gc_fast_forward.py does each on a real repository; with the new check taken out, the three moves and the branch moved on after its own work landed fail.
