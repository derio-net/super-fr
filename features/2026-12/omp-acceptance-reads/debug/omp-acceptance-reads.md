<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-acceptance-reads--omp-acceptance-reads

<!-- fr:journal kind=repro scope=debug id=302231a64b83 created=2026-12-19T16:49:04+00:00 -->
### 302231a64b83 · repro · Acceptance preflight rewrites a clean base checkout under omp (#2121)

Start with committed, migratable artifacts in a base checkout. Run FR_HARNESS=omp CI=true FR_NON_INTERACTIVE=1 fr acceptance check. The reported checkout changed without a commit. Exercise check, status and report against synthetic git trees only.
