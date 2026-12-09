Plan `2026-12-07-readers-and-closeout`: under quiet and stealth, fr's readers read every feature root through one view, and a close-out is one write to the `fr` branch.

```diff
 packages/fr/src/fr/
+  artifacts/view.py            # the one reader of another feature's artifacts, or one at a ref
   artifacts/paths.py           # read_space: a reader's own space; a detached CI checkout reads origin/fr
+  placement/ledger.py          # a merged feature's ledger root: amendments and outcomes after merge
   placement/merged.py          # a feature's merged record (closeout: true) on the fr branch
   placement/quiet.py           # fr_branch_problem (R15), unfetched_configuration (R24)
+  acceptance/ledger_fold.py    # folds ledger amendments after a feature's frozen rows (R6)
+  verification/gate_passes.py  # a merged feature's gate passes, walks ran or owed (R7), in its ledger root
+  spec_locate.py               # fr spec show <slug>: path and forge link under any placement
+  triage/runview.py            # how the wave driver reaches a feature's artifacts (R4)
+  usage/features.py            # fr usage reads every feature root (R5)
+  gatebackfill/features.py     # gate backfill finds another feature's spec and plan (R5)
   closeout.py                  # close_out: outcomes, filing, merged record, usage; one write, one push
   record/pr_body.py            # Requirements, Test Plan, Plan; links pinned to pushed fr commits; size cut
   triage/batch_closeout.py     # quiet: plan an in-process close-out, or a held Need
+  triage/wave_driver_archive.py  # conflicting archive PRs; under quiet, the in-process close-out
-  triage/wave_driver_export.py   # per-wave triage export PR (R16)
-  triage/batch_drive_export.py   # its pure planning
-  triage/wave_driver_landed.py   # landed-state import from the export
   ops/placement_writes.py      # the walkers' writes go to the placement; close_out_in_process
+  ops/product_pr.py            # an op's product change: a draft chore/ops code PR before close-out (R8a)
```

The close-out under quiet, from either caller (R8, R8a, R9):

```mermaid
sequenceDiagram
  participant D as wave driver / gate walker
  participant C as fr.closeout.close_out
  participant F as fr branch (origin)
  D->>C: close_out_here(root, feature)
  C->>F: read the merged record, feature root + ledger root
  alt a Test Plan step has no outcome
    C-->>D: held with reasons → a Need, retried only when close_out_inputs_changed
  else all outcomes recorded
    Note over C,F: under the placement lock
    C->>F: read the merged record again (already closed out? stop)
    C->>C: file out-of-scope findings as issues (R11)
    C->>F: one commit (merged record, repriced usage), then one push
    C-->>D: closed (a second call: already closed out)
  end
```
