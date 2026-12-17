Gates: `devops` splits into `ops-pre` / `ops-post`; one reader takes the old names.

```diff
 packages/fr/src/fr/
   gates.py                    # gate vocabulary; read_old_gate; env names <=29 written, <=31 read
+  artifacts/gate_names.py     # spec 4 / journal 6 migration to the new gate names
+  artifacts/gate_pass_skips.py # gate-pass 1 -> 2: the recorded skips of the landing order
+  ops/order.py                # ops-pre/ops-post landing order and R29c pass trust
   ops/gate.py                 # fr ops gate --gate ops-pre|ops-post; a dropped feature fails stage 1 (#2043)
   labels.py                   # the gate labels and their environment instances
```

The queue: one continuous record, every fact durable, one lease, trains that end in a release.

```diff
 packages/fr/src/fr/triage/
+  queue_record.py       # the one writer of queue events (judgements 17), and the halt
+  legacy.py             # frozen QueueRecordV16, read for stamps 1-16
+  queue_facts.py        # conflicts, trials, waits, merges read back from the record (R34)
   wave_queue.py         # the pure plan: trains, states(), waiting list, refusals
   queue_exec.py         # build slots, land_push under lease_check (R34a), release per slot
+  queue_release.py      # the release-only train and a red release told from a red PR
+  queue_release_exec.py # lands a release only when main's program rebuilds the same tree
+  release_facts.py      # tags, labels and PRs a slot's release is decided from
+  labelled_head.py      # first approval at the head the approver labelled (R33)
+  placement_gate.py     # R30: refuse a repo-placement checkout
+  final_envs.py         # read_final_envs: which environments hold a final
+  gated_merged.py       # merged PRs still held by a gate (the waiting list)
-  closeout_revive.py    # the collected close-out, gone with R29/R30
   gitseam.py            # seed_sandbox: a hook-less throwaway repo, links checked out as files; the program runs from a git-less copy of main
 scripts/
+  release_program.py    # tree and facts in, a release commit or none out
+  release_check.py      # under queue.release train the workflow only checks and tags
```

```text
driver pass:  read record → lease_check → plan (states, train) → build slot k on slot k-1
              → release commit from main's program in the sandbox → CI on the combination
              → land_push (one push per green prefix) → queue_merged read back → tag by workflow
```
