```diff
  packages/fr-dispatch/src/fr_dispatch/protocols.py   # optional runner protocols
+   SessionObservation, SessionObserver, AlertDelivery, OrchestratorAlerter
  packages/fr-herdr/src/fr_herdr/
+   hc_alert.py             # find the orchestrator, guard, one hc send
    hc_session.py           # input_empty() per harness; errors never hold a question's text
    hc_runner.py            # observe_sessions, alert_orchestrator; notes give the kind alone
  packages/fr/src/fr/triage/
+   activity.py             # pure: record, observe(), due(), activities(), breakdown()
+   session_watch.py        # publish(), tick(), the 15 s thread, the notice thread
    wave_driver_execute.py  # hands the batches in flight to the watch; the breakdown
    views.py, kanban_render.py, render.py   # operator-wait rows, the card's facts
    scope_config.py         # the `alert` command
    supervise.py            # waits longer than a watch may take to stop
  packages/fr/src/fr/commands/
    triage_drive_loop.py    # the watch lives inside drive.lock
    triage_drive_cmd.py     # drive status: facts, waits, the orchestrator
    triage_kanban_cmd.py    # pages observe the record in memory
```

```mermaid
sequenceDiagram
  participant P as driver pass
  participant W as SessionWatch thread
  participant N as notice thread
  participant H as HerdrCoreRunner
  P->>W: publish(batches in flight)
  W->>H: observe_sessions, every 15 s
  H-->>W: blocked, question, since
  W->>W: observe, due, save the intent
  W->>N: one message for all waits due
  N->>H: alert_orchestrator (sends only into an empty box)
  H-->>N: delivered, undelivered or unsure, with the reason
  N->>W: the outcome, in memory, and a wake
  W->>W: settle and save (the only writer of activity.json)
  W->>N: a second job, if owed: the alert command
```
