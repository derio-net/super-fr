```diff
  packages/fr/src/fr/triage/
    batch_drive.py           # closeout_of: an event recorded as archived is final
    drive_limits.py          # is_record: archive and claim records are no activity; looked_at: which
                             #   batches are still read, and why; landing_archived; one cause, one entry
-     page_notes
+   page_notes.py            # pure: Note, Unread, session_notes, limits_notes, fallback_note, notes_html
    wave_driver_slots.py     # calls drive_limits.landings
    session_watch.py         # page_record: the fallback note is information
    shell.py                 # page_shell renders Note: warning or information
    kanban_render.py, render.py  # their notes may be Note
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py     # read_sessions gives Unread; session_page_notes; both pages use it
-     session_statuses, notes_only
    triage_cmd.py            # Overview asks every runner, and gives the same notes
  tests/scenarios/
+   archived-worker-slots.sh # the installed driver: mixed runners, three passes, both pages
    fixtures/merge-train-label-gate/bin/gh  # can serve merged pull requests
```

```text
a session cannot be read
  the driver still looks at the batch?   (in flight | 24 h from a real event | last seen working)
    yes  -> Warning, before the routine notes: who could not read which batch, its cost, what to do
    no, or its landing is archived and past the 24 h
         -> information: no worker slot, no action needed
  each error once on the page, in details that stay open over a reload
```
