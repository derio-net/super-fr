<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-fold-git-processes

<!-- fr:journal kind=repro scope=debug id=repro-fold created=2026-12-13T08:35:46+00:00 -->
### repro-fold · repro · fr acceptance status under quiet starts 11,235 git processes

615 merged features on origin/fr. `fr acceptance status --brief` 397 s, 385 s of it git (measured in #2024, fr 9.2.5). Reproduced by dumping `fr.acceptance.fold.effective` twice in one process from the unchanged source, counting `subprocess.run`.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-13T08:36:13+00:00 -->
### root-cause · root-cause · the quiet fold asks git per feature, and is not memoised

X because Y: `_outside_fold` loops over the merged features and, for each, starts its own git processes for questions one process answers for all of them: the product merge time and the last pushed commit (`frozen_commit`), the placement toplevel (`pushed_ref`, three times), the fragments (`files_at`) and the ledger root (`read_ledgers`). The `repo` fold keeps its git call count constant (one log, `cat-file --batch`) and memoises on the commit; the quiet path got neither. It runs twice because `acceptance_cmd._load` and `_contested` each call `effective`; `_contested`'s own comment says the fold is memoised, which holds under `repo` only. A second source of growth, not in the issue's table: `merged._Judge` asks `merge-base` about log2(history) times for every feature whose head is not on the first-parent line. The ~600 moved features are on it, every feature merged since the move is not.

<!-- fr:journal kind=ruled-out scope=debug id=name-only-pass created=2026-12-13T08:48:57+00:00 -->
### name-only-pass · ruled-out · one `git log --name-only` pass is not enough for frozen_commit

The issue's direction (one `git log --format --name-only` over the branch) names no file for a merge commit, and `git log -1 --before -- <path>` simplifies history: at a merge it follows only the first parent that has the path as the merge has it, and it visits commits by committer date. The real `fr` branch has no merge (871 commits), so it would hide the difference. Trees are compared per parent instead (`diff-tree --stdin`), and git's walk is replayed over them; git is the oracle in tests/unit/test_refhistory.py.

<!-- fr:journal kind=ruled-out scope=debug id=whole-fold-memo created=2026-12-13T08:48:57+00:00 -->
### whole-fold-memo · ruled-out · memoising the whole quiet fold was not needed, and its key would be unsafe

The second fold of a command could reuse the first whole, but the answer also depends on forge labels, the repo's gate remap and the strategy manifests, none of which a commit id names. Only a commit's history is kept (it never changes); the second fold costs about 80 processes and takes most of its time parsing YAML.

<!-- fr:journal kind=finding scope=debug id=fold-git-calls created=2026-12-13T08:48:57+00:00 state=fixed -->
### fold-git-calls · finding [fixed] · the quiet fold's git processes no longer grow with the merged features

Source: new `fr.placement.refhistory` (`RefHistory`, `Ancestry`, `commit_times`), `merged.frozen_commits`/`files_at_each`/`pushed_refs`, `view._ls_each`, a rewritten `read_ledgers`, `Admission.read_ahead`. Pinned by tests/unit/test_fold_git_calls.py, red first (61 processes for 2 features, 254 for 10), now equal for 3 and 12 gated features, under quiet and stealth. Measured on this repo: one fold 6,017 processes and 223 s before, 92 processes and 9 s after, and the dumped fold (rows, revisions, notices in order, frozen texts and commits) is byte-identical.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-13T09:50:44+00:00 -->
### review-1 · review · adversarial review of the batched fold, two passes by one independent reviewer

The reviewer compared old code with new over 47 random quiet and stealth products, and the history replay with git over 60 random repositories (octopus merges, skewed and equal dates, extra roots, sha1 and sha256). The first pass raised d-r1 to d-r5, each reproduced. The second pass, over the fixes, raised none: each new test fails when its fix is undone.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-13T09:50:44+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · a submodule entry at a feature or ledger root crashed the whole fold with a ValueError

`cat-file --batch` answers `<id> submodule` for a commit the clone does not hold; the old code read such a root as holding no files.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-13T09:50:44+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · every fold was refused if `ledger` or `features` was ever a file on the placement branch

`diff-tree -- <top>` also prints the bare path when it is a file, and the parser took that for a lost tree.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-13T09:50:44+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · with core.quotePath off, a ledger fragment with a non-ASCII name was ordered differently

A row's status changed from failing to unwired.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-13T09:50:44+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · a BASE the default ref does not hold still cost one merge-base per feature

10 processes for 2 such features, 16 for 8.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-13T09:50:44+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · the gated rows this branch's own merged root amends still cost about 9 git calls each

39 processes for 2 amended rows, 93 for 8.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-13T09:50:44+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: a submodule entry at a feature or ledger root crashed the whole fold with a ValueError

`_objects` reads it as no object. Pinned by test_a_ledger_root_that_is_a_commit_entry_holds_no_ledger.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-13T09:50:44+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: every fold was refused if `ledger` or `features` was ever a file on the placement branch

The bare path is skipped. Pinned by test_a_ledger_directory_that_was_once_a_file_is_read.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-13T09:50:44+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: with core.quotePath off, a ledger fragment with a non-ASCII name was ordered differently

`_plain` follows the repository's setting. Pinned by test_a_ledger_name_git_prints_as_the_repos_setting_says.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-13T09:50:44+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: a BASE the default ref does not hold still cost one merge-base per feature

`Ancestry.beyond` reads the history of all such bases at once. Pinned by test_a_base_the_default_ref_does_not_hold_costs_no_process_each.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-13T09:50:44+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: the gated rows this branch's own merged root amends still cost about 9 git calls each

`Admission.prefetch` covers the working fragments it judges. Pinned by test_the_rows_this_branchs_own_merged_root_amends_cost_no_process_each.
