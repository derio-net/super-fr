---
fr_schema: 4
---
# The wave driver tells a waiting worker from a working one, and raises the alarm

## Background

In wave 39 the driver reported "in flight 4" for about 17 hours while three of the four workers
waited on a question form (super-fr#2291). Two of the questions reached nobody, and the third
was relayed by hand (super-fr#2292).

What the code does today:

- `summary_line` (`packages/fr/src/fr/triage/batch_drive.py`) prints counts of batch stages. A
  stage says nothing about what the session does.
- A quiet pass (`_quiet_pass`, `wave_driver_execute.py`) reads no session. `_batch_sessions` and
  `_idle` (`wave_driver_reads.py`) read only sessions with red CI, an owed hand-back or no PR.
- The Batches page reads sessions when it is rendered, and a quiet pass renders nothing.
- `HerdrCoreRunner.session_notes` returns the worker's own message, which is the question's text.

### Measured (hc 0.1.23, omp, one terminal, one form open for 10 minutes)

| What | Result |
|---|---|
| Status while the form is open | `state: blocked`, `kind: question`, `msg` holds text of the question |
| `status_ms` | set when the form opened, unchanged until it was answered, then a new value |
| After the answer | `state: working` within two seconds |
| The driver's own terminal | `hc get` gives the orchestrator's terminal as `parent` |

Measured again in a separate hc core with omp and one disposable terminal:

| What | Result |
|---|---|
| `hc send` to an idle, a done and a working omp | `{"started": true, "status": <status before>}`; the working one reads the message inside its turn |
| omp's input box, idle, done, working or with a form open | the line between the last two rules; blank when empty |
| A draft in the box, then `hc send` | the text is joined to the draft and submitted (`my draftReply ok.`): the draft is lost |
| `hc send` to a terminal with an open form | refused, `kind: blocked`, nothing typed |
| `hc server restart` with a form open | `status`, `kind`, `status_ms` and `turn` are unchanged |
| `hc read` | plain text only, so Claude's faint suggestion looks like a draft |

hc's manual says that a send waits for an unfinished draft for up to 60 seconds after a person's
last key. `hc attach <t>` puts a terminal on the session (`hc --help`).

## Requirements

| ID | Requirement |
|---|---|
| R1 | For each batch in flight fr states what is going on now, each fact with its evidence and its age. The facts are a closed set: waits for an answer (a question or a permission prompt), blocked for an unknown reason, working (with the run's step when it is known, so implementation and review can be told apart), CI running on the PR's current head, waiting in the merge queue, waiting for your approval, idle, stalled, session gone, completed, and unknown. The Design defines each. Facts that hold at the same time are all shown. A wait for an answer is never hidden by CI or queue work. |
| R2 | fr infers no activity. A live process, a dispatched batch or an open PR is not "working". A session is waiting for an answer only when its runner reports it as blocked with the reason `question` or `permission`. Any other block is "blocked, reason unknown". A session whose status could not be read is unknown, never idle or working. |
| R3 | The driver's summary keeps its counts and adds a breakdown of the batches in flight, one group per batch, whose numbers add up to the in-flight count. A quiet pass prints the same breakdown from the current session state, not from the last full pass. A batch that starts or stops waiting is printed once, on its own line. |
| R4 | A session change is noticed within about 30 seconds while a looping driver runs, whatever the forge does and however long a pass takes. A repo that a pass could not read keeps its batches and their waits. |
| R5 | An open wait keeps its first time over driver restarts, failed reads and reconnects. The age counts from the time the runner gives for the change. Without one it counts from fr's first look, and is shown with `≥`. A time that is not known is shown as unknown, never as zero. |
| R6 | A wait ends only on a positive read: the session does something else, asks another question, is replaced, is gone, or a pass read the repo and the batch is no longer in flight. A failed read, an unknown status or a runner that cannot be reached ends nothing; fr then shows when the wait was last confirmed. A wait that ended wrongly and comes back as the same question keeps its age and the notices already given. |
| R7 | Each question has an identity of its own. A second question in the same session, also directly after the first, is a new wait with a new age and its own notices. |
| R8 | "Needs you now" on the pages, the batch's card and `fr triage drive status` show each open wait with the batch, its issues, the tab a person reads, the command that reaches the session, and the age. They, the summary and the notices all follow one set of rules over one record. After a wait opens or ends, the pages follow at the end of the driver's current or next pass, a quiet one included. Below the quota floor the pages wait, as today; the output, the log and `drive status` do not. |
| R9 | When a wait opens, fr sends a notice at once, a reminder after 5 minutes and an escalation after 15 minutes. The deadlines count from the wait's own age and do not depend on passes. All waits with a notice due at the same moment go into one message that names each of them. No notice is given twice, except after the record itself was lost. |
| R10 | After a restart or a gap fr gives at most one message for everything that became due meanwhile, at the highest level each wait has reached. Waits whose notice was already given at that level add nothing. |
| R11 | A notice goes to the responsible orchestrator: the one live hc terminal labelled `fr_orchestrator=<scope id>`, else the driver's own terminal when a coding agent runs in front there, else that terminal's parent. fr looks it up for each notice. With two or more labelled terminals the label does not decide, and fr says so with each notice. fr never sends a notice to a terminal that carries a batch item of fr. |
| R12 | fr types into the orchestrator's terminal only when a coding agent runs there in front, it is idle, done or working, and fr can see that its input box is empty. A draft, a form, an error, an unreadable screen or a harness fr does not know means that nothing is typed. Text that may be a suggestion of the harness counts as a draft. |
| R13 | fr never types into a worker's terminal because of a wait, and never answers, dismisses, approves or changes a form. |
| R14 | A notice that did not reach the orchestrator says so with the reason, in the driver's output, the driver log, the pages and `drive status`, and fr tries again until it arrives, a higher level replaces it or the wait ends. When fr cannot tell whether a message arrived, it does not send it again at that level, and says that it is unsure. |
| R15 | Every notice is also a line in the driver's output and log. An optional `alert` command in the scope's host settings (`scope.yaml`, an argument list, no shell) runs for an escalation, and for any notice that is undelivered or unsure, once per wait and level. Its failure is one warning and stops nothing. |
| R16 | When a wait ends, its reminders stop, and one line in the driver's output and log says how it ended and how long it lasted. |
| R17 | The text of a question, an answer, a permission prompt or a draft never leaves the session: not in fr's record, the log, a notice, the pages or the forge. This holds for sessions on herdr-core. The record stays on this host and is not part of the scope's state branch. |
| R18 | Nothing here changes scheduling: a waiting batch keeps its slot, and no batch is dispatched, replaced, closed, approved, merged or passed through a gate because of a wait. A failure in reading or alerting never ends a pass or the driver. |
| R19 | A run without `--yes`, `drive status` and a page rendered by hand never write the record and never send anything. Where they can read the sessions they show the current state, else the record with its age. With `--once --yes` fr looks once, at the end of the pass, and gives what is due. |
| R20 | The docs say what each activity means, when notices come, how to label an orchestrator, how to set the `alert` command, and what fr cannot see on classic herdr and in cloud sessions. |

### Not in this change

- Classic `herdr` and `claude-cloud` report a block without a reason. Such a session shows as
  "blocked, reason unknown" on its card and gets no notices. A cloud session keeps the
  "Session blocked" row it has today, with the text the cloud gives.
- The cloud's `drive pass` gives no notices and keeps no record: each wake may start on a new
  machine. Its pages show what the sessions report then, with ages as unknown.
- A PR that waits for your approval keeps its own row, and gets no notices.
- Tabs for hidden workers are super-fr#2290. This change does not need it. Both change the
  "Needs you" row of a waiting worker. The one that merges second keeps both: this row, with the
  other's note that the worker has no tab.

## Design

### What a runner can say

`fr_dispatch.protocols` gets two optional protocols beside `Runner`:

- `SessionObserver.observe_sessions(items)` returns one `SessionObservation` per item: the
  `SessionStatus`, the reason (`question`, `permission` or none), the time of the change, the
  handle, the place a person reads, the command that reaches it, and whether background work
  runs. An item whose read failed is left out. So one bad terminal does not hide the others.
- `OrchestratorAlerter.alert_orchestrator(scope_id, text)` returns an `AlertDelivery`:
  `delivered`, `undelivered` with a reason, or `uncertain` with a reason.

`HerdrCoreRunner` implements both. `observe_sessions` maps one `hc get` per item: `status.kind`,
`status_ms`, `address`, the `where` label and `hc attach <address>`. It drops `status.msg`. For a
runner without `SessionObserver`, fr uses `session_statuses`: a status with no reason and no time.
`HerdrCoreRunner.session_notes` returns the kind alone for a question and a permission prompt
(R17), because the Batches page can be published.

The rules of R11 and R12 are in a new module, `fr_herdr.hc_alert`. It finds the target, reads
`hc get`, then the visible screen, and only then calls `hc send`. For a working or idle target it
passes `--if`, so hc refuses when the status changed in between; for a done one it uses
`hc_session.done_still`, as `message` does. `input_empty(harness, screen)` answers yes, no or
unknown for omp, Claude and OpenCode; only yes allows a send. A Claude box with any text is
"unknown", because it may be a suggestion. New captures under `tests/fixtures/hc/` hold the
measured screens: omp done, working, with a draft and with a form open, and an empty Claude box.

The reply decides the outcome. `started: true` is `delivered`. A refusal by hc (`blocked`,
`status_mismatch`, `not_found`, `finished`) and every check of fr's before the send are
`undelivered`: nothing was typed. A timeout, another error or another reply is `uncertain`. What
is left is a person who starts to type after fr looked and then stops for a minute; the docs say so.

### One record

`fr.triage.activity` is pure and holds the model and the rules; it reads no clock and starts
nothing. The record is `activity.json` in the scope's state directory, mode 0600, not in
`state_ref.REF_FILES`. Per batch in flight it holds:

- the forge side, as the last pass that read it saw it, with the time of that read: the head,
  whether CI runs on it, the queue state, whether it waits for approval, whether the run
  delivered, the run's step, the time from which an idle session owes work (`idle_session`'s own
  rule), and whether this drive counts the batch (`Summary.in_flight`);
- per session (the batch's, its fresh conflict and archive-conflict sessions, its close-out's):
  the last good observation, when it was made, and since when reads fail;
- the waits: identity, reason, start, whether the start is exact, the last confirmation, the
  level given, how the orchestrator got it, and how the wait ended. Ended waits are kept, up to
  20 per batch, until a pass reads the batch as no longer in flight (R6).

The run's step comes from the run's cursor, found by the batch's branch, so it is known before
there is a PR. Under quiet and stealth that is the placement branch as the pass fetched it. A step
is shown with the time it was read.

A wait's identity is the item, the handle, the reason and the runner's time of the change. Without
a time it is the item, the handle and the reason, for as long as the block lasts.

Three functions do the work:

- `observe(record, batches, reads, now)` returns the new record and what changed.
- `due(record, now)` returns the notices to give now: per open wait the highest level it has
  reached and was not given.
- `activities(entry, now)` returns a batch's facts, and `headline(...)` the first of them in the
  order of this table, which is the one that counts in the breakdown.

| Fact | Holds when | Age from |
|---|---|---|
| waits for your answer | an open wait | the wait |
| blocked, reason unknown | a session is `blocked` without a reason | the observation |
| working | a session is `working`, or idle with background work; with the step when known: `implementing` for an `implement` step, `reviewing` for a step that reviews, else the step's name | the observation |
| CI running | the PR's checks are pending at the head last read | first seen at that head |
| in the merge queue | the queue's state is `ready`, `in train` or `waiting` | first seen in that state |
| waits for your approval | delivered, green and `unapproved` | first seen |
| completed | the run delivered, and no fact above holds | first seen |
| stalled | the session is idle or done and `idle_session` says it owes work | the observation |
| idle | the session is idle or done, not delivered, not stalled | the observation |
| session gone | the runner has no session for it, and the run has not delivered | first seen |
| unknown | nothing else is known: the read failed, or the runner cannot say | the last good read |

Reads that fail add "last seen <time>" to the facts of that session; they do not change them.

**One time in state.** `idle_session` stays the one rule for owed work, and `wait_of`, the columns
and the dwell ledger stay as they are, for the board's columns and the time per wave. On the card
of a batch in flight the facts take the place of the dwell line's `waits for …` part, so a card
shows one age per fact.

An unreadable record starts over with a warning. Its ages then come from the runner's times, so
hc waits lose nothing but the memory of their notices.

### The watcher

`fr.triage.session_watch.SessionWatch` owns the record while a driver runs. `tick()` reads the
sessions, calls `observe`, saves, gives what is due, and saves again. A looping `--yes` driver
runs it in a thread every 15 seconds. The thread lives inside `drive.lock`: it starts after the
lock is taken and stops before it is released, on every way out (the end of the work, a refusal,
an interrupt, a supervisor that is gone, a restart). The stop waits up to 65 seconds, because one hc call may
take 60; a thread that is still busy then is reported, and gives and saves nothing more.
`--once --yes` calls `tick()` once, at the end of the pass, with no thread.

The thread shares one value with the pass, in memory: after each snapshot and after each dispatch
the pass publishes the batches in flight with their forge side as an immutable tuple. A batch
whose repo was not read stays in it as it was. The record keeps the last tuple, so the watcher works
from the first second after a restart and through a pass that takes long or fails. The watcher
reads no forge, no judgements and no clone. It is the only writer of `activity.json`, which it
replaces atomically, and it writes nothing else but lines of `drive.log`.

`SessionWatch` takes its clock, its sleep and its runner loader as arguments. That is the seam the
tests and the scenario use, by Python, with the installed candidate; no environment variable or
option moves the clock. `session_watch.py` joins the modules that
`test_tripwire_drive_pass_boundary.py` checks for exits and for clock reads.

An intent to send is saved before the send. A driver that dies in between finds the intent at its
next start and treats that notice as `uncertain` (R14).

An exception in `tick()` is one warning per cause, and the next tick runs. When no tick has
succeeded for five minutes, the breakdown says so instead of showing old facts as current.

### The alert command

`alert` in `scope.yaml` is an argument list like `publish`, run by the same helper with no shell.
`{level}` (`new`, `reminder`, `escalation`), `{count}`, `{text}` (the message below) and
`{scope_id}` are substituted inside each word. It runs in the scope's state directory with a limit
of 20 seconds.

### Where it shows

- **Summary.** `in flight 4 (1 working, 3 wait for your answer, longest 17h 2m), merged 2, …`, and
  on a quiet pass `quiet: 5 probes unchanged; in flight 4 (…)`. A batch that counts as in flight
  and is not in the record counts as unknown, so the groups always add up. `Summary` itself keeps
  its fields, so capacity, `idle`, `stalled` and pacing read what they read today (R18).
- **Pages.** `write_board` and the Backlog page load the record, and run `observe` on it with
  their own session reads, in memory. `needs_you` gets the open waits and makes one
  `operator-wait` row each. It replaces the `session-blocked` row of the same session. A card
  shows its batch's facts with their ages. When a wait opened or ended since the last render, the
  next quiet pass writes the Batches and Backlog pages once, with the reads any render makes. That
  is a few forge reads per question, not per pass. An essential-only pass still writes none.
- **`fr triage drive status`** lists each batch in flight with its facts, the open waits with
  their locator and notices, and the orchestrator's terminal or why there is none. It reads the
  record and says how old it is. It lists them too when no driver runs on this host. When another
  host holds the lease it says that the record is there.
- **`drive.log`** gets the entry kind `wait`. The line of a new wait is the line of its first
  notice; there is no second one.

### Message

```text
fr driver (scope s-…): 2 workers wait for the operator.
- cloud-costs (derio-net/super-fr#2288): question, 5m, escalation at 15m. Tab: "<space> / <tab>". Reach it: hc attach t12
- …
Tell the operator now. Do not answer, dismiss or type into these sessions yourself.
```

## Design shape

```diff
  packages/fr-dispatch/src/fr_dispatch/protocols.py   # optional runner protocols
+   SessionObservation, SessionObserver, AlertDelivery, OrchestratorAlerter
  packages/fr-herdr/src/fr_herdr/
+   hc_alert.py             # find the orchestrator, input_empty(), guarded hc send
    hc_runner.py            # observe_sessions, alert_orchestrator; notes without text
  packages/fr/src/fr/triage/
+   activity.py             # pure: record, observe(), due(), activities(), headline()
+   session_watch.py        # tick(): read, save, give notices; the 15 s thread
    batch_drive.py          # summary_line takes the breakdown
    wave_driver_execute.py  # publishes the batches in flight; quiet pass breakdown
    views.py                # needs_you: operator-wait rows
    kanban.py, kanban_render.py   # the card's facts
    render.py               # the Backlog page's rows
    scope_config.py         # the `alert` command
    drive_log.py            # entry kind `wait`
  packages/fr/src/fr/commands/
    triage_drive_loop.py    # starts and stops the watcher
    triage_drive_cmd.py     # drive status
    triage_kanban_cmd.py    # write_board: the record, observed in memory
    triage_cmd.py           # the Backlog page: the same
  docs/herdr-control-sessions.md, docs/explainers/fr-wave-driver.md, fr-triage.md
  tests/unit/test_tripwire_drive_pass_boundary.py   # also reads session_watch.py
  tests/fixtures/hc/        # new screens and a blocked omp question
  tests/scenarios/
+   operator-waits.sh       # stub hc, controlled clock
+   operator-waits-live.sh  # own hc core, real omp forms
```

```mermaid
sequenceDiagram
  participant P as driver pass
  participant W as SessionWatch
  participant R as HerdrCoreRunner
  participant O as orchestrator
  P->>W: batches in flight (published)
  W->>R: observe_sessions, every 15 s
  R-->>W: blocked, question, since
  W->>W: observe, save, due
  W->>W: save the intent
  W->>R: alert_orchestrator(scope, text)
  R->>O: hc send (box empty, not blocked)
  R-->>W: delivered, or a reason
  W->>W: save the result, log line, alert command
```

## Verification

strategy: candidate
- operator-wait-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

Two scenarios carry the other rows.

`operator-waits.sh` runs the installed candidate against a stub hc with a clock the scenario sets.
CI runs it. It covers: two forms at once and an active peer; a quiet pass; notices at 0, 5 and 15
minutes; restarts before and after each deadline; a kill between the intent and the send; a
second question in one session; a failed read and a reconnect; the same wait seen again after its
session looked gone; a repo no pass could read; a replaced session; a wait while CI runs and while
the PR is in the queue, and the change from one to the other; a lost orchestrator, one with a draft
and one with its own form open; two labelled orchestrators; an answer; and that no question text is
in any file or output.

`operator-waits-live.sh` is the live walk, run before the merge. It starts its own hc core
(`HC_SESSION`, scratch `XDG_*` folders) and stops before it creates anything when the core it
reaches is the operator's. In that core it starts real omp sessions: an orchestrator, two workers
with an open form each, and a working peer. It runs the candidate's driver watcher, kills and
restarts it, and checks:

1. the orchestrator gets one message that names both waiting workers and not the peer;
2. after the restart no message comes twice and the ages continue, also after `hc server restart`;
3. a draft in the orchestrator's input box stays as it was, the notice is shown as undelivered,
   and it arrives once the box is empty;
4. the reminder and the escalation come at their times;
5. both forms are still open and unanswered after all of this, and answering one ends its
   reminders only;
6. a second question in the answered session gives a new notice.

With no `hc` or no omp it exits non-zero and says the walk is owed. It touches no worker and no
form of a real batch. Evidence that reaches the PR holds no host, user or path outside this repo.

## Test Plan

Nothing to walk: the live walk runs before the merge, against the candidate build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-operator-wait-alerts--operator-waits | `derio-net/super-fr` | `2026-12-batch-operator-wait-alerts--operator-waits` | — |
