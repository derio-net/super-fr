```diff
  packages/fr/src/fr/
    capacity/
~     parallel.py         # also the line for a program whose workers fr does not know, and
~                         #   whether fr hosts run fills in a {cpus} of fast_tier
+     cpu_time.py         # one reading of every process: parent, start, CPU time, ids
+     use.py              # pure: who belongs, CPUs used, over / within / measuring / unknown
+     use_file.py         # compute/<id>.use.json and the helper's own lock
+     watch.py            # the helper: starts, reads, warns once, ends with the command
~     host_compute.py     # the use of each hold in the snapshot; sweeps its files
~     alive.py            # its id parsing is shared with cpu_time.py
~   commands/hosts_run_cmd.py       # prints the line, starts the helper, then execs
~   commands/hosts_compute_cmd.py   # shows the use of each holder, text and --json
~   harness/long_commands.py        # the briefs' rule covers custom parallel work
~   run/ci_evidence.py, run/brief.py  # {cpus} in fast_tier behind fr hosts run --cpus
~ tests/conftest.py                 # no test leaves a helper behind
+ tests/scenarios/host-overuse.sh   # both halves with the installed fr; shares
+                                   #   fixtures/host_workers.py with host-compute.sh
~ docs/host-capacity.md             # the operator page
```

```text
fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'
  granted 5 of 9
  start(helper) -> ready        the command's pid is still fr
  exec node sweep.cjs pages 5
      helper, every 10 s: list processes -> who belongs -> CPU time since the last reading
        60 s average above the limit, and 3/4 of it above  -> one line on stderr
        60 s at or under the limit                         -> one line, if the first was written
        cannot see (container, failed reading, long gap)   -> unknown, no line
  node ends -> helper lets go of stderr at once, ends when nothing of the command is left
```
