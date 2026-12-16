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
