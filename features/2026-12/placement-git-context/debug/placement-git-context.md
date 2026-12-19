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
