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
| R1 | The driver has two limits. The outstanding limit, `--max-inflight` (default 4, its meaning kept), bounds batches that are dispatched and not landed. The worker limit, `--max-workers`, bounds active workers; without it, it equals the outstanding limit. A batch starts only when both have room. Both options exist on `batch drive` and `drive pass`, and a supervised, restarted or printed drive command carries them. |
| R2 | The outstanding limit counts the batches this drive selected, stage `dispatched` or `pr-open`, except a gated PR on the queue's waiting list and a batch of a repo the driver refuses. A batch outside the selection never counts against it. |
| R3 | The worker limit counts every batch of the scope whose worker is active, in the selection or not, at most once per batch, whatever runner holds it. A worker is active when its runner says it works, or is idle with work in the background; when it is blocked (a question, a permission or a cause fr does not know); when it was started, adopted, replaced or handed work less than 5 minutes ago; and, for a batch in flight, when its state is unknown or could not be read. |
| R4 | A worker is not active when its runner says it is idle or done with nothing in the background, or that it is gone, and none of the 5-minute cases of R3 holds. This is so whether or not its run delivered, so a delivered batch that waits for CI, the queue, an approval or a gate holds no worker slot. A worker that resumes counts again from the next read. |
| R5 | A batch that is no longer in flight counts while its session is seen working or blocked, for 24 hours after its last event. An unread session of such a batch does not count. |
| R6 | A red or conflict hand-back is never held by the worker limit. It takes a slot at once, before any batch the same pass starts. The count may then pass the limit, and new batches wait until it is below it. |
| R7 | One pass never starts more batches than both limits allow, counting what it started and handed back itself. A restarted driver counts the same workers from the recorded events and a fresh read. A batch is started once. |
| R8 | A batch held for its prerequisites, by a claim, by intake or by a live walk uses no slot and is reported for that reason, before either limit. fr never stops a worker, closes a session or drops a PR to free a slot. |
| R9 | When a limit holds a batch, the driver's line names the limit with its option and number, each batch in it with why it counts, and what frees a slot. When both are full it names both. Each full pass ends with both counts. |
| R10 | A runner that refuses or fails to start a batch is reported as that, with the runner's own cause. It uses no slot, is never shown as a full limit, and does not end the driver; the batch is tried again on a later pass. A quota hold keeps its own line. fr reserves nothing in the host's ledger: that stays with super-fr#2189. |
| R11 | The Batches page, "Next up" on the Backlog and `fr triage drive status` show both limits as the last driver ran with them, both counts, who is in each and the time of that reading. A card held by a limit names that limit. With no reading on this host they say so and use the defaults. |
| R12 | A looping driver starts a held batch on its next pass after a worker slot frees, also when nothing changed on the forge, unless the quota is below its floor. |
| R13 | `docs/explainers/fr-wave-driver.md`, `docs/host-capacity.md` and the `fr-triage` skill describe both limits, their scope and defaults, what counts, and how they relate to the host's capacity. |

## Design

### What counts

`fr/triage/drive_limits.py` is a new pure module. It holds both rules, their words and the record.
Nothing else counts.

| Worker's state (evidence) | In flight | Not in flight, event under 24 h |
|---|---|---|
| working, or idle with background work | counts, `working` | counts |
| blocked with a reason | counts, `waits for your answer` | counts |
| blocked with no reason | counts, `blocked` | counts |
| started or handed work under 5 minutes ago | counts, `just started` / `just handed work` | does not count |
| unknown, read failed, runner cannot say | counts, `state unknown` and why | does not count |
| idle or done, no background work | free | free |
| absent | free | free |

- `outstanding(snap, stages, waiting)` replaces `cap_occupants` and applies R2.
- `active_workers(batches, stages, items, seen, now)` gives batch id to words (R3-R5). A batch with
  several sessions (its own, a fresh conflict session) counts once, with the first state that
  counts in the table's order.
