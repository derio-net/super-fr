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

- `render_board` (`kanban_render.py`) writes `batches.html`: queue section, time per wave, twelve
  columns, then the newest 50 lines of `drive.log`. 260 of the 269 cards are Done. The Tester column
  holds 2 batches and 13 merged PRs that belong to no batch. The queue line names 40 landed entries.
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
- `--publish` hands out the page without links and inspector content, but with each session's status,
  its ages, the jump commands and the activity lines.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Batches page becomes Operations: title `Operations`, file `operations.html`, command `fr triage operations`, at the same place in the page links. `fr triage batches` and `fr triage board` keep working: each says the new name, then does the same. |
| R2 | Every old address keeps working. A render writes `batches.html` as a small page that forwards to `operations.html` with the part after `#` kept, and has a plain link for when scripts are off. It is not listed in the page links. An address that names a card (`#card-<id>`) or a column shows the Kanban for that visit, opens the card and brings it into view. |
| R3 | Operations has two views, Flow and Kanban, with a control that switches between them. Flow is the default. The view the reader last chose is remembered per scope; a link that needs the other view does not change what is remembered. The address can name the view (`view=kanban`), so a copied address shows the same view. |
| R4 | The Kanban keeps its columns, cards, wave cutoff, remembered columns and open cards, and a card still expands in place. Each card has a link that opens its batch in the inspector. |
| R5 | Flow has one block per unfinished wave, with the waves that have work in flight first, the highest number first, then the others, then the unfinished batches with no wave. A wave with nothing in flight (only gates left, or nothing dispatched) starts closed. Finished waves are not in Flow; one line says how many there are and links to History. |
| R6 | A wave's header says how many of its batches have landed, are in flight, wait to start and ended without merging, which together are all its batches (a count of zero is left out), and how many wait for you. |
| R7 | Each batch of a wave that is not finished is one row: its name, its issues (each opens in the inspector, with its own stage in its tooltip and record), the progress strip, what happens now, whom it waits for and for how long. Landed batches that owe nothing more, and batches that ended without merging, are not rows: they are behind one closed line with their count. |
| R8 | The progress strip has six stages, the same for every batch: Design, Build, PR CI, Approval, Queue, After merge. Each is passed, current, failed or not reached. Under it stands the current stage in words, with the run's own step when it is known (`Design: brainstorm`). A step fr does not know is shown by its own name under Build. When the step was not read, the strip says `step not read` and marks neither Design nor Build as passed. The strip is about the batch; no issue is given a progress of its own. |
| R9 | "Now" lists what holds for the batch: the facts of the activity record with the words they have there, PR CI, queue CI and gate holds. PR CI and queue CI are two separate entries that are never merged or taken for each other. PR CI names the PR, the counts passed, failed and running, and links to the PR's checks. Queue CI names the entry's state, its slot and the base it was built on, since when, and links to that commit's checks. It says that the results of a queue build are not on the page. |
| R10 | Each row names exactly one party it waits for: you (with the role), the agent, background work, CI, the merge queue, another batch (by name), or the driver. When the sources do not tell, it says `not known`; it never falls back to another party. An open question or permission prompt is always you. A delivered PR whose CI still runs reads `CI, then you · reviewer` and does not count as waiting for you. |
| R11 | The time on a row is how long the batch has waited for that party: from the activity record's fact, else from the dwell ledger when that holds the same party. `≥` marks a time fr only saw under way, and `unknown` one it does not know. An observation whose source could not be read says when it was last seen. The page gives no verdict on whether a time is too long. |
| R12 | Rows that wait for you come first, the longest wait on top, then the rest by stage, the furthest first, then by name. A row with an unknown time comes after those with a known one. The same inputs give the same order. |
| R13 | A gate that still holds a batch is named on its row with who must pass it: `gate:ops-pre` before the merge, `gate:tester` and `gate:ops-post` after it, each environment apart. A gate label fr could not count says so and is never shown as passed. Merged PRs with an open gate that belong to no batch are in one closed section with their count, after the waves. |
| R14 | The merge queue, the time per wave, the issues other scopes hold and the activity log are each a closed section with a one-line summary that is readable while it is closed. The queue's line counts its entries by state and the landed ones and says when it is halted or held, and a halted or held queue starts open. Opening a section shows what the page shows today. |
| R15 | The activity section folds routine lines: repeated lines of one routine kind (collect, quiet pass, claim refresh, adopt, unchanged queue lines) become one line with their number and the time of the first and last. A refusal, a stop, a warning, a wait, a dispatch, a landing and every kind fr does not list as routine are always shown in full, newest first. |
| R16 | A click on a batch in Flow opens it in the inspector, with the same width, keys, Back, address and narrow-window behaviour as an issue (`#inspect=batch:<id>`). `j` and `k` walk the batches and issues Flow shows. The batch named in an issue's record opens in the inspector too, when the page holds it. |
| R17 | A batch in the inspector has four tabs, Summary, Session, CI and Timeline. Summary: stage, what happens now, whom it waits for, its issues, wave, dependencies, gates, rationale and next action. Session: each session of the batch with its role, status, since when, when it was last read, its runner, the place a person reads it and the command that reaches it. CI: PR CI and queue CI apart, with the readiness facts. Timeline: the batch's recorded events with their times. Each tab names its source and that source's time. |
| R18 | The chosen tab is in the address (`tab=ci`) and stays when the reader moves to another batch or the page reloads. The tabs work with the arrow keys. For an issue there are no tabs and the address carries none. |
| R19 | What the page does not hold is said, not guessed: no session read, no record on this host, no PR yet, checks not read. No question text, answer, log or transcript is on the page. |
| R20 | The copy that `--publish` hands out holds nothing observed from a session: no status, activity fact, wait or age that came from one, no terminal, tab or jump command, and no activity log. It keeps stages, issues, PR CI, queue state, gates and events. A party that only a session could tell reads `not shown`. It is made without reading those sources, so a new field cannot leak into it. The name it is published under does not change. |
| R21 | A reload keeps the view, the open sections, the scroll position, the inspected batch and its tab. |
| R22 | With scripts off the page is complete: both views show, one under the other, each with its heading; a batch's details are in its Kanban card; no control that does nothing shows. With storage unavailable everything works and nothing is remembered. |
| R23 | At 390px wide a row is a card with a label for each value, and nothing scrolls sideways. State, stage and party are never told by colour alone. Both views hold in light and dark and beside the open inspector. |
| R24 | The page still loads nothing from the network, the same inputs give the same bytes, and no text from the facts, the record or the log reaches a script or is read as markup. |
| R25 | Nothing here changes what the driver decides, collects or records: no new forge read, no new file but the two pages, and the dwell ledger is observed as before. |
| R26 | The fr-triage skill and its mirrors, the triage and wave-driver pages, the other pages that name Batches, the CLI reference and `AGENTS.md` describe Operations, its views, the address forms and what the published copy leaves out. |

