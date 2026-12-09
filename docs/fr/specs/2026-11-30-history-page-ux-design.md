---
fr_schema: 3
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
`wave_report` for every queue record of the scope (waves 22–27 and three "between waves"
blocks today), and its **Time per wave** section a block for every wave the dwell ledger
knows. Both are history, not "what is running".

Two sources say where a batch was, and when:

- the **dwell ledger** (`dwell.json`, `fr.triage.dwell`, written only by `write_board`):
  exact board columns and wait parties per batch, as closed intervals plus an open one; only
  since the ledger started (2026-11-28 on this scope), and a batch's intervals are capped
  (`CAP`, `truncated`);
- the **batch events** in `judgements.yaml` (dispatch, approval, post_merge, closeout,
  cancel, conflict, red_handback, …), the queue records' events, and the batch PRs'
  `created_at` / `merged_at` in `facts.json`: back to wave 1, but with no record of a gate
  label's arrival (so the Needs-you lanes cannot be rebuilt) and no `closed_at` for a PR
  closed unmerged.

The stored snapshots (`snapshots/`, 27 on this scope, a gap from 10-07 to 11-14) are too
sparse to drive a replay, but each marks a moment worth seeing.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The Batches page shows only unfinished work: its Merge queue section omits the report of every queue record whose wave is finished (`batch_drive.finished_waves`) and, per repo, every "between waves" report but that repo's newest; its Time per wave section omits every finished wave's block. The queue lines and each unfinished wave's report and time stay. |
| R2 | The History page shows the finished waves as one summary table, one row per wave in wave order: the wave, its first dispatch, its end (the latest batch end, R5a), its batches counted as merged (`merged` or `partial`), cancelled, and other (`abandoned`, `obsolete`, `left-scope`), its wall time (first dispatch to end), the CI cycles its queue reports counted, and its longest batch with that batch's wall time. A figure no source holds is `—`; a figure resting on an approximate end (R5a) carries `≈`. A wave whose batches all ended cancelled, abandoned or obsolete is marked cancelled (`views.cancelled_waves`). |
| R3 | Each wave row expands, in place, to that wave's detail: the batch table the page shows today (`render.wave_table`), its merge queue report or reports, and its time per column and per wait party from the dwell ledger. A part with no data is left out with one line saying so. The "between waves" queue reports the Batches page no longer shows are listed, per repo, in one folded block after the table. A dwell ledger that cannot be read is reported as the Batches page reports it (`dwell.load`'s note), and the rest of the page still renders. |
| R4 | The History page has a **board replay**: the Batches board's columns in the Batches page's order (`kanban.COLUMNS`), showing every batch where it stood at a chosen moment *t*. A slider can be dragged from the start (the earliest of every batch event, every snapshot and every ledger interval) to the render time; the board follows it. |
| R5 | A batch's column at *t* comes from the dwell ledger when one of that batch's ledger intervals (closed, or the open one ending at the render time) covers *t*. Otherwise it is rebuilt from events by the table in §C: the latest rebuild event at or before *t* decides the column; before any, the batch is `waiting` when some batch its `after` names does not yet meet the dependency at *t* (merged by then, or obsolete), else `proposed`. A batch is on the board from its first sighting: the earliest of its first event, the earliest snapshot naming it and its first ledger interval; a batch with none of these appears at the render time. |
| R5a | A batch's end is the time of its terminal event: its merge (its PR's `merged_at`, else its `post_merge` event) for `merged` and `partial`, its `cancel` event for `cancelled`. An `abandoned`, `obsolete` or `left-scope` batch has no dated terminal event; its end is its last event, marked approximate. A batch with no end has wall time up to *t* (replay) or `—` (waves table) and is never a wave's longest batch. |
| R6 | The replay has a play/pause button and a step selector, `1 hour`, `6 hours` (default), `1 day`, `1 week` and `next change`. Playing advances the slider one step per second and stops at the render time. The left and right arrow keys step back and forward while the slider has focus. |
| R7 | Each replay card shows the batch id, its title, its wave and its wall time at *t*: first dispatch to the earlier of *t* and its end (R5a), `—` before its first dispatch. A card whose current span was rebuilt from events (not read from the ledger) carries `≈`. Each wave on the board at *t* shows its elapsed time at *t* in a legend above the board: its first dispatch to the earlier of *t* and the wave's end. The slider shades the stretch before the ledger's first interval, labelled "reconstructed: the Needs-you lanes are not known here". |
| R8 | Each stored snapshot is a tick on the slider. Clicking a tick moves the replay to it, and a panel under the board shows the latest snapshot at or before *t*, headed with that snapshot's moment: its figures, stage counts and its diff from the snapshot before, as the timeline panel does today (none before the first snapshot). The separate Snapshot timeline section is removed. |
| R9 | The History page opens with a navigation bar that stays at the top of the screen and links to the Replay, Waves and Archive sections. The replay is open; the wave detail rows are closed. The replay's data is embedded once in the page as one JSON block whose `<`, `>` and `&` are written as JSON escapes, so no value can end the block; the page's script writes every id, title and wave label as text, and inserts as markup only the snapshot panels the server rendered. The page loads nothing from the network that it does not load today. Same inputs, same bytes: the render time is the only clock. |
| R10 | The History page lists every `history/archive/*.html` in the scope's state directory, newest name first, in an Archive section as links relative to the page, and says "No archived pages." when there are none. An archive file is never spliced into the page. |
| R11 | This repo's three 2026-10-02 fragments become one standalone archive page, `docs/triage/derio-net--super-fr/history/archive/2026-10-02.html`, with a heading that says it is a frozen record of 2026-10-02 and is not updated. It names no host, org, repo or user outside `derio-net` in its text or links, and the private `claude.ai` artifact link is removed from it and from every copy kept in `docs/triage/` (`authored-src/old/`, `authored-src/extracted/`). The three fragments leave `history/manifest.yaml` and `history/`, their stale copies leave `architecture/`, and `authored-src/build.py` stops writing them. |

