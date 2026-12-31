```diff
  packages/fr/src/fr/ops/
+   coverage.py         # which acceptance rows need an op before the merge, and which have one or a reason
+   row_walks.py        # the walk of a row its ops close, and the fragment it goes to
+   binding.py          # the PR head and op text a proof is made on
+   publish.py          # fr ops publish: checks, then marker and labels, a stale pass withdrawn
+   own_records.py, earlier_heads.py  # under repo: only what fr ops wrote in this clone counts, never what a PR head carried
    model.py, load.py   # Op.rows and the file's rows_without_op
    stub.py, debug_stub.py  # walk-<row-id> stubs
    prose.py, lint.py   # a person's commands before the merge; a script that only prints
    evidence.py         # whether a record counts for its op
    record_commit.py    # op entry and row walk in one commit
    gate.py             # the ops-pre unit: rows walked, proofs of this build, the workspace on the PR head
    holds.py, refresh.py    # the row items fr run dod shares; ops that changed reopen in ops-pre too
  packages/fr/src/fr/
    run/deliver.py, run/followup.py, plan_review/checks.py  # refuse an uncovered row
    record/pr_body.py   # the owed section names the ops and the gate command, or the reason
    triage/gitseam.py   # Checkout.proof_covers: judges each commit after the proof
+   artifacts/ops_rows.py, artifacts/journal_op_binding.py  # stamp hops: ops 4, followup 2, record 16, journal 8
+ tests/scenarios/ops-premerge-coverage.sh, tests/scenarios/ops-premerge-publish.sh
  docs/ops.md, plugins/super-fr/skills/{fr-brainstorming,fr-plan,fr-goal,fr-debugging,fr-devops-gate}
```

```text
a row a person walks before the merge
  deliver            ->  an op names it, or rows_without_op says why not; else refused
  fr ops gate (ops-pre) ->  the op is applied, proved or attested; its entry and the row's walk are one commit
  the PR moves on    ->  fr's own commits and clean merges of main keep the proof; new code asks for it again
  an op added late   ->  fr ops publish: the hold is on, and a pass that no longer covers the run comes off
```
