The driver proves every prerequisite's landing, then the worker's own fr checks the checkout again.

```mermaid
sequenceDiagram
  participant D as driver
  participant O as origin
  participant C as clone
  participant W as worker
  D->>D: dependency_gate: stage, waiver, ops-post
  D->>O: fetch, read each merge commit
  D->>C: prove: default branch and start hold every landing?
  alt local runner
    D->>C: ensure_start: record the landings, make the branch if there is no start
  end
  D->>W: launch, the brief names the commits and --requires
  W->>W: fr isolation up, fr run start check the record
  Note over W: refused if its checkout lacks a landing
```

```diff
  packages/fr/src/fr/
    isolation/
+     requires.py            # the landings a branch requires: record, read, check, the way out
      branchrefs.py          # cold_start_base: where a new branch starts
      local.py, external.py  # up: refuse a start that lacks a landing
    run/workspace.py         # fr run start: the same check
    triage/
+     prerequisites.py       # the one gate and proof for the pass, dispatch, adopt and the pages
+     cloud_brief.py         # the cloud preflight text
      batch.py               # dependency_state: stage, waiver and ops-post in one rule
      model.py               # Batch.waivers, judgements schema 21
      pacing.py              # a standing hold is asked again for 10 passes
      batch_dispatch.py, batch_adopt.py   # prove first, record, then launch or adopt
      wave_driver_reads.py, batch_drive.py  # held or blocked instead of dispatch
      board_reads.py, views.py, kanban.py  # the same answer on the pages
    commands/
      isolation_cmd.py       # up --requires
+     triage_waive_cmd.py    # batch waive
```
