<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-write-isolation--epic-write-isolation

<!-- fr:journal kind=decision scope=plan id=p1-published-epics-module created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-published-epics-module · decision · One question, 'which epics have an unpublished change here', serves the refusal and the reader (phase 1)

It is `unpublished` in a new module, `fr/placement/published_epics.py`, with the reader's copy of the published epics (`beside`). The spec puts the copy in `unconverted.py`; that module keeps only the making and removing of copies, which both use. The branch is asked as well as HEAD, because HEAD holds only some of the unpublished commits while a rebase is under way.

<!-- fr:journal kind=discovery scope=plan id=p1-owner-check-needs-a-branch created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-owner-check-needs-a-branch · discovery · The quiet worktree's owner check refused a detached HEAD, so an unfinished rebase would have blocked every epic write (phase 1)

`quiet._check_owner` asks two things: that the worktree is this repository's, and that it is on `fr`. `check_repo` is now the first alone, and `fr.epic.root.home` asks only that.

<!-- fr:journal kind=decision scope=plan id=p1-migrate-does-not-sync created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-migrate-does-not-sync · decision · `fr migrate artifacts` makes the placement's checkout when there is none, and no longer syncs one that is there (phase 1)

Under stealth its first step asked for the writer's space, which rebased the clone's unpublished commits and failed while another command held the lock. R1 names this command. The step's own docstring asks only that a checkout exists. The feature's own artifacts are now migrated in the clone as it stands; the commit that records them syncs it, as every recorded step does.

<!-- fr:journal kind=decision scope=plan id=p1-lock-place created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-lock-place · decision · The epic writers' lock is `<git dir of the shared worktree>/fr/epic-writers.lock` (phase 1)

`fr.file_lock` tightens the mode of the directory its file is in. In git's own directory that would change the repository's permissions, so the file is in fr's directory there, beside the publication marker. A writer waits 60 s for its turn.

<!-- fr:journal kind=discovery scope=plan id=p1-tracking-ref-guard created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-tracking-ref-guard · discovery · Without the shared lock the tracking ref could be set back (phase 1)

Another session can fetch a newer tip between an epic write's push and its `update-ref`. The update now names the old value, so it only ever moves the ref from the tip that the write was built on. A fetch that loses the ref to another process is tried again; git says that in two wordings ("cannot lock ref", "fetching ref ... failed").

<!-- fr:journal kind=discovery scope=plan id=p1-publish-after-a-fetch created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-publish-after-a-fetch · discovery · A second `fr epic publish` after a newer chart was fetched reads that chart instead of refusing as stale (phase 1)

The first one still refuses, because it read the older chart before its own fetch. `test_complete_quiet_chart_cannot_overwrite_a_newer_publication` says both now; nothing older is ever written over the newer index.

<!-- fr:journal kind=discovery scope=plan id=p1-test-order created=2026-12-28T19:49:46+00:00 phase=1 -->
### p1-test-order · discovery · No new test was seen red first: tests were written beside the code (tasks 1, 2) or after it (tasks 3 to 5) (phase 1)

