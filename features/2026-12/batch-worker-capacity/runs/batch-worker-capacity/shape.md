```diff
  packages/fr/src/fr/triage/
+   drive_limits.py          # pure: outstanding, active_workers, hold, the words, drive-limits.json
+   wave_driver_slots.py     # mixin: reads the workers, counts each start, the record, the quiet wake
    batch_drive.py           # Snapshot.drive/max_workers/workers/failed_starts; start_order; step 4 asks hold
-     cap_occupants
    wave_driver_execute.py   # _drift first, then the queue and the actions; _act passes no count
    wave_driver_recovery.py  # _read_session: a batch being re-homed takes no hand-back
    wave_driver_snapshot.py, wave_driver_queue.py, wave_driver_archive.py, wave_driver_ports.py
+   runner_ready.py          # may this runner take the batch now: a refusal or a raise is RunnerDispatchError
    batch_dispatch.py        # asks it before the first forge write
    drift.py, pacing.py      # the re-homed driver keeps both limits; a freed slot wakes held repos
    views.py, kanban.py, render.py  # plan with the record's limits and order
  packages/fr/src/fr/commands/triage_*.py  # --max-workers; pages and drive status read the record
  packages/fr-dispatch/src/fr_dispatch/
+   protocols.py RehomeTracker      # optional: does the runner still hold a pending re-home
-   protocols.py SessionActivity    # background work comes from SessionObserver alone
  packages/fr-herdr/src/fr_herdr/runner.py  # the classic runner is a SessionObserver; an unread pane has a cause
  packages/fr-claude-cloud/src/fr_claude_cloud/runner.py  # implements it over its mailbox
+ tests/scenarios/drive-limits.sh   # the installed `batch drive` on a disposable scope
```

```text
one pass
  read each runner's sessions  ->  active workers (an unread one keeps its slot; past 24 hours it does not)
  plan: prerequisites, claim, intake  ->  outstanding < --max-inflight and workers < --max-workers
  re-home, queue, hand-backs   ->  each takes a worker slot at once
  start: count again           ->  held (names the limit) | started | not started (no slot, next batch tries)
  write drive-limits.json      ->  Batches page, Next up, drive status, the next quiet pass
```
