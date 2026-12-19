<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-acceptance-reads--omp-acceptance-reads

<!-- fr:journal kind=repro scope=debug id=302231a64b83 created=2026-12-19T16:49:04+00:00 -->
### 302231a64b83 · repro · Acceptance preflight rewrites a clean base checkout under omp (#2121)

Start with committed, migratable artifacts in a base checkout. Run FR_HARNESS=omp CI=true FR_NON_INTERACTIVE=1 fr acceptance check. The reported checkout changed without a commit. Exercise check, status and report against synthetic git trees only.

<!-- fr:journal kind=root-cause scope=debug id=45a4e28ada29 created=2026-12-19T16:49:35+00:00 -->
### 45a4e28ada29 · root-cause · The migration trigger confuses the shell’s CI flag with a disposable checkout

The root callback passes the acceptance group, so even its three readers enter the automatic migration path. in_ci treats CI alone as authoritative even with FR_HARNESS=omp. classify then selects in-place migration before the opt-out, TTY and workspace checks. Clean tracked files pass the dirty-file veto.

<!-- fr:journal kind=finding scope=debug id=omp-acceptance-read-migration created=2026-12-19T16:55:12+00:00 state=fixed -->
### omp-acceptance-read-migration · finding [fixed] · Keep acceptance reads from migrating a persistent checkout

Regression tests start with a clean committed base, a stale plan and a failing row. The old trigger would rewrite the plan before the command ran. Check now reports the failing row, status lists it, and report writes only the requested output. The tests compare the worktree and HEAD, exercise obsolete inputs and argument errors, and distinguish writer refusals from hosted CI migration.
Click supplies the actual arguments to the gate. The three reads inspect acceptance data without applying migrations. A provider marker still selects CI; omp’s generic CI flag alone selects neither CI nor an interactive operator. The targeted checks passed (239 tests; 24 focused tests repeated after import sorting), as did Ruff and fr docs check.
