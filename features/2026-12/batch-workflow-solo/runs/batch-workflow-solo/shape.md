Delivered: one cursor drives every workflow; each unit is a sealed ticket whose return ends at its own commit; a planless fix declares its follow-up, and gate passes bind to the run that owes them.

```text
packages/fr/src/fr/
  workflow/model.py             # schema 2: station per step, staffing: solo, coordinator, continuation
  workflow/resolve.py, v1/      # recorded @1 runs resolve the frozen workflow/v1/ shapes
  run/solo.py                   # stop_after selection, pause, handoff, explicit --continue
  run/document_review.py        # no-run spec / plan review adoption (preview, --expect)
  run/reshape.py                # previewed same-run schema transition, --reopen-debug
  run/tickets.py, ticket_inputs.py  # unit decision, sealed contract + pinned input revisions
  run/returns.py                # ticket/revision CAS, owned transitions (plan table, journal)
  run/staffing.py               # named child dispatch with an observed return, independent review
  run/publication.py, boundary.py   # boundary receipts; repo / quiet / stealth publication, recovery
  run/ci_evidence.py, proof_recovery.py  # CI proof bound to code and base, rechecked on recovery
  record/apply.py               # one checked record per unit: owned edits, transitions, receipt
  git_policy/boundaries.py, draft.py  # pending boundaries guarded; draft intent before forge write
  run/followup.py               # typed planless declaration: none | ops + tester steps
  tester/pre.py, post.py        # human outcomes bound to run, step, landing, digest
  ops/source.py, post_ready.py  # --run ops source; post-merge ops wait for merge and order
  verification/lifecycle.py     # obligations marker, qualified passes, complete joins
  verification/labels.py        # publishes the marker at delivery; -passed only on the join
  commands/gate_cmd.py          # fr gate pass binds a run's pass to its landing and digest
  triage/debug_cutover.py       # durable first-collection baseline for legacy debug credit
  closeout.py                   # close-out holds on undischarged planless outcomes
plugins/super-fr/defaults/workflows/  # fr-goal, fr-goal-light, fr-debugging now schema 2
plugins/super-fr/skills/fr-review/    # standalone review entry
```

```mermaid
flowchart LR
  unit[issued ticket] --> ret[checked return]
  ret --> commit[boundary commit]
  commit --> pub[publish per placement]
  pub --> next[next unit or requested stop]
  debug[debug + followup] --> review[independent review] --> deliver
  deliver --> pre{ops-pre owed?}
  pre -->|yes| prepass[bound ops-pre pass] --> land[landing]
  pre -->|no| land
  land --> post[qualified ops-post / tester per instance]
  post --> join[complete join] --> close[close-out]
```
