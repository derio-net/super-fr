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

<!-- fr:journal kind=finding scope=debug id=fixed-2177 created=2026-12-24T21:43:13+00:00 state=fixed -->
### fixed-2177 · finding [fixed] · #2177: one check reads the placement branch once

paths.one_reading holds the first layout a reader is given for the whole check; is_stale, plan_migrations, inspection_failures and run_migrations open one. Pinned by tests/unit/test_gate_reads_the_branch_once.py (3 of its 5 tests failed before). The installer tests also run in the fake home, not in the checkout under test, and show the installer's output when the bindings were not applied.

<!-- fr:journal kind=finding scope=debug id=fixed-clone created=2026-12-24T21:43:13+00:00 state=fixed -->
### fixed-clone · finding [fixed] · Clone race: git's automatic maintenance is off in the suite's sandbox git config

Pinned by test_no_git_of_a_test_starts_maintenance_in_the_background, which saw 9 maintenance lines in a trace before.

<!-- fr:journal kind=finding scope=debug id=fixed-1980 created=2026-12-24T21:43:13+00:00 state=fixed -->
### fixed-1980 · finding [fixed] · #1980: a committed deletion counts by when HEAD left the file in this checkout

From HEAD's own reflog, not the commit's date, so a fast-forward that brings an old deletion in after the log is still seen. No reflog: the directory's mtime, as before. Limit, stated in the docstring: a GIT_COMMITTER_DATE set back when the deletion was committed sets that time back too.

<!-- fr:journal kind=finding scope=debug id=fixed-2210 created=2026-12-24T21:43:13+00:00 state=fixed -->
### fixed-2210 · finding [fixed] · #2210: code_tree hashes the listing as a stream and refuses one over 256 MiB

The hash is unchanged. 10^5 paths traced 26 MB before; the test holds the peak under 1 MB.

<!-- fr:journal kind=finding scope=debug id=fixed-rest created=2026-12-24T21:43:13+00:00 state=fixed -->
### fixed-rest · finding [fixed] · #1824 #1903 #1904 #1579 #2173 #2031 and inherited colour settings

#1824: both workflows skip a draft without ci:run and run on ready_for_review. #1903: the scenario waits for the sweep's process (never observed failing, so no failing test). #1904: with a PATH that holds no bash, 61 of 93 tests failed before and none does now. #1579: the template advance carries a Result's fields. #2173: an install and an upgrade over a stale runtime cache are compared with the source for both plugins; the installer already did this right, so the test is a guard. #2031: .test_durations merged from the shards of the green v11.5.0 queue run 51658602655. Found on the way: an exported NO_COLOR failed 78 tests; conftest drops it.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-24T22:38:53+00:00 -->
### review-1 · review · Independent review in four passes: eleven findings, ten in scope and fixed, one out

SteadinessReview read e28aeaaeb8..aecc63e15e and raised d-r1 to d-r7. SteadinessReview2 read the rework and raised d-r8 to d-r10. SteadinessReview3 read the whole change at e63c064e63 and raised d-r11. SteadinessReview4 read the final head 20ad04e27e, confirmed d-r1 to d-r9 and d-r11 fixed, and raised nothing new.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · _left_head_by calls a suite log fresh when a file whose deletion was committed was restored for the suite and dropped again (revert -n + reset --hard, checkout + rm -f, stash); the old code said stale

_left_head_by calls a suite log fresh when a file whose deletion was committed was restored for the suite and dropped again (revert -n + reset --hard, checkout + rm -f, stash); the old code said stale

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · _left_head_by asks cat-file for every reflog commit times every deleted path, so many deletions with a long reflog hit the 30 s timeout and valid suite evidence is refused

_left_head_by asks cat-file for every reflog commit times every deleted path, so many deletions with a long reflog hit the 30 s timeout and valid suite evidence is refused

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · wait_for_gc uses ps without -ww under COLUMNS=200, so on Linux a longer temp path is truncated and the wait returns at once

wait_for_gc uses ps without -ww under COLUMNS=200, so on Linux a longer temp path is truncated and the wait returns at once

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · _left_head_by trusts a HEAD reflog whose newest entry is not HEAD (branch moved by update-ref from another worktree) and misses a later deletion

_left_head_by trusts a HEAD reflog whose newest entry is not HEAD (branch moved by update-ref from another worktree) and misses a later deletion

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · acceptance-report.yml's comment omits that fr pr request-ci and fr pr create add the label after the event and re-run only ci.yml, so the acceptance gate stays skipped on that head

acceptance-report.yml's comment omits that fr pr request-ci and fr pr create add the label after the event and re-run only ci.yml, so the acceptance gate stays skipped on that head

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · paths.one_reading duplicates the name and ContextVar name of clean_index.one_reading, which memoises something else

paths.one_reading duplicates the name and ContextVar name of clean_index.one_reading, which memoises something else

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · code_tree reports any signal death of git ls-tree as a timeout

code_tree reports any signal death of git ls-tree as a timeout

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · the d-r1 regression test writes its log in the same whole second as the deletion commit, so all four cases pass on the reflog code that had d-r1; it must wait past that second before writing the log

the d-r1 regression test writes its log in the same whole second as the deletion commit, so all four cases pass on the reflog code that had d-r1; it must wait past that second before writing the log

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · .docs-reviews/fix-batch-suite-steadiness.yaml still says a committed deletion counts by when HEAD left the file, the reflog rule this commit removed

.docs-reviews/fix-batch-suite-steadiness.yaml still says a committed deletion counts by when HEAD left the file, the reflog rule this commit removed

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-24T22:38:53+00:00 state=open review_scope=out -->
### d-r10 · finding [open] (reviewer: out of scope) · in a directory holding ignored files, newest_code_mtime misses a branch-added file dropped by reset --hard HEAD~ or amend, a staged-only file removed, an assume-unchanged file removed and a sparse-checkout exclusion after the log, and the stated limits do not name them

