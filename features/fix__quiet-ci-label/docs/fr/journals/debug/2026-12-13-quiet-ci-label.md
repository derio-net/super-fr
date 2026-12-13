<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-quiet-ci-label

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-13T07:22:19+00:00 -->
### repro · repro · fr pr request-ci on a deferred draft in a quiet repo prints label: manual, rerun: none and nothing else

Run on a draft of this repo (placement quiet) without ci:run: no label is added, no run is re-run, no reason is printed. tests/unit/test_ci_request_quiet.py reproduces it on v9.2.5 (every test failed before the fix).
