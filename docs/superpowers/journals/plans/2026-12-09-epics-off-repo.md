<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-epics-off-repo

<!-- fr:journal kind=decision scope=plan id=p1-cas-push-no-replay created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-cas-push-no-replay · decision · commit_epic pushes compare-and-swap and rebuilds on a moved tip; it never replays a commit (phase 1)

fr.epic.root.commit_epic does not use atomic_push or stealth.commit_and_push: both replay a local commit onto a moved tip, which would land a change whose checks (create's slug check, close's delivered check, save's check_epic) ran on the old tip. It takes the placement lock itself (fr_worktree_lock is not re-entrant), fetches and fast-forwards, runs build, commits exactly the files build returned, and pushes with triage.gitseam.push_ref_cas leased on the base. A refused push is taken back and, with retry, built again on the new tip, at most 3 attempts. So T3.S3 found no duplication with ledger._commit_quiet to fold: the two push differently on purpose.

<!-- fr:journal kind=decision scope=plan id=p1-refuse-unpushed-placement-branch created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-refuse-unpushed-placement-branch · decision · an epic write refuses while the local placement branch holds commits the remote lacks (phase 1)

A placement branch ahead of or diverged from its remote refuses every epic write ("holds commits that are not on the remote"), so a pending ledger commit blocks epic writes until it is pushed. The alternative, pushing it along, would land another writer's commit under an epic message; refusing never leaves anything "push pending".

<!-- fr:journal kind=decision scope=plan id=p1-retired-refusal-test created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-retired-refusal-test · decision · test_every_verb_refuses_outside_the_repo_placement is removed, not rewritten (phase 1)

tests/unit/test_epic_cmd.py pinned the refusal R1 retires (every epic verb refused under quiet and stealth). Its replacement is the verbs' own tests under quiet and stealth (tests/unit/test_epic_root_verbs.py, test_epic_edit_save.py) and the epics-quiet scenario. The epic group's verb-count test now names six verbs (edit and save added).

<!-- fr:journal kind=discovery scope=plan id=p1-close-judges-the-tip created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-close-judges-the-tip · discovery · fr epic close, preview included, must judge the fetched tip, not the placement worktree (phase 1)

The epics-quiet scenario found it: a sub-feature another host closed out after this host last fetched made both the close preview and close --yes refuse "S1 is not delivered", because close_cmd ran close_plan on the worktree as it stood before the write. Fixed: off repo, close --yes goes straight to fr.epic.root.close (whose build re-runs close_plan on the fetched tip each attempt), and the preview first brings the placement worktree to the tip under the lock (fr.epic.root.to_tip). Pinned by test_epic_root_verbs.py::test_close_yes_judges_the_tip_not_a_stale_worktree.

<!-- fr:journal kind=decision scope=plan id=p1-epic-row-d36 created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-epic-row-d36 · decision · Q1's answer is epic row D36 (backed by journal entry d37), not row D37 (phase 1)

The plan named the new decision row D37. The epic's last row is D35 (backed by d36), so the next row id is D36; it is backed by the imported entry d37 as planned. The entry carries imported= and no decided_by: the journal model makes the two exclusive.

<!-- fr:journal kind=decision scope=plan id=p1-scenario-journal-discovery created=2026-12-09T13:11:48+00:00 phase=1 -->
### p1-scenario-journal-discovery · decision · the epics-quiet scenario adds a discovery to the epic journal, not two decisions (phase 1)

The plan's scenario wrote two decisions with fr journal add. An operator decision is verified against a harness transcript a scenario fixture does not have (tests/scenarios/ epics.sh writes its decisions by hand for that reason), so the scenario adds a discovery, which exercises the same epic-root write path, and its edit adds a sub-feature row. Decisions written through the verb are covered by test_epic_root_verbs.py.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

paths gained three constants and two root helpers beside read_space/space_for; kind_dir and search_roots each took one branch, nothing repeated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the readers route through the one helper epic_roots (logical.py) and journal _write_root; no copy of the lookup was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

create, close and journal add each pass one build to commit_epic; the shared checks (pending_change, closed) are already single functions

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

edit and save are two functions over the existing home/fetch/commit_epic; check_epic took one optional path rather than a second checker

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

own_feature took one early return and run_migrations one optional predicate; migrate_cmd's epic run reuses run_migrations rather than a second loop

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

one guard at the top of branch_artifacts and one scope test; nothing else in closeout.py classifies epics

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t8 created=2026-12-09T13:11:48+00:00 phase=1 -->
### no-refactor-p1-t8 · discovery · no-refactor-because P1.T8 (phase 1)

a scenario, row moves, a journal entry, an epic row and a fragment: no production code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-09T13:21:31+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · journal resolve --scope epic derives target, record_id and discharges_owed from the pre-tip worktree (phase 1)

An owed entry that only the remote tip holds was refused (discharges_owed false) and discharge_filed skipped; the printed record id could be stale (journal_cmd.py:622-647).

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-09T13:21:31+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _put_back cannot unstage files a failed first commit added (phase 1)

With no epics/ at the base, `git restore --staged` fails on the pathspec and `git clean` skips staged files (epic/root.py:159-167).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-09T13:21:31+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · fr epic edit and save take the slug unvalidated into the edits directory and git paths (phase 1)

A slug holding `/` or `..` reached the copy path and `git show` (epic/root.py:452-519); create validates, edit and save did not.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-09T13:21:31+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · migrate --yes for the epic root filters on the writer worktree while the runner reads a snapshot in a detached quiet checkout (phase 1)

The preview listed files that --yes then silently did not migrate (migrate_cmd.py:334-340).

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-09T13:21:31+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · push_ref_cas reports a transport failure as PushRefusedError, so root.py says "origin refused the push" for a network error (phase 1)

The mapping is in the existing triage/gitseam.py helper, which this change only calls.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-09T13:21:31+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 4 in-scope findings fixed with tests, 1 out of scope (phase 1)

Reviewer probed commit_epic (R3) under quiet and stealth, R5-R10, R14 and repo-placement behaviour; no defect in the CAS writer. Raised p1-r1..p1-r4 (in, all fixed in 8ed092b08 with regression tests) and p1-r5 (out). Receiving check narrowed p1-r4: under stealth a detached checkout still reads the tracking clone and migrates correctly, so only quiet refuses.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-09T13:21:31+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: journal resolve --scope epic derives target, record_id and discharges_owed from the pre-tip worktree (phase 1)

8ed092b08: checks() keeps the tip's entries; discharge, target and record id are read from them. Test test_epic_root_verbs.py::test_resolve_discharges_an_owed_entry_only_the_tip_holds.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-09T13:21:31+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _put_back cannot unstage files a failed first commit added (phase 1)

8ed092b08: _put_back unstages with `git reset -- epics`, restores only a path HEAD holds, then cleans. Test test_epic_root_writer.py::test_a_failed_first_commit_leaves_nothing_staged.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-09T13:21:31+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: fr epic edit and save take the slug unvalidated into the edits directory and git paths (phase 1)

8ed092b08: edit and save call fr.epic.create.check_slug first. Test test_epic_edit_save.py::test_edit_and_save_refuse_a_slug_that_is_no_epic_slug.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-09T13:21:31+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: migrate --yes for the epic root filters on the writer worktree while the runner reads a snapshot in a detached quiet checkout (phase 1)

8ed092b08: --yes refuses when read_space is a snapshot (detached quiet checkout), naming the cause. Test test_epic_root_migration.py::test_migrate_yes_refuses_the_epic_root_from_a_detached_quiet_checkout.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-09T13:21:31+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: push_ref_cas reports a transport failure as PushRefusedError, so root.py says "origin refused the push" for a network error (phase 1)

True, but the wording comes from triage/gitseam.py push_ref_cas, which predates this change; this phase only calls it.

<!-- fr:journal kind=decision scope=plan id=dispatch-untiered-p2 created=2026-12-09T13:22:08+00:00 phase=2 -->
### dispatch-untiered-p2 · decision · phase 2 dispatched untiered: tier hard has no fr models binding, so it runs on the session model (phase 2)

fr models resolve prints nothing for hard; the untiered fr-phase-executor was used, as for phase 1.
