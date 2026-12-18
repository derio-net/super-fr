"""One wave's figures on the History page (spec 2026-11-30-history-page-ux R2, R5a).

`batch_end` and `batch_wall` are the one definition of when a batch ended and how long it
ran. The board replay reads `batch_end` and serves each batch's first dispatch and end, so its
script computes the same wall time at the slider's moment. Pure: no clock (the moment is
passed in), no I/O.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from fr.triage.batch import batch_pr, derive_batch_stage
from fr.triage.model import (
    Batch,
    CancelEvent,
    DispatchEvent,
    Facts,
    Judgements,
    PostMergeEvent,
)
from fr.triage.timestamps import parse_aware
from fr.triage.views import batch_stages, cancelled_waves
from fr.triage.wave_report import WaveReport

MERGED_STAGES = frozenset({"merged", "partial"})
CANCELLED_STAGES = frozenset({"cancelled"})
OTHER_STAGES = frozenset({"abandoned", "obsolete", "left-scope"})


@dataclass(frozen=True)
class End:
    at: datetime
    approximate: bool


def _merge_end(b: Batch, facts: Facts) -> End | None:
    pr = batch_pr(b, facts)
    merged = parse_aware(pr.merged_at) if pr is not None else None
    if merged is not None:
        return End(merged, False)
    for event in reversed(b.events):
        if isinstance(event, PostMergeEvent):
            return End(event.at, False)
    return None


def _cancel_end(b: Batch, facts: Facts) -> End | None:
    for event in reversed(b.events):
        if isinstance(event, CancelEvent):
            return End(event.at, False)
    return None


def _last_event_end(b: Batch, facts: Facts) -> End | None:
    """No dated terminal event exists: the last event stands for the end, marked approximate."""
    return End(b.events[-1].at, True) if b.events else None


END_READERS: dict[str, Callable[[Batch, Facts], End | None]] = {
    **dict.fromkeys(MERGED_STAGES, _merge_end),
    **dict.fromkeys(CANCELLED_STAGES, _cancel_end),
    **dict.fromkeys(OTHER_STAGES, _last_event_end),
}
"""Stage -> how its end is read; a new terminal stage is one entry."""


def batch_end(b: Batch, facts: Facts) -> End | None:
    """When *b* ended (R5a); None for a stage that has not ended or holds no event to say."""
    reader = END_READERS.get(derive_batch_stage(b, facts))
    return reader(b, facts) if reader is not None else None


def first_dispatch(b: Batch) -> datetime | None:
    return next((e.at for e in b.events if isinstance(e, DispatchEvent)), None)


def batch_wall(b: Batch, facts: Facts, at: datetime) -> tuple[timedelta, bool] | None:
    """First dispatch to the earlier of *at* and the batch's end; the second element says that
    span rests on an approximate end. None before the first dispatch."""
    start = first_dispatch(b)
    if start is None or at < start:
        return None
    end = batch_end(b, facts)
    if end is not None and end.at <= at:
        return max(end.at - start, timedelta(0)), end.approximate
    return at - start, False


@dataclass(frozen=True)
class WaveRow:
    wave: str  # str(batch.wave), the key `finished_waves` uses
    cancelled: bool
    first_dispatch: datetime | None
    end: End | None
    merged: int
    cancelled_count: int
    other: int
    cycles: int | None  # summed over the wave's queue reports' PRs; None: no report
    longest: tuple[str, timedelta, bool] | None  # batch id, its wall time, approximate


def _wave_row(
    key: str,
    members: Sequence[Batch],
    facts: Facts,
    stages: dict[str, str],
    reports: Sequence[WaveReport],
    cancelled: Collection[str],
) -> WaveRow:
    starts = [s for b in members if (s := first_dispatch(b)) is not None]
    ends = [(b, e) for b in members if (e := batch_end(b, facts)) is not None]
    walls: list[tuple[str, timedelta, bool]] = []
    for b, e in ends:
        wall = batch_wall(b, facts, e.at)
        if wall is not None:
            walls.append((b.id, *wall))
    # A queue record names no wave (gates-and-queue R34): the wave's cycles are its members'
    ids = {b.id for b in members}
    mine = [p for r in reports for p in r.prs if p.key in ids]
    count = [stages[b.id] for b in members]
    return WaveRow(
        wave=key,
        cancelled=key in cancelled,
        first_dispatch=min(starts, default=None),
        end=max((e for _, e in ends), key=lambda e: e.at, default=None),
        merged=sum(s in MERGED_STAGES for s in count),
        cancelled_count=sum(s in CANCELLED_STAGES for s in count),
        other=sum(s in OTHER_STAGES for s in count),
        cycles=sum(p.cycles for p in mine) if mine else None,
        longest=max(walls, key=lambda w: w[1], default=None),
    )


def wave_rows(
    facts: Facts,
    judgements: Judgements,
    reports: Sequence[WaveReport],
    finished: Collection[str],
) -> list[WaveRow]:
    """One row per finished wave, in wave order (R2)."""
    stages = batch_stages(facts, judgements)
    cancelled = cancelled_waves(judgements.batches, stages)
    grouped: dict[int, list[Batch]] = {}
    for b in judgements.batches:
        if b.wave is not None and str(b.wave) in finished:
            grouped.setdefault(b.wave, []).append(b)
    return [
        _wave_row(str(w), grouped[w], facts, stages, reports, cancelled) for w in sorted(grouped)
    ]
