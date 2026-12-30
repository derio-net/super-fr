"""The History page's board replay data (spec 2026-11-30-history-page-ux R4-R8, §C).

Where was each batch at a chosen moment? From the dwell ledger when it covers the moment
(exact), else rebuilt from the batch's events by the table in `_marks` (approximate). The
browser only draws what `replay_data` returns. Pure: the clock (*now*) is passed in; no I/O.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fr.triage.batch import batch_pr, dependency_state, derive_batch_stage, last_moved, waiver_of
from fr.triage.components import card_tone
from fr.triage.dwell import Entry, Ledger
from fr.triage.history_waves import MERGED_STAGES, batch_end, first_dispatch, wave_rows
from fr.triage.kanban import COLUMN_TITLES, COLUMNS, Column
from fr.triage.model import (
    Batch,
    CancelEvent,
    CloseoutEvent,
    DispatchEvent,
    Facts,
    Judgements,
)
from fr.triage.replace_runner import continues_move
from fr.triage.snapshot import Snapshot
from fr.triage.timestamps import parse_aware
from fr.triage.views import batch_stages, finished_waves

PanelRenderer = Callable[[Snapshot, Snapshot | None], str]
Snapshots = Sequence[tuple[datetime, Snapshot]]
Interval = tuple[Column, datetime, datetime, bool]  # column, start, end, exact


@dataclass(frozen=True)
class Span:
    """One batch in one column from *start* to *end* (None: up to now)."""

    column: Column
    start: datetime
    end: datetime | None
    exact: bool  # read from the ledger (True) or rebuilt from events (False)
    pill: str = ""  # cancelled | abandoned | left-scope | partial | ""


@dataclass(frozen=True)
class _Mark:
    at: datetime
    column: Column
    pill: str = ""


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ledger_intervals(entry: Entry, now: datetime) -> list[Interval]:
    """The entry's closed intervals and the open one; exact unless first-seen or truncated."""
    every = [*entry.intervals, entry.open_interval(now)]
    return [(i.column, i.start, i.end, not (i.first_seen or entry.truncated)) for i in every]


def _first_sighting(b: Batch, ledger: Ledger, snapshots: Snapshots, now: datetime) -> datetime:
    """The earliest of the batch's first event, the earliest snapshot naming it and its first
    ledger interval (R5); a batch with none appears at *now*."""
    seen = [e.at for e in b.events[:1]]
    seen += [when for when, snap in snapshots if b.id in snap.batches]
    entry = ledger.batches.get(b.id)
    if entry is not None:
        seen.append(min(start for _, start, _, _ in _ledger_intervals(entry, now)))
    return min(seen, default=now)


def _marks(b: Batch, facts: Facts, sighted: datetime) -> list[_Mark]:
    """The rebuild table (§C): each event that starts a column, in time order."""
    stage = derive_batch_stage(b, facts)
    marks = [  # a move's own dispatch (R11) continues the run: no second running mark
        _Mark(e.at, "running")
        for i, e in enumerate(b.events)
        if isinstance(e, DispatchEvent) and not continues_move(b.events, i)
    ]
    pr = batch_pr(b, facts)
    opened = parse_aware(pr.created_at) if pr is not None else None
    if opened is not None:
        marks.append(_Mark(opened, "pr-open"))
    end = batch_end(b, facts)
    if stage in MERGED_STAGES and end is not None:
        marks.append(_Mark(end.at, "closing-out"))
    for e in b.events:
        if isinstance(e, CloseoutEvent) and e.archived is not None:
            # an archived close-out keeps the pill its stage carries (a cancelled batch stays
            # cancelled on the board after its close-out)
            pill = stage if stage in ("partial", "cancelled") else ""
            marks.append(_Mark(e.at, "partial" if stage == "partial" else "done", pill))
        elif isinstance(e, CancelEvent):
            marks.append(_Mark(e.at, "done", "cancelled"))
    if stage in ("abandoned", "left-scope") and end is not None:
        # approximate: the last event, never before what the table already placed
        marks.append(_Mark(max([end.at, *(m.at for m in marks)]), "done", stage))
    elif stage == "obsolete":
        marks.append(_Mark(end.at if end is not None else sighted, "obsolete"))
    return sorted(marks, key=lambda m: m.at)  # stable: ties keep the table's order


