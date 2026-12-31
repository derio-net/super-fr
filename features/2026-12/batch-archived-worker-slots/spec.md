---
fr_schema: 4
---
# An archived close-out is final, holds no worker slot, and Batches says what needs action

## Background

In wave 40 the driver counted six workers while four sessions worked (super-fr#2383). The other two
were `consumer-delivery` (wave 20) and `opencode-child-guard` (wave 28), both archived weeks ago.

What the code does today:

- Both batches were closed out by a collected close-out whose PR was closed without merging. Their
  archive then reached the default branch another way. The driver adopted that: it appended the
  batch's `closeout` event again with `archived: 0` (`ARCHIVED_BY_UNKNOWN_PR`), a copy that keeps
  `archive`, the closed PR's branch.
- `closeout_of` (`packages/fr/src/fr/triage/batch_drive.py`) answers "no close-out, so one is owed"
  for an event that names a collected close-out whose PR was closed unmerged. It does not look at
  `archived`. So each pass finds the batch owed, finds it archived, and adopts it again. The two
  batches hold 2,976 and 2,022 `closeout` events.
- `drive_limits.candidates` and `active_workers` look at a batch that is no longer in flight for 24
  hours from its landing or its last event, of any kind. Each repeated event starts those 24 hours
  again. The old runner, `herdr`, cannot be read on this host, so both sessions stay
  `state unknown` and each holds a worker slot.
- The Batches page puts every note in one amber list (`shell.page_shell`). `read_sessions`
  (`commands/triage_kanban_cmd.py`) asks each runner about the sessions of every batch the state
  holds, finished ones too, and says of a runner that refuses only that "its sessions show unknown",
  with the runner's own advice to switch to another one. The line on the limits is in the same list
  and repeats one socket error for each batch. No line says which batches it is about or whether to act.

## Requirements

| ID | Requirement |
|---|---|
| R1 | A batch whose latest close-out event is recorded as archived is closed out for that landing. No later pass, and no driver started later on the same state, adopts it, closes it out or appends another event for it. This holds whatever became of the PR that the event's branch names. What a batch owes that is dispatched and lands a second time is as today. |
| R2 | A close-out event that is not recorded as archived and names a collected close-out whose PR was closed unmerged still leaves the batch owed a close-out, as today. Once the archive is found on the default branch, it is adopted once. |
| R3 | A record that a batch was archived, or that its claims were released, is no sign of a worker. It never makes a batch's worker looked at, nor extends the time it is looked at. The landing, a dispatch, a close-out that a runner started, a hand-back, a replacement, a cancel and every other event count as today. A close-out made in the driver's own process or by hand starts no session, so its record is only the record of an archive. |
| R4 | A state that already holds repeated archive records needs no edit: from the first pass on, those batches hold no worker slot because of the records. fr neither rewrites nor removes the old records. |
| R5 | These keep their slot as today: a batch in flight whose session cannot be read; a batch that landed, was cancelled or had a close-out started by a runner in the last 24 hours and whose session cannot be read; a worker that works or is blocked; one started or handed work under 5 minutes ago; and a batch dispatched again after its archive. |
| R6 | The limits the driver dispatches by, `fr triage drive status`, the Batches page and Overview show the same counts from the same reading. |
| R7 | Batches and Overview separate warnings from information. A warning is marked as one in words and in colour. The limits and their counts are information, also when a limit is full or no driver has run on this host, and say that no action is needed. A record of the limits that is there and cannot be read is a warning. |
| R8 | When a session that the driver looks at (R5) cannot be read, there is a warning. It names each affected batch with its wave, says what that costs, and says what to do. The cost: its card shows unknown, and the batch keeps a worker slot while it is in flight or inside the 24 hours. A batch past them that was last seen working or blocked holds no slot, and the warning says that it is read again on the next pass. What fr itself says never advises switching the runner or dispatching again, since the session may still work. A runner's own text is quoted in the details as the runner's, with the remark that any advice in it is for new work and does not move a running session. |
| R9 | A session that cannot be read gives no warning when the driver no longer looks at its batch, or when the batch is archived and past its 24 hours, also if an earlier reading once saw it working. One line of information says that the runner could not be read, that it is only about batches out of flight for over 24 hours, and that no action is needed. The batches and the cause are in details that the reader opens. |
| R10 | An underlying error is given once for each distinct text, in details that the reader opens, whatever the number of batches it is about. `fr triage drive status` too gives a repeated cause once, with the batches it is about. |
| R11 | The note that a page shows the driver's record in place of sessions it could not read appears only when a session of R8 is among them, and is information. |
| R12 | The other notes of both pages stay as they are, as warnings. The board's layout, cards and columns do not change. |
| R13 | `docs/explainers/fr-wave-driver.md` says which events count for the 24 hours, and what the pages' warnings and information mean. |

## Design

### One close-out, once

`closeout_of` returns the event as soon as its `archived` is set, before it looks at the collected
marker. Both callers, `drive_pass` step 2 and the snapshot (`wave_driver_snapshot.py`), then treat the
batch as closed out. The snapshot reads nothing more for it, so the pass also saves two reads for
each such batch. Nothing is remembered in the process, so a restart gives the same answer.

### What counts as a worker's last event

`drive_limits._last_at`, the one place the 24 hours are measured from, leaves out `closeout` events
whose `archived` is set and `claims_released` events. Both callers, `candidates` and
`active_workers`, use it. A close-out that a runner started has its own event without `archived`, so
a close-out session still counts for 24 hours from its start.

The exclusion is by event kind and not "a repeat of an earlier event": the first record of an archive
says no more about a worker than the second.

### The notes

A new pure module, `fr/triage/page_notes.py`, holds:

- `Note`: `key`, `kind` (`warning` or `info`), `text`, and `details`, a tuple of lines. Its HTML,
  `notes_html`, escapes everything, puts warnings before information, starts a warning with the word
  "Warning", and renders `details` as a closed `<details>`. `key` is a constant that says what the note
  is about, never made from its text, its batches or its place. There is one note for each key: all
  unread sessions of R8 share one, whatever their runners, and those of R9 another.
- `Unread`: a runner, a cause, and the batches whose sessions it could not read. `read_sessions`
  returns these (`SessionReads.unread`) where today it writes sentences.
- `session_notes(unread, looked_at, waves, limits)`: the sentences of R8 to R10.
- `limits_notes(record, unusable)`: the sentences of R7 for the limits; it takes the place of
  `drive_limits.page_notes`.

*looked_at* is `drive_limits.candidates` with the page's own facts, judgements and clock, and the
record's `previous()`: the rule that dispatch uses, not a second one. It also needs each batch's stage
and landing time, so `_landings` moves from `wave_driver_slots.py` to `drive_limits`, and the driver
and both pages call it there. `_probes` keeps the batch ids of each item, since the sessions are asked
by item and one collected close-out's item belongs to several batches.

A batch that is in the record as `state unknown` because of a session read (its runner could not be
loaded or read, cannot report a status or cannot tell) and is still looked at is part of the same
warning as one the page itself could not read, so one batch is never named by two warnings. A record
written before this change may list an archived batch; it is not looked at any more, so it gives no
warning. The record's two other unknown causes, a repo that is not in the facts and a re-homes ledger
that cannot be read, are no session reads: each is a warning of its own with its batches, its cause and
the slot that they keep, without the advice of R8.

The record's `watched` keeps a batch that was once seen working and cannot be read, for as long as that
lasts. That rule stays: it holds no slot, and a session that is read again is found. For an archived
batch it would repeat a warning for good, so `session_notes` puts an archived batch past its 24 hours
under R9.

A runner that by design cannot report a status is an `Unread` too, with that as its cause.
A failed read of a runner's own session notes stays a plain warning.

Overview asks today only the runners that give notes or observations (`read_sessions(notes_only=True)`),
so it cannot name an unread session of any other. It asks every runner now, as Batches does, and
`notes_only` goes: both pages build their notes from the same kind of reading.

`page_shell` takes `Note` or `str` in `notes`; a `str` is a warning without details, so the other pages
do not change. `render_board` and `render_overview` pass their `notes` on and only widen the type. Only
that list's markup and its CSS change in `shell.py`: super-fr#2311 edits the same file for its
inspector.

The board reloads itself. An opened details block of a note stays open over a reload, also when the
note's batches or counts changed: its element id is made from `key`, and `data-remember` is the means
that the page already has.

`fr triage drive status` prints `record_lines`; it groups the batches of one `state unknown` cause.
The driver's `held` lines keep their form.

### The scenario's world

The fixtures of `drive-limits.sh` do not hold the world that the Verification section describes. The
scenario needs, added so that the scenarios that share a fixture keep theirs:

- in the stub forge, a merged PR for each archived batch (in the list, by number with its merge commit,
  and its files), else both read as in flight;
- on the disposable `fr` branch, a feature of each batch's branch whose `after-merge/merged.yaml` says
  that it was closed out;
- a `herdr` stub that fails, first on `PATH`, so no real `herdr` is ever started;
- an order: the passes with only archived batches on `herdr` first, since the driver's warning about a
  runner names no batch; then the unread session in flight.

### Not in this change

Removing the old records; the other notes' wording; the runners' own refusal texts; the quiet
close-out; any limit's default.

## Design shape

```diff
  packages/fr/src/fr/triage/
    batch_drive.py           # closeout_of: an archived event is final
    drive_limits.py          # _last_at skips archive and claim records; record_lines groups a cause
-     page_notes
+   page_notes.py            # pure: Note, Unread, session_notes, limits_notes, notes_html
    session_watch.py         # page_record: the fallback note is information
    shell.py                 # page_shell renders Note
    kanban_render.py         # render_board: notes may be Note; open details over a reload
    render.py                # render_overview: notes may be Note
    wave_driver_slots.py     # calls drive_limits for the landing times
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py     # read_sessions returns Unread; write_board builds the notes
    triage_cmd.py            # write_overview builds the same notes, from every runner
    triage_drive_cmd.py      # drive status prints the grouped lines
  tests/scenarios/
+   archived-worker-slots.sh # installed driver, mixed runners, passes and a restart
```

```text
session cannot be read
  driver still looks at the batch?  (in flight, 24 h from a real event, or last seen working)
    yes -> Warning: batches + waves, cost, what to do        > details: each cause once
    no, or archived and past the 24 h
        -> information: batches out of flight, no action     > details: batches, each cause once
```

## Verification

strategy: candidate
- archived-slots-docs: none — `fr docs check` (CI `docs-check`) and the review of the pages verify the text

`tests/scenarios/archived-worker-slots.sh` runs the installed `fr triage batch drive` on a disposable
scope with a stub forge, a stub hc and an old `herdr` runner that cannot be read, never a live wave.
The state holds two archived batches with repeated records and a closed collected PR, beside working
hc sessions. Their archive is on the placement branch, so the driver before this change adopts them on
every pass of the same world. It walks two passes and a driver started again: no adoption, no new event,
no warning or worker count of a pass that names `herdr` for them, the free slots used for a new batch,
the same counts in `drive status` and on the Batches page, an unread session in flight that keeps its
slot and gives a warning, and the archived ones that give none.

## Test Plan

Nothing to walk: the candidate scenario and the screenshots cover every row before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-archived-worker-slots--archived-slots | `derio-net/super-fr` | `2026-12-batch-archived-worker-slots--archived-slots` | — |