## Design

### A. Batches page: unfinished only (R1)

`kanban.Board` gains `finished: frozenset[str] = frozenset()` (defaulted, so every existing
`Board(...)` keeps working). `build_board` fills it with
`finished_waves(judgements.batches, batch_stages(facts, judgements))`; the board does not call
it today, and its 30-day cutoff (`cutoff_hidden_waves`) is a different rule and stays.
`build_board` keeps building `wave_reports` from the scope's own queue records
(`q.scope == snapshot.scope_id`), as now. The filter is applied in `kanban_render`:
`_queue_section` drops a report whose `str(wave)` is in `board.finished` and keeps, per repo,
only the last `wave is None` report in record order; `_wave_time_section` skips a `WaveTime`
whose wave is finished.

### B. History waves table (R2, R3, R5a)

`dwell.wave_time` is refactored to take `(ledger, waves: Mapping[str, int | None], now)`, a
batch id → wave map, instead of a `Board`; `kanban_render` passes
`{c.batch.id: c.wave for col in board.columns for c in col.cards}` and History passes the map
built from `judgements.batches`. Its output is unchanged.

A new pure module `fr/triage/history_waves.py`:

```python
@dataclass(frozen=True)
class End:
    at: datetime
    approximate: bool

def batch_end(b: Batch, facts: Facts) -> End | None           # R5a
def batch_wall(b: Batch, facts: Facts, at: datetime) -> tuple[timedelta, bool] | None

@dataclass(frozen=True)
class WaveRow:
    wave: str                    # str(batch.wave), the key finished_waves uses
    cancelled: bool
    first_dispatch: datetime | None
    end: End | None
    merged: int
    cancelled_count: int
    other: int
    cycles: int | None           # sum over the wave's queue reports' PRs; None: no report
    longest: tuple[str, timedelta, bool] | None   # id, wall, approximate

def wave_rows(facts, judgements, reports, finished) -> list[WaveRow]
```

`batch_end` and `batch_wall` are the one definition of a batch's end and wall time; the replay
(§C) reads them too. History calls `wave_report` with the same scope filter `build_board`
applies (moved into a small `kanban.scope_queues(judgements, scope_id)` both call).

