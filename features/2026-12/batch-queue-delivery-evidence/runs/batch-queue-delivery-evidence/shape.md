```diff
  packages/fr/src/fr/
+   queue_enforcement.py        # unenforced: does the forge enforce the landing proof, or why not
    real_ghrestclient.py        # + ruleset, + check_annotations; branch_rules reads every page
    settle/managed.py           # + the batch-branch test, + MERGE_TARGET_SENTENCE for briefs
    run/
+     witness.py                # the one parser and writer of a `tests` witness
      ci_evidence.py            # + queue_rule, queue_base, _tested_merge, log_base
      evidence/{ci,suite}.py    # CI, log and reuse proof under either rule
      proof_recovery.py         # rechecks by the rule the witness recorded
      deliver.py                # delivery_pr takes its rule from the witness
    record/pr_body.py           # names the tested base and who proves the landing
    triage/
      cursor.py, model.py       # CursorPosition.queue_evidence, facts schema 28
      queue_exec.py             # read_enforcement: proven, lapsed or unread
      readiness.py              # verdict queue-unproven; admission refused
      wave_queue.py             # a train with such a member waits on an unread answer
  scripts/ci_lane.py            # record also prints the fr-tested-merge notice
```

```text
worker, batch branch, `tests: ci`:
  queue_rule  → a fact is false  → current-base rule, as before
              → a read failed    → exit 75, nothing recorded
              → enforced         → _tested_merge: merge commit = (tested base, PR head)
                                   witness: ci:<head>+<tested base>;landing=queue;…
driver, each pass, a batch whose witness says landing=queue:
  read_enforcement → proven → admitted
                   → lapsed → held, leaves its train
                   → unread → held, its open train waits
```
