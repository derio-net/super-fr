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

<!-- fr:journal kind=decision scope=plan id=p2-frozen-keyword created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-frozen-keyword · decision · search_roots takes frozen=True for a state reader; has_fragments uses it (phase 2)

search_roots leaves closed-out feature roots out by default (validation and the migration locators, R13). acceptance.fold.has_fragments is a state reader that also calls it, so it passes frozen=True: a repo whose only rows live in closed-out roots still keeps rows.

<!-- fr:journal kind=decision scope=plan id=p2-readme-in-epics-commit created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-readme-in-epics-commit · decision · the README rides in the `chore(fr) move epics` commit, which a move from repo always writes (phase 2)

R15 needs the README on every move into quiet or stealth, also for a repo with no epic. The epics commit holds the epic root (epics/, exact: stale files below it are dropped) and the top-level README.md (set, nothing else at the top touched). With no epic it holds the README alone. The commit touches no feature path, so R23's one-feature-per-commit rule still holds.

<!-- fr:journal kind=decision scope=plan id=p2-closed-date-first-parent created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-closed-date-first-parent · decision · an archived epic's closed record is dated by the default ref's first-parent commit that last touched it (phase 2)

`git log --first-parent -1 --format=%cI <ref> -- <archived epic>`: the commit on the default branch (the merge), as a feature's head is read, not the branch commit inside it.

<!-- fr:journal kind=decision scope=plan id=p2-verify-frozen-both-sides created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-verify-frozen-both-sides · decision · verify validates neither side of a closed-out feature (phase 2)

_validate_destination's source report now covers only the groups that are not closed out plus the epic root, laid at their live paths, and _space_validation skips a destination root whose merged.yaml has closeout: true. Counting the closed-out roots on one side only would fail the checked-count comparison. The epic root never freezes, so an archived epic moved to a live path is validated on both sides.

<!-- fr:journal kind=discovery scope=plan id=p2-fr-branch-allows-epics created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-fr-branch-allows-epics · discovery · quiet.fr_branch_problem refused an fr branch holding epics/ or README.md (phase 2)

The move's foreign-branch check allowed only features/, ledger/ and settings.yaml at the top of origin/fr, so a second move (or a move onto an fr branch that phase 1's verbs had given an epics/ root) refused it as not fr's own. The allowed set now names paths.EPIC_ROOT_DIR and paths.README_FILE.

<!-- fr:journal kind=discovery scope=plan id=p2-update-ref-without-local-fr created=2026-12-09T14:16:53+00:00 phase=2 -->
### p2-update-ref-without-local-fr · discovery · _copy_quiet's update-ref named origin/fr's sha as the old value of a refs/heads/fr that did not exist (phase 2)

