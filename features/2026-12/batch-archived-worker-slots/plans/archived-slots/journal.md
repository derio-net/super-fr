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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The session warning says its card shows unknown and keeps a worker slot when the page or the driver did read the session (phase 1)

page_notes.py joined page and driver readings under one sentence.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The same error text appears twice on a page: in the warning and the information note, and in the warning and the limits' details (R10) (phase 1)

Each note collected its causes alone.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Runner could not be read, only for N batches out of flight, is false when the warning above names the same runner for a live batch (phase 1)

Also wrong grammar for one batch.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A batch dispatched again after its archive counts as archived, so its warning becomes no action needed once it is only watched (phase 1)

session_page_notes read the latest close-out event whatever dispatch follows it.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · With free room the limits line still says the driver starts the next batch when a slot frees (phase 1)

The clause was unconditional.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The re-homes ledger warning blames the session read, and can name a batch that the session warning names too (phase 1)

One sentence served two causes.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · On Batches the live-session warning comes after all routine warnings and can be missed (phase 1)

write_board added the session notes last.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · fr-wave-driver.md gives an incomplete list of the events that count for 24 hours and leaves out warning cases (phase 1)

R13.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The scenario named by row archived-closeout-final never walks a close-out that is not yet archived (R2) (phase 1)

Only unit tests covered R2.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=out -->
### p1-r10 · finding [open] (reviewer: out of scope) · session_tabs.pass_items tests closeout.archived for truth, so batches archived with 0 are still shown on every pass (phase 1)

packages/fr/src/fr/triage/session_tabs.py: `closeout.archived` is 0 for an adoption and for every in-process close-out (ARCHIVED_BY_UNKNOWN_PR), so those archived batches are still passed to the runner's show_sessions on every pass, against the function's docstring. Smallest fix: `closeout.archived is not None`.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · The same error text still appears twice, in the information note and in the limits' details, when the record holds a finished batch as state unknown (R10) (phase 1)

Raised by the first fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-31T13:00:29+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · The session warning says the runner named in the details when the driver's cause names no runner, and omits that the card shows unknown there (phase 1)

Raised by the first fix check.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-31T13:00:29+00:00 phase=1 -->
### review-phase-1 · review · Independent review of phase 1: p1-r1 to p1-r12, eleven fixed over two fix checks, one out of scope (phase 1)

Phase1Review read the whole diff, took both rules back in a scratch copy (7 of 8 new driver tests
fail there; the eighth guards behaviour that did not change), and re-ran the capture into shots of
its own. It found the slot and adoption rules correct; its findings are about the notes, one page
and the scenario. Phase1FixCheck found p1-r1 to p1-r9 fixed and raised p1-r11 and p1-r12.
Phase1FixCheck2 found both fixed and raised nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The session warning says its card shows unknown and keeps a worker slot when the page or the driver did read the session (phase 1)

The warning says who could not read which batch, speaks of the card only when it shows unknown, and of a slot only as the driver's record counts it.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The same error text appears twice on a page: in the warning and the information note, and in the warning and the limits' details (R10) (phase 1)

A cause that a note above gives is not repeated; the scenario counts the error once on each page.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Runner could not be read, only for N batches out of flight, is false when the warning above names the same runner for a live batch (phase 1)

The line says `also could not be read for` when the warning names the runner too.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A batch dispatched again after its archive counts as archived, so its warning becomes no action needed once it is only watched (phase 1)

drive_limits.landing_archived stops at the latest dispatch.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: With free room the limits line still says the driver starts the next batch when a slot frees (phase 1)

The clause appears only when a limit is full.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The re-homes ledger warning blames the session read, and can name a batch that the session warning names too (phase 1)

The ledger has a sentence of its own and leaves out a batch the session warning names.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: On Batches the live-session warning comes after all routine warnings and can be missed (phase 1)

The session notes come first on both pages; on Batches only a stopped driver stands before them.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: fr-wave-driver.md gives an incomplete list of the events that count for 24 hours and leaves out warning cases (phase 1)

The page says that every event counts except two records, and names the other cases.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The scenario named by row archived-closeout-final never walks a close-out that is not yet archived (R2) (phase 1)

The scenario has a batch adopted once and one that stays owed.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=open resolves=p1-r10 out_of_scope=true -->
### p1-r10-resolved · finding [out-of-scope] · resolves p1-r10: session_tabs.pass_items tests closeout.archived for truth, so batches archived with 0 are still shown on every pass (phase 1)

The same line is on origin/main and this change does not touch it.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: The same error text still appears twice, in the information note and in the limits' details, when the record holds a finished batch as state unknown (R10) (phase 1)

limits_notes also compares with the runner's own quoted text.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-31T13:00:29+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: The session warning says the runner named in the details when the driver's cause names no runner, and omits that the card shows unknown there (phase 1)

The advice names no runner it does not know, and a status of unknown no longer counts as shown.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md gives the wrong rule for warning or information

An archived batch past its 24 hours is information though still looked at, and the information line also appears beside a warning on the same runner.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md says an unread batch always keeps a worker slot

