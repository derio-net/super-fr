<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-operator-wait-alerts--operator-waits

<!-- fr:journal kind=decision scope=plan id=p1-activity-not-fr-dispatch created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-activity-not-fr-dispatch · decision · activity.py keeps its own Seen; the soft point converts SessionObservation (phase 1)

`fr` may import `fr_dispatch` only at its soft points (test_import_direction), so
`fr.triage.activity.Seen` mirrors `SessionObservation` and the conversion (`seen_of`,
`session_reader`, `read_sessions`' `observed`) lives in `triage_kanban_cmd`. The watcher and
the pages read a runner through an `activity.Reader` callable.

<!-- fr:journal kind=decision scope=plan id=p1-reopen-needs-a-runner-time created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-reopen-needs-a-runner-time · decision · Only a wait with a runner time can come back as the same wait (phase 1)

R6 keeps the age of a wait that ended wrongly and comes back as the same question. Without
a runner time the identity is item, handle and reason "for as long as the block lasts", so a
block seen again after a positive end is a new wait: fr cannot tell it from a new question.

<!-- fr:journal kind=decision scope=plan id=p1-unknown-status-is-no-read created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-unknown-status-is-no-read · decision · A status read as `unknown` is treated as a failed read (phase 1)

It changes no fact and ends no wait (R6); the session keeps its last good observation and
shows `last seen <time>`. A blocked status with no reason is a positive read and ends a wait
as `blocked, reason unknown`.

<!-- fr:journal kind=decision scope=plan id=p1-gone-only-batch-and-closeout created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-gone-only-batch-and-closeout · decision · `session gone` is said of the batch's and the close-out's session only (phase 1)

A fresh conflict or archive-conflict session that finished is no news; their waits and
their other facts are still read.

<!-- fr:journal kind=decision scope=plan id=p1-readers-load-in-the-pass-thread created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-readers-load-in-the-pass-thread · decision · The watcher's runner readers are loaded in the pass's thread (phase 1)

`try_load` swaps the error console to capture a refusal, which is not safe from a second
thread, so `SessionWatch` resolves each runner's reader when it starts (from the record) and
on each `publish`; the thread only calls readers. Readers ask no preflight, like the driver's
own status reads, and a runner that cannot report status is read as "cannot say" (unknown
facts), never a warning.

<!-- fr:journal kind=decision scope=plan id=p1-plan-mode-reads-sessions created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-plan-mode-reads-sessions · decision · Plan mode and `--once` look at the sessions once, at the end of the pass (phase 1)

R19: a run without `--yes` shows the current state where it can read it, and saves nothing
(`SessionWatch(write=False)`). The summary line carries the breakdown in every mode, so the
four drive tests that pinned the bare counts now pin `in flight N (<breakdown>)`. The idle
probe tests (test_triage_batch_drive_idle) pin the idle probe's reads alone and stub the
watch's runner out.

<!-- fr:journal kind=decision scope=plan id=p1-board-probes-fresh-sessions created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-board-probes-fresh-sessions · decision · The board probes every session of a batch through `session_items` (phase 1)

T3.S3: `_probes` and the watcher share `session_watch.session_items`, so the board now also
reads a batch's fresh conflict and archive-conflict sessions (their waits reach Needs you
now); the batch's and close-out's ids are unchanged.

<!-- fr:journal kind=decision scope=plan id=p1-breakdown-wording created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-breakdown-wording · decision · Breakdown groups follow the table order, the waits last with the longest (phase 1)

`1 working, 3 wait for your answer, longest 17h 2m`, as the spec's example; a counted batch
the record lacks is `unknown`, and with no session read for 5 minutes every batch is
(`N unknown: no session read for 7m`). The groups are cut to `Summary.in_flight`, waits
first, so they always add up.

<!-- fr:journal kind=discovery scope=plan id=p1-backlog-asks-observers created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-backlog-asks-observers · discovery · The Backlog page now asks a runner that observes, not only one that gives notes (phase 1)

`read_sessions(notes_only=True)` skipped every runner without `SessionNotes`; a
`SessionObserver` is asked too, since its open waits are Needs you now rows.

<!-- fr:journal kind=discovery scope=plan id=p1-question-capture created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-question-capture · discovery · Captured: omp's open ask form in a disposable hc core (phase 1)

`tests/fixtures/hc/omp-blocked-question.json` (hc 0.1.23, omp 19.8): `status.state:
blocked`, `status.kind: question`, `status.msg` the question's text, `status_ms` the time
the form opened and unchanged while it stays open. Taken in a core of its own (HC_SESSION
and scratch XDG_* in a script), stopped afterwards; the operator's core was not touched.

<!-- fr:journal kind=discovery scope=plan id=p1-docs-owed-phase-2 created=2026-12-29T10:18:45+00:00 phase=1 -->
### p1-docs-owed-phase-2 · discovery · Docs for the facts and `drive status`' new lines are owed by phase 2 (phase 1)

Phase 1 changes paths that docs pages cover (triage pages, the driver); per the plan the
pages (R20) are written in phase 2, which must edit or stamp them for `fr docs check`.
