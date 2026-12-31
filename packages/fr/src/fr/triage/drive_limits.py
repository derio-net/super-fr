"""The wave driver's two limits (spec 2026-12-batch-worker-capacity): the outstanding limit,
`--max-inflight`, bounds the batches dispatched and not landed; the worker limit,
`--max-workers`, bounds the workers that are active. A batch starts only when both have room.

This module is the one place that counts: the planner (`batch_drive.drive_pass`), the
executor (`wave_driver_slots`), the pages and `fr triage drive status` all read these rules
and print these words. It also holds the record a driver leaves of its last reading,
`drive-limits.json`.

It is pure: it imports no command module, no `fr_dispatch` and no `typer`, starts nothing and
reads no clock (the time is an argument). The one rule it never breaks: a state fr cannot read
is never a free slot.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.triage.batch import batch_pr
from fr.triage.batch_drive import DEFAULT_MAX_INFLIGHT, IN_FLIGHT, Snapshot
from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    BatchEvent,
    CancelEvent,
    ClaimsReleasedEvent,
    CloseoutEvent,
    ConflictEvent,
    DispatchEvent,
    Facts,
    RedHandbackEvent,
    ReplacementEvent,
)
from fr.triage.timestamps import parse_aware

if TYPE_CHECKING:  # the pages read this module, and `activity` reads the pages' board
    from fr.triage.activity import Seen

OUTSTANDING_OPTION = "--max-inflight"
WORKERS_OPTION = "--max-workers"
RECENT = timedelta(minutes=5)
"""How long a worker counts after it was started or handed work, whatever a read says."""
LOOK_BACK = timedelta(hours=24)
"""How long a batch that landed or was cancelled is still looked at."""
RECORD_FILE = "drive-limits.json"

# The words: why a batch counts against a limit.
WORKING = "working"
WAITS = "waits for your answer"
BLOCKED = "blocked"
JUST_STARTED = "just started"
JUST_HANDED = "just handed work"
UNKNOWN = "state unknown"
NOT_READ = "not read"
CANNOT_TELL = "the runner cannot tell"
NO_REPO = "its repo is not in the facts"
REHOMING = "being re-homed"  # its runner holds a re-home not yet recorded (p1-r1, p1-r13)
NO_LEDGER = "the re-homes ledger cannot be read"  # l-errors-r4
STAGE_WORDS: Mapping[str, str] = {
    "dispatched": "dispatched, no PR yet",
    "pr-open": "its PR is open",
}

LimitName = Literal["outstanding", "worker"]
_LIMITS: Mapping[LimitName, tuple[str, str, str]] = {
    "outstanding": (
        "the outstanding limit",
        OUTSTANDING_OPTION,
        "a slot frees when one of them lands or is cancelled",
    ),
    "worker": (
        "the worker limit",
        WORKERS_OPTION,
        "a slot frees when one of them goes idle, finishes or is gone",
    ),
}


def elsewhere_words(runner: str) -> str:
    """Why a batch on a runner this driver does not carry counts while it is in flight."""
    return f"runs on {runner}, which this driver does not read"


def unknown_words(why: str) -> str:
    return f"{UNKNOWN}: {why}"


# ------------------------------------------------------------------ the outstanding limit (R2)


def outstanding(
    snap: Snapshot, stages: Mapping[str, str], waiting: Iterable[str] = ()
) -> dict[str, str]:
    """The batches that hold an outstanding slot, with why: those this drive selected
    (`Snapshot.drive`, the selection before the batches of unread repos were left out, so a
    repo this pass could not read frees no slot), dispatched or with an open PR, except a
    gated PR on the queue's waiting list and a batch of a refused repo (*waiting*). A batch
    outside the selection never counts."""
    drive = snap.drive if snap.drive is not None else snap.selected
    off = frozenset(waiting)
    return {
        b.id: STAGE_WORDS[stage]
        for b in snap.batches
        if (drive is None or b.id in drive)
        and (stage := stages.get(b.id, "")) in IN_FLIGHT
        and b.id not in off
    }


def workers_of(snap: Snapshot, stages: Mapping[str, str]) -> dict[str, str]:
    """The worker set a plan starts from: the snapshot's reading, or, with none (an offline
    view), every batch in flight as `not read`."""
    if snap.workers is not None:
        return dict(snap.workers)
    return {b.id: NOT_READ for b in snap.batches if stages.get(b.id) in IN_FLIGHT}


# ------------------------------------------------------------------ the worker limit (R3-R5)


@dataclass(frozen=True)
class Reading:
    """What the driver read of the workers: each candidate batch's sessions as (item id,
    runner), each item's good read or why it was not read, the runners this driver does not
    carry, when each batch was last re-homed, and the batches the last reading showed
    working or blocked."""

    sessions: Mapping[str, Sequence[tuple[str, str]]] = field(default_factory=dict)
    seen: Mapping[str, Seen | str] = field(default_factory=dict)
    elsewhere: frozenset[str] = frozenset()
    rehomed: Mapping[str, datetime] = field(default_factory=dict)
    previous: frozenset[str] = frozenset()


def is_record(event: BatchEvent) -> bool:
    """Whether *event* only records what became of a batch and says nothing of a worker: a
    close-out recorded as archived (an adoption, or one the driver made in its own process or
    by hand, which starts no session) and a release of claims (super-fr#2383 R3). A close-out
    a runner started has its own event, not archived, so it still counts."""
    return isinstance(event, ClaimsReleasedEvent) or (
        isinstance(event, CloseoutEvent) and event.archived is not None
    )


def landing_archived(batch: Batch) -> bool:
    """Whether the landing of *batch*'s latest dispatch is recorded as archived: a batch
    dispatched again after its archive is not, until that landing is."""
    for event in reversed(batch.events):
        if isinstance(event, DispatchEvent):
            return False
        if isinstance(event, CloseoutEvent):
            return event.archived is not None
    return False


def landings(batches: Iterable[Batch], facts: Facts) -> dict[str, datetime]:
    """When each batch's PR merged, where the facts say: the landing its 24 hours count from.
    The driver and both pages read it here."""
    out = {}
    for b in batches:
        pr = batch_pr(b, facts)
        if pr is not None and (at := parse_aware(pr.merged_at)) is not None:
            out[b.id] = at
    return out


def _last_at(batch: Batch, landed: Mapping[str, datetime]) -> datetime | None:
    """When the batch's worker last showed a sign: its landing or its latest event that is no
    record (`is_record`). The 24 hours are measured from it."""
    times = [e.at for e in batch.events if not is_record(e)]
    if batch.id in landed:
        times.append(landed[batch.id])
    return max(times, default=None)


Look = Literal["in flight", "recent", "watched"]
"""Why the driver reads a batch's workers: it is in flight; it landed, was cancelled or had
an event that is no record in the last 24 hours; or the last reading saw it working or
blocked (or could not clear it), past those 24 hours."""


def looked_at(
    batches: Iterable[Batch],
    stages: Mapping[str, str],
    landed: Mapping[str, datetime],
    previous: Collection[str],
    now: datetime,
) -> dict[str, Look]:
    """Batch id -> why its workers are read, for each batch the driver looks at: the one rule
    the driver's reading and the pages' notes share."""
    out: dict[str, Look] = {}
    for b in batches:
        last = _last_at(b, landed)
        if stages.get(b.id) in IN_FLIGHT:
            out[b.id] = "in flight"
        elif last is not None and now - min(last, now) < LOOK_BACK:
            out[b.id] = "recent"
        elif b.id in previous:
            out[b.id] = "watched"
    return out


def candidates(
    batches: Iterable[Batch],
    stages: Mapping[str, str],
    landed: Mapping[str, datetime],
    previous: Collection[str],
    now: datetime,
) -> list[Batch]:
    """The batches whose workers are read (`looked_at`), in their order."""
    batches = list(batches)
    looks = looked_at(batches, stages, landed, previous, now)
    return [b for b in batches if b.id in looks]


_HANDED = (ConflictEvent, ArchiveConflictEvent)


def recent(batch: Batch, now: datetime, rehomed: datetime | None = None) -> str | None:
    """Why *batch*'s worker counts whatever a read says, when it was started, adopted,
    replaced, re-homed or handed work less than 5 minutes ago and no cancel followed: its
    words, else None. An event ahead of the clock counts as now."""
    marks = [(rehomed, JUST_STARTED)] if rehomed is not None else []
    for event in batch.events:
        if isinstance(event, DispatchEvent) or (
            isinstance(event, ReplacementEvent) and event.result == "success"
        ):
            marks.append((event.at, JUST_STARTED))
        elif (isinstance(event, _HANDED) and event.delivered in ("session", "fresh")) or (
            isinstance(event, RedHandbackEvent) and event.delivered == "session"
        ):
            marks.append((event.at, JUST_HANDED))
    if not marks:
        return None
    at, words = max(marks, key=lambda mark: mark[0])
    if any(isinstance(e, CancelEvent) and e.at >= at for e in batch.events):
        return None
    return words if now - min(at, now) < RECENT else None


_ORDER = (WORKING, WAITS, BLOCKED)


def _session_words(got: Seen | str | None) -> str | None:
    """One session's words by the table, or None when it holds no slot."""
    if got is None:
        return unknown_words(NOT_READ)
    if isinstance(got, str):
        return unknown_words(got)
    if got.status == "working" or (got.status in ("idle", "done") and got.background):
        return WORKING
    if got.status == "blocked":
        return WAITS if got.reason else BLOCKED
    if got.status == "unknown":
        return unknown_words(CANNOT_TELL)
    return None  # idle or done with nothing in the background, or absent


def active_workers(
    batches: Iterable[Batch],
    stages: Mapping[str, str],
    landed: Mapping[str, datetime],
    reading: Reading,
    now: datetime,
) -> dict[str, str]:
    """Batch id -> why its worker is active (R3-R5), once per batch whatever runner holds it,
    with the first state that counts in the table's order: working, waiting, blocked, the
    5-minute case, unknown, then a runner this driver does not carry. A batch no longer in
    flight is looked at for 24 hours from its landing or last event that is no record, then
    only while the last reading saw it working or blocked, and then only those two states
    count; a runner this driver does not carry counts only while in flight."""
    out: dict[str, str] = {}
    for b in candidates(batches, stages, landed, reading.previous, now):
        flying = stages.get(b.id) in IN_FLIGHT
        last = _last_at(b, landed)
        fresh = flying or (last is not None and now - min(last, now) < LOOK_BACK)
        states: list[str] = []
        for item, runner in reading.sessions.get(b.id, ()):
            if runner in reading.elsewhere:
                if flying:
                    states.append(elsewhere_words(runner))
                continue
            words = _session_words(reading.seen.get(item))
            if words is not None and (fresh or words in _ORDER):
                states.append(words)
        if fresh and (just := recent(b, now, reading.rehomed.get(b.id))) is not None:
            states.append(just)
        if states:
            out[b.id] = min(states, key=_rank)
    return out


def still_watched(
    batches: Iterable[Batch], stages: Mapping[str, str], reading: Reading
) -> frozenset[str]:
    """The batches no longer in flight that the last reading saw working or blocked and this
    read could not clear: a session unread, or one whose runner cannot tell (l-errors-r2).
    Read again on the next pass until a good read says it is idle, done or absent, also once
    the 24 hours run out in between (l-errors-r7); past them it holds no slot meanwhile
    (R5)."""
    out = set()
    for b in batches:
        if b.id not in reading.previous or stages.get(b.id) in IN_FLIGHT:
            continue
        for item, runner in reading.sessions.get(b.id, ()):
            words = _session_words(reading.seen.get(item))
            if runner not in reading.elsewhere and words is not None and words.startswith(UNKNOWN):
                out.add(b.id)
    return frozenset(out)


def _rank(words: str) -> int:
    if words in _ORDER:
        return _ORDER.index(words)
    if words in (JUST_STARTED, JUST_HANDED):
        return 3
    return 4 if words.startswith(UNKNOWN) else 5


# ------------------------------------------------------------------ the hold (R8, R9)


def _names(members: Mapping[str, str]) -> str:
    return ", ".join(f"{b} ({why})" for b, why in sorted(members.items()))


def _grouped(members: Mapping[str, str]) -> str:
    """`_names`, with the batches of one `state unknown` cause in one entry, so a cause many
    batches share is said once (super-fr#2383 R10): `a1, a2 (state unknown: …), d1 (working)`."""
    by_why: dict[str, list[str]] = {}
    for b, why in sorted(members.items()):
        by_why.setdefault(why if why.startswith(UNKNOWN) else f"\0{b}", []).append(b)
    return ", ".join(f"{', '.join(batches)} ({members[batches[0]]})" for batches in by_why.values())


def full_line(name: LimitName, limit: int, members: Mapping[str, str]) -> str:
    """One full limit: its option and number, each batch in it with why, what frees a slot."""
    title, option, frees = _LIMITS[name]
    return f"{title} ({option} {limit}) is full: {_names(members)}; {frees}"


def hold(
    outstanding: Mapping[str, str],
    workers: Mapping[str, str],
    *,
    max_inflight: int,
    max_workers: int,
) -> str | None:
    """Why a batch may not start now: every full limit named, both when both are full; None
    while both have room."""
    parts = []
    if len(outstanding) >= max_inflight:
        parts.append(full_line("outstanding", max_inflight, outstanding))
    if len(workers) >= max_workers:
        parts.append(full_line("worker", max_workers, workers))
    return "; and ".join(parts) or None


def limits_named(detail: str) -> tuple[LimitName, ...]:
    """The limits a `held` action's *detail* names; () for any other hold."""
    return tuple(
        name for name, (title, option, _) in _LIMITS.items() if f"{title} ({option} " in detail
    )


def held_phrase(detail: str) -> str | None:
    """A card's hint for a batch a limit holds: `held by the worker limit`; None otherwise."""
    named = limits_named(detail)
    if not named:
        return None
    if len(named) == 2:
        return "held by the outstanding and worker limits"
    return f"held by {_LIMITS[named[0]][0]}"


def counts_line(
    outstanding: int, max_inflight: int, workers: int, max_workers: int
) -> str:  # fmt: skip
    """Both counts against their limits, as a pass line ends with them."""
    return f"outstanding {outstanding} of {max_inflight}, workers {workers} of {max_workers}"


# ------------------------------------------------------------------ the record (R11)


class Record(BaseModel):
    """`drive-limits.json`: what the last driver on this host counted, at *at*, with its
    limits, the batches it was named (None: the default selection), both sets with their
    words, the batches a limit held with the limits that held them, when each proposed
    batch's start last failed (p1-r12), and the batches past 24 hours still to read again
    (`still_watched`). Host-local, never on the state ref."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    schema_: Literal[1] = Field(default=1, alias="schema")
    at: AwareDatetime
    max_inflight: int = Field(ge=1)
    max_workers: int = Field(ge=1)
    named: tuple[str, ...] | None = None
    outstanding: dict[str, str]
    workers: dict[str, str]
    held: dict[str, tuple[LimitName, ...]] = Field(default_factory=dict)
    failed: dict[str, AwareDatetime] = Field(default_factory=dict)
    watched: tuple[str, ...] = ()

    def previous(self) -> frozenset[str]:
        """The batches this reading saw working or blocked, and those it could not clear:
        still read past 24 hours."""
        return frozenset(b for b, why in self.workers.items() if why in _ORDER) | set(self.watched)


def save_record(state_dir: Path, record: Record) -> None:
    """Replace the record atomically, readable by its owner alone. Raises `OSError`."""
    state_dir.mkdir(parents=True, exist_ok=True)
    text = record.model_dump_json(by_alias=True, indent=2)
    write_text_atomic(state_dir / RECORD_FILE, text + "\n", mode=0o600)


def load_record(state_dir: Path) -> tuple[Record | None, str | None]:
    """The record in *state_dir*, or None: with a note when the file is there but unusable."""
    path = state_dir / RECORD_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as exc:
        return None, f"{path}: cannot be read ({exc})"
    try:
        return Record.model_validate_json(text), None
    except ValidationError as exc:
        errors = exc.errors()
        where = ".".join(str(p) for p in errors[0]["loc"]) if errors else ""
        why = f"{where or '(file)'}: {errors[0]['msg'] if errors else 'invalid'}"
        return None, f"{path}: cannot be read ({why})"


def record_lines(record: Record | None, unusable: str | None = None) -> list[str]:
    """What the pages and `drive status` say of the limits: those the last driver on this
    host ran with, both counts, who is in each and when that was read; with no record, that
    there is none, or that it cannot be read (*unusable*), and the defaults the pages use."""
    defaults = (
        f"the defaults ({OUTSTANDING_OPTION} {DEFAULT_MAX_INFLIGHT}, {WORKERS_OPTION} "
        f"{DEFAULT_MAX_INFLIGHT}) and read no worker"
    )
    if record is None and unusable:  # l-errors-r5: a record is there, so a driver has run
        return [f"limits: {unusable}, so the pages use {defaults}"]
    if record is None:
        return [f"limits: no driver has run on this host, so the pages use {defaults}"]
    when = record.at.isoformat()
    lines = [
        f"limits as the driver ran at {when}: {OUTSTANDING_OPTION} {record.max_inflight}, "
        f"{WORKERS_OPTION} {record.max_workers}",
        f"  outstanding {len(record.outstanding)} of {record.max_inflight}"
        + (f": {_names(record.outstanding)}" if record.outstanding else ""),
        f"  workers {len(record.workers)} of {record.max_workers}"
        + (f": {_grouped(record.workers)}" if record.workers else ""),
    ]
    if record.held:
        held = ", ".join(f"{b} ({' and '.join(n)} limit)" for b, n in sorted(record.held.items()))
        lines.append(f"  held: {held}")
    return lines
