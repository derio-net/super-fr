<!-- fr:journal-schema=6 -->
# Journal: 2026-12-migrate-artifact-outcome--migrate-artifact-outcome

<!-- fr:journal kind=repro scope=debug id=d194c18aeb57 created=2026-12-19T17:20:58+00:00 -->
### d194c18aeb57 · repro · A quiet migration claims an uncommitted journal was pushed (#2115)

In a quiet feature workspace with a carried schema-5 debug journal, run fr validate artifacts, then fr migrate artifacts --yes. The report calls the journal published configuration and prints git add -- without paths; the stamp edit remains in the placement worktree.
