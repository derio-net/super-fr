---
fr_schema: 4
---
# The wave driver counts outstanding batches and active workers apart

## Background

`fr triage batch drive --max-inflight N` (default 4) is one limit for two things. During wave 40
(super-fr#2352) the driver refused to start an independent batch at `--max-inflight 5` while one
worker worked. The five that filled the limit were: one working, one in the merge queue, two
delivered and waiting, and one idle batch that the operator had taken out of the drive.

What the code does today:

- `cap_occupants` (`packages/fr/src/fr/triage/batch_drive.py`) counts every batch of the state file
  whose stage is `dispatched` or `pr-open`, except a gated PR on the queue's waiting list. It reads
  no session, and it ignores the drive's selection.
- `drive_pass` step 4 holds a batch at that limit with the line `the in-flight cap (N) is full`.
  `_act` (`wave_driver_execute.py`) counts again, from the plan's occupants, before it dispatches.
- The session watch (`session_watch.py`, `activity.py`, spec `2026-12-batch-operator-wait-alerts`)
  reads each session of a batch in flight and never changes scheduling.
- The board and "Next up" plan at the default limit, whatever the driver runs with
  (`kanban._default_plan`, `views.next_up`).
- A pass where nothing changed on the forge is quiet: it plans nothing (`probe.pass_kind`), for up
  to 15 minutes. A worker that ends its turn changes nothing on the forge.
- A runner that refuses in `preflight` ends the driver (exit 2). One whose `dispatch` raises is
  reported and tried again on a later pass (`_dispatch_failed`).
- Nothing reserves in the host's capacity ledger yet (`docs/host-capacity.md`). super-fr#2189 is to
  connect the driver to it.

## Requirements

| ID | Requirement |
|---|---|
| R1 | The driver has two limits. The outstanding limit, `--max-inflight` (its meaning and its defaults kept: 4 on `batch drive`, 3 on the cloud's `drive pass`), bounds batches that are dispatched and not landed. The worker limit, `--max-workers`, bounds active workers; without it, it equals the outstanding limit. A batch starts only when both have room. Both commands take both options, and a supervised, restarted, re-homed or printed drive command carries them. |
| R2 | The outstanding limit counts the batches this drive selected (those named, else the default selection), stage `dispatched` or `pr-open`, except a gated PR on the queue's waiting list and a batch of a repo the driver refuses. A selected batch whose repo this pass could not read still counts. A batch outside the selection never counts against it. |
| R3 | The worker limit counts every batch of the scope whose worker is active, in the selection or not, at most once per batch, whatever runner holds it. A worker is active when its runner says it works, or is idle with work in the background; when it is blocked (a question, a permission or a cause fr does not know); when it was started, adopted, replaced, re-homed or handed work less than 5 minutes ago; and when its state is unknown or could not be read, also because this driver does not carry its runner. |
| R4 | A worker is not active when its runner says it is idle or done with nothing in the background, or that it is gone, and none of the 5-minute cases of R3 holds. This is so whether or not its run delivered, so a delivered batch that waits for CI, the queue, an approval or a gate holds no worker slot. A worker that resumes counts again from the next read. |
| R5 | A batch that is no longer in flight counts by the same rules for 24 hours after it landed, was cancelled or had its last event. After that it counts only as long as its worker is still read as working or blocked. On a runner this driver does not carry it does not count, since no read can ever change its state. |
| R6 | A red, conflict or archive-conflict hand-back and a re-home are never held by the worker limit. Each takes a slot at once, before any batch the same pass starts. The count may then pass the limit, and new batches wait until it is below it. |
| R7 | One pass never starts more batches than both limits allow, counting what it started, handed back and re-homed itself. A restarted driver counts the same workers from what was recorded and a fresh read. A batch is started once. |
| R8 | A batch held for its prerequisites, by a claim, by intake or by a live walk uses no slot and is reported for that reason, before either limit. fr never stops a worker, closes a session or drops a PR to free a slot. |
| R9 | When a limit holds a batch, the driver's line names the limit with its option and number, each batch in it with why it counts, and what frees a slot. When both are full it names both. Each pass that is not quiet ends with both counts. |
| R10 | A runner that refuses or fails to start a batch is reported as that, with the runner's own cause. It uses no slot, is never shown as a full limit, and does not end the driver. The slot goes to the next batch in the same pass, and the refused one is tried again on a later pass. One case still ends the driver, as today: the runner already holds the batch's session and no dispatch is recorded, which only `--repair` settles. A quota hold keeps its own line. fr reserves nothing in the host's ledger: that stays with super-fr#2189. |
| R11 | The Batches page, "Next up" on the Backlog and `fr triage drive status` show both limits as the last driver on this host ran with them, both counts, who is in each and the time of that reading. A card held by a limit names that limit. With no reading on this host they say so and use the defaults. While another host drives, `drive status` says that the reading is there. |
| R12 | A looping driver starts a held batch on its next pass after a worker slot frees, also when nothing changed on the forge, unless the quota is below its floor. |
| R13 | `docs/explainers/fr-wave-driver.md`, `docs/host-capacity.md` and the `fr-triage` skill describe both limits, their scope and defaults, what counts, and how they relate to the host's capacity. |

## Design

### What counts

`fr/triage/drive_limits.py` is a new pure module. It holds both rules, their words and the record.
Nothing else counts.

A batch is looked at while it is in flight. After that it is looked at for 24 hours from the latest
of its landing (`merged_at` in the facts) and its last event, and then for as long as the previous
reading (the record below) showed it working or blocked. Past the 24 hours only `working` and
`blocked` hold a slot.

| Worker's state (evidence) | Holds a worker slot |
|---|---|
| working, or idle with background work | yes, `working` |
| blocked with a reason | yes, `waits for your answer` |
| blocked with no reason | yes, `blocked` |
| started or handed work under 5 minutes ago | yes, `just started` / `just handed work` |
| unknown, read failed, runner cannot say | yes, `state unknown` and why |
| on a runner this driver does not carry | in flight: yes, `runs on <runner>, which this driver does not read`; else no |
| idle or done, no background work | no |
| absent | no |

- `outstanding(snap, stages, waiting)` replaces `cap_occupants` and applies R2. It reads a new
  `Snapshot.drive`, the drive's selection before the batches of unread repos are left out:
  `Snapshot.selected` lacks those, and must not free their slots.
- `active_workers` takes the batches, their stages and landing times, their sessions, what was read,
  the re-home times and the clock, and gives batch id to words (R3-R5). A batch with
  several sessions (its own, a fresh conflict session) counts once, with the first state that
  counts in the table's order.
- The 5-minute case reads events only: `dispatch` (an adoption writes one too), `conflict` and
  `archive_conflict` with `delivered` `session` or `fresh`, `red_handback` with `delivered:
  session`, and a succeeded `replacement`. A re-home writes no batch event, so its time comes from
  the drift ledger (`rehomes.yaml`, `drift.load_ledger`). A later `cancel` ends the case. An event
  time ahead of the clock counts as now. This case is why a restart seconds after a dispatch does
  not start one batch too many, and why a session that the runner does not list yet is not free.
- With no reading at all (`Snapshot.workers` is `None`: an offline view) every batch in flight
  counts as `not read`, and no other batch does.

### The reading

`wave_driver_slots.py` is a new section mixin of `WaveDriver`. `_active_workers` lists the
candidate batches (in flight, or with an event under 24 hours old), takes each one's sessions from
`session_watch.session_items`, and asks each runner once through a new port `observe`, which is
`triage_kanban_cmd._observe`: the same read the watch and the pages use. A runner this driver does
not carry, cannot load, or that raises leaves its sessions unread. The cause is said once.
The pass reads before it plans, also in plan mode. The read is strict: a failed read is not
replaced by an older one from `activity.json`. A batch whose repo collect skipped is read too,
since a session read needs no forge.

`batch merge` starts nothing, so it reads no worker.

### Planner and executor

`Snapshot` gets `max_workers` (`None`: the outstanding limit) and `workers`. `drive_pass` step 4
asks `drive_limits.hold` where it asked the cap, after the prerequisites and the runner refusal,
and adds each planned start to both sets. `Pass` carries both sets as they were before the planned
starts.

The executor counts from the plan's sets, not from the stages. Before each dispatch it adds the
batches the pass started and, from the judgements it has just loaded, those in the 5-minute case.
So a hand-back made earlier in the pass takes its slot with no call at each hand-back site. When
the worker limit filled that way, the batch is reported `held` with the same words as in the plan;
a disagreement on the outstanding limit stays a warning. `_act` no longer passes a count through
every branch.

A start that did not happen adds nothing to the executor's sets: the runner refused or failed, or
a claim turned out to be another scope's (`_held_now`). A `held` action that a limit caused is in
the plan at its place in the dispatch order, so the executor asks `hold` again there. When a start
that did not happen left room, the action becomes a dispatch and takes every step of a planned
one: the `_held_now` check first, the dispatch line, `publish_pass` after it, the count. Only a
planned start that did not happen can leave room, so a pass that planned none starts nothing.
Every planned start that did not happen goes into `_unstarted`, a runner's failure too (today it
does not), and each substituted one is taken off, so the summary, its breakdown and the quiet
passes that repeat it count what really runs. The record lists what the executor left held.

`_drift` moves before the actions and returns the batches it re-homed, which the executor adds to
its set of workers. A ledger write that fails is reported as today; the driver then remembers the
re-home itself for its own later passes.

super-fr#2351 changes when a prerequisite is met, in the steps before this one. This change adds
nothing between a met prerequisite and `hold`, and keeps the held batch out of both counts.

### Runner refusal

In a driver pass (`read_errors`), a `preflight` refusal and a `can_dispatch` refusal in
`dispatch_batch` raise `RunnerDispatchError`, as a failed `dispatch` does. A live session with no
recorded dispatch still ends the driver: it is a worker nobody counts until the operator records
it. `_dispatch_failed` says `not started: <cause>;
it holds no slot and is tried again on a later pass`, in full once per batch and cause. `--once`
then exits 1, not 2. `fr triage batch dispatch` keeps its exit 2.

### The record and the pages

At the end of each `--yes` pass that is not quiet, an essential one included, the driver writes
`drive-limits.json` in the scope's state directory: mode 0600, host-local (no entry of
`state_ref.REF_FILES`), schema 1, strict. `batch merge` writes none: it runs with no limits of its
own and would replace the drive's. The file holds
the time, both limits, the named batches (none: the default selection), both sets with their
words, and the batches a limit held. A write that fails is one warning per cause. A file that
cannot be read is no record, with a note.

