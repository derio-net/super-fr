<!-- fr:journal-schema=6 -->
# Journal: 2026-12-placement-git-context--placement-git-context

<!-- fr:journal kind=repro scope=debug id=hook-and-index created=2026-12-19T16:51:40+00:00 -->
### hook-and-index · repro · Hook and foreign status failures in local Git repositories

At 6eb4f0e2df run uv run pytest --fr-ended --no-cov tests/unit/test_placement_git_context.py. Five failures, one pass. A genuine linked pre-commit hook failed acceptance with a pathspec error under GIT_DIR and a ValueError with GIT_WORK_TREE; index alone passed. Root discovery selected another clone. Move listed staged and dirty siblings correctly but refreshed index bytes and mtimes, and a corrupt sibling index passed as clean.

<!-- fr:journal kind=hypothesis scope=debug id=checkout-selection created=2026-12-19T16:52:41+00:00 -->
### checkout-selection · hypothesis · Git environment outranks cwd and -C; porcelain refresh is independent of staging

Compare the same explicit Git calls with inherited repository selectors removed only in their child environments. Disable optional index writes on probes, preserve explicit plumbing and check the status exit rather than reading stdout alone.

<!-- fr:journal kind=root-cause scope=debug id=git-context created=2026-12-19T16:55:54+00:00 -->
### git-context · root-cause · Inherited selectors override checkout discovery; status refresh is an optional write

Git used the caller’s repository, work tree, object store or index instead of the directory passed to it. This mixed the linked product with quiet fr and fr-config. The move probe separately allowed a stat-cache write and ignored nonzero status, interpreting empty stdout as clean. The index-only control rules out staging as the cause of the path failures.

<!-- fr:journal kind=finding scope=debug id=checkout-fix created=2026-12-19T16:59:03+00:00 state=fixed -->
### checkout-fix · finding [fixed] · Isolate Git child environments and fail closed on unreadable workspace status

4024b5edcc applies repository selection per Git child, then explicit private indexes and object overrides. Optional cache refresh is disabled, not mandatory locks. Real synthetic hooks now match shell output; caller staging and sibling bytes and mtimes survive. A locked add fails and an unlocked add succeeds. Ruff and 40 tests passed across test_placement_git_context, test_placement_move_dirty_clones, test_git and test_container_git_ownership with --fr-ended.

<!-- fr:journal kind=review scope=debug id=debug-review created=2026-12-19T17:17:16+00:00 -->
### debug-review · review · GitContextRecheck validated the original four findings and raised two more

GitContextReview identified d-r1 through d-r4. Its unfenced return was refused, so the replacement native reviewer independently checked those findings and the corrections at b265fa9bc6, then identified d-r5 and d-r6. The latter fixes and raw path regression tests are in e462f624dc.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · Archive staging and rollback still used the hook checkout

An archive dry run could move the caller's journal instead of the scratch copy.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Isolation exec discarded operator Git selectors

An explicit private index was lost and git add could stage the real workspace instead.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · Acceptance fetch and HEAD reads still followed the hook

Product evidence could come from a different checkout even after root selection succeeded.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Regression setup could write through an inherited index

The fixture made commits before establishing its own synthetic Git environment.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Acceptance metadata selected the hook's origin, legacy matrix and report stamp

A synthetic target with its own remote, retired matrix and different HEAD reproduced all three incorrect reads.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-19T17:17:16+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · Marker validation could corroborate the wrong checkout

The calling hook's Git directories could make a primary checkout look like a linked worktree.

<!-- fr:journal kind=finding scope=debug id=raw-paths created=2026-12-19T17:17:16+00:00 state=fixed -->
### raw-paths · finding [fixed] · Preserve path bytes from NUL-delimited Git output

Independent review found a non-UTF-8 index entry could break the new tracked-file check. Synthetic index-only names with invalid UTF-8 and carriage returns failed before e462f624dc. Config and main-worktree probes now read bytes and decode paths with os.fsdecode; the test also checks the index remains unchanged.

<!-- fr:journal kind=finding scope=debug id=foreign-replay created=2026-12-19T17:17:16+00:00 state=fixed -->
### foreign-replay · finding [fixed] · Independent review found additional foreign read and runner gaps

Independent synthetic replay exposed archive fetch and plan reads, absolute Git commands, status failures, hidden untracked paths, nested worktrees and diff index refresh. Eleven additional regressions failed before the corrections. Worktree diffs now disable automatic refresh, tracked-file selection uses non-refreshing status, and unreadable probes refuse. The final focused run passed 107 tests with --fr-ended; Ruff and docs checks passed.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: Archive staging and rollback still used the hook checkout

Archive mutations including git mv, follow-ups and rollback select their own checkout. A real linked commit --only hook previews the archive, commits only the chosen file and leaves the other change staged.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Isolation exec discarded operator Git selectors

The runner respects explicit environments and host and external exec preserve the operator's environment. Synthetic private-index, passthrough and absolute Git add tests pass.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: Acceptance fetch and HEAD reads still followed the hook

The acceptance fetch and both HEAD readers use the requested product. A local second origin with different committed contents verifies FETCH_HEAD, blob identity, pipeline text and plan evidence.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Regression setup could write through an inherited index

The autouse sandbox removes ambient Git selectors before repository setup and permits file transport only. Individual tests inject synthetic selectors after setup.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Acceptance metadata selected the hook's origin, legacy matrix and report stamp

Origin fallback, added-since legacy reads and report stamps use the target checkout. Three synthetic foreign metadata cases passed.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-19T17:17:16+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: Marker validation could corroborate the wrong checkout

The marker probe checks only the requested checkout's Git directories. Tests cover a primary target from a linked caller and the reverse.
