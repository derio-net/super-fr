```diff
  packages/fr/src/fr/
    capacity/
~     model.py            # Hold, ComputeWaiter, LeftWaiter, ComputeLedger beside the session shapes
+     store.py            # one JSON file under the host lock: strict read, atomic write
~     ledger.py           # FileHostCapacity, now over store.py
+     compute_config.py   # compute.yaml: the CPU budget and the most one command gets
+     compute.py          # pure: who gets how many CPUs now, and why the others wait
+     parallel.py         # pure: the count a command line asks for, and the line that fits
+     alive.py            # is anything of this reservation left: lock file, process list
+     host_compute.py     # HostCompute port, its file adapter, and the claim the callers share
+   command_prefix.py     # the options of env, nice, uv run and fr hosts run, for both readers
~   stations/model.py     # its strict reader of versioned files also reads compute.yaml
~   file_lock.py          # opens a lock file without creating it; retries a create on macOS
~   ci_env.py             # on_ci_runner: CI alone is no CI in an omp shell
+   commands/hosts_run_cmd.py       # fr hosts run
+   commands/hosts_compute_cmd.py   # the CPU part of capacity and release
~   commands/hosts_capacity_cmd.py  # shows the count it can read beside the other's error
~   verification/walk.py            # holds up to 2 CPUs; reads its plan again after the wait
~   harness/long_commands.py        # tells agents to use fr hosts run
~   run/telemetry.py                # reads the program behind fr hosts run
~ plugins/super-fr/hooks/lib/fr-approval-command.sh  # judges the command behind it
~ packages/fr-harness-core/src/approval.ts           # the same for OpenCode and omp
~ tests/conftest.py                 # this repo's pytest -n reserves for itself
+ tests/scenarios/host-compute.sh   # the whole of it with real processes
~ docs/host-capacity.md             # the operator page
```

```text
claim:  lock ledger -> a hold whose lock is not held? -> no: decide, write
                                                -> yes: read processes twice, free what ended,
                                                        decide, write
run:    granted N -> fit the command line to N -> exec it, the lock's descriptor kept open
end:    lock free, no process carries the id, nothing nested left -> the next claim frees it
```