`write_board`, `write_backlog` and `drive status` read it. `drive_snapshot` takes it and
plans with its limits, its workers and its selection for R2, so cards and "Next up" use the
driver's own words (`Action.detail`) and count nothing themselves. A page note gives the counts.

### Quiet passes

When the record says that a limit held a batch and the quota is above its floor, the pass checks
for room before it probes: the outstanding count as recorded, since nothing on the forge moved, and
the workers read now, both against the limits this driver runs with. When both have room, the repos
of the held batches join those read whatever the probes say (`always` in `Pacer.plan`), so the pass
plans. Otherwise it stays quiet: a batch that the outstanding limit holds never turns quiet passes
into collects. The workers are read only when the recorded outstanding count has room.

### The cloud driver

`drive pass` keeps its default of 3 and gets `--max-workers`. When the cloud driver re-homes
itself, `drift.driver_brief` names both limits in the command it gives the new session, which
today drops `--max-inflight`.

### Tests beside the plan's

The plan names the unit tests. These cases are owed too:

- a runner that does not take run-unit work (`can_dispatch`): no slot, the loop goes on, `--once`
  exits 1, `batch dispatch` keeps exit 2;
- a start refused, then a substituted one: the summary, the breakdown, the record and the published
  sessions name the one that runs; a substituted batch whose claim is lost is left alone;
