```diff
  packages/fr/src/fr/
+   capacity/
+     model.py              # session identity, holders, waiters, the ledger file's shape
+     admission.py          # pure: who gets a slot now, and why the others wait
+     host.py               # load, memory, container runtime, the slot number
+     sessions.py           # what a runner says: present, absent, silent, elsewhere, server-gone
+     ledger.py             # HostCapacity port, FileHostCapacity adapter
+   commands/hosts_capacity_cmd.py  # fr hosts capacity | release; the soft import of fr_dispatch
+   commands/hosts_cmd.py           # the hosts group (S4-A adds `check`)
~   cli.py, artifacts/trigger.py, placement/modes.py   # registrations
~ packages/fr-herdr/src/fr_herdr/runner.py   # an answer without a list of tabs is refused, not read as absent
+ docs/host-capacity.md
+ tests/scenarios/host-capacity.sh
```

```text
reserve(request) -> reserved | held | wait
  sample host                                  (outside the lock)
  lock: decide
  held, or no slot?         ask runners        (outside the lock)
                            lock: free absent, decide again
caller launches, then launch_over(holder)
...
runner says absent  ->  the next reserve or `fr hosts capacity` frees the slot
runner cannot say   ->  the slot stays; fr proposes `fr hosts release`, the operator runs it
```