- The 5-minute case reads events only: `dispatch` (an adoption writes one too), `conflict` and
  `archive_conflict` with `delivered` `session` or `fresh`, `red_handback` with `delivered:
  session`, and a succeeded `replacement`. A later `cancel` ends it. An event time ahead of the
  clock counts as now. This case is why a restart seconds after a dispatch does not start one
  batch too many, and why a session that the runner does not list yet is not free.
- With no reading at all (`Snapshot.workers` is `None`: an offline view) every batch in flight
  counts as `not read`.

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
and adds each planned start to both sets. `Pass` carries both sets.

The executor counts from the plan's sets, not from the stages. Before each dispatch it adds the
batches the pass started and, from the judgements it has just loaded, those in the 5-minute case.
So a hand-back made earlier in the pass takes its slot with no call at each hand-back site. When
the worker limit filled that way, the batch is reported `held` with the same words as in the plan;
a disagreement on the outstanding limit stays a warning. `_act` no longer passes a count through
every branch.

super-fr#2351 changes when a prerequisite is met, in the steps before this one. This change adds
nothing between a met prerequisite and `hold`, and keeps the held batch out of both counts.

### Runner refusal

In a driver pass (`read_errors`), a `preflight` refusal in `dispatch_batch` raises
`RunnerDispatchError`, as a failed `dispatch` does. `_dispatch_failed` says `not started: <cause>;
it holds no slot and is tried again on a later pass`, in full once per batch and cause. `--once`
then exits 1, not 2. `fr triage batch dispatch` keeps its exit 2.

### The record and the pages

At the end of each full `--yes` pass the driver writes `drive-limits.json` in the scope's state
directory: mode 0600, host-local (no entry of `state_ref.REF_FILES`), schema 1, strict. It holds
the time, both limits, the named batches (none: the default selection), both sets with their
words, and the batches a limit held. A write that fails is one warning per cause. A file that
cannot be read is no record, with a note.

`write_board`, `write_backlog` and `drive status` read it. `drive_snapshot` takes it and
plans with its limits, its workers and its selection for R2, so cards and "Next up" use the
driver's own words (`Action.detail`) and count nothing themselves. A page note gives the counts.

### Quiet passes

When the record says that a limit held a batch and the quota is above its floor, the pass reads
the workers before it probes. When a slot is free now, or a limit differs from the recorded one,
the repos of the held batches join those read whatever the probes say (`always` in `Pacer.plan`),
so the pass plans. Otherwise it stays quiet.

### Not in this change

Reserving in the host's ledger (super-fr#2189), limits per repo, a setting in a file, and any
change to approval, CI, gates, claims or prerequisites.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   drive_limits.py          # pure: outstanding, active workers, hold line, drive-limits.json
+   wave_driver_slots.py     # mixin: reads the workers, the record, the wake of a quiet pass
    batch_drive.py           # Snapshot.max_workers/workers; step 4 asks drive_limits.hold
-     cap_occupants
    wave_driver_execute.py   # counts from the plan's sets plus this pass's starts and hand-backs
    wave_driver_ports.py     # port `observe`
    batch_dispatch.py        # a driver's preflight refusal is RunnerDispatchError
    views.py, kanban.py      # plan with the record's limits; held cards name the limit
  packages/fr/src/fr/commands/
    triage_batch_cmd.py      # --max-workers, loop_command, build_driver
    triage_drive_cmd.py      # drive pass --max-workers; drive status prints the counts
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
refuses, then takes the batch; a session that cannot be read; a batch outside the selection, idle
and then working; a red hand-back that takes the slot of a new batch; a driver restarted directly
after a dispatch; a dependent batch that keeps waiting; and a quiet pass after a worker went idle.

## Test Plan

Nothing to walk: the candidate scenario covers every row before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-worker-capacity--drive-limits | `derio-net/super-fr` | `2026-12-batch-worker-capacity--drive-limits` | — |
