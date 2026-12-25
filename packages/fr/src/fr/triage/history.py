"""The history page, `fr triage history render` (spec 2026-10-05-triage-pages-goal, R8, §F;
2026-11-30-history-page-ux).

The page answers "How did we get here?": a sticky nav, the board **replay** (a slider over the
Batches board's columns, `replay.py` building its data), the **finished waves** as one table
(`history_waves.py`; each row expands to the wave's detail), the **archive** of frozen pages
under `history/archive/`, then the authored fragments `history/manifest.yaml` places among
them. A wave is finished when every batch in it is terminal (`batch_drive.finished_waves`, the
one predicate); a finished wave shows here and not on the board.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import quote

from fr.triage.batch import BATCH_STAGES, batch_pr
from fr.triage.components import (
    BASE_CSS,
    BOARD_CSS,
    CHROME_CSS,
    COLUMN_SCRIPT,
    GRID_CSS,
    GUTTER_CSS,
    PAGE_CSS,
    PAGE_SCRIPT,
    TOKENS_CSS,
    Linker,
    board_column,
    fold,
    page,
    page_header,
    rendered_by,
    when,
)
from fr.triage.dwell import Ledger, WaveTime, format_duration, wave_time
from fr.triage.fragments import Resolved, splice
from fr.triage.history_waves import WaveRow, wave_rows
from fr.triage.kanban_render import older_per_repo, report_table, wave_block
from fr.triage.model import Facts, Judgements
from fr.triage.render import FONTS, esc, wave_table
from fr.triage.replay import replay_data
from fr.triage.snapshot import Snapshot, diff_snapshots
from fr.triage.timestamps import parse_aware
from fr.triage.views import batch_stages, finished_waves, waves
from fr.triage.wave_report import WaveReport, only

DASH = "—"
GENERATED = ("replay", "finished-waves", "archive")
MOVED = {"waves": "backlog"}  # a section an old manifest may name that the Backlog owns
RENAMED = {"timeline": "replay"}  # the Snapshot timeline's ticks live on the replay's slider

CSS = (
    TOKENS_CSS
    + BASE_CSS
    + GRID_CSS
    + """
.mono { font-family: var(--mono); font-size: .92em; }
.pill { font-size: .75rem; border-radius: 999px; padding: 1px 9px; color: var(--surface);
  background: var(--muted); white-space: nowrap; }
.pill.bstage-dispatched, .pill.bstage-pr-open { background: var(--live); }
.pill.bstage-merged { background: var(--accent); }
.pill.bstage-partial { background: var(--sev-2); }
.pill.bstage-cancelled, .pill.bstage-abandoned, .pill.bstage-obsolete { background: var(--sev-4); }
.pill.bstage-left-scope { background: var(--muted); }
.pill.bstage-proposed { background: transparent; color: var(--muted);
  border: 1px solid var(--line); }
.scroll { overflow-x: auto; max-width: 100%; }
table.waves { border-collapse: collapse; width: 100%; }
table.waves th, table.waves td { padding: 4px 8px; text-align: left; vertical-align: top; }
.wave-toggle { font: inherit; cursor: pointer; background: none; border: 0; padding: 0;
  color: var(--accent); text-decoration: underline; }
.wave-detail[hidden] { display: none; }
.wave-report table { border-collapse: collapse; }
.wave-report th, .wave-report td { padding: 2px 8px; text-align: left; }
.wave-scroll { overflow-x: auto; max-width: 100%; }
.wave-report h3, .wave-report .meta { overflow-wrap: anywhere; }
/* A wave's report sits in a cell of the waves table: with no width of its own its table
   would widen that table, and the report would scroll with it. Width 0 keeps it out of the
   table's sizing; it then takes the cell's width, at most the viewport's less the page's
   padding, and scrolls inside its own box (triage-board-fixes R9). */
.wave-detail .wave-report .wave-scroll { width: 0; min-width: min(100%, calc(100vw - 32px)); }
.wave-detail .wave-report h3, .wave-detail .wave-report .meta { max-width: calc(100vw - 32px);
  overflow-wrap: anywhere; }
nav.sticky { position: sticky; top: 0; z-index: 5; display: flex; gap: 4px 18px;
  padding: 8px 0; background: var(--surface); border-bottom: 1px solid var(--line); }
