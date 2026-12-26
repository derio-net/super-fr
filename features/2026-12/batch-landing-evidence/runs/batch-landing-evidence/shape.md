Where each part of the change lives:

```diff
  packages/fr/src/fr/
    ghclient.py                    # one page walk for head_changes and branch_moves
+     branch_moves                 # a branch's moves, newest first, paged on demand
    real_ghclient.py, real_ghrestclient.py   # both answer it from the activity route
    placement/
+     pushlog.py                   # PushLog.at(when, tip): the commit, or why not
      view.py                      # feature_at_tip, clean_commit
      rows_stand.py                # an adoption pinned at a landing
    artifacts/clean_layout.py      # pins: a feature read at a given commit in the fold
    acceptance/
      fold.py                      # a pinned feature's rows, spec and cursors at its pin
      walks.py                     # view_walks, shared with ops/placement.py
    ops/holds.py                   # the two "left out" reasons as constants
    triage/
+     baseline.py                  # find_baseline, landed_run, landed_evidence
+     wave_driver_landing.py       # both routes ask here; records kept and dropped
      model.py, batch.py           # BaselineRecord, baselines:, schema 19, save_baselines
      ledger.py                    # gated_rows_at(baseline=)
      pr_gates.py                  # gate-held: unknown landing, evidence left out
      wave_driver_snapshot.py      # the route of a batch's PR
      wave_driver_execute.py       # a held gate is printed once per cause
    commands/triage_drive_loose.py # the route of a PR outside every batch
```

How a held gate is judged now:

```text
merged PR  → kept record? else: quiet, stealth: push log, last push before the merge
                                repo: the merge commit
  unknown  → gate-held, with the reason and the way out by hand; nothing passes
             (the same when what the commit holds cannot be read)
  known    → run, spec, plan, rows as that commit holds them (repo: today's tip)
             + after-merge/ and other features' amendments at today's tip
             - walks, outcomes and op evidence that commit holds already
               (not: an outcome still owed, a pre-merge op, a declared "Nothing to walk")
           → every row walked and no blocker → gate-pass, else gate-held or silent
```