`history.py`'s `_finished_waves` becomes a table: one `<tbody>` per wave holding the summary
row and a detail row hidden until the row's button (`aria-expanded`) is pressed. The detail
holds `render.wave_table(...)` as today, the wave's `WaveReport`s and its `WaveTime`. The two
renderers the Batches page has for those (`_queue_section`'s report table, `_wave_block`) are
imported from `kanban_render` as public functions (`report_table`, `wave_block`), not moved:
History already imports from `render`, and importing `kanban_render` adds no cycle
(`kanban_render` does not import `history`). `write_history` reads `dwell.json` with
`dwell.load` (read only; `write_board` stays its one writer) and shows its note among the
page notes.

### C. Board replay (R4–R8)

A new pure module `fr/triage/replay.py` builds the replay's data; the browser only draws it.

The rebuild table (R5). Each row is an event, where its time comes from, and the column it
starts; the latest event at or before *t* wins.

| Event | Time | Column |
|---|---|---|
| a dispatch | `DispatchEvent.at` | `running` |
| the batch's PR opened (`batch_pr`, the PR of the last dispatch) | `PullRequest.created_at` | `pr-open` |
| the merge | `PullRequest.merged_at`, else `PostMergeEvent.at` | `closing-out` |
| a close-out with `archived` set | `CloseoutEvent.at` | `done` (or `partial` when the batch's stage is `partial`) |
| a cancel | `CancelEvent.at` | `done`, cancelled pill |
| abandoned (PR closed unmerged) | the batch's last event, approximate | `done`, abandoned pill |
| obsolete | the batch's last event (or first sighting), approximate | `obsolete` |
| left scope | the batch's last event, approximate | `done`, left-scope pill |

A re-dispatch after a cancel is a later dispatch, so the batch is `running` again from it. A PR
opened for an earlier dispatch is not in the facts (`batch_pr` keeps only the PR of the last
dispatch), so an earlier dispatch shows `running` until its next event.

```python
@dataclass(frozen=True)
class Span:            # one batch in one column from start to end (end None: up to now)
    column: Column
    start: datetime
    end: datetime | None
    exact: bool        # read from the ledger (True) or rebuilt from events (False)
    pill: str = ""     # cancelled | abandoned | left-scope | partial | ""

def batch_spans(b, facts, judgements, ledger, snapshots, now) -> tuple[Span, ...]
def replay_data(facts, judgements, ledger, snapshots, now) -> dict  # JSON-ready
```

`batch_spans` rebuilds the event spans by the table, splits the pre-dispatch stretch into
`waiting` / `proposed` at the moments each `after` dependency comes to meet the dependency
(`batch.meets_dependency`: merged, or obsolete at its approximate end), then overlays the
ledger: each ledger interval replaces what the events said for the time it covers, with
`exact=True`, unless it is the batch's first ledger interval marked `first_seen` (its start
is only when the ledger first saw it) or the entry is `truncated`; those keep `exact=False`.
`replay_data` emits:

```json
{"columns": [["proposed", "Proposed"], ...],
 "start": "...", "end": "...", "exact_from": "..." | null,
 "batches": [{"id": "...", "title": "...", "wave": "20" | null,
              "dispatch": "..." | null, "end": "..." | null, "end_approx": false,
              "spans": [["running", "...", "...", true, ""], ...]}],
 "waves": [{"wave": "20", "first": "...", "end": "..." | null}],
 "snapshots": [{"at": "...", "panel": "<server-rendered html>"}]}
```

Batches sorted by id, spans by start, waves by number, snapshots by time; timestamps ISO-8601
UTC. A snapshot's panel is today's `_snapshot_panel` HTML, rendered once. `history.py`
serialises with `json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`
and then replaces `<`, `>` and `&` with their JSON escapes (backslash, `u`, then `003c`,
`003e` and `0026`), and writes it into `<script type="application/json" id="replay-data">`.

The replay's script (a new `REPLAY_SCRIPT` constant in `history.py`, appended after
`PAGE_SCRIPT`) parses that block with `JSON.parse`, builds the columns with
`document.createElement` and `textContent`, and on every slider change places each batch in
the span covering *t* (no span: not on the board), writes its wall time and `≈` (R7), the wave
legend, and, when *t* equals a snapshot's `at`, that snapshot's `panel` through `innerHTML`
(the only markup it inserts). The slider is an `<input type="range">` over seconds since
`start`; ticks are clickable marks above it; the shaded stretch runs from `start` to
`exact_from`. Play uses `setInterval(…, 1000)`; `next change` jumps to the next span boundary
or snapshot after *t*. Without script, the section says the replay needs JavaScript.

