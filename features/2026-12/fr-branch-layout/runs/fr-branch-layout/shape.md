# Shape of the change — 2026-12-12-feat-fr-branch-layout

The quiet `fr` branch, before and after `fr placement convert` (what this PR delivers; the real
branch is converted only after merge, by the operator):

```diff
  fr (branch)
-   features/feat__quiet-cutover/docs/fr/{specs,plans,journals,runs}/…   # one tree per branch
-   features/moved__<slug>/…                                             # runs the move parked
-   ledger/<feature-id>/…                                                # after-merge records
-   OWNER  BASE  HEADS                                                   # who holds what
+   README.md                                       # the layout, in plain words
+   features/2026-12/quiet-cutover/
+     feature.yaml                                  # branch, fork, merge, old names (formerly)
+     spec.md  plans/  runs/  debug/  evidence/  change.yaml
+     after-merge/                                  # everything recorded after the merge
+   epics/                                          # epics, no feature of their own
+   repo/                                           # audits, legacy rows, formerly.yaml
```

Where the code lives (`packages/fr/src/fr/`):

```text
artifacts/layout.py         # the one Layout protocol; TodayLayout; readme_layout_text
artifacts/clean_layout.py   # CleanLayout: features/<month>/<name>/, id <month>-<name>
artifacts/clean_index.py    # the index of features, old names, repo/ and its problems
artifacts/feature_kind.py   # feature.yaml and repo/formerly.yaml, a new artifact kind
placement/convert*.py       # fr placement convert: build, check (rows, gates, names), push
placement/join.py           # old tree -> clean features; shared by convert, move, migrate-branch
placement/move*.py          # fr placement move / --run / migrate-branch write the clean layout
placement/resume.py         # a stopped move goes on with the same command, in its own workspace
placement/unconverted.py    # an unconverted branch is read through a conversion in memory
placement/old_layout.py     # frozen reader of the old layout (pinned)
run/held.py (removed)       # #1996's stopgap; runs are found beside their spec now
scripts/changes.py          # release scripts find change.yaml in both layouts
```
