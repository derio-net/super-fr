<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-suite-steadiness--suite-steadiness

<!-- fr:journal kind=repro scope=debug id=r-2177 created=2026-12-24T20:59:24+00:00 -->
### r-2177 · repro · #2177: the migration gate refuses when origin/fr moves mid-command

In a fresh clone with every ref still, fr models apply exits 0. With origin/fr moved between the gate's two reads (own_feature, then iter_paths_of), is_stale is True for the same two tips that each read False when still. Under a loop moving the ref, 13 of 20 applies exited 2 with 'must be migrated'.

<!-- fr:journal kind=ruled-out scope=debug id=h-2177-tip created=2026-12-24T21:00:07+00:00 -->
### h-2177-tip · ruled-out · #2177: the content of one origin/fr or origin/fr-config tip

The two failing release commits pass with every candidate tip of both branches around the failure times.

<!-- fr:journal kind=ruled-out scope=debug id=h-2177-repack created=2026-12-24T21:00:22+00:00 -->
### h-2177-repack · ruled-out · #2177: git repack or pack-refs in the checkout

With ref values constant, 7 runs under repack and 5 under pack-refs passed. Few runs: this does not exclude a rare race.

<!-- fr:journal kind=root-cause scope=debug id=rc-2177 created=2026-12-24T21:00:46+00:00 -->
### rc-2177 · root-cause · #2177: the gate reads the live origin/fr twice and treats a path outside the first copy as repository configuration

own_feature and iter_paths_of each materialise origin/fr. When a fetch moves the ref between them, the second copy is another directory, owned() answers True for its paths, and another feature's old journal makes the tree stale. The installer test ran in the shared checkout, so it met this. INFERENCE for CI: both failures fell while fr was being pushed (tip 17:18:52Z on 2026-12-22, tips every 30 s around 22:59Z on 2026-12-23), but the CI logs do not hold the installer output, and what fetched in the CI checkout was not identified.

<!-- fr:journal kind=root-cause scope=debug id=rc-clone created=2026-12-24T21:00:59+00:00 -->
### rc-clone · root-cause · Clone race: background git maintenance rewrites a test origin while it is cloned

CI run 51193593234 attempt 1: 'fatal: hardlink different from source at .../objects/info/packs' in test_straggler. Same cause as CI 49976100485, which was fixed for one scenario only.

<!-- fr:journal kind=root-cause scope=debug id=rc-1980 created=2026-12-24T21:01:11+00:00 -->
### rc-1980 · root-cause · #1980: a committed deletion counts its parent directory's mtime even where that mtime is ambiguous

Reproduced: a file deleted by a branch commit, then the log, then an ignored *.db written beside it: newest_code_mtime names src/ as newer than the log.

<!-- fr:journal kind=root-cause scope=debug id=rc-2210 created=2026-12-24T21:01:23+00:00 -->
### rc-2210 · root-cause · #2210: code_tree captures the whole ls-tree output before hashing it

_out keeps all of git's stdout in memory, then splits and joins it.

<!-- fr:journal kind=root-cause scope=debug id=rc-tests created=2026-12-24T21:01:35+00:00 -->
### rc-tests · root-cause · #1824 #1903 #1904 #1579 #2173 #2031: independent test and workflow gaps

acceptance-report.yml and pinned-clis.yml have no draft check (the fr-config half of #1824 is gone: that branch holds no workflow). The scenario never waits for the detached gc. Tests run bare bash on PATH=/usr/bin:/bin. _Advance lacks a CLI Result's other fields. No test compares the runtime cache's skills. .test_durations has 220 unpriced test files and 12 that are gone.

<!-- fr:journal kind=ruled-out scope=debug id=h-2177-worktree created=2026-12-24T21:02:41+00:00 -->
### h-2177-worktree · ruled-out · #2177: a race creating the shared fr worktree

fr models apply creates no worktree; 5 concurrent runs passed.

<!-- fr:journal kind=decision scope=debug id=d-scope created=2026-12-24T21:04:35+00:00 -->
### d-scope · decision · Fix all ten causes in this one PR; #2177 in the gate and in the tests; no pre-merge or post-landing step

The operator chose this in the session's one question round (answered about 20:53Z on 2026-12-24). It carries no answered_by: fr's check looks only after the journal's last entry, and the root causes were journaled between the answer and this record.
