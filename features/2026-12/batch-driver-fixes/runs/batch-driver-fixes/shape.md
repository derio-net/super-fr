What wakes a paced pass, after the change:

```text
forge unchanged, last full pass under 15 minutes old:
  no queue change, no open train        -> quiet, the same probes as before
  the repo's queue mark changed         -> partial: reads that repo, plans its queue
  a train slot's checks changed         -> partial: lands the train or hands it back
  a build or landing did not go through -> partial: tries it again
```

Where it lives:

```diff
  packages/fr/src/fr/triage/
~   probe.py                  # queue_marks, retries_owed, train_tips; plan_pass takes one `always` set
~   pacing.py                 # reads a repo whose mark changed; stores the marks of what a pass read
~   pacing_state.py           # queue_marks in pacing.json
~   queue_exec.py             # QueueExecutor.retry: a build or landing to try again
~   wave_queue.py             # Replay.retried
~   wave_driver_queue.py      # _unread_repos; _settled and _record_pass use it; the executor's clock
~   wave_driver_execute.py    # hands them what was read and which executors ran
~   wave_driver_ports.py      # their protocol stubs
~   wave_driver_reads.py      # probes the fresh conflict sessions on their runners
~   handback_rules.py         # fresh_sessions
~   batch_drive.py            # step 5 closes them
~   drift.py                  # an idle or done session is re-homed
~   batch.py, wave_overlap.py # cited_paths: no issue citation, known repo or origin/ ref
~   move_blockers.py          # covers: only scopes that cover the product are read
~   checkouts.py              # quiet_toplevel is gone
~   wave_driver_{archive,recovery}.py  # the clock port
~ packages/fr/src/fr/commands/triage_batch_cmd.py  # the notice names the driver's own clone
~ packages/fr/src/fr/commands/triage_cmd.py        # plan_paced_pass hands over marks and tips
~ tests/unit/test_tripwire_drive_pass_boundary.py  # operator_entries.py; no system clock
```
