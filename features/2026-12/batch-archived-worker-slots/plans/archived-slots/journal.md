<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-archived-worker-slots--archived-slots

<!-- fr:journal kind=decision scope=plan id=one-phase created=2026-12-31T09:42:01+00:00 -->
### one-phase · decision · One phase: the pages' notes are built from the driver's own rule of which batches are still looked at

<!-- fr:journal kind=decision scope=plan id=x2383-unread-shape created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-unread-shape · decision · Unread carries fr's words (cause) and the runner's own text (said) apart (phase 1)

`page_notes.Unread(runner, cause, batches, said)`: `cause` is fr's wording of what failed
(could not be loaded, cannot report session status, refused to report sessions, failed to
report sessions, could not read the session); `said` is the runner's own text, quoted in the
details as the runner's, with one remark that its advice is for new work (R8). The driver
record's unknown causes join the warning as "the driver's last reading: <cause>".

<!-- fr:journal kind=decision scope=plan id=x2383-looked-at created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-looked-at · decision · drive_limits.looked_at gives why a batch is read (in flight, recent, watched); candidates and both pages use it (phase 1)

session_notes needs to tell a watched batch (past its 24 hours) from one that keeps its
slot, and to put an archived watched batch under R9, so the one rule returns a reason per
batch; `candidates` filters by it. `page_notes.warns` is the one test both the notes and
the R11 fallback use. session_notes takes `archived` as an extra argument.

<!-- fr:journal kind=decision scope=plan id=x2383-session-statuses-gone created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-session-statuses-gone · decision · triage_kanban_cmd.session_statuses removed; its tests read read_sessions (phase 1)

It had no production caller and only returned the old sentences. `lost_notes` (a failed
read of a runner's own notes) stays a plain warning, worded in page_notes.

<!-- fr:journal kind=discovery scope=plan id=x2383-old-rules-fail created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-old-rules-fail · discovery · The scenario fails with the two rules taken back (phase 1)

With `event.archived is not None` dropped from closeout_of and `is_record` dropped from
_last_at, tests/scenarios/archived-worker-slots.sh fails on pass 1: "adopt a1: archived on
the default branch already", "adopt a2: ...", and "held new: the worker limit
(--max-workers 2) is full: a1 (state unknown: runner `herdr` ...), a2 (...), work
(working)". Both rules were restored and the scenario passes again.

<!-- fr:journal kind=discovery scope=plan id=x2383-fake-gh created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-fake-gh · discovery · The shared fake gh gained merged_prs and a member state, additive keys (phase 1)

merge-train-label-gate/bin/gh serves `merged_prs` (in the list, by number, files, reviews)
from #1080's captures with the world's facts, including created_at: a PR opened before the
batch's dispatch is not the batch's. A member may be `state: closed`. Worlds without the
keys are served as before. The fake gh runs under `python3` on PATH and needs 3.11+
(`datetime.UTC`); under `uv run` the venv's python is first.

<!-- fr:journal kind=discovery scope=plan id=x2383-claims-repeat created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-claims-repeat · discovery · The repeated claims_released events came from the repeated adoption (phase 1)

claims._released_keys resets on any other event, so each re-adoption made the claims owed a
release again. With closeout_of final, a batch adopted once releases its claims once (unit:
test_a_closed_collected_closeout_not_yet_archived_is_adopted_once).

<!-- fr:journal kind=discovery scope=plan id=x2383-shots-fixes created=2026-12-31T12:01:57+00:00 phase=1 -->
### x2383-shots-fixes · discovery · The screenshots showed three faults in the notes, fixed in e791d0f4a6 (phase 1)

Amber text on the light page read at low contrast, the notes ran together, and the limits
line gave the record's time with microseconds. A warning's text is now in the ink with an
amber bar beside it and the word "Warning", information is muted with a grey bar, notes
stand 6px apart, and the limits line says `2026-12-31 11:45 UTC`
(tests/unit/test_triage_shell.py, test_triage_drive_limits_record.py hold them).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-31T12:01:57+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

closeout_of changed one condition and its docstring; nothing else in batch_drive.py moved, and the module stays within its budget (1,422 of 1,430 lines)