None was run against the old code, so none has shown that it fails there. The tests that replace an old expectation (`test_push_quiet.py`'s replay with an uncommitted file, the retired `test_a_dirty_epic_root_or_unpushed_commit_refuses`) name the behaviour that changed. T6.S3's acceptance entries are not in this record, as the brief says; the driver has the refs.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-28T19:49:46+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the change is one argument of replay's check; vouch.move already refused the overlapping files by name

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-28T19:49:46+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

a scenario, prose and stamps: no code of its own to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Under stealth, `fr migrate artifacts --yes` migrates a stale clone and blocks it for every session (phase 1)

In scope: this change removed the sync that prevented it.
Where: packages/fr/src/fr/commands/migrate_cmd.py:315 (`_ensure_placement_checkout`).
`space_for` now runs only when there is no checkout, so the feature's own artifacts are migrated in the clone as it stands.
Reproduced on a stealth fixture:
1. Another host migrates this feature's spec and pushes it. This host's clone is one commit behind.
2. `fr migrate artifacts --yes` exits 0, rewrites the old spec and leaves it uncommitted.
3. The next writer lookup (`space_for`, so `sync`) refuses: "cannot bring the tracking worktree ... to the tip: Your local changes to the following files would be overwritten by merge".
The clone is shared, so every stealth writer on the host stays blocked until someone repairs it by hand.
With the old migrate_cmd.py and root.py the same scenario prints "every artifact is already current" and the sync works.
The journal note p1-migrate-does-not-sync ("the commit that records them syncs it") does not hold here, because that sync is what fails.
Fix: keep syncing an existing clone before the feature's own artifacts are migrated. If that sync cannot run (lock held, or commits that do not replay), skip or refuse only the feature part and still migrate the epic root, which is what R1 asks for. Add this scenario as a test.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · `fr epic publish` refuses an unpublished change of its epic without naming the epic, file or commit (phase 1)

In scope: R5 requires the names, and docs/epics.md:428 now promises them for every write.
Where: packages/fr/src/fr/epic/publish.py:187 and :278-280.
`Source.read(publishing=True)` compares the text it read with the fetched chart first, and `can_save` calls `unchanged()` before `pending_on`.
With an uncommitted or committed-but-unpublished change of `epics/<slug>/epic.md`, the command stops at "dirty or stale epic source on the fr branch". Reproduced for both cases, in the preview call.
`pending_on` can answer only when the change is in another file of the epic, such as the journal.
Fix: under quiet, ask `pending_on` before the text comparison in `Source.read` when publishing, and before `unchanged()` in `can_save`. Keep "stale" for a chart that really is older. Removing the `pending_on` check from `can_save` turned no test red, so add one for each case.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · One leftover of the old layout in the shared worktree makes every epic read stale again (phase 1)

In scope: R8 has no such exception, and only this change lets the published epics differ from the shared worktree for long.
Where: packages/fr/src/fr/placement/unconverted.py:520-523.
`epics_top` is set only when `_is_clean` holds. `_is_clean` also looks at names on disk, so an untracked `epics/docs/` or `epics/closed.yaml`, or a shared HEAD still in the old layout, sends the reader down the converted path. That path takes the epics from the shared worktree.
Reproduced under quiet and stealth: with the worktree behind and an untracked `epics/docs/x.md`, `fr journal render --scope epic --slug demo` exits 0 and omits the published entry d3. Nothing says the answer is old.
Fix: also set `epics_top` on the layout the converted path returns when the published tip is in the clean layout, or decide the epics' source before `_is_clean`. Test it with a leftover file.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · `prune_stale` can deregister a live private checkout of another pid namespace (phase 1)

In scope: the rule is older, but this change runs it at the start of every epic write instead of only for archive dry runs.
Where: packages/fr/src/fr/scratch.py:103-120.
Staleness is judged by `os.kill(pid, 0)` alone. A devcontainer that acts for a feature shares the git common dir read-write with its host (fr/placement/recorded.py). On a Linux host both use /tmp, so the scratch_root check passes on both sides. Each side then sees the other's running write as a dead pid.
Reproduced at function level: a registered worktree whose directory is not visible here and whose pid is unknown here loses its registration, and git in it then fails with "not a git repository". I did not run it in a real container.
The write that loses its checkout fails before it lands. Nothing is lost, but the refusal is spurious and unexplained.
Fix: skip an entry whose directory is not present here. A killed local write leaves its directory, and git expires a bare registration by itself.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The private checkout still runs the repository's `post-index-change` hook (phase 1)

In scope: R11 and docs/epics.md:398 say that no hook runs there.
Where: packages/fr/src/fr/epic/root.py:330 (`_stage`).
`git add` goes through `_git`, which does not disable hooks. Only `scratch.run_git` and `PLACEMENT_COMMIT` do.
Reproduced: with a `post-index-change` hook installed, `commit_epic` ran it with the private checkout as its working directory. `test_it_runs_no_hook_of_the_repository` does not install that hook.
Fix: stage through `scratch.run_git`, or pass the same `core.hooksPath` option, and add the hook to the test's list.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · An OSError with two paths still shows the temporary path (phase 1)

In scope: R11 says no message names a path in the private checkout.
Where: packages/fr/src/fr/epic/root.py:191-192 (`_private`).
Only `e.filename` is rewritten, and `str(OSError)` also prints `filename2`.
Reproduced with a failing `os.replace` in a build: "No such file or directory: 'epics/no' -> '/private/var/.../fr-epic-write-71803-zmq8pv0o/epics/yes'". A two-path rename error in an atomic write has this shape.
Fix: rewrite `filename2` in the same way. Removing the existing `filename` rewrite also turned no test red, so one test should cover both.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · The test of the repeated fetch never meets the lock it sets (phase 1)

In scope: the test is new and protects nothing.
Where: tests/integration/test_epic_write_races.py:170.
The tracking ref is already at the remote's tip, so git has no ref to update and ignores the `.lock` file. The test passes with `FETCH_TRIES = 1`, and also with the lock held for 3 s.
The code itself works: after I pushed a new tip first, one try fails with "fetching ref ... failed: reference already exists" (lock held 1.5 s), and five tries pass with a 0.4 s hold.
Fix: push from the second clone before taking the lock, and hold it longer than git's own short wait but shorter than the five tries.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · No test covers a write of several epics where a later one has an unpublished change (phase 1)

In scope: R5 states this case for the migration.
Where: packages/fr/src/fr/epic/root.py, the loop over touched epics in `commit_epic`.
Checking only the first changed path left all 154 tests of the writer, race, migration, verb and save files green.
The code is right: my throwaway test, writing `aa` and `zz` with `zz` unpublished, was refused by name under both placements.
Fix: add that test for both placements.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · Five more guarantees of the write and read paths have no test that can fail (phase 1)

In scope: the plan or its journal claims each of these, and no test was seen red first. I removed each one alone and the files concerned stayed green:
- root.py:364, the old value in `update-ref`, so the tracking ref is never set back (journal p1-tracking-ref-guard).
- root.py:280, the marker check in `_move_forward`: no move while a boundary publication is unconfirmed (spec, The write, step 5).
- published_epics.py `unpublished`, asking the branch as well as HEAD, so an unpublished commit of the same epic still refuses during a rebase (journal p1-published-epics-module).
- root.py `_pending`, the second look under the shared lock (spec, The write, step 4).
- root.py `_as_space`, the refusal of a tip in the old layout.
Fix: one focused test each. The first can move the tracking ref between the push and the update; the third can use the existing unfinished-rebase fixture with an epic commit that is not yet replayed.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-28T21:31:23+00:00 phase=1 state=open review_scope=out -->
### p1-r10 · finding [open] (reviewer: out of scope) · Moving the shared worktree can replace an ignored file that stands where a new directory goes (phase 1)

Out of scope: `vouch.move` is unchanged, and the check that `replay` dropped covered tracked files only.
Where: packages/fr/src/fr/git_policy/vouch.py, `_dirty` and `move`.
`_dirty` asks git about the changed paths. When the new tip adds `d/b` and an ignored file `d` is there, the status for `d/b` names nothing.
Reproduced with plain git 2.53, using the same status and `read-tree -m -u` calls: the ignored file is replaced without a word. The same file untracked but not ignored is refused by git.
Fix, in a change of its own: also check the parent directories of each added path for a file.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-28T21:31:23+00:00 phase=1 -->
### p1-review · review · Phase 1 review: the write design holds; one stealth regression and several smaller gaps to fix (phase 1)

Reviewed 7f94aefe..b024c3e8 against R1-R12: all changed source, the new tests, the scenario script and the docs.

Verdict by requirement:
- R2, R3, R6, R7, R9 and R10 hold as read and tested. R4 holds, with the older gap in p1-r10.
- R1 holds for epic writes, but the way it was met for `migrate` causes p1-r1.
- R5 is short in `publish` (p1-r2), R8 with old-layout leftovers (p1-r3), R11 in p1-r5 and p1-r6. R12's page is accurate except for the sentences named in p1-r2, p1-r3 and p1-r5.

Checked with no finding:
- Another process moving the tracking ref mid-write: the push is compare-and-swap on the attempt's base.
- `closed()` adds the fetched ref to the attempt's tip, so it can only refuse more.
- The `quiet.py` lock refactor keeps the behaviour of existing callers.
- `replay` with uncommitted files: staged, changed and untracked files on a changed path are refused by name.
- Under `repo`, the epic, journal and migrate commands take the same path as before.
- Cost: a private checkout of the real `fr` tree (4,653 files) took about 1.9 s.

Baseline: the seven files most concerned gave 122 passed.

Mutations that turned tests red:
- build in the shared worktree: 65 failures across the writer and race files
- no second look for a pending change: test_unpublished_work_on_the_same_epic_refuses_by_name
- `unpublished` ignores uncommitted files: the same test, and test_an_epic_with_an_unpublished_change_is_read_as_it_is_here
- no reset on retry, or replaying the commit on the new tip: test_a_conflicting_race_rebuilds_on_the_new_tip, test_a_remote_that_moves_once_is_built_on_again and others
- save compares with the shared HEAD: test_a_save_lands_when_only_the_shared_worktree_is_behind, test_a_stale_save_refuses_and_keeps_the_copy
- save makes no comparison: test_a_stale_save_refuses_and_keeps_the_copy, test_save_refuses_when_the_epic_moved_on_the_tip
- `replay` with dirty=True: test_a_replay_keeps_an_uncommitted_change_of_another_session, test_the_owners_push_lands_both_beside_an_uncommitted_file
- no second root for readers: five tests of test_epic_reads_published.py
- an epic's own change read as published: test_an_epic_with_an_unpublished_change_is_read_as_it_is_here
- move forward without the lock: test_a_busy_shared_worktree_is_neither_waited_for_nor_moved
- hooks on in the commit or the merge: test_it_runs_no_hook_of_the_repository
- no rewriting of exception arguments: test_a_write_that_does_not_land_leaves_no_trace, test_a_link_for_the_epic_root_is_refused_by_its_name
- no writers' lock: only test_a_second_writer_that_waited_too_long_says_why (the two-process tests still pass through the retry)
- `migrate`, `journal add` or `close` syncing again, or `home` creating: test_no_epic_command_needs_the_shared_worktree and/or test_under_stealth_the_next_recorded_step_publishes_both
- publish without its check of the tip's text: test_quiet_changed_under_lock_never_replays_network_create

Mutations that stayed green and are findings: p1-r2, p1-r6, p1-r7, p1-r8, p1-r9.

Mutations that stayed green and are not raised:
- no explicit `update-ref`: probably because git's own push updates the ref
- no rebase check in `_move_forward`: the branch check and git's own refusal look sufficient
- the reader's change stamp, the names in the journal outcome, and `check_repo` in `home`: small, and I saw no failure from them

Not run: the epics-pending scenario, `fr docs check` and the full suite. The throwaway copies are deleted and the workspace is clean at b024c3e8.

<!-- fr:journal kind=decision scope=plan id=p1-migrate-syncs-again created=2026-12-28T21:31:23+00:00 phase=1 -->
### p1-migrate-syncs-again · decision · Replaces p1-migrate-does-not-sync: an existing stealth clone is synced before a feature's own artifacts are migrated (phase 1)

Review p1-r1 showed that migrating the clone as it stands can leave it stale and blocked for every session. When the sync cannot run (lock held, commits that do not replay, an unfinished rebase), only the feature part is refused, with exit 2, and the epic root is still migrated on the published tip.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Under stealth, `fr migrate artifacts --yes` migrates a stale clone and blocks it for every session (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: `fr epic publish` refuses an unpublished change of its epic without naming the epic, file or commit (phase 1)

cf9823dc3b; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: One leftover of the old layout in the shared worktree makes every epic read stale again (phase 1)

76a043ac45; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: `prune_stale` can deregister a live private checkout of another pid namespace (phase 1)

40c6221242; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The private checkout still runs the repository's `post-index-change` hook (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: An OSError with two paths still shows the temporary path (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: The test of the repeated fetch never meets the lock it sets (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: No test covers a write of several epics where a later one has an unpublished change (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: Five more guarantees of the write and read paths have no test that can fail (phase 1)

266359217d; checked by FixCheckerOne

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-28T21:31:23+00:00 phase=1 state=open resolves=p1-r10 out_of_scope=true -->
### p1-r10-resolved · finding [out-of-scope] · resolves p1-r10: Moving the shared worktree can replace an ignored file that stands where a new directory goes (phase 1)

vouch.move is unchanged by this feature and the check that replay dropped covered tracked files only, so an ignored file was as exposed before.
