<!-- fr:journal-schema=6 -->
# Journal: 2026-12-migrate-artifact-outcome--migrate-artifact-outcome

<!-- fr:journal kind=repro scope=debug id=d194c18aeb57 created=2026-12-19T17:20:58+00:00 -->
### d194c18aeb57 · repro · A quiet migration claims an uncommitted journal was pushed (#2115)

In a quiet feature workspace with a carried schema-5 debug journal, run fr validate artifacts, then fr migrate artifacts --yes. The report calls the journal published configuration and prints git add -- without paths; the stamp edit remains in the placement worktree.

<!-- fr:journal kind=hypothesis scope=debug id=8732d65612fb created=2026-12-19T17:22:12+00:00 -->
### 8732d65612fb · hypothesis · The CLI inferred publication from a path outside the product

The migration report also includes local placement writes and both sides of relocations. Check successful configuration moves against the writer contract, separate unchanged and frozen files, and exercise the printed commands against synthetic Git checkouts.

<!-- fr:journal kind=root-cause scope=debug id=9c6c3ce87754 created=2026-12-19T17:22:40+00:00 -->
### 9c6c3ce87754 · root-cause · Commit advice discarded the migration outcome and validation omitted the owner

The CLI split changed_paths only by product containment. This lost the successful move to the configuration branch versus an ordinary stamp in the placement checkout, included kept sources, and always printed a product commit. Validation walks all live features, but its generic repair command only migrates the calling workspace’s unmerged feature.

<!-- fr:journal kind=finding scope=debug id=migration-advice created=2026-12-19T17:30:12+00:00 state=fixed -->
### migration-advice · finding [fixed] · Separate local edits from published configuration and identify the owning workspace

Use successful cross-space actions to identify publication. Intersect the other migration paths with each checkout’s Git changes and scope both commands to those literal paths. Validation names the owning branch for a carried stamp and avoids advising a frozen rewrite. Tests execute the commands in local quiet, stealth and product repositories, preserve unrelated staged work, and cover mixed, published-only and repeated runs. The first frozen assertion used a current plan stamp with stale contents; the corrected test uses a schema-5 journal and checks unchanged bytes. The six targeted files passed; Ruff, mypy and docs check passed.
