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
