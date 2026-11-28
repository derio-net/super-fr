<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-gitea-ci

<!-- fr:journal kind=discovery scope=plan id=p1-trigger-reexport created=2026-11-28T23:56:13+00:00 phase=1 -->
### p1-trigger-reexport · discovery · trigger re-exports need explicit aliases (phase 1)

ruff --fix drops an unused re-export from fr.artifacts.trigger and mypy then rejects in_ci imports from it; the `X as X` form keeps both quiet.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the template edit was a pure deletion; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

a one-regex widening; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the move itself was the cleanup; trigger keeps thin aliases

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-28T23:56:13+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a message and docs edit; nothing to clean