in a directory holding ignored files, newest_code_mtime misses a branch-added file dropped by reset --hard HEAD~ or amend, a staged-only file removed, an assume-unchanged file removed and a sparse-checkout exclusion after the log, and the stated limits do not name them

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-24T22:38:53+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · .claude/rules/acceptance-matrix.md:180 and its .opencode mirror still say acceptance-report.yml gates every PR, but the new if: skips a draft without ci:run

.claude/rules/acceptance-matrix.md:180 and its .opencode mirror still say acceptance-report.yml gates every PR, but the new if: skips a draft without ci:run

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: _left_head_by calls a suite log fresh when a file whose deletion was committed was restored for the suite and dropped again (revert -n + reset --hard, checkout + rm -f, stash); the old code said stale

The reflog is gone. A deleted path the index lacks counts by the earlier of its directory's mtime and the index's last write. Pinned by test_a_deleted_file_restored_for_the_suite_and_dropped_after_it_is_seen (4 cases, all failing on the reflog code). The `git rm --cached` case is an untracked file's deletion and is now named in the stated limits.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: _left_head_by asks cat-file for every reflog commit times every deleted path, so many deletions with a long reflog hit the 30 s timeout and valid suite evidence is refused

No per-move lookup is left: one stat of the index.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: wait_for_gc uses ps without -ww under COLUMNS=200, so on Linux a longer temp path is truncated and the wait returns at once

`ps -A -ww -o args=`.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: _left_head_by trusts a HEAD reflog whose newest entry is not HEAD (branch moved by update-ref from another worktree) and misses a later deletion

The reflog is no longer read.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: acceptance-report.yml's comment omits that fr pr request-ci and fr pr create add the label after the event and re-run only ci.yml, so the acceptance gate stays skipped on that head

The comment names the label-only path and says ci.yml alone is re-run.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: paths.one_reading duplicates the name and ContextVar name of clean_index.one_reading, which memoises something else

Renamed one_reader_layout / fr_one_reader_layout.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: code_tree reports any signal death of git ls-tree as a timeout

The timer sets a flag; any other signal is named. Pinned by test_code_tree_names_the_signal_that_ended_git.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: the d-r1 regression test writes its log in the same whole second as the deletion commit, so all four cases pass on the reflog code that had d-r1; it must wait past that second before writing the log

The case waits past the index's own second before the log is written; the four cases then fail on aecc63e15e's code_tree.py.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: .docs-reviews/fix-batch-suite-steadiness.yaml still says a committed deletion counts by when HEAD left the file, the reflog rule this commit removed

The stamp names the index rule.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-24T22:38:53+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: .claude/rules/acceptance-matrix.md:180 and its .opencode mirror still say acceptance-report.yml gates every PR, but the new if: skips a draft without ci:run

Both files and docs/explainers/fr-acceptance.md now say a draft is gated only once it carries ci:run.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-24T22:38:53+00:00 state=open resolves=d-r10 out_of_scope=true -->
### d-r10-resolved · finding [out-of-scope] · resolves d-r10: in a directory holding ignored files, newest_code_mtime misses a branch-added file dropped by reset --hard HEAD~ or amend, a staged-only file removed, an assume-unchanged file removed and a sparse-checkout exclusion after the log, and the stated limits do not name them

Not caused by this change: the reviewer saw the same answers on main. These paths are in neither the base, HEAD nor the branch's first-parent history, so nothing names them. To be filed.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved-2 created=2026-12-24T22:39:59+00:00 state=open resolves=d-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2229 -->
### d-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2229] · resolves d-r10: in a directory holding ignored files, newest_code_mtime misses a branch-added file dropped by reset --hard HEAD~ or amend, a staged-only file removed, an assume-unchanged file removed and a sparse-checkout exclusion after the log, and the stated limits do not name them

Filed at deliver as https://github.com/derio-net/super-fr/issues/2229.

<!-- fr:journal kind=discovery scope=debug id=fragment-placement created=2026-12-24T23:02:32+00:00 -->
### fragment-placement · discovery · The change fragment was in the product tree; under quiet it belongs on the fr branch

CI run 51680061579 failed on it twice (change-fragment, and test_repo_invariants in shard 3); every other shard passed. Moved with `fr change add`; 30c1054bce removes the product copy and nothing else.

<!-- fr:journal kind=review scope=debug id=review-2 created=2026-12-24T23:06:15+00:00 -->
### review-2 · review · Review of the final head 30c1054bce: no new finding

SteadinessReview6 read the whole change at this head and found nothing new; SteadinessReview5, dispatched moments before the step opened, confirmed that 30c1054bce only removes the product copy of the change fragment, that the fragment on origin/fr is valid and true, and read the whole change once more. d-r1 to d-r11 stand as recorded under review-1.

<!-- fr:journal kind=discovery scope=debug id=base-moved created=2026-12-24T23:20:15+00:00 -->
### base-moved · discovery · main moved to v11.5.1 while CI ran; merged it without a conflict

CI run 51682874615 was green on 30c1054bce, but against the older base. deliver proves the current one.

<!-- fr:journal kind=review scope=debug id=review-3 created=2026-12-24T23:26:12+00:00 -->
### review-3 · review · Review of the merged head 2064fe94c8: no new finding

SteadinessReview7 confirmed that the merge of main (v11.5.1) lost and added nothing, that no file changed on both sides, and that nothing main brought depends on what this branch changes. It ran 19 affected test files from both sides.
