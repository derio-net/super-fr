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
