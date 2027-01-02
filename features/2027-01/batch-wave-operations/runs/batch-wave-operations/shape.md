What was delivered: three new modules under `packages/fr/src/fr/triage/`; the Batches page is now Operations.

```diff
  packages/fr/src/fr/triage/
+   operations.py         # Flow's model: STAGES, PARTIES, build_flow; pure
+   operations_render.py  # render_operations: Flow, the Kanban, the sections, batch_record
+   operations_copy.py    # Shared: the sources no session fills, which the copy is made from
    components.py         # PAGES: Operations, its file and its old names
    kanban.py             # Card: also why it needs you, and the needs Overview lists for it
    kanban_render.py      # the board as one view of Operations; a card expands in place
    readiness.py          # Readiness.mover: whose move the verdict says it is, as a value
    views.py              # needs_you: read by Overview and by PARTIES
    inspector.py          # opens a batch: Summary, Session, CI, Timeline
    drive_log.py          # folds the driver's routine lines
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py  # `fr triage operations`; batches and board stay as old names
+ tests/scenarios/triage-operations.sh
```

Where the page and the published copy part:

```text
Shared (forge, git, ranking, queue, claims)
  ├─ + session statuses, activity record, dwell ledger, limits, driver's log
  │     → build_board → build_flow → operations.html
  └─ nothing added
        → build_board → build_flow(published) → the copy, made only for a `publish` command

PARTIES, first row that holds: the party, its time and its next action;
  the copy uses only the rows marked for it, else `not shown`
```
