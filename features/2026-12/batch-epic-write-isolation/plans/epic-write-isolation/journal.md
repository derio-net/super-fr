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

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/epics.md says the close preview reads this computer's unpublished specs and epic changes; it judges the fetched tip

In scope: this change wrote the paragraph.
Where: docs/epics.md:431-435 ("What a read shows") lists "the preview of `close`" and `publish`. It then says that an epic with an unpublished change "is shown with that change", and that "Specs and runs are read from the placement worktree, with the ones that are not published yet".
Code: the preview runs inside `at_tip` (packages/fr/src/fr/commands/epic_cmd.py:346-347). That moves the whole space, specs included, to a private checkout of the fetched tip (packages/fr/src/fr/epic/root.py:232-240). An unpublished change of the epic makes it refuse (epic/close.py:47-51). `publish` also refuses such a change before it shows anything (epic/publish.py:187-188). Page lines 371-372 and 426-429 say so, so the page contradicts itself.
Reproduced under quiet and stealth. S1's spec and its `closeout: true` record were in an unpublished commit of the shared worktree. `fr epic status demo --offline` printed S1 as "2026-12-others (closed out)". `fr epic close demo --offline` refused with "S1 (first) is not delivered". A reader of this page cannot explain that difference.
Fix: take the close preview out of the list. Say that it, like `close --yes`, judges the epic, specs and close-out records on the fetched tip, so unpublished work does not count. Say that `publish` and the close preview refuse an epic with an unpublished change instead of showing it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/epics.md names `fr push` as the way to publish the other session's commits, which is true under quiet only

In scope: the sentence is new, and the section covers quiet and stealth together.
Where: docs/epics.md:421-423: "The other session later publishes its work with its usual command, for example `fr push`. fr then puts its commits on top of the new tip."
Code: under stealth `fr push` handles the product branch alone. With no product commit to push it prints "nothing to push" and returns (packages/fr/src/fr/commands/push_cmd.py:278-282). The tracking clone's commits are published by the next command that records feature work (spec R10; tests/integration/test_epic_write_then_publish.py, test_under_stealth_the_next_recorded_step_publishes_both). docs/explainers/01-fr-goal.md:1886 also says that `fr push` pushes the feature branch alone there.
Scenario: a stealth user follows the page to publish pending records. `fr push` leaves them unpublished, or asks for approval to push product code to the target.
Fix: "Under quiet that is `fr push` or the run's next publication. Under stealth it is the next command that records feature work; `fr push` does not publish the tracking clone."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · Step 6 in docs/epics.md promises that the placement worktree moves in cases where it stays behind

In scope: the step list is new.
Where: docs/epics.md:407-408: "If the placement worktree holds no unpublished commit and no other command uses it, fr moves it to the new tip."
Code: `_move_forward` (packages/fr/src/fr/epic/root.py:269-287) also leaves it during an unfinished rebase or merge, while a boundary publication is unconfirmed, when it is on another branch, and when `git merge --ff-only` refuses because an uncommitted file is one that the new tip changes. Spec R7 says "When it cannot move forward ... it stays where it is".
Reproduced under quiet and stealth: no unpublished commit, no lock held, and one uncommitted file that another clone's push had changed. `fr epic create demo` exited 0 and the worktree was not at the new tip.
The order is also reversed: the worktree is moved inside the `_private` block (root.py:379, 395-397), before the private checkout is removed.
Fix: "If the placement worktree can move forward (no unpublished commit, no unfinished rebase or merge, no uncommitted file that the new tip changes) and no other command uses it, fr moves it to the new tip. If not, it stays, and the write still counts. Then fr removes the private checkout."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/epics.md says a stopped command left the whole change or none of it, which is false for `publish`

In scope: this change rewrote the sentence, and "whole" makes the claim stronger. The older wording had the same gap.
Where: docs/epics.md:415: "When the command stops, the remote has the whole change, or it has none of it." The paragraph above it names `publish`.
Code: `publish --yes` lands one commit for each issue number, through `Source.save` and `commit_epic` (packages/fr/src/fr/epic/publish.py:296-314). The guarantee holds for one write, not for the command. Lines 198 and 223 of the same page say that each number is committed before the next issue is created, and that you keep the committed numbers after an interruption.
Scenario: `publish --yes` stops after the parent issue. The remote has the parent's number and none of the children's. Someone who trusts line 415 may conclude that nothing was recorded.
Fix: "Each write is on the remote whole, or not at all. `publish --yes` makes one write for each number, so the numbers it saved before it stopped stay."

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · The stealth section of the fr-goal explainer still says that every state write commits in the clone and every command syncs it