- a re-home in the pass holds a start of the same pass, and still counts on the next one from the
  ledger, and from memory when the ledger could not be written;
- a batch held by the outstanding limit alone leaves the next pass quiet;
- a batch that landed or was cancelled: 24 hours from the landing, a worker still working after
  that, an unread one after that, and one on a runner this driver does not carry.

### Not in this change

Reserving in the host's ledger (super-fr#2189), limits per repo, a setting in a file, and any
change to approval, CI, gates, claims or prerequisites.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   drive_limits.py          # pure: outstanding, active workers, hold line, drive-limits.json
+   wave_driver_slots.py     # mixin: reads the workers, the record, the wake of a quiet pass
    batch_drive.py           # Snapshot.drive/max_workers/workers; step 4 asks drive_limits.hold
-     cap_occupants
    wave_driver.py           # max_workers beside max_inflight
    wave_driver_snapshot.py  # fills the three Snapshot fields
    wave_driver_execute.py   # counts from the plan's sets plus this pass's starts and hand-backs
    wave_driver_queue.py     # _dispatch_failed: not started, no slot, tried again
    wave_driver_ports.py     # port `observe`
    batch_dispatch.py        # a driver's preflight or can_dispatch refusal is RunnerDispatchError
    drift.py                 # the re-homed driver's command carries both limits
    pacing.py                # Pacer.plan: the repos a freed slot wakes join `always`
    views.py, kanban.py, render.py  # plan with the record's limits; held cards name the limit
  packages/fr/src/fr/commands/
    triage_batch_cmd.py      # --max-workers, loop_command, build_driver
    triage_drive_cmd.py      # drive pass --max-workers; drive status prints the counts
    triage_drive_loop.py     # the supervised command
    triage_drive_loose.py    # act_loose without the passed count
    triage_kanban_cmd.py, triage_cmd.py  # write_board and write_backlog read the record
```

```text
start(batch):  prerequisites, claim, intake met?  no -> held for that reason, no slot
               outstanding < --max-inflight  and  active workers < --max-workers ?
                 no  -> held: names each full limit, who is in it, what frees a slot
                 yes -> dispatch; runner refuses -> not started, no slot, tried again
```

## Verification

strategy: candidate
- drive-limits-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

`tests/scenarios/drive-limits.sh` runs the installed `fr triage batch drive` on a disposable scope
with a stub forge and a stub hc, never a live wave. It walks: the wave 40 mix, where the new batch
starts exactly once at `--max-inflight 5 --max-workers 2`; each limit full alone; a runner that
refuses the first batch while the next one starts, then takes it; a session that cannot be read; a batch outside the selection, idle
and then working; a red hand-back that takes the slot of a new batch; a driver restarted directly
after a dispatch; a dependent batch that keeps waiting; and a quiet pass after a worker went idle.

## Test Plan

Nothing to walk: the candidate scenario covers every row before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-worker-capacity--drive-limits | `derio-net/super-fr` | `2026-12-batch-worker-capacity--drive-limits` | — |