With origin/fr present and no local fr branch, the first update-ref passed `parent` (origin/fr's tip) as the expected old value of a missing ref and failed. It now tracks what refs/heads/fr holds (`at`, absent until the first commit). Found by test_a_rerun_replaces_an_older_readme.

<!-- fr:journal kind=finding scope=plan id=p2-move-out-of-quiet-drops-epics created=2026-12-09T14:16:53+00:00 phase=2 state=open review_scope=out -->
### p2-move-out-of-quiet-drops-epics · finding [open] (reviewer: out of scope) · a move out of quiet or stealth does not carry the epic root (phase 2)

Ctx.epics() is None unless the source is repo: a move quiet -> stealth or quiet -> repo copies the merged features only, so the epic root stays on fr and the destination has no epics. R11 covers moves from repo into quiet or stealth only, and D24 makes the move one-way; a move between quiet and stealth that carries epics needs its own requirement.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-09T14:16:53+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

one predicate, paths.closed_out, and one keyword on search_roots; has_fragments, the one state reader on search_roots, asks for frozen roots

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-09T14:16:53+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the remap is its own module (placement/move_paths.py) keyed on KIND_DIRS; move.py gained one helper (_remapped) and two Group methods, nothing repeated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-09T14:16:53+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the tree writer was generalised while going green (_commit_files for quiet, _stealth_commit for stealth), so features, epics and the README share one writer each; closed_record is shared with fr epic close

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-09T14:16:53+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

docs, acceptance rows and lint: no production code to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-09T14:53:56+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · A move out of quiet copies only features/ and drops the epics/ root this change introduced (phase 2)

_start/_switch accept quiet -> stealth and quiet -> repo (move.py ~1842, ~1643); Ctx.epics() is None unless the source is repo, verify never looks at epics/, so the switch landed with the epics lost. No refusal like _refuse_ledgers.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-09T14:53:56+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · search_roots parses every merged.yaml uncached once per locator of every kind (phase 2)

paths.search_roots calls closed_out (read + yaml.safe_load) per feature root, and iter_paths_of calls search_roots per locator per kind: kinds x locators x roots parses on validate and the CLI-entry scan.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-09T14:53:56+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · An epic-root path collision is detected only after the feature commits are written or pushed (phase 2)

ctx.epics() is lazy, so its _remapped collision check ran after the quiet fr ref was written and the stealth tracking ref pushed; R12 says refuse before anything is written.

<!-- fr:journal kind=discovery scope=plan id=d-frozen-migrate created=2026-12-09T14:53:56+00:00 phase=2 -->
### d-frozen-migrate · discovery · Skipping closed-out roots in the locators changes no live reader (phase 2)

Checked at review: outside repo the runner migrates only this checkout's own feature root (registry.own_feature ~988-1015; MigrationReport.elsewhere), and the fold reads merged features' fragments from git at their frozen commit (fold.py _merged_outside ~697-716), so a closed-out root was never migrated before this change either; only validation and the elsewhere report changed. A stealth --run move leaves the tracking repo's shared epic root in place (nothing lost), so it is not refused.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-09T14:53:56+00:00 phase=2 -->
### review-p2 · review · phase 2 review: 3 in-scope findings fixed with tests; the executor's out note judged in scope and fixed (phase 2)

Reviewer probed R11-R13, R15, R17: the closed-out rule, frozen readers, the epic move, README, docs. Raised p2-r1..p2-r3 (in), fixed in 0cfe829c3 and 005f59e62 with regression tests. The executor's note p2-move-out-of-quiet-drops-epics is the same defect as p2-r1; the reviewer judged it in scope (this change put epics on fr), so it is fixed, not filed.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-09T14:53:56+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: A move out of quiet copies only features/ and drops the epics/ root this change introduced (phase 2)

0cfe829c3: _refuse_epic_root beside _refuse_ledgers refuses a move out of quiet while origin/fr or the local fr holds files below epics/, before anything is written; docs/epics.md says so. Test test_placement_move_one_done_state.py::test_a_move_out_of_quiet_refuses_while_fr_holds_an_epic_root.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-09T14:53:56+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: search_roots parses every merged.yaml uncached once per locator of every kind (phase 2)

005f59e62: paths.closed_out caches per merged.yaml keyed on (mtime_ns, size); cleared by the autouse checkout-cache fixture. Test test_placement_move_one_done_state.py::test_search_roots_parses_an_unchanged_merged_cache_once.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-09T14:53:56+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: An epic-root path collision is detected only after the feature commits are written or pushed (phase 2)

0cfe829c3: _copy evaluates ctx.groups() and ctx.epics() before any write. Test test_placement_move_one_done_state.py::test_two_epic_files_mapping_to_one_live_path_refuse_before_any_commit.

<!-- fr:journal kind=finding scope=plan id=p2-move-out-of-quiet-drops-epics-resolved created=2026-12-09T14:53:56+00:00 phase=2 state=fixed resolves=p2-move-out-of-quiet-drops-epics -->
### p2-move-out-of-quiet-drops-epics-resolved · finding [fixed] · resolves p2-move-out-of-quiet-drops-epics: a move out of quiet or stealth does not carry the epic root (phase 2)

Same defect as p2-r1, fixed in 0cfe829c3 by the refusal and its test.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · _put_back swallows every git return code, so a failed take-back still reports nothing was written

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · edit turns any git show failure into no epic at the tip, dropping git's stderr

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · save's staleness check reads a missing base commit as None

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · no verb-level test races a second writer mid-attempt on epic create/close

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · move_paths derives the remap by kind-name surgery and adds a tri-state archived_form plus _live_dirs

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · epic/root.py Home.placement is a field nothing reads

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · docs/epics.md lists repo-only close --yes refusals without scoping them

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · docs/epics.md says any refused push is retried

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr epic close help and cli.md say it archives under every placement

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-09T15:02:33+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · docs/epics.md says any move to quiet or stealth carries epics and the README

Raised by the lens reviewer; see its return.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-09T15:02:33+00:00 -->
### review-lenses · review · lens review: docs-accuracy 4, errors 3, simplicity 2, tests 1; all in scope, all fixed

One reviewer per lens over eea939dc8..HEAD; each checked the shape file against the diff and found no contradiction. All ten findings fixed in ded3ba9d7 with tests where the behaviour changed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: _put_back swallows every git return code, so a failed take-back still reports nothing was written

ded3ba9d7: each take-back step checks its exit and raises naming git's words, the branch head and the base to reset to. Test test_epic_root_writer.py::test_a_take_back_that_fails_says_so.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: edit turns any git show failure into no epic at the tip, dropping git's stderr

ded3ba9d7: edit tests presence with cat-file -e first; any other show failure names git's words.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: save's staleness check reads a missing base commit as None

ded3ba9d7: save refuses a base commit the worktree cannot read, naming it and the way out; the copy is kept. Test test_epic_edit_save.py::test_save_refuses_a_copy_whose_base_commit_is_unknown.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: no verb-level test races a second writer mid-attempt on epic create/close

ded3ba9d7: test_epic_root_verbs.py::test_create_rechecks_the_slug_when_another_host_creates_it_mid_attempt and ::test_close_rechecks_when_another_host_closes_it_mid_attempt push from a second clone between build and push.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: move_paths derives the remap by kind-name surgery and adds a tri-state archived_form plus _live_dirs

ded3ba9d7: the tri-state archived_form is gone; closed_out counts archivable files and asks live_path(rel) != rel. The remap stays derived from KIND_DIRS: a hand-written kind table would be a second list of kinds, which tests/unit/test_tripwire_artifact_kinds.py forbids.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: epic/root.py Home.placement is a field nothing reads

ded3ba9d7: dropped.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: docs/epics.md lists repo-only close --yes refusals without scoping them

ded3ba9d7: scoped to repo; the off-repo refusal (an uncommitted or unpushed epic change) stated.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: docs/epics.md says any refused push is retried

ded3ba9d7: retried only when another writer pushed first; any other refusal stops at once.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr epic close help and cli.md say it archives under every placement

ded3ba9d7: close and its --yes help now name both behaviours; cli.md regenerated.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-09T15:02:33+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: docs/epics.md says any move to quiet or stealth carries epics and the README

ded3ba9d7: says a move from repo.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-12-09T15:04:11+00:00 phase=1 state=open resolves=p1-r5 tracked_by=https://github.com/derio-net/super-fr/issues/1959 -->
### p1-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1959] · resolves p1-r5: push_ref_cas reports a transport failure as PushRefusedError, so root.py says "origin refused the push" for a network error (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1959.