The warning can say it held none, and the repo and ledger causes keep one only in flight.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md says every warning is amber and needs action

Every plain-text note is a warning, some need nothing, and only the bar is amber.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md says each cause is in details that open

The repo, ledger and unreadable-limits warnings give it in their text and have no details.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · herdr-control-sessions.md is stamped as true but says an unread item always keeps its slot

Past the 24 hours it holds none, and the stamp's own wording is wrong for a watched batch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · shape.md says the session warning is first on the page

Overview puts collect and judgement warnings before it, and Batches a stopped driver.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-31T13:18:57+00:00 state=open review_scope=out -->
### l-docs-accuracy-r7 · finding [open] (reviewer: out of scope) · herdr-control-sessions.md says archived batches are left out of the tab pass; session_tabs.py still shows those archived with 0

The page side of p1-r10: docs/herdr-control-sessions.md:264 is right as written once session_tabs.py:100 tests `closeout.archived is not None`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-31T13:18:57+00:00 state=open review_scope=out -->
### l-docs-accuracy-r8 · finding [open] (reviewer: out of scope) · fr-triage.md says the background pill is read from the herdr runner; the herdr-core runner reports it too

docs/explainers/fr-triage.md:517-518; packages/fr-herdr/src/fr_herdr/hc_runner.py:199. Smallest fix: `read from the herdr and herdr-core runners`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · The page and the session warning say a batch past its 24 hours holds no slot also when the driver read it as working

Raised by the first fix check: the warning contradicted the limits note.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · fr-wave-driver.md says a warning says what fr could not read or do; some report a state fr found

Raised by the first fix check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-31T13:18:57+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · The information line can say the driver read a session that it did not read

Raised by a fix check: _read_active took every counted word but state unknown as a read.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-31T13:18:57+00:00 -->
### lens-review · review · Docs accuracy lens over the whole diff: r1 to r11, nine fixed, two out of scope

LensDocsAccuracy read the wave driver page, the AGENTS.md section and the stamped pages. LensFixCheck
found r1 to r6 fixed and raised r9 and r10. LensFixCheck2 found those fixed, raised r11 and called a
re-wrapped line in docs/herdr-control-sessions.md unrelated: the whole change was taken back
(ad7cffc137) and made again without it. LensFixCheck3 found r9 to r11 fixed and raised nothing.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-wave-driver.md gives the wrong rule for warning or information

The page gives the archived case and the shared runner.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md says an unread batch always keeps a worker slot

The page splits the slot cases; the repo and ledger causes say while in flight.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-wave-driver.md says every warning is amber and needs action

An amber bar, and may need you to act.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md says each cause is in details that open

The sentence is about the error behind an unread session.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: herdr-control-sessions.md is stamped as true but says an unread item always keeps its slot

The page is edited and links the 24 hours; its stamp is gone.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: shape.md says the session warning is first on the page

The shape says before the routine notes.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-31T13:18:57+00:00 state=open resolves=l-docs-accuracy-r7 out_of_scope=true -->
### l-docs-accuracy-r7-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r7: herdr-control-sessions.md says archived batches are left out of the tab pass; session_tabs.py still shows those archived with 0

The line in session_tabs.py is on origin/main and not touched here; it is the page side of p1-r10.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-31T13:18:57+00:00 state=open resolves=l-docs-accuracy-r8 out_of_scope=true -->
### l-docs-accuracy-r8-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r8: fr-triage.md says the background pill is read from the herdr runner; the herdr-core runner reports it too

The sentence is on origin/main and this change does not touch the background pill.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: The page and the session warning say a batch past its 24 hours holds no slot also when the driver read it as working

Both notes read the driver's record before they speak of a slot; the page says the same.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: fr-wave-driver.md says a warning says what fr could not read or do; some report a state fr found

Adds: or what it found out of order.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-31T13:18:57+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: The information line can say the driver read a session that it did not read

Only working, waiting for an answer and blocked count as a read.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved-2 created=2026-12-31T13:35:59+00:00 phase=1 state=open resolves=p1-r10 tracked_by=https://github.com/derio-net/super-fr/issues/2388 -->
### p1-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2388] · resolves p1-r10: session_tabs.pass_items tests closeout.archived for truth, so batches archived with 0 are still shown on every pass (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2388.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved-2 created=2026-12-31T13:35:59+00:00 state=open resolves=l-docs-accuracy-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2389 -->
### l-docs-accuracy-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2389] · resolves l-docs-accuracy-r8: fr-triage.md says the background pill is read from the herdr runner; the herdr-core runner reports it too

Filed at deliver as https://github.com/derio-net/super-fr/issues/2389.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved-2 created=2026-12-31T13:53:32+00:00 state=open resolves=l-docs-accuracy-r7 tracked_by=derio-net/super-fr#2388 -->
### l-docs-accuracy-r7-resolved-2 · finding [deferred → derio-net/super-fr#2388] · resolves l-docs-accuracy-r7: herdr-control-sessions.md says archived batches are left out of the tab pass; session_tabs.py still shows those archived with 0

The page side of p1-r10: the page is right as written once the one-line fix of that issue lands.