nav.sticky a { color: var(--accent); text-decoration: none; }
.replay-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; }
.replay-slider { position: relative; margin: 14px 0 6px; }
#replay-range { width: 100%; }
#replay-shade { position: absolute; left: 0; top: 18px; height: 6px; width: 0;
  background: var(--line); pointer-events: none; }
#replay-shade-label { font-size: .8rem; color: var(--muted); }
#replay-ticks { position: relative; height: 16px; }
.replay-tick { position: absolute; width: 8px; height: 14px; margin-left: -4px; padding: 0;
  border: 0; border-radius: 2px; background: var(--accent); cursor: pointer; }
#replay-legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 6px 0; }
/* The replay board takes the page's whole width, as the Batches board does (gh#1842); the
   rest of the page keeps the reading width. */
main { max-width: none; }
main > :not(.wide) { max-width: 1040px; margin-left: auto; margin-right: auto; }
.wide > .lede, #replay-panel { max-width: 1040px; }
.replay-card { background: var(--surface); border: 1px solid var(--line); border-radius: 4px;
  padding: 3px 6px;
  margin-bottom: 6px; font-size: .8rem; overflow-wrap: anywhere; }
.replay-card .meta { display: block; color: var(--muted); }
/* The card's colour (gh#1842): its wave's hue, shaded per card, as a thin line under the
   title; a column's title takes the colour of the card that arrived in it last. */