### D. Page layout and section names (R9)

The sections, in order: nav bar, Replay (open), Finished waves, Archive, then any authored
fragments the manifest still lists. `GENERATED` becomes `("replay", "finished-waves",
"archive")`; `MOVED` keeps `{"waves": "backlog"}`. The old in-page name `timeline` is
handled by a new `renamed` argument of `fragments.resolve_manifest` (`{"timeline":
"replay"}` for History): a manifest entry `timeline` resolves to `replay` in the same
position, with the note "manifest names `timeline`, now `replay`". `moved` is checked before
`renamed`, and a name may not be in both (a `TriageError`). The nav is a `<nav
class="sticky">` with three anchors, styled in `history.CSS`.

### E. Archive (R10, R11)

`history.py` lists `state_dir / "history" / "archive" / "*.html"` (sorted by name,
descending) and links each as `history/archive/<name>`. `resolve_manifest` already refuses a
manifest entry naming a path (`fragments.py`'s `load` refuses a `/`), so an archive file
cannot be spliced; a new test pins that for `history/archive/`. `history/` is already in
`state_sync.DURABLE_DIRS`, so export and import carry the archive with no change there.

The archive page is assembled once from the three fragments by a script the implementer
runs and does not commit (its output is committed): the fragments wrapped in one document
with the History page's CSS and `FONTS` link (the font stylesheet is the only thing it loads;
it uses no other file), under a frozen-record heading. The PR, under
`docs/triage/derio-net--super-fr/`: adds `history/archive/2026-10-02.html`; deletes
`history/{closing-order,origins-2026-10-02,history-2026-10-02}.html` and the same three
names in `architecture/`; sets `history/manifest.yaml` to `replay`, `finished-waves`,
`archive`; cuts the history half out of `authored-src/build.py` (it keeps running
`pipeline.py`); and removes the `claude.ai` link from `authored-src/old/*.html` and
`authored-src/extracted/extract-origins.json`.

After merge, on the host that runs this scope's driver, the state takes the same change in the
documented direction (`docs/triage/README.md`, "Which way it flows"):
`fr triage state import --from docs/triage --repo derio-net/super-fr --only history --only
architecture --only authored-src`, then the driver's next export finds no drift. This is a
`developer` step (§ Rollout), not a gate.

### F. Docs, help and rows

- `docs/explainers/fr-triage.md`: a History section is added (replay, waves table, archive);
  its Time per wave paragraph says finished waves now show on History and drops the 30-day
  remark for them.
- `fr triage history` help and `render`'s docstring name the replay and the waves table;
  `scripts/sync-readme.py` regenerates README and `docs/reference/cli.md`.
- Merged rows this change makes untrue are amended in this feature's fragment:
  `triage-history-page` (reword: no snapshot timeline section; the replay and waves table),
  `triage-history-pr-summary` (reword: its timeline fold is gone; the waves table holds the
  summary), `batch-wave-time-summary` (reword: the Batches page shows unfinished waves; finished
  ones on History), `wave-queue-visible` (reword: the Batches page shows unfinished waves'
  reports).

## Design shape

