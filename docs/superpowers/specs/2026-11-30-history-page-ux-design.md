---
fr_schema: 2
---
# History page UX: waves at a glance, a board replay, and a frozen archive

## Background

The triage History page (`history.html`, `fr triage history render`,
`packages/fr/src/fr/triage/history.py`) answers "How did we get here?". On this repo's scope
it is 864 KB and hard to navigate:

- a **Snapshot timeline** of 27 tabs, one pre-rendered panel each (figures, stage counts, diff);
- **Finished waves** as 25 tabs, each the Backlog's wave table;
- three **hand-built fragments** that `history/manifest.yaml` places after them:
  `closing-order.html` ("The 2026-10-02 closing order, and how it went"),
  `origins-2026-10-02.html` ("Found or made?") and `history-2026-10-02.html` ("History to
  2026-10-02"). Together about 470 KB. `authored-src/build.py` built them once from the
  pages published on 2026-10-02; nothing the driver does changes them.

The Batches page (`batches.html`, "What is running, and what needs me?",
`kanban_render.py`) carries finished waves too: its **Merge queue** section prints a
`wave_report` for every queue record (waves 22–27 and three "between waves" blocks today),
and its **Time per wave** section a block for every wave the dwell ledger knows. Both are
history, not "what is running".

Two sources say where a batch was, and when:

- the **dwell ledger** (`dwell.json`, `fr.triage.dwell`, written by `write_board`): exact
  board columns and wait parties per batch, as closed intervals; only since the ledger
  started (2026-11-28 on this scope);
- the **batch events** in `judgements.yaml` (dispatch, approval, post_merge, closeout,
  cancel, conflict, red_handback, …), the queue records' events (`queue_built`,
  `queue_land`, `queue_drain`, …), and the batch PRs' `created_at` / `merged_at` in
  `facts.json`: back to wave 1, but with no record of a gate label's arrival, so the
  Needs-you lanes cannot be rebuilt from them.

The stored snapshots (`snapshots/`, 27 on this scope, a gap from 10-07 to 11-14) are too
sparse to drive a replay, but each marks a moment worth seeing.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Batches page shows only unfinished work: its Merge queue section omits the report of every queue record whose wave is finished (`batch_drive.finished_waves`) and every "between waves" report but the newest, and its Time per wave section omits every finished wave's block. The queue lines and the open wave's report and time stay. |
| R2 | The History page shows the finished waves as one summary table, one row per wave in wave order: the wave, its first dispatch and its end (the last merge or cancel among its batches), the batch count split into merged and cancelled, its wall time (first dispatch to end), the CI cycles its queue report counted, and its longest batch with that batch's wall time. A figure no source holds is `—`. A cancelled wave is marked as such. |
| R3 | Each wave row expands, in place, to that wave's detail: the batch table the page shows today (`render.wave_table`), its merge queue report or reports, and its time per column and per wait party from the dwell ledger. A part with no data is left out with one line saying so. The "between waves" queue reports the Batches page no longer shows are listed together in one folded block after the table. |
| R4 | The History page has a **board replay**: the Batches board's columns in the Batches page's order (`kanban.COLUMNS`), showing every batch where it stood at a chosen moment. A slider spans the earliest batch event to the render time and can be dragged; the board follows it. |
| R5 | A batch's column at moment *t* comes from the dwell ledger when an interval of that batch covers *t*. Otherwise it is rebuilt from events: before its first dispatch, `waiting` when a batch its `after` names has not merged by *t*, else `proposed`; from its first dispatch, `running`; from its PR's creation, `pr-open`; from its merge (PR `merged_at`, else its `post_merge` event), `closing-out`; from a close-out event with `archived` set, `done`; from a `cancel` event, `done` with a cancelled pill. A batch is on the board from its first sighting: its first event, the earliest snapshot naming it, or its first ledger interval, whichever is earliest; a batch with none of these appears at the render time. The slider marks the stretch before the ledger's first interval as "reconstructed: the Needs-you lanes are not known here". |
| R6 | The replay has a play/pause button and a step selector, `1 hour`, `6 hours` (default), `1 day`, `1 week` and `next change`. Playing advances the slider one step per second and stops at the render time. The left and right arrow keys step back and forward while the slider has focus. |
| R7 | Each replay card shows the batch id, its title, its wave and its wall time at *t*: first dispatch to the earlier of *t* and its end (merge, or cancel), `—` before its first dispatch. Each wave present on the board at *t* shows its elapsed time at *t* in a legend above the board: its first dispatch to the earlier of *t* and the wave's end. |
| R8 | Each stored snapshot is a tick on the slider. Clicking a tick moves the replay to it, and while the replay sits at a snapshot's moment, a panel under the board shows that snapshot's figures, stage counts and its diff from the snapshot before, as the timeline panel does today. The separate Snapshot timeline section is removed. |
| R9 | The History page opens with a navigation bar that stays at the top of the screen and links to the Replay, Waves and Archive sections. The replay is open; the Waves detail rows are closed. The replay's data is embedded once in the page as one JSON block, and the page loads nothing from the network that it does not load today. Same inputs, same bytes: the render time is the only clock. |
| R10 | The History page lists every `history/archive/*.html` in the scope's state directory, newest name first, in an Archive section as links relative to the page, and says "No archived pages." when there are none. Files under `history/archive/` are never spliced into the page, whatever the manifest says. |
| R11 | This repo's three 2026-10-02 fragments become one standalone, self-contained archive page, `history/archive/2026-10-02.html` in this scope's state (so its export lands at `docs/triage/derio-net--super-fr/history/archive/2026-10-02.html`), with a heading that says it is a frozen record of 2026-10-02 and is not updated. Its links point only to `github.com/derio-net/*`; the one `claude.ai` link is removed. The three fragments leave `history/manifest.yaml` and the scope's `history/` directory, their stale copies leave `architecture/`, and `authored-src/build.py` stops writing them. |