## Non-goals

- Follow, and moving a pin across rebatching (S5). Filters on Operations (S4). Replay, execution
  intervals and the History page (S9). A live reader or logs on demand (`operational-observability`).
- An Artifacts tab: the page's sources hold no spec or plan path, and reading them is a new read.
- Check results of a queue build, subagents, and session detail the runners do not report.
- Overview keeps its wave tables and its links to batch cards; its Needs you now stays the full list.
- Acceptance rows of earlier features that say "Batches page" stay as they are: what they claim holds.

## Design

### The model (`fr/triage/operations.py`, new)

Pure, as `kanban.py` is: no clock, no file, no forge. `build_flow(board, record, ledger, now)` returns
the `Flow`: its waves, each with its counts and rows, the finished count and the gated PRs outside
batches. It decides nothing the board already decided: it reads `Card` (column, stage, wait, lane,
readiness, PR, dependencies), the activity `Record` and the dwell `Ledger`.

`Card` gains what the board computes today and drops: the lane's verdict, the queue entry's state,
and the combination that holds it (slot, base, tip, built at), from the plan's `QueueView` and the
record's replay. Nothing new is read for them.

**Stage.** The first row that matches:

| Stage | Holds when |
|---|---|
| not started | no dispatch |
| After merge | the PR merged |
| Queue | the queue's state is `ready`, `in train` or `waiting` for anything but CI or delivery |
| PR CI | the run delivered, and checks run or fail at the PR's head |
| Approval | the run delivered and checks are green |
| Design | the step is `brainstorm`, `spec-review`, `plan`, `plan-review` or `spec-plan-review` |
| Build | any other known step |
| not read | dispatched, and no step is known |

The step is the record's, else the position collect stored for the open PR. A red PR marks PR CI
failed, and an ejected queue entry marks Queue failed, whatever the current stage is. In a repo with
no CI the PR CI stage counts as passed once the run delivered.

**Party.** `owner_of(card, entry)` starts from `Card.wait` and corrects it with evidence:

1. an open wait in the record: you;
2. `you` from the board, when its only reason is the Reviewer lane and CI still runs: `CI, then you`;
3. `you`, `dependency`, `ci`, `agent` and `background` as the board says;
4. `queue`, when the queue knows the entry: the merge queue;
5. `queue` for a dispatched batch without a PR: `not known` when its session could not be read,
   the driver when the session is gone;
6. any other `queue`: the driver.

`wait_of` and the Kanban's pill stay as they are, so the ledger's history keeps its meaning.

**Time.** Each party names the facts that can date it (you: `wait`, `approval`; agent: `working`,
`idle`, `stalled`; CI: `ci`; queue: `queue`). The oldest of those facts that holds gives the age;
without one the ledger's `wait_since` does, when the ledger's party is the row's.