In scope: R10 of this change makes it untrue for epic writes. `fr docs check` cannot report it, because the page's `covers:` lists only the fr-goal skill and workflow.
Where: docs/explainers/01-fr-goal.md:1864-1873: "fr commits every state write in that clone", "replays its own commit on the new tip", "Each command's first look at the clone fetches it under the clone's lock and brings it to the tip", and fr "refuses" a clone whose unpushed commits will not replay.
Code: `home` asks for an existing clone with `create=False`, so it does no sync (packages/fr/src/fr/epic/root.py:97-100; the sync is in placement/stealth.py, `stealth_space`, under `create`). The write is committed in a private checkout and is built again on a moved tip, never replayed (root.py:379-404). Before this change `home` called `paths.space_for`, which synced the clone.
Scenario: the clone holds unpushed commits that conflict with the tip. The page says that fr refuses; `fr epic save` now lands and leaves the clone as it was. The page also contradicts docs/epics.md:394-424.
Fix: limit the two paragraphs to a feature's records, and add one sentence: "An epic write does not use or sync this clone's files; see [Epics under quiet and stealth](../epics.md#epics-under-quiet-and-stealth)."

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A failed `git diff` in the private checkout is read as "changed nothing": the command reports success and `fr epic save` deletes the edited copy

In scope: `_stage` is new code here. The old `_commit` ignored the same exit code, so the gap was carried over, but R6 says the edited copy stays on any failure.
Where: packages/fr/src/fr/epic/root.py:336-337 (`_stage`), with 387-388 and 686-688.
`git diff --cached --name-only` is never checked for its exit code. When git fails, stdout is empty, `commit_epic` returns None, and every caller treats that as done.
Reproduced with `diff.orderFile=docs/none` in the git config. A relative order file is looked up in the checkout, and the placement branch does not hold it, so git exits non-zero.
- `fr epic save demo2` exits 0 with "saved demo2 (it changed nothing)". The remote did not move, and the edited copy and its base are deleted, so the edit is lost. Seen under quiet and stealth.
- `fr epic create demo3` exits 0 with "wrote epics/demo3/epic.md ...", and nothing is on the remote (quiet).
- `fr journal add --scope epic` exits 0 with "added discovery d1", and nothing is on the remote (quiet).
Fix: raise `EpicRootRefused` with git's words when `staged.returncode != 0`. Asking with `diff-index --cached --name-only -z HEAD` and `-c diff.orderFile=` also avoids this cause. Add a save test that asserts the copy is kept.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A move forward that is cut short leaves the shared worktree half moved and says nothing

In scope: `_move_forward` is new. It drops every failure, while the old `_to_tip` raised with git's words. R7 allows only "stays where it is".
Where: packages/fr/src/fr/epic/root.py:278-287. `suppress(SettingsError, OSError)` hides a git that was killed, and the exit code of `merge --ff-only` is ignored.
`_git` kills git after 30 s (`GIT_TIMEOUT_SECONDS`), which a loaded host or a slow filter can reach. Ctrl-C reaches git too.
Reproduced under quiet with a slow smudge filter in the shared worktree, and a shortened timeout for the first case:
- Timeout: the command exits 0 and prints only the landed commit. The shared worktree keeps a stale `index.lock`, ` D epics/demo/x.slow` and `?? epics/demo/a-first.md`. The lock blocks every session's next git write there.
- Ctrl-C: the same half-written files, without the lock. The commit is on the remote, and nothing says so.
- In both cases the next write of that epic is refused with "epics/demo/x.slow is uncommitted: publish or discard that change first". That blames a session for fr's own leftover.
Fix: run this one merge without the 30 s kill, and in its own process group so that Ctrl-C does not cut it. When it still fails, print a warning on stderr that the write landed as <sha>, that <worktree> was not moved, git's words, and what to do about a leftover `index.lock`. Keep silence for the expected cases (lock busy, unpublished commits). Test the killed merge.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · A private checkout killed during `git worktree add` stays registered for good

In scope: R11 says one left by a killed process is removed by the next epic write, and every epic write now makes such a checkout.
Where: packages/fr/src/fr/scratch.py:84-100 (`_remove`) and 120 (`prune_stale`).
While `git worktree add` runs, its registration holds a `locked` file ("initializing"). `worktree remove --force` given once refuses a locked worktree, and that result is discarded. `rmtree` then deletes the directory, and `forget_stale_entry` skips a locked entry. After that `prune_stale` skips it because the directory is gone, and git never prunes a locked entry.
Reproduced: SIGKILL of the process group during the checkout, then a successful epic write. The entry `fr-epic-write-<pid>-...` is still there and still locked, also after `git worktree prune --expire=now`. With SIGINT git cleaned up by itself.
The checkout takes about 2 s on the real `fr` tree (p1-review), so the window is real. Each such kill leaves one more entry, and nothing reports it.
Fix: in `_remove`, pass `--force` twice, which removes a locked worktree. It is safe because the path is fr's own scratch and its pid is dead or this process. Add a test that writes `locked` into the entry of a dead pid.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · No usable temporary directory, or a full one, ends an epic write or close preview in a traceback

In scope: epic writes and the close preview need the temporary directory only since this change.
Where: packages/fr/src/fr/epic/root.py:184-195 (`_private`), packages/fr/src/fr/scratch.py:131, and the `except (EpicError, SettingsError)` clauses in packages/fr/src/fr/commands/epic_cmd.py.
Only `ScratchError` becomes a refusal. An `OSError` from `tempfile.mkdtemp` or `gettempdir` is re-raised, and no epic command except `publish` catches it. `_public` calls `scratch_root()` inside the handler, so with no usable temporary directory the handler itself raises again.
Reproduced by making those calls fail:
- `mkdtemp` with ENOSPC: `fr epic create` and `fr epic close` (preview) exit 1 with a raw `OSError(28, 'No space left on device')`.
- `gettempdir` with "No usable temporary directory found": `fr epic create` exits 1 with a raw `FileNotFoundError`.
Nothing was written, but the person gets a Python traceback instead of that fact and of what to free or set (`TMPDIR`).
Fix: in `scratch.detached_worktree`, turn an `OSError` from creating the directory into `ScratchError` that names the temporary directory. In `_private`, work out the scratch root before the `try`. Test one of the two cases through the CLI.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · One unreadable file in an epic with unpublished changes makes epic reads fail with a traceback

In scope: the copy is new, and these reads did not open such files before.
Where: packages/fr/src/fr/placement/published_epics.py:137-144 (`_lay`).
`shutil.copytree` copies everything below `epics/<slug>/`. Its `shutil.Error` is an `OSError`, which the epic and journal commands do not catch.
Reproduced under quiet: the shared worktree is behind the fetched tip, and `epics/demo2/.epic.md.swp` is there with mode 000. `fr epic check --offline`, `fr epic status demo2 --offline` and `fr journal render --scope epic --slug demo2` all exit 1 with a raw `shutil.Error`.
The same call can fail when another session removes or renames a file between the directory listing and the copy [INFERENCE, not run]. `_stamp` already allows for that race and `_lay` does not.
Fix: in `_lay`, turn `OSError` into `ViewUnreachable`, which the commands already report, naming the epic and the file. For a file that disappeared, take the copy once more.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · A lock that cannot be confirmed is reported as another epic write that is running

In scope: `_writers_turn` is new.
Where: packages/fr/src/fr/epic/root.py:308-313.
`FileLockUnconfirmed` means that the check of the lock itself failed, not that somebody holds it. It shares the branch of `FileLockHeld`, so after 60 s the refusal starts with "another epic write is running on this host" and ends with "Run the command again when it is done".
Reproduced with a probe that cannot start: "another epic write is running on this host (...: cannot confirm the lock: its probe failed (...)); nothing was written. Run the command again when it is done". No other write existed, so a person waits for something that never ends. The real cause is only in the brackets.
Fix: keep retrying both until the deadline, but word them apart. For `FileLockUnconfirmed`: "cannot lock the epic root: <cause>; nothing was written".

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test shows that the move forward leaves another session's changed tracked file alone when the new tip changes that same file

In scope: R3 and R7 promise it, and `_move_forward` is new in this change.
Where: packages/fr/src/fr/epic/root.py:284 (`merge.autoStash=false`); tests/integration/test_epic_root_writer.py:483 and :775.
The test at :483 changes a file that the new tip does not touch. The one at :775 (new in f41784fde7) uses an untracked file, which git refuses with or without autostash.
Mutation at f41784fde7: with `merge.autoStash=true`, every test of the writer, race and verb files still passes.
In my probe the same mutation wrote `<<<<<<< Updated upstream` markers into the other session's file, for a changed and for a staged file, under quiet and stealth. The write still reported success.
Scenario: no unpublished commit in the shared worktree, session A has an uncommitted edit of a published file, another host pushes that file, session B writes an epic. If the option is lost, a user with `merge.autoStash=true` gets A's file damaged.
The code is right today: the unmutated probe kept the file, index, HEAD and stash list as they were.
Fix: add that test for both placements, changed and staged, with `merge.autoStash=true` set in the fixture's git config. Assert the file's text, `status`, `diff --cached`, HEAD and an empty stash list.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No test notices when an epic write lands in another repository that has the same directory name

In scope: this change replaced the owner check on this path with the new `check_repo` call in `home`.
Where: packages/fr/src/fr/epic/root.py:106.
`home` computes the space with `create=False` once the worktree exists, so `ensure_worktree` and its `_check_owner` no longer run. `check_repo` is the only guard left there.
Mutation at f41784fde7: with that line removed, the writer, verb, edit/save and test_placement_quiet.py files all pass.
In my probe (two quiet repositories whose directories share a name, one HOME), the mutated `fr epic create demo` in the second repository exited 0 and pushed the epic to the first repository's `fr` branch.
The phase review listed this mutation as "small, and I saw no failure". This is the failure.
The code is right today: the unmutated command exits 2 and neither remote moves.
Fix: add that two-repository test. Assert exit 2 and both remotes' tips unchanged.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The retry of `fr journal add|resolve --scope epic` is not tested; the race tests call `commit_epic` with a `retry=True` of their own

In scope: R6 promises up to three attempts for a write fr builds itself, and the new race file is meant to show it for journal entries.
Where: packages/fr/src/fr/record/apply.py:2337; tests/integration/test_epic_write_races.py:94 (`_append`).
`_append` rebuilds the journal append by hand and passes `retry=True` itself, so it does not exercise the command's own call.
The two-process test uses the real command, but its writers take turns under the lock, so no retry is needed.
Mutation: with `retry=False` in `_apply_epic`, all of these pass: the writer, race, verb and test_journal_epic_scope.py files at f41784fde7, and at 266359217d also the epic readers, paths, edit/save, intake, guide and write-then-publish files.
In my probe, another host pushed an unrelated epic just before the command's push. The mutated `fr journal add` then exits 2 with "1 attempt". The real one lands.
`create` and `close` are covered: the same mutation there turns a test red.
Fix: run `fr journal add` and `resolve` through the CLI, with a second clone pushing once before the first `push_ref_cas`. Assert exit 0 and both changes on the remote.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The test named "neither waited for" passes when the write does wait for the busy shared worktree

In scope: the test is new, and its name claims what it does not check.
Where: tests/integration/test_epic_root_writer.py:382; packages/fr/src/fr/epic/root.py:286.
The test sets `LOCK_WAIT_SECONDS` to 0.2 and asserts only that HEAD stayed.
Mutation at f41784fde7: with `worktree_held(..., wait=True)` in `_move_forward`, all four busy tests pass.
Scenario: with the real 10 s limit, every epic write that lands during another run's step would hang for ten more seconds. The spec says the lock is tried once, without waiting.
Fix: in this test leave the limit high and fail if the wait's sleep in `quiet` is reached, or record the `wait` values passed to `worktree_held` and assert that the landed write only used False.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The "costs no git process" test passes without the shortcut it is about, because an earlier call has filled the cache

In scope: test and shortcut are both new.
Where: tests/unit/test_epic_reads_published.py:170; packages/fr/src/fr/placement/published_epics.py:113.
The test calls `layout_for` once before it replaces `_git`. Without the `here == published` shortcut, that first call asks git and `_same_epics` caches the answer, so the checked calls find it there.
Mutation at f41784fde7: with `or here == published` removed, the test passes for both placements. My probe, which calls `published_epics.clear()` first and records `subprocess.Popen`, fails and shows the git calls.
Scenario: each `fr` command is a new process with an empty cache, so losing the shortcut adds git processes to every command that looks up a layout, unnoticed.
Fix: call `published_epics.clear()` just before the direct `beside` call, and record `subprocess.Popen` around that call instead of replacing two module names.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · A reader's error about a broken published epic names a temporary file that is gone when the command ends, and no test covers it

In scope: only this change sends an ordinary epic read to a temporary copy. R11's wording covers the private checkout only, so this breaks its purpose and not its letter; the scenario's `no_temporary` already treats `fr-artifacts-` as forbidden.
Where: packages/fr/src/fr/epic/check.py:87 (`cannot read {path}`) and packages/fr/src/fr/journal/model.py:575 (`{shown}: {e}`).
Reproduced under quiet at 266359217d, with the shared worktree behind; f41784fde7 changes neither place:
- published journal with a malformed entry: `fr journal check --scope epic --slug side` prints "journal parse error: /private/var/.../fr-artifacts-j1vj7u3y/epics/side/journal.md: journal entry missing required field: 'created'".
- published epic.md that is not UTF-8: `fr epic status side --offline` prints "cannot read /private/var/.../fr-artifacts-s15clfu7/epics/side/epic.md".
The copy is removed at exit, so the person is pointed at a file that does not exist.
The new test of an uncopyable file asserts that no `fr-artifacts-` is printed, but covers only that failure.
Fix: name the file with the reader layout's `name_of` in both messages (`epics/side/journal.md`), and test both inputs with the worktree behind.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The warning of a failed move forward told a person to put back files that another session had changed

Raised by the first fix check. packages/fr/src/fr/epic/root.py, `_half_moved`: a merge that failed before git touched a file was described as a half-done move, and following the advice destroyed the other session's edit.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A failed `git worktree add` printed the private checkout's path again

Raised by the first fix check. packages/fr/src/fr/epic/root.py, `_private`: the path was replaced only once the checkout existed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · A full temporary directory was reported as an unreadable epic file, with advice to remove it

Raised by the first fix check. packages/fr/src/fr/placement/published_epics.py, `_copy_here`: a failure of the destination was handled as one of the source, which holds the unpublished change.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-28T23:26:19+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · A file name that is not UTF-8 in the shared worktree crashed an epic write after it had landed

Raised by the second fix check. packages/fr/src/fr/epic/root.py, `_changed_there`: names were decoded strictly after the push. The look was removed; nothing after a landed push fails the write any more.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-28T23:26:19+00:00 -->
### lens-review-1 · review · Lens review: docs-accuracy, errors and tests over the whole diff

17 findings, all in scope: 5 on docs, 6 on error handling, 6 on tests. Three fix checks by fresh agents raised 4 more on the fixes and closed all 21. Every source fix was undone once by a checker and turned a shipped test red. Noted and not raised: a remote's refusal in words that are not UTF-8 is reported without the hook's reason; Ctrl-C during the cleanup after a landed push ends without saying that the change landed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/epics.md says the close preview reads this computer's unpublished specs and epic changes; it judges the fetched tip

docs/epics.md and docs/explainers/01-fr-goal.md; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/epics.md names `fr push` as the way to publish the other session's commits, which is true under quiet only

docs/epics.md and docs/explainers/01-fr-goal.md; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: Step 6 in docs/epics.md promises that the placement worktree moves in cases where it stays behind

docs/epics.md and docs/explainers/01-fr-goal.md; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/epics.md says a stopped command left the whole change or none of it, which is false for `publish`

docs/epics.md and docs/explainers/01-fr-goal.md; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: The stealth section of the fr-goal explainer still says that every state write commits in the clone and every command syncs it

docs/epics.md and docs/explainers/01-fr-goal.md; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A failed `git diff` in the private checkout is read as "changed nothing": the command reports success and `fr epic save` deletes the edited copy

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A move forward that is cut short leaves the shared worktree half moved and says nothing

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: A private checkout killed during `git worktree add` stays registered for good

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: No usable temporary directory, or a full one, ends an epic write or close preview in a traceback

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: One unreadable file in an epic with unpublished changes makes epic reads fail with a traceback

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: A lock that cannot be confirmed is reported as another epic write that is running

f41784fde7; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test shows that the move forward leaves another session's changed tracked file alone when the new tip changes that same file

82a7ddfc1d; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No test notices when an epic write lands in another repository that has the same directory name

82a7ddfc1d; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The retry of `fr journal add|resolve --scope epic` is not tested; the race tests call `commit_epic` with a `retry=True` of their own

82a7ddfc1d; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The test named "neither waited for" passes when the write does wait for the busy shared worktree

82a7ddfc1d; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The "costs no git process" test passes without the shortcut it is about, because an earlier call has filled the cache

ea35c6ea2c; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: A reader's error about a broken published epic names a temporary file that is gone when the command ends, and no test covers it

ea35c6ea2c; checked by FixCheckerLens

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The warning of a failed move forward told a person to put back files that another session had changed

b7a7f2ac12; checked by FixCheckerLensTwo

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A failed `git worktree add` printed the private checkout's path again

b7a7f2ac12; checked by FixCheckerLensTwo

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: A full temporary directory was reported as an unreadable epic file, with advice to remove it

b7a7f2ac12; checked by FixCheckerLensTwo

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-28T23:26:19+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: A file name that is not UTF-8 in the shared worktree crashed an epic write after it had landed

cf377234e6; checked by FixCheckerLensThree

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved-2 created=2026-12-28T23:42:25+00:00 phase=1 state=open resolves=p1-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2301 -->
### p1-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2301] · resolves p1-r10: Moving the shared worktree can replace an ignored file that stands where a new directory goes (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2301.
