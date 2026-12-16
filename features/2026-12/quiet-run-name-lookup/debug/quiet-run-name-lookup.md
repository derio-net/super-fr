<!-- fr:journal-schema=5 -->
# Journal: 2026-12-quiet-run-name-lookup--quiet-run-name-lookup

<!-- fr:journal kind=repro scope=debug id=repro-2046 created=2026-12-16T07:48:45+00:00 -->
### repro-2046 · repro · find_run and the preserve listing take a cursor's run: unchecked (#2046)

On a branch converted from the old layout (convert.build), feature x's cursor carries run: <y's id>. find_run(repo, <x's id>) returned a RunState that called itself y's run; preserve._runs_in listed it as run <y's id>; under repo, branch_runs listed b.yaml carrying run: a as run a. Pinned by tests/unit/test_run_name_checked.py (four tests failed before the fix).