```
packages/fr/src/fr/triage/
  history.py          ~ sections: nav, replay, finished-waves (table), archive (was: timeline, tabs)
                      + REPLAY_SCRIPT, replay JSON block, archive listing; GENERATED updated
  history_waves.py    + End, WaveRow, wave_rows, batch_end, batch_wall          (pure)
  replay.py           + Span, batch_spans (events table, then ledger overlay), replay_data (pure)
  fragments.py        ~ resolve_manifest(..., renamed=) — in-page rename keeps position, one note
  dwell.py            ~ wave_time(ledger, waves: Mapping[str, int | None], now)   (was: board)
  kanban.py           ~ Board.finished: frozenset[str] = frozenset(); + scope_queues()
  kanban_render.py    ~ queue + time-per-wave sections skip finished waves; newest between-waves per repo
                      ~ report_table, wave_block made public for History
packages/fr/src/fr/commands/
  triage_history_cmd.py ~ dwell.load (read only) + note; scope_queues; help text
docs/triage/derio-net--super-fr/
  history/manifest.yaml                ~ replay, finished-waves, archive
  history/archive/2026-10-02.html      + the frozen archive
  history/{closing-order,origins-2026-10-02,history-2026-10-02}.html      - removed
  architecture/{closing-order,origins-2026-10-02,history-2026-10-02}.html - removed (orphans)
  authored-src/build.py                ~ only runs pipeline.py
  authored-src/old/*.html, extracted/extract-origins.json  ~ claude.ai link removed
docs/explainers/fr-triage.md           + History section; ~ Time per wave paragraph
README.md, docs/reference/cli.md       ~ regenerated help lines
tests/scenarios/history-page-ux.sh     + the candidate scenario
```

```
time ──────────────────────────────────────────────────────────▶ now
       [ rebuilt from events (≈)            ][ dwell ledger (exact) ]
batch:  proposed/waiting ─ dispatch▶ running ─ PR▶ pr-open ─ merge▶ closing-out ─ archived▶ done
                                  ▲ re-dispatch   └ cancel ▶ done (cancelled)
                                  └───────────────┘  abandoned / left-scope ≈ ▶ done
```

## Verification

strategy: candidate
gate: developer

- batches-unfinished-only: candidate — `tests/scenarios/history-page-ux.sh` renders Batches from a fixture state with a finished and an open wave and finds only the open wave's queue report and time
- history-waves-table: candidate — the same scenario renders History and finds one row per finished wave with its wall time, cycles and expandable detail
- history-board-replay: candidate — the scenario reads the page's replay JSON and finds each fixture batch in the expected column at chosen moments on both sides of the ledger's start; unit tests cover the rebuild table; the drag and play behaviour gets a script-load smoke check, no browser
- history-archive-section: candidate — the scenario places a file under `history/archive/` and finds it linked and not spliced

## Test Plan

- pre-merge — CI: `Board.finished`, the queue and time-per-wave filters, newest between-waves report per repo (R1) (row `batches-unfinished-only`).
- pre-merge — CI: `batch_end` for every terminal stage, `batch_wall`, `wave_rows` counts and `≈`, the refactored `wave_time` unchanged on the Batches page, the ledger-unreadable note (R2, R3, R5a) (row `history-waves-table`).
- pre-merge — CI: every row of the rebuild table, re-dispatch after cancel, waiting on a merged and on an obsolete dependency, ledger overlay with `first_seen` and `truncated`, start spanning snapshots and ledger, snapshot ticks and panels, JSON escaping and byte-identical renders, the script parsed by `node --check` when node is present (R4–R9) (row `history-board-replay`).
- pre-merge — CI: the archive listing and its empty line, a manifest entry naming `archive/…` refused, `renamed` resolving `timeline` to `replay` in place with its note (R10) (row `history-archive-section`).
- pre-merge — CI: this repo's archive page has its frozen-record heading, names no host outside `derio-net` and holds no `claude.ai` link, and no file under `docs/triage/` holds that link (R11) (row `history-archive-section`).
- pre-merge — candidate: `tests/scenarios/history-page-ux.sh`, run by `tests/integration/test_scenarios.py` (rows `batches-unfinished-only`, `history-waves-table`, `history-board-replay`, `history-archive-section`).

## Rollout

After merge, on the host that runs the `derio-net/super-fr` driver, run
`fr triage state import --from docs/triage --repo derio-net/super-fr --only history --only architecture --only authored-src`
so the state drops the fragments and gains the archive before the driver's next export
(§E). No gate holds this.

## Out of scope

- Recording a timestamp when a gate label changes (so the Needs-you lanes could be replayed
  exactly before the ledger): a judgements schema change, left for a later feature.
- A headless-browser test of the replay's interaction.
- Publishing the archive on the documentation site.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-history-page-ux | `derio-net/super-fr` | `2026-11-30-history-page-ux` | — |