def _dependency_met(
    b: Batch,
    dep: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    ledger: Ledger,
    snapshots: Snapshots,
    now: datetime,
) -> datetime | None:
    """When *dep* came to satisfy *b*'s `after` on it (`dependency_state`); None if never. A
    waiver that satisfies it counts from its own time, never before."""
    if dependency_state(b, dep.id, batches, facts) != "satisfied":
        return None
    end = batch_end(dep, facts)
    at = end.at if end is not None else _first_sighting(dep, ledger, snapshots, now)
    stage = derive_batch_stage(dep, facts)
    waiver = waiver_of(b, dep.id, stage, last_moved(dep)) if stage != "merged" else None
    return max(at, waiver.at) if waiver is not None else at


def _event_spans(
    marks: Sequence[_Mark], sighted: datetime, waits: bool, ready: datetime | None
) -> list[Span]:
    """The pre-dispatch stretch (`waiting` while a dependency is unmet, then `proposed`) and
    one span per mark. *waits*: the batch has dependencies; *ready*: when all are met."""
    stop = marks[0].at if marks else None
    pre: list[Span] = []
    if waits and (ready is None or ready > sighted):
        until = stop if ready is None or (stop is not None and stop < ready) else ready
        pre.append(Span("waiting", sighted, until, False))
        if until is not None:
            pre.append(Span("proposed", until, stop, False))
    else:
        pre.append(Span("proposed", sighted, stop, False))
    ends = [m.at for m in marks[1:]] + [None]
    return pre + [Span(m.column, m.at, end, False, m.pill) for m, end in zip(marks, ends)]


def _overlay(spans: Sequence[Span], intervals: Sequence[Interval], now: datetime) -> list[Span]:
    """Each ledger interval replaces what the events said for the time it covers."""
    pieces = list(spans)
    for column, start, end, exact in intervals:
        kept: list[Span] = []
        pill = ""
        for s in pieces:
            s_end = s.end if s.end is not None else now
            if s_end <= start or s.start >= end:
                kept.append(s)
                continue
            if s.column == column and not pill:
                pill = s.pill
            if s.start < start:
                kept.append(Span(s.column, s.start, start, s.exact, s.pill))
            if s_end > end:
                kept.append(Span(s.column, end, s.end, s.exact, s.pill))
        kept.append(Span(column, start, end, exact, pill))
        pieces = sorted(kept, key=lambda s: s.start)
    return pieces


def _tidy(spans: Sequence[Span], now: datetime) -> tuple[Span, ...]:
    """Drop empty spans, run the last to now (end None), join neighbours that say the same."""
    out: list[Span] = []
    for s in sorted(spans, key=lambda s: s.start):
        end = None if s.end is None or s.end >= now else s.end
        if end is not None and end <= s.start:
            continue
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.end == s.start
            and (prev.column, prev.exact, prev.pill) == (s.column, s.exact, s.pill)
        ):
            out[-1] = Span(prev.column, prev.start, end, prev.exact, prev.pill)
        else:
            out.append(Span(s.column, s.start, end, s.exact, s.pill))
    return tuple(out)


def batch_spans(
    b: Batch,
    facts: Facts,
    judgements: Judgements,
    ledger: Ledger,
    snapshots: Snapshots,
    now: datetime,
) -> tuple[Span, ...]:
    """Where *b* stood over time: rebuilt from events, then the ledger laid over them (§C)."""
    sighted = _first_sighting(b, ledger, snapshots, now)
    by_id = {x.id: x for x in judgements.batches}
    met = [
        _dependency_met(b, by_id[d], judgements.batches, facts, ledger, snapshots, now)
        for d in b.after
        if d in by_id
    ]
    ready = None if any(m is None for m in met) else max((m for m in met if m), default=None)
    spans = _event_spans(_marks(b, facts, sighted), sighted, bool(met), ready)
    entry = ledger.batches.get(b.id)
    if entry is not None:
        spans = _overlay(spans, _ledger_intervals(entry, now), now)
    return _tidy(spans, now)