## Design

### A. Batches page: unfinished only (R1)

`kanban.build_board` keeps building `wave_reports` from every queue record; `kanban_render`
filters at render time with the one predicate the History page and the driver already
use, `batch_drive.finished_waves`. The filter takes `Board.finished`, a new
`frozenset[str]` field `build_board` fills by calling
`finished_waves(judgements.batches, batch_stages(facts, judgements))` (the board does not
call it today; its 30-day cutoff, `cutoff_hidden_waves`, is a different rule and stays). `_queue_section` drops a report whose `str(wave)` is in it, and keeps only the
newest `wave is None` report (the last in record order). `_wave_time_section` skips a
`WaveTime` whose wave is finished. Nothing moves out of `kanban.py`; the History page reads
the same `wave_report` and `wave_time` functions directly.

### B. History waves table (R2, R3)

A new pure module `fr/triage/history_waves.py`:

```python
@dataclass(frozen=True)
class WaveRow:
    wave: str
    cancelled: bool
    first_dispatch: datetime | None
    end: datetime | None
    merged: int
    cancelled_count: int
    cycles: int | None          # sum over the wave's queue report PRs; None: no report
    longest: tuple[str, timedelta] | None

def batch_end(b: Batch, facts: Facts) -> datetime | None      # merge (PR merged_at, else post_merge) or cancel
def batch_wall(b: Batch, facts: Facts, at: datetime) -> timedelta | None
def wave_rows(facts, judgements, reports, finished) -> list[WaveRow]
```

