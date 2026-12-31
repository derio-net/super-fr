"""Which sessions the post-merge restart must spare (spec 2026-12-01-restart-fresh-sessions
R1, R5).

Pure: no ``fr_dispatch``, no ``typer``, no command module. The driver loads its
judgements after the pass's own writes and passes the handles this returns to every
runner's ``restart_idle(exclude=...)``. Handles are opaque: a herdr handle is a pane id,
and a handle another runner minted never matches a herdr pane.
"""

from __future__ import annotations

from collections.abc import Container, Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from fr.session_age import FRESH_SESSION_GRACE
from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    CloseoutEvent,
    ConflictEvent,
    DispatchEvent,
    Judgements,
    ReplacementEvent,
    load_judgements,
)

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot


def handles_of(batch: Batch) -> Iterator[str]:
    """The handle of every session the state records *batch*'s, empty ones never."""
    return (handle for _, handle in _batch_starts(batch) if handle)


def refused_handles(snap: Snapshot, refused: Container[str]) -> Iterator[str]:
    """Spare even long-idle sessions of repos whose release mode refuses work."""
    for batch in snap.batches:
        if snap.repos.get(batch.id, "") in refused:
            yield from handles_of(batch)
    for marker in snap.closeouts:
        if marker.repo in refused and marker.handle:
            yield marker.handle


def _started(judgements: Judgements) -> Iterator[tuple[datetime, str | None]]:
    """Every (when, handle) the state records as a session the driver started."""
    for batch in judgements.batches:
        yield from _batch_starts(batch)
    for marker in judgements.closeouts:
        yield marker.at, marker.handle


def _batch_starts(batch: Batch) -> Iterator[tuple[datetime, str | None]]:
    for event in batch.events:
        if isinstance(event, DispatchEvent | CloseoutEvent):
            yield event.at, event.handle
        elif isinstance(event, ConflictEvent | ArchiveConflictEvent):
            if event.delivered == "fresh":
                yield event.at, event.handle
        elif isinstance(event, ReplacementEvent):
            yield event.at, event.target_pane or event.pane


def fresh_handles(judgements: Judgements, cutoff: datetime) -> frozenset[str]:
    """The handle of every session started at or after *cutoff* (R1); empty handles never."""
    return frozenset(handle for at, handle in _started(judgements) if handle and at >= cutoff)


def restart_exclude(target: Path, pass_started: datetime, now: datetime) -> list[str]:
    """The handles every runner's restart must spare, read from *target*'s judgements after
    the pass's own writes: started since the earlier of the pass's start and *now* minus the
    grace, so a pass longer than the grace still spares what it started (R1). Raises
    whatever loading the state raises; the caller restarts nothing then."""
    cutoff = min(pass_started, now - FRESH_SESSION_GRACE)
    return sorted(fresh_handles(load_judgements(target / "judgements.yaml"), cutoff))


def restart_lines(
    ok: int, skipped: int, failed: Sequence[tuple[str, str]], unnamed: Sequence[tuple[str, str]]
) -> list[str]:
    """What the driver says after one runner's restart (R5): the summary line, counting the
    lost names, then one line per failed pane and per pane whose name was not restored."""
    tail = f", {len(unnamed)} name(s) not restored" if unnamed else ""
    return [
        f"restart: {ok} ok, {skipped} skipped, {len(failed)} failed{tail}",
        *(f"restart failed {pane}: {reason}" for pane, reason in failed),
        *(f"restart: name not restored {pane}: {reason}" for pane, reason in unnamed),
    ]


def age_unreadable_line(count: int) -> str:
    """The once-per-process line for panes skipped because their age could not be read."""
    return (
        f"restart: {count} pane(s) skipped because their age could not be read; "
        "they are never restarted while it cannot be"
    )


def drafts_unknown_line(count: int) -> str:
    """The once-per-runner line for sessions the driver leaves alone because their host cannot
    show a draft in the input box (herdr-core R7)."""
    return (
        f"restart: {count} session(s) left alone because a draft in its input box cannot be "
        "seen and a restart would discard it; `fr-herdr restart-idle --discard-drafts` "
        "restarts them once you accept that"
    )