def _tones(batches: Sequence[Batch]) -> dict[str, str]:
    """Each batch's colour (gh#1842): its wave's hue, shaded by its place among the wave's
    batches in id order. Computed once per render, so a card keeps it at every replay step."""
    by_wave: dict[int | None, list[str]] = {}
    for b in sorted(batches, key=lambda x: x.id):
        by_wave.setdefault(b.wave, []).append(b.id)
    return {
        bid: card_tone(wave, i, len(ids))
        for wave, ids in by_wave.items()
        for i, bid in enumerate(ids)
    }


def _batch_json(
    b: Batch, facts: Facts, spans: Sequence[Span], now: datetime, tone: str
) -> dict[str, Any]:
    end = batch_end(b, facts)
    dispatched = first_dispatch(b)
    return {
        "id": b.id,
        "title": b.title,
        "wave": None if b.wave is None else str(b.wave),
        "dispatch": None if dispatched is None else _iso(dispatched),
        "end": None if end is None else _iso(end.at),
        "end_approx": end is not None and end.approximate,
        "tone": tone,
        "issues": len(b.ids),
        "spans": [[s.column, _iso(s.start), _iso(s.end or now), s.exact, s.pill] for s in spans],
    }


def _waves_json(facts: Facts, judgements: Judgements) -> list[dict[str, Any]]:
    stages = batch_stages(facts, judgements)
    rows = wave_rows(facts, judgements, (), finished_waves(judgements.batches, stages))
    ends = {r.wave: r.end for r in rows}
    firsts: dict[str, datetime] = {}
    for b in judgements.batches:
        d = first_dispatch(b)
        if b.wave is not None and d is not None:
            firsts[str(b.wave)] = min(d, firsts.get(str(b.wave), d))
    out = []
    for key in sorted(firsts, key=int):
        end = ends.get(key)
        out.append(
            {"wave": key, "first": _iso(firsts[key]), "end": None if end is None else _iso(end.at)}
        )
    return out


def replay_data(
    facts: Facts,
    judgements: Judgements,
    ledger: Ledger,
    snapshots: Snapshots,
    now: datetime,
    *,
    panel: PanelRenderer = lambda snap, previous: "",
) -> dict[str, Any]:
    """The replay's JSON-ready data (§C): sorted, ISO-8601 UTC, same inputs same output.
    *panel* renders a snapshot's panel from it and the one before (the page's own)."""
    per = {
        b.id: batch_spans(b, facts, judgements, ledger, snapshots, now) for b in judgements.batches
    }
    ledger_starts = [
        start for e in ledger.batches.values() for _, start, _, _ in _ledger_intervals(e, now)
    ]
    starts = [s.start for ss in per.values() for s in ss]
    starts += [when for when, _ in snapshots] + ledger_starts
    ordered = sorted(snapshots, key=lambda s: s[0])
    tones = _tones(judgements.batches)
    return {
        "columns": [[c, COLUMN_TITLES[c]] for c in COLUMNS],
        "start": _iso(min(starts, default=now)),
        "end": _iso(now),
        "exact_from": _iso(min(ledger_starts)) if ledger_starts else None,
        "batches": [
            _batch_json(b, facts, per[b.id], now, tones[b.id])
            for b in sorted(judgements.batches, key=lambda x: x.id)
        ],
        "waves": _waves_json(facts, judgements),
        "snapshots": [
            {"at": _iso(when), "panel": panel(snap, ordered[i - 1][1] if i else None)}
            for i, (when, snap) in enumerate(ordered)
        ],
    }