### The page (`operations_render.py`, new; `kanban_render.py`)

`render_operations` writes the page through `page_shell`: the view control, Flow, the Kanban, then
the four closed sections. It takes the Kanban's markup from `kanban_render.py`, which keeps the
columns, cards and their script and gives up the document. Flow is a `table.grid.stack` per wave
inside a `fold`, so phone layout, remembered sections and the `changed` mark come from S1. A wave's
fold is `flow-wave-<key>`; its items are batch, stage and party.

The view control is hidden until its script runs. `VIEW_SCRIPT` reads `view` from `frAddress`, then
what is remembered (`fr-triage:<scope>:operations:view`), then Flow. It listens to `fr:anchor` before
the fold script does, and shows the view that holds the target.

`digest(entries)` in `drive_log.py` is R15's rule: a closed table of routine kinds, everything else
whole. The page hands it the newest 400 lines and shows at most 50 entries.

### Batches in the inspector

A record's key may be `batch:<id>`; `#` never occurs in a batch id, so it cannot meet an issue's.
`batch_record` in `operations_render.py` builds the four tab panels from the functions the card's
body uses, so card and inspector say the same. `Records` holds issues and batches; only Operations
adds batches. `INSPECT_SCRIPT` turns the `[data-tab]` panels of a record it shows into tabs, with the
ARIA pattern of `TABS_SCRIPT`, and keeps the choice through `frAddress`. Its words that say "issue"
say "item" where it may be a batch. Pages without batches keep their behaviour.

### The published copy

`write_board` keeps what it built the page from. `publish` renders a second time from the same facts
and ranking with no session statuses, no record, no log and no page notes that came from them, then
`published_copy` removes links, templates and markers as today. Without a record or statuses, steps
4 to 6 of the party rule read `not shown`, and no age is given for a party a session decides.

### Names

The registry's page key becomes `operations`. `Legacy` gains `forward`, the old files a render
rewrites as forwarding pages; `board.html` is still deleted. The forwarding page is one constant with
the new file's name from the registry; its script is `location.replace(<file> + location.hash)`.
Remembered sections of the old page key are not carried over. The driver's page list, its ports and
Overview's link take the new key; a state directory written by an older fr needs no step.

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
    render.py             # Overview's link and words
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py  # operations; batches, board as old names; publish renders apart
    triage_drive_loop.py  # the published copy through the same call
  plugins/super-fr/skills/fr-triage/SKILL.md, docs/   # + mirrors, AGENTS.md
+ tests/scenarios/triage-operations.sh
```

```text
Operations                                                   [Flow] [Kanban]
v Wave 40   13 landed · 5 in flight · 4 waiting · 2 wait for you
  batch                   progress          now                        waits for        for
  custom-compute-budget   [!][ ][ ][ ][ ][ ]  waits for your answer    you              9h 46m
    super-fr#2395         Design: brainstorm
  omp-command-visibility  [x][x][>][ ][ ][ ]  PR CI #2398: 14 passed,  CI, then         6m
    super-fr#2390         PR CI               12 running               you · reviewer
                                              queue CI: waiting
  > 13 landed
> Wave 30   2 landed · 1 wait for you (gate:tester)
> Merged, held by a gate, in no batch   14
> Merge queue   1 waiting, 1 gated, 1 unapproved · 40 landed
> Time per wave    > Held elsewhere    > Activity
38 finished waves: History
```

```text
facts + ranking --> build_board --> Board --+--> Kanban view
activity.json, session reads --> Record ----+--> build_flow --> Flow view, batch records
dwell.json --------------------> Ledger ----+
publish: build_board(no sessions) --> build_flow(no record, no ledger parties) --> copy
```

## Verification

strategy: candidate
- triage-operations-docs: none — `fr docs check` in CI, the mirror and README tripwires and the `docs-accuracy` lens verify the pages

`tests/scenarios/triage-operations.sh` runs the installed candidate over fixture state: two
repositories, a wave with a question open, a batch whose CI runs while its queue entry waits, a red
PR, an entry in a train, each gate before and after the merge, a gate label that was not counted, a
session that could not be read, one that is gone, a batch with two issues, a wave with only gates
left, a finished wave and a repeated log. It checks the rows, parties, ages, order and counts, the
forwarding page, both old commands, that the published copy holds no session value planted in the
fixture, nothing loaded from the network, and equal bytes from a second render.

The model is unit-tested per row of the stage and party tables, the scripts under node. A real browser
drives a realistic scope at 1440px and 390px wide, light and dark, with a mouse, with the keyboard
alone and with scripts off, for the rows' `visual` states; its evidence is redacted.

Scenarios and unit tests that use the old names move to the new ones; what they check stays.

## Test Plan

Nothing to walk: the pages are files a command writes, and the candidate walk and the browser evidence exercise them before the merge.
