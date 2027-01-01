---
fr_schema: 4
epic: triage-experience#S3
---
# Operations: follow a live wave, see who is waiting and which CI is running

Third child of the triage-experience epic (super-fr#2312). It turns the Batches page into
Operations: a Flow view by wave, the Kanban beside it, and batches in the S2 inspector. It keeps to
`epic:triage-experience#D5` (pages work offline and embed no logs or transcripts) and to the epic's
Brief (private observations stay out of shared reports; a live session does not prove progress).

## Background

What the code does today, read on `2eed1618cc` and on a live scope with 269 batches in 39 waves:

- `render_board` (`kanban_render.py`) writes `batches.html`: issues other scopes hold, queue section,
  time per wave, twelve columns, then the newest 50 lines of `drive.log`. 260 of the 269 cards are
  Done. The queue line names 40 landed entries.
- The board lists 14 merged PRs with an open gate beside its cards. 11 belong to no batch. The other
  3 are PRs of closed-out batches: `lane_of` places a batch by its gate only until its close-out
  starts, so after that the gate is on a loose PR and the batch's card is in Done. Two of their waves
  count as finished.
- A card says who it waits for (`waits.wait_of`), what its sessions do (`activity.card_lines`,
  super-fr#2291) and its PR's verdict (`readiness.Readiness`), each in its own words and place. To
  see a wave, the reader collects its cards from the columns.
- `wait_of` answers `queue` for a dispatched batch whose session status is unknown.
- The run's step is in `activity.json` for batches in flight, as the driver read it, with the time of
  that read. A page reads no cursor itself, except the position collect stored for an open PR.
- `facts.json` holds a PR's check counts at its head. For a queue entry the page has its state
  (`wave_queue.states`) and its `queue_built` event; the check results of a queue build are read by
  the driver alone and stored nowhere.
- In `drive.log` most lines repeat: of 3371 lines, 694 are `action adopt`, 536 `action collect`.
- The inspector (`inspector.py`, `records.py`) shows issues only. S2 left batches, sessions, CI and
  the timeline to this child.
- `--publish` hands out the page without the page links and the inspector's content, but with each
  session's status, its ages, the jump commands and the activity lines.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Batches page becomes Operations: title `Operations`, file `operations.html`, command `fr triage operations`, at the same place in the page links. `fr triage batches` and `fr triage board` keep working: each says the new name, then does the same. |
| R2 | Every old address keeps working. A render writes `batches.html` as a small page that forwards to `operations.html` with the part after `#` kept. With scripts off it shows a plain link to the page, which cannot keep that part. It is not listed in the page links. An address that names a card (`#card-<id>`) or a column shows the Kanban for that visit, opens the card and brings it into view, and does not change which view is remembered. |
| R3 | Operations has two views, Flow and Kanban, with a control that switches between them. Flow is the default. The view the reader last chose is remembered per scope; a link that needs the other view does not change what is remembered. The address can name the view (`view=kanban`), so a copied address shows the same view. |
| R4 | The Kanban keeps its columns, cards, wave cutoff and remembered columns, and a card still expands in place and stays open over a reload. Each card has a link that opens its batch in the inspector. |
| R5 | Flow has one block per wave that has a row (R7): the waves with a batch in flight first, the highest number first, then the others, then the batches with no wave. A wave with nothing in flight (only gates or a close-out left, or nothing dispatched) starts closed. A wave whose work is done but whose gate is still open is therefore in Flow. One line says how many waves have no row and links to History. |
| R6 | A wave's header counts its batches by the groups Overview uses (merged, merged with issues still open, in flight, waiting, ended without merging), which together are all its batches (a count of zero is left out), and how many wait for you. |
| R7 | A batch is a row while something is owed: it is waiting or in flight, it waits to be retired with `batch cancel`, or it landed and a gate still holds it or its close-out is not finished. A row has the batch's name, its issues (each opens in the inspector, with its own stage beside it), the progress strip, what happens now, whom it waits for and for how long. The other batches of the wave are behind one closed line with their count. |
| R8 | The progress strip has six stages, the same for every batch: Design, Build, PR CI, Approval, Queue, After merge. Each is passed, current, failed or not reached; the Design's table decides. Under it stands the current stage in words, with the run's own step when it is known (`Design: brainstorm`). A step fr does not know is shown by its own name under Build. When the step was not read, the strip says `step not read` and marks neither Design nor Build as passed. The strip is about the batch; no issue is given a progress of its own. |
| R9 | "Now" lists what holds for the batch: the facts of the activity record with the words they have there, PR CI, queue CI and gate holds. PR CI and queue CI are two separate entries that are never merged or taken for each other. PR CI names the PR, the counts passed, failed and running, and links to the PR's checks. Queue CI names the entry's state, its slot and the base it was built on, since when, and links to that commit's checks. It says that the results of a queue build are not on the page. |
| R10 | Each row names exactly one party it waits for: you (with the role), the agent, background work, CI, the merge queue, other batches (each unfinished one by name), or the driver. When the sources do not tell, it says `not known`; it never falls back to another party. "The merge queue" means that the queue holds the batch as ready, in a train or waiting, never that it is red, conflicting, gated or unapproved. An open question or permission prompt is always you. A delivered PR whose CI still runs reads `CI, then you · reviewer` and does not count as waiting for you. |
| R11 | The time on a row is how long the batch has waited for that party, from a source that dates exactly that (the Design lists them). `≥` marks a time fr only saw under way, and `unknown` one no source dates. An observation whose source could not be read says when it was last seen. The page gives no verdict on whether a time is too long. |
| R12 | Rows that wait for you come first, the longest wait on top, then the rest by stage, the furthest first, a step not read after Design, a batch not started last, then by name. A row with an unknown time comes after those with a known one. The same inputs give the same order. |
| R13 | A gate that still holds a batch is named on its row with who must pass it: `gate:ops-pre` before the merge, `gate:tester` and `gate:ops-post` after it, each environment apart, whether or not its close-out started. A gate label fr could not count says so and is never shown as passed. Merged PRs with an open gate that are no batch's PR are in one closed section with their count, after the waves; a batch's PR is never in it. |
| R14 | The merge queue, the time per wave, the issues other scopes hold and the activity log are each a closed section with a one-line summary that is readable while it is closed. The queue's line counts its entries by state and the landed ones and says when it is halted or held, and a halted or held queue starts open. Opening a section shows what the page shows today; for the activity log, folded as R15 says. |
| R15 | The activity section folds the routine lines of the driver's log: lines of one routine kind (collect, quiet pass, claim refresh, adopt, a queue line that repeats the one before) become one line with their number and the time of the first and last. Every other line within the newest 400 is shown whole, newest first, however many there are: a refusal, a stop, a transient failure, a wait, a `warn` action, a dispatch, a landing and every kind fr does not list as routine. |
| R16 | A click on a batch in Flow opens it in the inspector, with the same width, keys, Back, address and narrow-window behaviour as an issue (`#inspect=batch:<id>`). `j` and `k` walk the batches and issues Flow shows. The batch named in an issue's record opens in the inspector too, when the page holds it. |
| R17 | A batch in the inspector has four tabs, Summary, Session, CI and Timeline. Summary: stage, what happens now, whom it waits for, its issues, wave, dependencies, gates, rationale and next action. Session: each session of the batch with its role, status, since when, when it was last read, its runner, the place a person reads it and the command that reaches it. CI: PR CI and queue CI apart, with the readiness facts. Timeline: the batch's recorded events with their times. Each tab names its source and that source's time. |
| R18 | The chosen tab is in the address (`tab=ci`) while a batch is shown, and stays when the reader moves to another batch, also by way of an issue, and when the page reloads. The tabs work with the arrow keys. For an issue there are no tabs and the address carries none. |
| R19 | What the page does not hold is said, not guessed: no session read, no record on this host, no PR yet, checks not read. No session's log or transcript is on the page, and no question or answer a herdr-core session holds. A blocked cloud session's hint keeps the text its runner gives, on its Kanban card as today. |
| R20 | The copy that `--publish` hands out holds nothing observed from a session: no status, activity fact, wait or age that came from one, no runner terminal, tab or jump command, no count of workers and no activity log. It keeps stages, issues, PR CI, queue state, gates and recorded events. A party that only a session could tell, or could overrule, reads `not shown`. It is made without those sources, so a new field cannot leak into it. The file handed to the command is still called `batches.html` and the name it is published under does not change, so a published address holds. |
| R21 | A reload keeps the view, the open sections, the scroll position, the inspected batch and its tab. |
| R22 | With scripts off the page is complete: both views show, one under the other, each with its heading; a batch's name in Flow links to its Kanban card, which holds its details; the view control, the wave cutoff, the jump buttons and the cards' inspector links do not show. With storage unavailable everything works and nothing is remembered. |
| R23 | At 390px wide a row is a card with a label for each value, and nothing scrolls sideways. State, stage and party are never told by colour alone. Both views hold in light and dark and beside the open inspector. |
| R24 | The page still loads nothing from the network, the same inputs give the same bytes, and no text from the facts, the record or the log reaches a script or is read as markup. |
| R25 | Nothing here changes what the driver decides, collects or records: no new forge read, no new file but the two pages, and the dwell ledger is observed as before. In the driver only the call that hands over the published copy changes. |
| R26 | The fr-triage skill and its mirrors, the triage and wave-driver pages, the other pages that name Batches, the CLI reference, `AGENTS.md`, and the help texts and messages of the commands describe Operations, its views, the address forms and what the published copy leaves out. |

## Non-goals

- Follow, and moving a pin across rebatching (S5). Filters on Operations (S4). Replay, execution
  intervals and the History page (S9). A live reader or logs on demand (`operational-observability`).
- An Artifacts tab: the page's sources hold no spec or plan path, and reading them is a new read.
- Check results of a queue build, subagents, and session detail the runners do not report.
- Overview keeps its wave tables and its links to batch cards; its Needs you now stays the full list.
- Acceptance rows of earlier features that say "Batches page" stay as they are: what they claim holds.
- The Kanban's own placement of a closed-out batch whose gate is open stays as it is.

## Design

### The model (`fr/triage/operations.py`, new)

Pure, as `kanban.py` is: no clock, no file, no forge. `build_flow(board, record, ledger, now)` returns
the `Flow`: its waves, each with its counts and rows, the number of waves with no row and the gated
PRs of no batch. It decides nothing the board already decided: it reads `Card` (column, stage, wait,
lane, readiness, PR, dependencies), the activity `Record` and the dwell `Ledger`. *record* and
*ledger* are None for the published copy.

`Card` gains what the board computes today and drops: the lane's verdict, the post-merge gates that
hold its PR, whether the run delivered, and its queue entry: the state, whether the queue ejected it
at the PR's head (the replay's, never read from the state's words, since `red at` is also a PR's own
red head), and the combination that holds it (slot, base, tip) with the time of the entry's last
`QueueBuiltEvent`. `Board` keeps each repo's `QueueView` beside the formatted line, for the counts of
R14. A `GatedCard` names the batch its PR is of, if any. Nothing new is read for any of them.

The gates of a landed batch are `gated_pr_lane`'s over its own PR, whatever its close-out state. The
groups of R6 are `WAVE_COUNTS` (`render.py`), moved to `views.py` so that both pages use one table; a
batch is in flight when its stage is `dispatched` or `pr-open`. A landed batch owes something while a
gate holds it or `closeout_state` is not `archived`.

**Stage.** The run delivered when the position collect stored for the open PR says `deliver-done`, or
the record does. The first row that matches:

| Stage | Holds when |
|---|---|
| not started | no dispatch |
| After merge | the PR merged |
| not read | the run has not delivered, and no step is known |
| Design | the run has not delivered, and the step is `brainstorm`, `spec-review`, `plan`, `plan-review` or `spec-plan-review` |
| Build | the run has not delivered (any other step) |
| Queue | the queue's state is `in train` |
| PR CI | checks run or fail at the PR's head, or were not read, which the words say |
| Queue | the approval is valid (`Readiness.approved`): the words are the queue's state (`ready`, `waiting: …`, `gated: ops-pre`, `conflicts: …`, a hold), or `approved; this repo has no merge queue` |
| Approval | none of these |

The step is the record's, else the stored position's. Failing checks mark PR CI failed and an ejected
entry marks Queue failed, whatever the current stage is. In a repo with no CI, PR CI counts as passed
once the run delivered. The order of R12 is After merge, Queue, Approval, PR CI, Build, Design, not
read, not started.

**Party and time.** `owner_of(card, entry)` is the one rule; the first row that matches names the
party, and its last column is the only source of the time. *Fact* is an activity fact of that kind;
without the source the time is `unknown`.

| Party | Holds when | Since |
|---|---|---|
| you | an open wait in the record | the wait's start |
| you · tester, you · devops | a post-merge gate holds the landed batch | the PR's merge time |
| CI, then you · reviewer | the Reviewer lane, no merge stop, and checks run at the PR's head | fact `ci` |
| you · reviewer | the Reviewer lane, or the board's `awaiting` | fact `approval` |
| you · developer, you · devops | the other lanes | the ledger's `column_since` |
| you | the board says `you` for any other reason | fact `blocked` or `stalled` |
| other batches | the board says `dependency`: each dependency that is not satisfied | the ledger's `wait_since` |
| the agent, background work | the board says so | fact `working`, `idle` |
| CI | the board says `ci` | fact `ci` |
| the merge queue | the entry's state is in `activity.QUEUE_STATES` | fact `queue` |
| not known | dispatched, no PR, and its session could not be read | none |
| the driver | anything else (a red PR to run again, a conflict to hand back, a lost session, a close-out due, a dispatch to come) | fact `gone` |

`wait_of`, the Kanban's pill and the ledger stay as they are. The ledger's `queue` and `you` cover
several parties of a row, so it dates only a lane's column and `dependency`, which it holds alone.

### The page (`operations_render.py`, new; `kanban_render.py`)

`render_operations` writes the page through `page_shell`: the view control, Flow, the Kanban, then
the four closed sections. It takes the Kanban's markup from `kanban_render.py`, which keeps the
columns, cards and their script and gives up the document. Flow is a `table.grid.stack` per wave
inside a `fold`, so phone layout, remembered sections and the `changed` mark come from S1. A wave's
fold is `flow-wave-<key>`; its items are batch, stage and party.

The view control, the cutoff, the jump buttons and the cards' inspector links are `hidden` in the
markup; the page's script shows them. `VIEW_SCRIPT` reads `view` from `frAddress`, then what is
remembered (`fr-triage:<scope>:operations:view`), then Flow. It listens to `fr:anchor` before the fold
script does, and shows the view that holds the target.

A PR's checks are `<PR url>/checks`, as `readiness` links them. A combination's are
`<repo url>/commit/<sha>/checks`, only when the PR's own url is https on github.com and the sha is
hexadecimal; elsewhere the short sha is text.

`digest(entries)` in `drive_log.py` is R15's rule: a closed table of routine kinds, everything else
whole. The page hands it the newest 400 lines.

### Batches in the inspector

A record's key may be `batch:<id>`; a batch id holds neither `#` nor `:`, so it cannot meet an
issue's. `batch_record` in `operations_render.py` builds the four tab panels from the functions the
card's body uses, so card and inspector say the same. The CI panel leaves out the readiness facts'
"Whose move" line: R10's party is the one answer on this page. `Records` holds issues and batches;
only Operations adds batches. In Flow a batch's name is an `<a data-inspect="batch:<id>">` whose
address is `#card-<id>`, so the inspector lists it, a modified click opens the card, and it works with
scripts off.

`INSPECT_SCRIPT` turns the `[data-tab]` panels of a record it shows into tabs, with the ARIA pattern
of `TABS_SCRIPT`. It keeps the choice for the visit and writes it to the address while a batch is
shown. Its words that say "issue" say "item" where it may be a batch, and for a batch the page does
not hold its message links to Operations, not to Issues. Pages without batches keep their behaviour.

### The published copy

`write_board` returns the page's path, its card count and a function that renders the copy, so
nothing is rendered twice unless there is a `publish` command. `publish` takes that function in place
of the path; the watch, the drive loop and the driver (through its port) pass it on.

The copy is a second `build_board` and render of the same facts and ranking. It reuses what came from
the forge and git: the approval and proof reads, the overlaps, the environments, the gated window, the
merge stops. It does not get the session statuses, background set and notes, the activity record, the
dwell ledger, the last driver's limits record, the log, or the page notes made from any of them. A
`published` flag makes the card leave out the status pills, the session parts, the jump commands, the
wait pill and the dwell line, and the page leave out Time per wave and Activity. `published_copy`
then removes the page links, templates and markers as today; links to the forge stay.

The party there is you for a gate or a lane, other batches, CI when the run delivered and checks run,
and the merge queue, with the merge time as the only age. Everything else reads `not shown`.

### Names

The registry's page key becomes `operations`. `Legacy` gains `forward`, the old files a render
rewrites as forwarding pages; `board.html` is still deleted. The forwarding page is one constant with
the new file's name from the registry; its script is `location.replace(<file> + location.hash)`.
What a browser remembered under the old page's key and path (folded sections, open cards) is not
carried over, once. Overview's link takes the new key. A state directory written by an older fr needs
no step: until the first render of Operations its `batches.html` stays as it is and the other pages
show no link to Operations.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   operations.py         # pure: Flow, stage, party, time, order, counts
+   operations_render.py  # the page, Flow, batch_record, the view control's script
    kanban.py             # Card: lane verdict, queue state and combination
    kanban_render.py      # the Kanban view and its script; no document of its own
    components.py         # PAGES: batches -> operations; Legacy.forward
    records.py            # Records also holds batch:<id>; batch links marked
    inspector.py          # tabs of a record, `tab` in the address
    drive_log.py          # digest(): routine lines folded
    views.py              # WAVE_COUNTS, from render.py
    render.py             # Overview's link and words
    wave_driver_execute.py, wave_driver_ports.py   # hand the copy's function to publish
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py  # operations; batches, board as old names; the copy's function
    triage_drive_loop.py, triage_batch_cmd.py      # the same call and port
    triage_cmd.py, triage_queue_cmd.py             # the page's key and name
  plugins/super-fr/skills/fr-triage/SKILL.md, docs/   # + mirrors, AGENTS.md
+ tests/scenarios/triage-operations.sh
```

```text
Operations                                                   [Flow] [Kanban]
v Wave 40   13 merged, 5 in flight, 4 waiting · 2 wait for you
  batch                   progress          now                        waits for        for
  custom-compute-budget   [!][ ][ ][ ][ ][ ]  waits for your answer    you              9h 46m
    super-fr#2395         Design: brainstorm
  omp-command-visibility  [x][x][>][ ][ ][ ]  PR CI #2398: 14 passed,  CI, then         6m
    super-fr#2390         PR CI               12 running               you · reviewer
                                              queue CI: waiting
  > 12 finished batches
> Wave 30   3 merged · 1 waits for you
> Merged, held by a gate, in no batch   11
> Merge queue   1 waiting, 1 gated, 1 unapproved · 40 landed
> Time per wave    > Held elsewhere    > Activity
36 finished waves: History
```

```text
facts + ranking --> build_board --> Board --+--> Kanban view
activity.json, session reads --> Record ----+--> build_flow --> Flow view, batch records
dwell.json --------------------> Ledger ----+
publish: build_board(no sessions, no limits) --> build_flow(no record, no ledger) --> copy
```

## Verification

strategy: candidate
- triage-operations-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-operations.sh` runs the installed candidate over fixture state: two
repositories, a wave with a question open, a batch whose CI runs while its queue entry waits, a red
PR, an entry in a train, each gate before and after the merge, a gate label that was not counted, a
session that could not be read, one that is gone, a batch with two issues, a wave with only gates
left, a closed-out batch whose gate is open, a finished wave and a repeated log. It checks the rows,
parties, ages, order and counts, the forwarding page, both old commands, that the published copy holds
none of the session values planted in every source that can carry one, nothing loaded from the
network, and equal bytes from a second render.

The model is unit-tested per row of the stage and party tables, the scripts under node. A real browser
drives a realistic scope at 1440px and 390px wide, light and dark, with a mouse, with the keyboard
alone and with scripts off, for the rows' `visual` states; its evidence is redacted.

Scenarios and unit tests that use the old names move to the new ones; what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-batch-wave-operations--operations | `derio-net/super-fr` | `2027-01-batch-wave-operations--operations` | — |