`batch_end` / `batch_wall` are shared with the replay (§C) so one definition of a batch's
wall time exists. `history.py`'s `_finished_waves` is replaced by `_waves`: one `<table>`
whose rows are `<details>`-style expanders (a `<tbody>` per wave, its detail row hidden
until the row's button is pressed, so the table keeps its columns). The detail holds
`render.wave_table(...)` as today, the wave's `WaveReport`s rendered by a function moved
from `kanban_render._queue_section` into `render.py` as `queue_report_html` (both pages
call it), and the wave's `WaveTime` rendered by `_wave_block`, moved the same way. The
History command reads `dwell.json` read-only (`dwell.load`) and passes the ledger in;
`write_board` stays its one writer.

### C. Board replay (R4–R8)

A new pure module `fr/triage/replay.py` builds the replay's data; the browser only draws it.

```python
@dataclass(frozen=True)
class Span:            # one batch in one column from start to end (end None: still there)
    column: Column
    start: datetime
    end: datetime | None
    exact: bool        # from the ledger (True) or rebuilt from events (False)
    cancelled: bool = False

def batch_spans(b, facts, judgements, ledger, snapshots, now) -> tuple[Span, ...]
def replay_data(facts, judgements, ledger, snapshots, reports, now) -> dict  # JSON-ready
```

`batch_spans` rebuilds the event spans per R5, then overlays the ledger: every ledger
interval (and the open interval, ending at `now`) replaces whatever the events said for the
time it covers. `waiting` vs `proposed` before the first dispatch is decided per `after`
dependency's merge time, so a batch can move from `waiting` to `proposed` without an event of
its own. `replay_data` emits, sorted and with ISO timestamps:

```json
{"columns": [["proposed", "Proposed"], ...],
 "start": "...", "end": "...", "exact_from": "..." | null,
 "batches": [{"id": "...", "title": "...", "wave": 20, "dispatch": "..."|null,
              "end": "..."|null, "spans": [["running", "...", "...", true, false], ...]}],
 "waves": [{"wave": "20", "first": "...", "end": "..."|null}],
 "snapshots": [{"at": "...", "panel": "<escaped html>"}]}
```

A snapshot's panel is today's `_snapshot_panel` HTML, rendered once. `history.py` writes it
into `<script type="application/json" id="replay-data">` with `<`, `>` and `&` escaped as
`<`, `>` and `&`, so no title can close the block.

The replay's script (a new `REPLAY_SCRIPT` constant in `history.py`, appended after
`PAGE_SCRIPT`) parses that block, draws the columns, and on every slider change places each
batch in the span covering *t* (no span: not on the board), writes the card's wall time
(R7, using the batch's `dispatch` and `end`), the wave legend, and the snapshot panel when *t*
equals a snapshot's `at`. The slider is an `<input type="range">` over seconds since
`start`, with the snapshot ticks drawn as a `<datalist>` and as clickable marks; the shaded
"reconstructed" stretch runs from `start` to `exact_from`. Play uses `setInterval(…, 1000)`;
`next change` jumps to the next span boundary or snapshot after *t*. Without script the
section says the replay needs JavaScript.

### D. Page layout (R9)

The sections, in order: nav bar, Replay (open), Waves, Archive, then any authored fragments
the manifest still lists. `GENERATED` becomes `("replay", "waves", "archive")`; `MOVED`
maps the old names `timeline` and `finished-waves` to the new ones in place (as `waves`
already maps to `backlog`), so an older manifest keeps rendering, with the notice
`moved_notes` already prints. The nav is a `<nav class="sticky">` with three anchors, styled
in `history.CSS`.

### E. Archive (R10, R11)

`history.py` lists `state_dir / "history" / "archive" / "*.html"` (sorted by name,
descending) and links each as `history/archive/<name>`. `fragments.resolve_manifest`
splices only the names a manifest lists, so an archive file is never spliced unless a
manifest names it by path; the History page's resolve refuses an entry containing `/`
(reported as a manifest error naming the entry, like a malformed fragment), and a test pins
it.
`history/` is already in `state_sync.DURABLE_DIRS`, so export and import carry the archive
with no change there.

The archive page is built once, by a one-off script in `authored-src/` that wraps the three
fragments in a document with the History page's CSS inlined, writes it into the state, and
is then deleted with the fragments (the `old/` and `extracted/` sources stay, as the
fragments' origin). This is data work in this scope's state, done through
`fr triage state import --only` and then `fr triage state export`, never by editing
`docs/triage/` alone.

## Design shape

```
packages/fr/src/fr/triage/
  history.py          ~ sections: nav, replay, waves, archive (was: timeline, finished-waves)
                      + REPLAY_SCRIPT, replay JSON block, archive listing; GENERATED/MOVED updated
  history_waves.py    + WaveRow, wave_rows, batch_end, batch_wall          (pure)
  replay.py           + Span, batch_spans (events, then ledger overlay), replay_data   (pure)
  render.py           + queue_report_html, wave_time_html (moved from kanban_render)
  kanban.py           ~ Board.finished: frozenset[str]
  kanban_render.py    ~ queue + time-per-wave sections skip finished waves; one between-waves report
packages/fr/src/fr/commands/
  triage_history_cmd.py ~ reads dwell.json read-only, passes ledger + queue reports
docs/triage/derio-net--super-fr/        (through state import/export)
  history/manifest.yaml          ~ replay, waves, archive
  history/archive/2026-10-02.html  + the frozen archive
  history/*-2026-10-02.html, closing-order.html   - removed
  architecture/{closing-order,origins-2026-10-02,history-2026-10-02}.html  - removed (orphans)
  authored-src/build.py          ~ only runs pipeline.py
docs/explainers/fr-triage.md     ~ History section: replay, waves table, archive
```

```
time ──────────────────────────────────────────────────────────▶ now
       [ reconstructed from events          ][ exact (dwell ledger) ]
batch:  proposed ─ dispatch▶ running ─ PR▶ pr-open ─ merge▶ closing-out ─ archived▶ done
                                                    └ cancel ▶ done (cancelled)
```

## Verification

strategy: candidate
gate: developer

- batches-unfinished-only: candidate — the scenario renders Batches from a fixture state with a finished and an open wave and finds only the open wave's queue report and time
- history-waves-table: candidate — the scenario renders History from the same fixture and finds one row per finished wave with its wall time, cycles and expandable detail
- history-board-replay: candidate — the scenario reads the page's replay JSON and finds each fixture batch in the expected column at chosen moments on both sides of the ledger's start; unit tests cover the span rebuild; the drag and play behaviour is checked by a script-load smoke check, not a browser
- history-archive-section: candidate — the scenario places a file under `history/archive/` and finds it linked and not spliced

## Out of scope

- Recording a timestamp when a gate label changes (so the Needs-you lanes could be replayed
  exactly before the ledger): a judgements schema change, left for a later feature.
- A headless-browser test of the replay's interaction.
- Publishing the archive on the documentation site.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-history-page-ux | `derio-net/super-fr` | `2026-11-30-history-page-ux` | — |
