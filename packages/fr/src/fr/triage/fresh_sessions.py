"""Which sessions the post-merge restart must spare (spec 2026-12-01-restart-fresh-sessions
R1, R5).

Pure: no ``fr_dispatch``, no ``typer``, no command module. The driver loads its
judgements after the pass's own writes and passes the handles this returns to every
runner's ``restart_idle(exclude=...)``. Handles are opaque: a herdr handle is a pane id,
and a handle another runner minted never matches a herdr pane.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from fr.session_age import FRESH_SESSION_GRACE
from fr.triage.model import (
    ArchiveConflictEvent,
    CloseoutEvent,
    ConflictEvent,
    DispatchEvent,
    Judgements,
    ReplacementEvent,
    load_judgements,
)


def _started(judgements: Judgements) -> Iterator[tuple[datetime, str | None]]:
    """Every (when, handle) the state records as a session the driver started."""
    for batch in judgements.batches:
        for event in batch.events:
            if isinstance(event, DispatchEvent | CloseoutEvent):
                yield event.at, event.handle
            elif isinstance(event, ConflictEvent | ArchiveConflictEvent):
                if event.delivered == "fresh":
                    yield event.at, event.handle
            elif isinstance(event, ReplacementEvent):
                yield event.at, event.target_pane or event.pane
    for marker in judgements.closeouts:
        yield marker.at, marker.handle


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
