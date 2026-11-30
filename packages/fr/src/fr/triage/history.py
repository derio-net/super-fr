"""The history page, `fr triage history render` (spec 2026-10-05-triage-pages-goal, R8, §F).

The page answers "How did we get here?": the snapshot timeline (stepping through the stored
snapshots shows what the board showed then), then the **finished waves** as tabs (the
Backlog's own wave table, its batch links pointing at the Backlog), then the authored
fragments `history/manifest.yaml` places among them. A wave is finished when every batch in
it is terminal (`batch_drive.finished_waves`, the one predicate); a finished wave shows here
and not on the board.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from fr.triage.batch import BATCH_STAGES, batch_pr
from fr.triage.components import (
    BASE_CSS,
    CHROME_CSS,
    GRID_CSS,
    GUTTER_CSS,
    PAGE_CSS,
    PAGE_SCRIPT,
    TOKENS_CSS,
    Linker,
    fold,
    page,
    page_header,
    rendered_by,
    tabs,
    when,
)
from fr.triage.dwell import Ledger, WaveTime, format_duration, wave_time
from fr.triage.fragments import Resolved, splice
from fr.triage.history_waves import WaveRow, wave_rows
from fr.triage.kanban_render import newest_between_waves, report_table, wave_block
from fr.triage.model import Facts, Judgements
from fr.triage.render import FONTS, esc, wave_table
from fr.triage.snapshot import Snapshot, diff_snapshots
from fr.triage.views import batch_stages, finished_waves, waves
from fr.triage.wave_report import WaveReport

DASH = "—"
GENERATED = ("timeline", "finished-waves")
MOVED = {"waves": "backlog"}  # a section an old manifest may name that the Backlog owns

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
"""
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


def _timeline(snapshots: Sequence[tuple[datetime, Snapshot]]) -> str:
    def section(body: str, count: int | None) -> str:
        return fold("snapshot-timeline", "Snapshot timeline", count, body, heading="h2")

    if not snapshots:
        return section(
            '<p class="quiet">No snapshots yet: `fr triage backlog` stores one each '
            "time the board changes, and the timeline steps through them.</p>",
            None,
        )
    panels = [
        (f"s{i}", _stamp(when), _snapshot_panel(snap, snapshots[i - 1][1] if i else None))
        for i, (when, snap) in enumerate(snapshots)
    ]
    note = ""
    if len(snapshots) == 1:
        note = (
            '<p class="lede">Only one snapshot is stored, so there is nothing to step '
            "through yet; the next render that changes the board adds a step.</p>"
        )
    return section(f"{note}{tabs('snapshot', 'Snapshots', panels, len(panels) - 1)}", len(panels))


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
    table: str,
    reports: Sequence[WaveReport],
    time: WaveTime | None,
) -> str:
    mine = [r for r in reports if r.wave is not None and str(r.wave) == key]
    report_html = (
        "".join(report_table(r) for r in mine)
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
        flag = " · cancelled" if rows[key].cancelled else ""
        bodies.append(
            f'<tbody><tr class="wave-row" data-wave="{esc(key)}"><th scope="row">'
            f'<button type="button" class="wave-toggle" aria-expanded="false" '
            f'aria-controls="wave-detail-{esc(key)}">{label}</button>{flag}</th>'
            f"{_wave_cells(rows[key])}</tr>"
            f'<tr class="wave-detail" id="wave-detail-{esc(key)}" hidden><td colspan="7">'
            f"{_wave_detail(key, table, reports, times.get(key))}</td></tr></tbody>"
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
    between = newest_between_waves(reports)
    fold_html = (
        fold(
            "between-waves",
            "Between waves",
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
) -> str:
    """The page: same inputs, same bytes. The timeline, the finished waves and the authored
    fragments in the order *resolved* (the manifest) gives; *rendered_at* is the moment the
    masthead states (triage-pages-ux R5)."""
    generated = {
        "timeline": lambda: _timeline(snapshots),
        "finished-waves": lambda: _finished_waves(facts, judgements, reports, ledger, rendered_at),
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
        f"{page_header('history', present)}\n"
        + "\n".join(body)
        + f"\n</main>\n<script>{PAGE_SCRIPT}{SCRIPT}</script>\n</body>\n</html>\n"
    )
