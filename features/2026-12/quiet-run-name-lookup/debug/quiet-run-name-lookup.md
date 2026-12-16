<!-- fr:journal-schema=5 -->
# Journal: 2026-12-quiet-run-name-lookup--quiet-run-name-lookup

<!-- fr:journal kind=repro scope=debug id=repro-2046 created=2026-12-16T07:48:45+00:00 -->
### repro-2046 · repro · find_run and the preserve listing take a cursor's run: unchecked (#2046)

On a branch converted from the old layout (convert.build), feature x's cursor carries run: <y's id>. find_run(repo, <x's id>) returned a RunState that called itself y's run; preserve._runs_in listed it as run <y's id>; under repo, branch_runs listed b.yaml carrying run: a as run a. Pinned by tests/unit/test_run_name_checked.py (four tests failed before the fix).

<!-- fr:journal kind=root-cause scope=debug id=rc-2046 created=2026-12-16T07:49:00+00:00 -->
### rc-2046 · root-cause · Two cursor readers predate names_run and never applied it

every_cursor checks the field with fr.artifacts.layout.names_run (#2044); find_run (run/cursors.py) and isolation/preserve._runs_in were written before it and took data['run'] as the id whatever file it was found by.

<!-- fr:journal kind=finding scope=debug id=fix-2046 created=2026-12-16T07:49:15+00:00 state=fixed -->
### fix-2046 · finding [fixed] · find_run refuses a cursor whose run: names another run; the preserve listing names it by its served name

New fr.run.cursors.checked_run_id is the one rule (names_run plus validate_run_id), used by every_cursor's _run_id, find_run (_answers_to) and preserve._runs_in (per feature, _feature_runs). find_run raises RunLookupError, not RunNotFoundError, so fr gate pass does not answer it from another feature. Commit 2535b9f97; tests tests/unit/test_run_name_checked.py.

<!-- fr:journal kind=root-cause scope=debug id=rc-2045 created=2026-12-16T07:52:42+00:00 -->
### rc-2045 · root-cause · The second pass's cursor kept the first pass's run: when #1423 archived it under a suffixed name

Both runs of claude/vigilant-hopper-sfd7vk on 2026-11-12 had the id 2026-11-12-claude-vigilant-hopper-sfd7vk; #1423 (535c829b3) archived the second as 2026-11-12-claude-vigilant-hopper-sfd7vk-second-pass.yaml (cursor and usage) and left run: unchanged. The conversion recorded the suffixed name in formerly.runs. With the #2046 guard, find_run refused it by that id, naming the file (checked live from this branch's fr).

<!-- fr:journal kind=finding scope=debug id=fix-2045 created=2026-12-16T07:53:03+00:00 state=fixed -->
### fix-2045 · finding [fixed] · Data fix on fr: the second pass's run.yaml and usage.yaml name run 2026-11-12-claude-vigilant-hopper-sfd7vk-second-pass

One commit on the fr branch, 6d2fce8a1, changing only the run: line of the two files. Verified from this branch's fr: find_run by the suffixed id now returns that run; the first pass's id still finds the first pass's cursor; fr validate artifacts reports nothing new (36 problems before and after, all stale stamps of other features). Run cursors are never read at a frozen commit (frozen_commits is used for spec and acceptance only), so the tip edit is what every reader sees. Pushed to fr with this run's journal, never forced.

<!-- fr:journal kind=repro scope=debug id=repro-2048 created=2026-12-16T07:57:26+00:00 -->
### repro-2048 · repro · A deferral recorded in an after-merge plan journal no run names is missed: the close-out closes and files the finding again

Converted feature x (convert.build) also holds plan r, which no run names; the deferral of x's out-of-scope finding is in after-merge/plan-journal-r.md. close_out returned closed and filed issues/1. Test: test_closeout_converted::test_an_after_merge_journal_no_run_reads_holds_and_files_nothing (failed: closed).

<!-- fr:journal kind=root-cause scope=debug id=rc-2048 created=2026-12-16T07:57:39+00:00 -->
### rc-2048 · root-cause · The close-out reads after-merge journals by the run's names only, and nothing checks that every after-merge journal was read

_after_merge_journal asks ledger_of by the cursor's spec or plan name; a file no name resolves returns None, read as no entries. Nothing compared the feature's after-merge files with the ones read.

<!-- fr:journal kind=finding scope=debug id=fix-2048 created=2026-12-16T07:57:54+00:00 state=fixed -->
### fix-2048 · finding [fixed] · The close-out holds, naming the file, on an after-merge spec or plan journal no run's name read

ArtifactView.ledger_named gives (key, text); _after_merge_journal records (kind, key) in _Reading.read_after; _unread_after_merge holds for every key of view.ledger(journal-specs|journal-plans) outside it, naming features/<YYYY-MM>/<name>/after-merge/plan-journal-<folder>.md. A hold returns before _filing, so nothing is written. Scanned origin/fr: 2 features have after-merge journals, both read, so none newly holds. Commit on the PR branch.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T08:10:50+00:00 -->
### review-1 · review · Independent adversarial review of the three fixes and the fr data commit: all three real red-then-green, data value correct; one in-scope gap, one out of scope

One reviewer, given the diff, the fr data commit 6d2fce8a1 and the three issues' goals (not the fixer's conclusions), ran 811 tests (--fr-ended), ruff and mypy, and ran the new tests against origin/main's fr sources: the #2048 test closed and filed again, find_run handed back y's run, and the repo listing gave ['a','c'] before the fix. It traced _answers_to's repo/archive path, checked that ledger_named's key is ledger's, ran _read_feature over origin/fr's two features with after-merge journals (no false hold), and confirmed the data value equals formerly.runs and #1423's archived file name, with nothing left naming the old id in the -2 feature. Side effect noted, not a finding: the usage capture's host label was hashed from the old run id, so a later backfill on that host would not call it its own; every session there is already priced and the run is finished.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T08:10:50+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · _unread_after_merge's message is false where the feature has no run cursor or the run's own spec/plan journal is absent

The hold also fires where nothing would be filed: no run cursor, or a named journal whose own part is absent (read is None: continue). It said no run names that journal and to name it from the run: false in the second case, impossible in the first. Rare; none on origin/fr today.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T08:10:50+00:00 state=open review_scope=out -->
### d-r2 · finding [open] (reviewer: out of scope) · Other readers still take a cursor's run: unchecked: archive.find_run_for_plan, triage.ledger.find_run_at's pr= path, triage.batch_drive.find_run

archive.py:720-722 (fr archive, fr run adopt); triage/ledger.py ~197-201 and triage/batch_drive.py ~785 (the wave driver's gate and close-out reads). checked_run_id's docstring ('every lister') overstated its reach.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T08:10:50+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: _unread_after_merge's message is false where the feature has no run cursor or the run's own spec/plan journal is absent

Each unread hold now names its cause: no run cursor, or the run names the journal but the journal it continues is not in the feature (_named_but_absent), else no run names it. Test first: test_closeout_converted::test_an_after_merge_journal_unread_for_another_reason_holds_saying_why (both cases said 'no run of' before). Commit 9444a6788.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T08:10:50+00:00 state=open resolves=d-r2 out_of_scope=true -->
### d-r2-resolved · finding [out-of-scope] · resolves d-r2: Other readers still take a cursor's run: unchecked: archive.find_run_for_plan, triage.ledger.find_run_at's pr= path, triage.batch_drive.find_run

True and predates this branch: these readers match cursors by branch or plan, not by run name, and this fix's scope is the two readers #2046 names. The docstring now names which readers apply checked_run_id (9444a6788). Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=debug id=fix-2045-reopened created=2026-12-16T08:13:12+00:00 state=open resolves=fix-2045 -->
### fix-2045-reopened · finding [open] · Reverted: the data fix edited a merged feature's frozen files

6d2fce8a1 changed run.yaml and usage.yaml of features/2026-11/claude-vigilant-hopper-sfd7vk-2, a merged feature: every file outside after-merge/ is frozen (fr.placement.frozen), so validate-artifacts and test_this_repos_own_artifacts_are_structurally_valid failed on every PR. Reverted at t8's request by 3f73eea57 (fast-forward, no force); the own-artifacts test passes again. A data fix the validator accepts is proposed to t8 before anything else is pushed to fr.

<!-- fr:journal kind=decision scope=debug id=t8-2045-c created=2026-12-16T08:14:44+00:00 -->
### t8-2045-c · decision · #2045: no data change; the cursor stays as it is and is held correctly (option C, chosen by t8)

t8 (the coordinating session, via hc) chose C over A (readers rename a mismatched cursor to its layout id) and B (a new after-merge correction kind). The run is finished (closed out at #1423), nothing reads it by the suffixed id, and the #2046 guard now refuses it by name. The PR says Refs #2045; t8 closes #2045 after the merge.

<!-- fr:journal kind=finding scope=debug id=fix-2045-resolved created=2026-12-16T08:15:08+00:00 state=open resolves=fix-2045 tracked_by=https://github.com/derio-net/super-fr/issues/2045 -->
### fix-2045-resolved · finding [deferred → https://github.com/derio-net/super-fr/issues/2045] · resolves fix-2045: Data fix on fr: the second pass's run.yaml and usage.yaml name run 2026-11-12-claude-vigilant-hopper-sfd7vk-second-pass

Reverted (3f73eea57); by decision t8-2045-c no data change is made: the cursor is held correctly and refused by name. #2045 stays open until t8 closes it after this PR merges.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved-2 created=2026-12-16T08:16:08+00:00 state=open resolves=d-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2052 -->
### d-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2052] · resolves d-r2: Other readers still take a cursor's run: unchecked: archive.find_run_for_plan, triage.ledger.find_run_at's pr= path, triage.batch_drive.find_run

Filed at deliver as https://github.com/derio-net/super-fr/issues/2052.

<!-- fr:journal kind=finding scope=debug id=t8-1 created=2026-12-16T09:15:03+00:00 state=fixed -->
### t8-1 · finding [fixed] · the quiet and stealth gate lookup took a cursor's run: unchecked

t8's review of #2053, must-fix. fr ops gate and fr tester gate reach a run through fr.ops.placement._held under quiet and stealth, never find_run. _held now applies refuse_misnamed after parsing, naming the file by its placement-branch name. Tests: test_the_quiet_gate_lookup_refuses_a_cursor_whose_run_names_another_run, test_the_quiet_gate_lookup_finds_an_honest_converted_cursor.

<!-- fr:journal kind=finding scope=debug id=t8-2052 created=2026-12-16T09:15:17+00:00 state=fixed -->
### t8-2052 · finding [fixed] · the triage readers and the archive took a cursor's run: unchecked (#2052)

Folded in from #2052 (was d-r2, out of scope). The tester-gate auto-pass ledger (read_cursors), the wave driver's run lookup (wave_driver_items._cursors/_run_found) and fr.archive.find_run_for_plan now read the checked id; the driver refuses two features whose cursors name one branch. fr run adopt --supersede asks for the raw field to keep its own refusal. Tests in tests/unit/test_run_name_checked.py.

<!-- fr:journal kind=finding scope=debug id=t8-2 created=2026-12-16T09:15:30+00:00 state=fixed -->
### t8-2 · finding [fixed] · an unread after-merge journal of a run that held was said to be named by no run

t8's review, should-fix 2. The close-out notes each run's named journals before anything about the run can hold, and the hold says which run named the journal and that it held. Test: test_a_plan_journal_a_held_run_names_is_not_said_to_be_named_by_no_run.

<!-- fr:journal kind=finding scope=debug id=t8-3 created=2026-12-16T09:15:44+00:00 state=fixed -->
### t8-3 · finding [fixed] · the hold advised naming the journal from a frozen cursor

t8's review, should-fix 3. No fr command edits a cursor's emitted, and a merged feature's cursor is frozen. The hold now names the after-merge journal the feature's runs do name as where the entries go. Test: test_an_unread_after_merge_journals_hold_names_where_its_entries_belong.

<!-- fr:journal kind=finding scope=debug id=t8-4 created=2026-12-16T09:15:57+00:00 state=fixed -->
### t8-4 · finding [fixed] · find_run's refusal could name a temporary snapshot path

t8's review, should-fix 4. refuse_misnamed names the file with layout.name_of. Test: test_find_runs_refusal_names_the_file_as_the_placement_branch_has_it.

<!-- fr:journal kind=finding scope=debug id=t8-5 created=2026-12-16T09:16:11+00:00 state=fixed -->
### t8-5 · finding [fixed] · a retried tombstone listed one cursor twice across the upgrade

t8's review, nit. commit() replaces an earlier entry of the same file. Test: test_a_retried_tombstone_lists_a_cursor_once_when_its_id_changed.