.replay-tone { display: block; height: 3px; border-radius: 2px; margin: 3px 0 2px; }
"""
    + BOARD_CSS
    + CHROME_CSS
    + PAGE_CSS
    + GUTTER_CSS
)


SCRIPT = """
Array.prototype.forEach.call(document.querySelectorAll("button.wave-toggle"), function (btn) {
  btn.addEventListener("click", function () {
    var open = btn.getAttribute("aria-expanded") !== "true";
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    var row = document.getElementById(btn.getAttribute("aria-controls"));
    if (row) { row.hidden = !open; }
  });
});
"""


def _stamp(moment: datetime) -> str:
    return when(moment)


def _list(items: Sequence[str]) -> str:
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"


def _stage_counts(batches: Mapping[str, str]) -> str:
    """Batches per stage, with the per-batch list folded away (gh#917).

    A stage an older fr stored that `BATCH_STAGES` no longer names still counts, last.
    """
    if not batches:
        return '<p class="quiet">no batches</p>'
    counts = Counter(batches.values())
    order: list[str] = [s for s in BATCH_STAGES if s in counts]
    order += sorted(s for s in counts if s not in BATCH_STAGES)
    chips = "".join(f'<span class="chip">{esc(s)} <b>{counts[s]}</b></span>' for s in order)
    listing = "".join(
        f"<span><code>{esc(b)}</code> {esc(s)}</span>" for b, s in sorted(batches.items())
    )
    return (
        f'<div class="chips">{chips}</div><details class="stages">'
        f"<summary>All {len(batches)} {'batch' if len(batches) == 1 else 'batches'}</summary>"
        f'<div class="stage-list">{listing}</div></details>'
    )


def _snapshot_panel(snap: Snapshot, previous: Snapshot | None) -> str:
    rows = []
    for name, value in snap.figures.items():
        before = previous.figures.get(name) if previous is not None else None
        change = DASH if before is None else f"{value - before:+d}"
        rows.append(
            f'<tr><td>{esc(name)}</td><td class="n">{value}</td><td class="n">{change}</td></tr>'
        )
    table = (
        '<div class="scroll"><table><thead><tr><th>Figure</th><th class="n">Then</th>'
        f'<th class="n">Change</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )
    diff = diff_snapshots(previous, snap)
    parts = ['<p class="src">Measured then: the figures and batch stages this snapshot stored.</p>']
    parts.append(table)
    parts.append(_stage_counts(snap.batches))
    if diff is None:
        parts.append('<p class="lede">The earliest snapshot: nothing earlier to compare.</p>')
    elif diff.empty:
        parts.append('<p class="lede">Nothing changed since the snapshot before.</p>')
    else:
        for title, items in (
            ("Merged or closed", diff.merged_or_closed),
            ("Filed", diff.filed),
            ("Batch stage changes", diff.stage_changes),
            ("Acceptance rows moved", diff.acceptance_moved),
        ):
            if items:
                parts.append(f"<h4>{title}</h4>{_list(items)}")
    return "".join(parts)


REPLAY_SCRIPT = r"""
(function () {
  var holder = document.getElementById("replay-data");
  var range = document.getElementById("replay-range");
  if (!holder || !range) { return; }
  var data = JSON.parse(holder.textContent);
  var start = Date.parse(data.start);
  var finish = Date.parse(data.end);
  var total = Math.max(0, Math.round((finish - start) / 1000));
  var play = document.getElementById("replay-play");
  var stepSel = document.getElementById("replay-step");
  var whenEl = document.getElementById("replay-when");
  var legend = document.getElementById("replay-legend");
  var board = document.getElementById("replay-board");
  var panelBox = document.getElementById("replay-panel");
  var shade = document.getElementById("replay-shade");
  var shadeLabel = document.getElementById("replay-shade-label");
  var ticks = document.getElementById("replay-ticks");
  var timer = null;

  function ms(text) { return Date.parse(text); }
  function pct(moment) {
    return finish > start ? ((moment - start) / (finish - start)) * 100 : 0;
  }

  function latestSnapshot(snapshots, at) {
    var found = null;
    snapshots.forEach(function (s) { if (ms(s.at) <= at) { found = s; } });
    return found;
  }
  function span(seconds) {
    var s = Math.max(0, Math.round(seconds));
    var d = Math.floor(s / 86400);
    var h = Math.floor((s % 86400) / 3600);
    var m = Math.floor((s % 3600) / 60);
    if (d > 0) { return d + "d " + h + "h"; }
    if (h > 0) { return h + "h " + m + "m"; }
    return m + "m";
  }

  var columns = {};
  var sections = {};
  Array.prototype.forEach.call(board.querySelectorAll("section.col"), function (col) {
    sections[col.dataset.column] = col;
    columns[col.dataset.column] = col.querySelector(".col-body");
  });

  var marks = {};
  data.batches.forEach(function (b) {
    b.spans.forEach(function (s) { marks[ms(s[1])] = true; marks[ms(s[2])] = true; });
  });
  data.snapshots.forEach(function (s) { marks[ms(s.at)] = true; });
  var boundaries = Object.keys(marks).map(function (k) {
    return Math.round((Number(k) - start) / 1000);
  }).filter(function (x) { return x >= 0 && x <= total; }).sort(function (a, b) { return a - b; });

  function covering(spans, at) {
    var found = null;
    spans.forEach(function (s) {
      if (ms(s[1]) <= at && at <= ms(s[2])) { found = s; }
    });
    return found;
  }

  function wallText(b, s, at) {
    if (!b.dispatch || at < ms(b.dispatch)) { return "\u2014"; }
    var ended = b.end && ms(b.end) <= at;
    var stop = ended ? ms(b.end) : at;
    var approx = !s[3] || (ended && b.end_approx);
    return (approx ? "\u2248 " : "") + span((stop - ms(b.dispatch)) / 1000);
  }

  function legendWaves(waves, onBoard, at) {
    var out = [];
    waves.forEach(function (w) {
      if (!onBoard[w.wave] || ms(w.first) > at) { return; }
      var stop = w.end && ms(w.end) < at ? ms(w.end) : at;
      out.push("Wave " + w.wave + ": " + span((stop - ms(w.first)) / 1000));
    });
    return out;
  }

  function line(text, cls) {
    var el = document.createElement("span");
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function show(seconds) {
    var at = start + seconds * 1000;
    whenEl.textContent = new Date(at).toISOString().slice(0, 16).replace("T", " ") + " UTC";
    Object.keys(columns).forEach(function (k) { columns[k].textContent = ""; });
    var counts = {};
    var cards = {};
    var newest = {};
    var onBoard = {};
    data.batches.forEach(function (b) {
      var s = covering(b.spans, at);
      if (!s || !columns[s[0]]) { return; }
      if (b.wave !== null) { onBoard[b.wave] = true; }
      var card = document.createElement("div");
      card.className = "replay-card";
      var head = document.createElement("strong");
      head.textContent = b.id;
      card.appendChild(head);
      card.appendChild(line(b.title, "meta"));
      var tone = line("", "replay-tone");
      tone.style.background = b.tone;
      card.appendChild(tone);
      var info = (b.wave === null ? "no wave" : "wave " + b.wave) + " \u00b7 " + wallText(b, s, at);
      if (s[4]) { info += " \u00b7 " + s[4]; }
      card.appendChild(line(info, "meta"));
      columns[s[0]].appendChild(card);
      counts[s[0]] = (counts[s[0]] || 0) + b.issues;
      cards[s[0]] = (cards[s[0]] || 0) + 1;
      if (!newest[s[0]] || ms(s[1]) >= ms(newest[s[0]].since)) {
        newest[s[0]] = { since: s[1], tone: b.tone };
      }
    });
    Object.keys(sections).forEach(function (k) {
      frColumns.count(sections[k], counts[k] || 0, true, cards[k] || 0);
      var title = sections[k].querySelector("button.coltoggle");
      if (title) { title.style.color = newest[k] ? newest[k].tone : ""; }
    });
    legend.textContent = "";
    legendWaves(data.waves, onBoard, at).forEach(function (text) {
      legend.appendChild(line(text, "chip"));
    });
    panelBox.textContent = "";
    var snap = latestSnapshot(data.snapshots, at);
    if (snap) {
      var asOf = document.createElement("p");
      asOf.className = "src";
      asOf.textContent = "Snapshot of " + snap.at.replace("T", " ").replace("Z", " UTC");
      var body = document.createElement("div");
      body.innerHTML = snap.panel;
      panelBox.appendChild(asOf);
      panelBox.appendChild(body);
    }
    range.value = String(seconds);
  }

  function stepTo(boundaries, total, now, direction, step) {
    var next = now;
    if (step === "next") {
      var ahead = boundaries.filter(function (x) { return direction > 0 ? x > now : x < now; });
      next = ahead.length ? (direction > 0 ? ahead[0] : ahead[ahead.length - 1]) : now;
    } else {
      next = now + direction * Number(step);
    }
    return Math.min(total, Math.max(0, next));
  }

  function move(direction) {
    var now = Number(range.value);
    var next = stepTo(boundaries, total, now, direction, stepSel.value);
    show(next);
    return next !== now;
  }

  function stop() {
    if (timer !== null) { clearInterval(timer); timer = null; }
    play.textContent = "Play";
  }

  range.max = String(total);
  range.addEventListener("input", function () { show(Number(range.value)); });
  range.addEventListener("keydown", function (event) {
    if (event.key === "ArrowLeft") { event.preventDefault(); move(-1); }
    if (event.key === "ArrowRight") { event.preventDefault(); move(1); }
  });
  play.addEventListener("click", function () {
    if (timer !== null) { stop(); return; }
    if (Number(range.value) >= total) { show(0); }
    play.textContent = "Pause";
    timer = setInterval(function () { if (!move(1)) { stop(); } }, 1000);
  });

  data.snapshots.forEach(function (s) {
    var tick = document.createElement("button");
    tick.type = "button";
    tick.className = "replay-tick";
    tick.style.left = pct(ms(s.at)) + "%";
    tick.setAttribute("aria-label", "Snapshot at " + s.at);
    tick.addEventListener("click", function () { show(Math.round((ms(s.at) - start) / 1000)); });
    ticks.appendChild(tick);
  });
  if (data.exact_from) {
    shade.style.width = pct(ms(data.exact_from)) + "%";
    shadeLabel.textContent = "reconstructed: the Needs-you lanes are not known here";
  }
  show(total);
})();
"""


def _safe_json(data: Mapping[str, object]) -> str:
    """The data as JSON that cannot end its `<script>` block: `<`, `>` and `&` are JSON
    escapes, so no title or panel can carry a tag or an entity (R9)."""
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _replay(data: Mapping[str, object], scope: str) -> str:
    """The replay section: controls, the board's columns (the shared component, empty until
    the script fills them) and the data the script reads."""
    titles = cast("list[list[str]]", data["columns"])
    columns = "".join(
        board_column(key, title, 0, "", id_prefix="replay-col-") for key, title in titles
    )
    steps = (
        ("3600", "1 hour"), ("21600", "6 hours"), ("86400", "1 day"), ("604800", "1 week"),
        ("next", "next change"),
    )  # fmt: skip
    options = "".join(
        f'<option value="{value}"{" selected" if value == "21600" else ""}>{label}</option>'
        for value, label in steps
    )
    return (
        '<section id="replay" class="wide"><h2>Replay</h2>'
        '<p class="lede">Drag the slider to see every batch where it stood then. A card marked '
        "&#8776; was rebuilt from events, not read from the dwell ledger.</p>"
        '<div class="replay-controls"><button type="button" id="replay-play">Play</button>'
        f'<label>Step <select id="replay-step">{options}</select></label>'
        '<span id="replay-when" class="mono"></span></div>'
        '<div class="replay-slider"><div id="replay-ticks"></div><div id="replay-shade"></div>'
        '<input type="range" id="replay-range" min="0" max="0" step="1" value="0" '
        'aria-label="Replay moment"></div><div id="replay-shade-label"></div>'
        '<div id="replay-legend"></div>'
        f'<div class="board" id="replay-board" data-columns="replay-col" data-scope="{esc(scope)}">'
        f"{columns}</div>"
        '<div id="replay-panel"></div>'
        "<noscript><p>The replay needs JavaScript.</p></noscript>"
        f'<script type="application/json" id="replay-data">{_safe_json(data)}</script></section>'
    )


def _archive(names: Sequence[str]) -> str:
    head = '<section id="archive"><h2>Archive</h2>'
    if not names:
        return f'{head}<p class="quiet">No archived pages.</p></section>'
    items = "".join(
        f'<li><a href="history/archive/{esc(quote(n))}">{esc(n)}</a></li>'
        for n in sorted(names, reverse=True)
    )
    return f"{head}<ul>{items}</ul></section>"


_NAV = (
    '<nav class="sticky" aria-label="Sections"><a href="#replay">Replay</a>'
    '<a href="#finished-waves">Waves</a><a href="#archive">Archive</a></nav>'
)


def _approx(figure: str, approximate: bool) -> str:
    return f"≈ {figure}" if approximate else figure


def _wave_cells(row: WaveRow) -> str:
    wall = DASH
    if row.first_dispatch is not None and row.end is not None:
        span = max(row.end.at - row.first_dispatch, timedelta(0)).total_seconds()
        wall = _approx(format_duration(span), row.end.approximate)
    longest = DASH
    if row.longest is not None:
        bid, took, approximate = row.longest
        longest = (
            f'<span class="mono">{esc(bid)}</span> · '
            f"{esc(_approx(format_duration(took.total_seconds()), approximate))}"
        )
    first = DASH if row.first_dispatch is None else esc(_stamp(row.first_dispatch))
    end = DASH if row.end is None else esc(_approx(_stamp(row.end.at), row.end.approximate))
    cycles = DASH if row.cycles is None else str(row.cycles)
    return (
        f"<td>{first}</td><td>{end}</td>"
        f"<td>{row.merged} / {row.cancelled_count} / {row.other}</td>"
        f"<td>{wall}</td><td>{cycles}</td><td>{longest}</td>"
    )


def _wave_detail(
    key: str,
    members: Collection[str],
    table: str,
    reports: Sequence[WaveReport],
    time: WaveTime | None,
) -> str:
    # A queue record names no wave (gates-and-queue R34): a wave's part of a report is its
    # batches' PRs, headed with the wave (p7-r2)
    mine = [part for r in reports if (part := only(r, members)).prs]
    report_html = (
        "".join(report_table(r, f"wave {key}") for r in mine)
        if mine
        else '<p class="meta">No queue report for this wave.</p>'
    )
    time_html = (
        wave_block(time, False)
        if time is not None
        else '<p class="meta">No time measured for this wave.</p>'
    )
    return f"{table}{report_html}{time_html}"


def _finished_waves(
    facts: Facts,
    judgements: Judgements,
    reports: Sequence[WaveReport],
    ledger: Ledger | None,
    now: datetime | None,
) -> str:
    head = '<section id="finished-waves"><h2>Finished waves</h2>'
    stages = batch_stages(facts, judgements)
    done = finished_waves(judgements.batches, stages)
    grouped = {k: v for k, v in waves(judgements).items() if k in done}
    if not grouped:
        return f'{head}<p class="quiet">No wave is finished yet.</p></section>'
    linker = Linker.from_facts(facts)
    rows = {r.wave: r for r in wave_rows(facts, judgements, reports, done)}
    times: dict[str, WaveTime] = {}
    if ledger is not None and now is not None:
        owners = {b.id: b.wave for b in judgements.batches}
        times = {str(w.wave): w for w in wave_time(ledger, owners, now) if w.wave is not None}
    bodies = []
    for key, batches in grouped.items():
        table = wave_table(
            batches,
            facts,
            judgements,
            page("backlog").file,
            linker=linker,
            prs={b.id: batch_pr(b, facts) for b in batches},
        )
        label = f"Wave {esc(key)}"
        members = {b.id for b in batches}
        flag = " · cancelled" if rows[key].cancelled else ""
        bodies.append(
            f'<tbody><tr class="wave-row" data-wave="{esc(key)}"><th scope="row">'
            f'<button type="button" class="wave-toggle" aria-expanded="false" '
            f'aria-controls="wave-detail-{esc(key)}">{label}</button>{flag}</th>'
            f"{_wave_cells(rows[key])}</tr>"
            f'<tr class="wave-detail" id="wave-detail-{esc(key)}" hidden><td colspan="7">'
            f"{_wave_detail(key, members, table, reports, times.get(key))}</td></tr></tbody>"
        )
    columns = (
        "Wave", "First dispatch", "End", "Merged / cancelled / other", "Wall time", "CI cycles",
        "Longest batch",
    )  # fmt: skip
    thead = "".join(f'<th scope="col">{c}</th>' for c in columns)
    table_html = (
        f'<div class="scroll"><table class="waves"><thead><tr>{thead}</tr></thead>'
        f"{''.join(bodies)}</table></div>"
    )
    between = older_per_repo(reports)
    fold_html = (
        fold(
            "between-waves",
            "Earlier queue reports",
            len(between),
            "".join(report_table(r) for r in between),
            heading="h3",
        )
        if between
        else ""
    )
    return f"{head}{table_html}{fold_html}</section>"


def render_history(
    facts: Facts,
    judgements: Judgements,
    *,
    snapshots: Sequence[tuple[datetime, Snapshot]],
    resolved: Resolved,
    notes: Sequence[str] = (),
    present: Sequence[str] = ("history",),
    rendered_at: datetime | None = None,
    reports: Sequence[WaveReport] = (),
    ledger: Ledger | None = None,
    archives: Sequence[str] = (),
) -> str:
    """The page: same inputs, same bytes. The board replay, the finished-waves table, the
    archive links and the authored fragments in the order *resolved* (the manifest) gives;
    *rendered_at* is the moment the masthead states and the replay runs to
    (triage-pages-ux R5)."""
    now = rendered_at or parse_aware(facts.collected_at) or datetime.fromtimestamp(0, UTC)
    data = replay_data(facts, judgements, ledger or Ledger(), snapshots, now, panel=_snapshot_panel)
    generated = {
        "replay": lambda: _replay(data, facts.scope),
        "finished-waves": lambda: _finished_waves(facts, judgements, reports, ledger, rendered_at),
        "archive": lambda: _archive(archives),
    }
    body = splice(resolved, generated)
    title = f"History · {facts.scope}"
    notes_html = "".join(f"<li>{esc(n)}</li>" for n in notes)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n{FONTS}\n<style>{CSS}</style>\n</head>\n<body>\n<main>\n"
        f'<header class="mast"><h1>{esc(title)}</h1><div class="meta">'
        f"<span>collected {esc(facts.collected_at)}</span>"
        f"{rendered_by(rendered_at, 'fr triage history render')}</div>"
        f'<ul class="notes">{notes_html}</ul></header>\n'
        f"{page_header('history', present)}\n{_NAV}\n"
        + "\n".join(body)
        + f"\n</main>\n<script>{COLUMN_SCRIPT}{PAGE_SCRIPT}{SCRIPT}</script>\n"
        f"<script>{REPLAY_SCRIPT}</script>\n</body>\n</html>\n"
    )
