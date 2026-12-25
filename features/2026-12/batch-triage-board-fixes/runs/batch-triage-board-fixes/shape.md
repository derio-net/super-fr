The board takes three live answers from the driver's own rules. The driver hands over its pass's
answers; any other render reads them live.

```text
driver pass
  snapshot()  ->  _remember_board()              # triage/wave_driver_snapshot.py
  write_board / write_backlog(reads=board_reads())
other renders: fr triage batches, backlog, queue list; a stopped driver's last page
  triage_kanban_cmd.board_reads()  ->  read_board()   # triage/board_reads.py
    first label      who added it      untrusted_label
    red PR           base, check runs  gates_for, read_verdict
    configured queue git settings      refuse_unattended_under_ask
both  ->  BoardReads(approvals, reruns, holds, notes, heads)
  drive_snapshot(reads=)  ->  verdict, column, card, queue line, Needs you now
```

```diff
  packages/fr/src/fr/
    cli.py                      # takes triage_app from commands/triage.py
    commands/
+     triage.py                 # registers every triage command module
      triage_cmd.py             # fail_forge, collect_into(before_write=); imports no sibling at load
      triage_admit_cmd.py       # reads its key through issue_ref
      triage_issue_cmd.py       # reads its ref through issue_ref
      triage_kanban_cmd.py      # board_reads; the watch looks for a driver at every step
      triage_queue_cmd.py       # queue list uses board_reads, notes on stderr
    triage/
+     board_reads.py            # BoardReads and read_board
+     ci_none.py                # ci_none_at, ci_is_none, out of triage_batch_cmd
+     issue_ref.py              # IssueRef, parse_issue_ref, check_host
      views.py, kanban.py       # take reads
      lanes.py                  # lane_of takes the judged approval and the driver's re-run
      wave_queue.py             # QueueConfig.hold: nothing admitted, one queue-held action
      readiness.py              # a held repo admits nothing; a re-run is the driver's move
      kanban_render.py, history.py  # the queue report scrolls in its own box
      path_match.py             # shared_paths looks suffixes up
```
