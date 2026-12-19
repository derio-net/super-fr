<!-- fr:journal-schema=6 -->
# Journal: 2026-12-migrate-artifact-outcome--migrate-artifact-outcome

<!-- fr:journal kind=repro scope=debug id=d194c18aeb57 created=2026-12-19T17:20:58+00:00 -->
### d194c18aeb57 · repro · A quiet migration claims an uncommitted journal was pushed (#2115)

In a quiet feature workspace with a carried schema-5 debug journal, run fr validate artifacts, then fr migrate artifacts --yes. The report calls the journal published configuration and prints git add -- without paths; the stamp edit remains in the placement worktree.

<!-- fr:journal kind=hypothesis scope=debug id=8732d65612fb created=2026-12-19T17:22:12+00:00 -->
### 8732d65612fb · hypothesis · The CLI inferred publication from a path outside the product

The migration report also includes local placement writes and both sides of relocations. Check successful configuration moves against the writer contract, separate unchanged and frozen files, and exercise the printed commands against synthetic Git checkouts.
