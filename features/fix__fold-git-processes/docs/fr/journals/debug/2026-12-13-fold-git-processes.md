<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-fold-git-processes

<!-- fr:journal kind=repro scope=debug id=repro-fold created=2026-12-13T08:35:46+00:00 -->
### repro-fold · repro · fr acceptance status under quiet starts 11,235 git processes

615 merged features on origin/fr. `fr acceptance status --brief` 397 s, 385 s of it git (measured in #2024, fr 9.2.5). Reproduced by dumping `fr.acceptance.fold.effective` twice in one process from the unchanged source, counting `subprocess.run`.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-13T08:36:13+00:00 -->
### root-cause · root-cause · the quiet fold asks git per feature, and is not memoised

X because Y: `_outside_fold` loops over the merged features and, for each, starts its own git processes for questions one process answers for all of them: the product merge time and the last pushed commit (`frozen_commit`), the placement toplevel (`pushed_ref`, three times), the fragments (`files_at`) and the ledger root (`read_ledgers`). The `repo` fold keeps its git call count constant (one log, `cat-file --batch`) and memoises on the commit; the quiet path got neither. It runs twice because `acceptance_cmd._load` and `_contested` each call `effective`; `_contested`'s own comment says the fold is memoised, which holds under `repo` only. A second source of growth, not in the issue's table: `merged._Judge` asks `merge-base` about log2(history) times for every feature whose head is not on the first-parent line. The ~600 moved features are on it, every feature merged since the move is not.
