"""What each batch in flight does now, with its evidence and its age (spec
2026-12-batch-operator-wait-alerts R1-R7, R17).

One record, `activity.json` in the scope's state directory (mode 0600, host-local: no entry of
`state_ref.REF_FILES`), holds per batch in flight the forge side as the last pass read it
(`Flight`), the last good observation of each of its sessions (`Session`) and its waits for an
answer (`Wait`). Everything here is pure but `load` and `save`: the clock is passed in, and
nothing reads a runner, a forge or a clone.

- `observe(record, published, reads, now)` is the one rule that moves the record: a session's
  observation, a wait that opens, ends or comes back, a batch that leaves.
- `activities(entry, now)` lists a batch's facts in the order of `ORDER`; `headline` is the
  first of them, the one that counts in the summary's `breakdown`.

fr infers no activity (R2): a session waits for an answer only when its runner reports a
block with the reason `question` or `permission`; a read that failed or said `unknown` changes
no fact and ends no wait (R6). No field holds anything a session says (R17).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.triage.dwell import span

ACTIVITY_FILE = "activity.json"
SCHEMA: Literal[1] = 1
ENDED_KEPT = 20
"""The ended waits a batch keeps, newest last, until a pass reads it as no longer in flight."""
STALE_AFTER = timedelta(minutes=5)
"""With no session read for this long the breakdown shows no fact as current."""

Status = Literal["working", "blocked", "idle", "done", "unknown", "absent"]
Reason = Literal["question", "permission"]
Role = Literal["batch", "conflict", "archive-conflict", "closeout"]
Level = Literal["new", "reminder", "escalation"]
Outcome = Literal["delivered", "undelivered", "uncertain"]
FactKind = Literal[
    "wait",
    "blocked",
    "working",
    "ci",
    "queue",
    "approval",
    "completed",
    "stalled",
    "idle",
    "gone",
    "unknown",
]
QUEUE_STATES = ("ready", "in train", "waiting")
"""The queue states (`wave_queue.STATE_KINDS`) in which a batch waits in the merge queue."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Item(_Strict):
    """One session of a batch in flight, as a pass names it: the runner item id, which of the
    batch's sessions it is, the runner that holds it and what a runner needs to find it. The
    time from which an idle session owes work is `batch_drive.idle_session`'s, None when it
    owes none."""

    id: str
    role: Role = "batch"
    runner: str | None = None
    repo: str = ""
    workflow: str = ""
    group: str | None = None
    owes_from: AwareDatetime | None = None


class Forge(_Strict):
    """A batch's forge side as the pass that read it at `read_at` saw it."""

    read_at: AwareDatetime
    head: str | None = None
    ci_running: bool = False
    queue: str | None = None  # one of QUEUE_STATES, or None
    awaiting_approval: bool = False  # delivered, green and unapproved
    delivered: bool = False
    step: str | None = None  # the run's cursor step, found by the batch's branch
    step_read_at: AwareDatetime | None = None


class Flight(_Strict):
    """One batch in flight as a pass publishes it. *counted*: `Summary.in_flight` counts it."""

    batch: str
    repo: str
    issues: tuple[str, ...] = ()
    forge: Forge
    items: tuple[Item, ...] = ()
    counted: bool = True


@dataclass(frozen=True)
class Published:
    """What a pass hands the watcher: the batches it watches, and the repos it positively read.
    A flight of a read repo is the batch as read now, and a batch of a read repo that is not
    here left flight. A flight of any other repo (carried, or not read live) is kept with its
    old forge side and takes the new sessions, or is added when the record lacks it."""

    flights: tuple[Flight, ...] = ()
    read_repos: frozenset[str] = frozenset()


class Seen(_Strict):
    """One good read of a session: what its runner reports, never what it says."""

    status: Status
    reason: Reason | None = None
    changed_at: AwareDatetime | None = None
    handle: str | None = None
    where: str | None = None
    reach: str | None = None
    background: bool = False


class Session(_Strict):
    """The last good observation of a session, since when its status holds (*exact*: from the
    runner's own time) and since when reads fail."""

    seen: Seen | None = None
    seen_at: AwareDatetime | None = None
    since: AwareDatetime | None = None
    exact: bool = False
    failing_since: AwareDatetime | None = None
    first_read_at: AwareDatetime | None = None  # its first good read


class Wait(_Strict):
    """A wait for an answer. Its identity is the item, the handle, the reason and the runner's
    time of the change (`changed_at`, None without one); *ended* says how it ended.

    Its notices (R9-R15): *sending* is the level of a notice whose intent was saved and whose
    outcome was not yet; *level* the level of the last notice whose outcome is known, with
    that outcome (*delivery*), the terminal it went to (*to*) and, unless delivered, why
    (*why*); *alerted* the highest level the alert command ran for, and *alert_failure* why
    that run failed, None when it did not."""

    item: str
    handle: str | None
    reason: Reason
    changed_at: AwareDatetime | None
    start: AwareDatetime
    exact: bool
    confirmed_at: AwareDatetime
    level: Level | None = None
    delivery: Outcome | None = None
    to: str | None = None
    why: str | None = None
    sending: Level | None = None
    tried_at: AwareDatetime | None = None
    alerting: Level | None = None
    alerted: Level | None = None
    alert_failure: str | None = None
    ended_at: AwareDatetime | None = None
    ended: str | None = None

    @property
    def key(self) -> tuple[str, str | None, str, datetime | None, datetime]:
        """The wait among its batch's: its identity and its start."""
        return (self.item, self.handle, self.reason, self.changed_at, self.start)

    def same(self, seen: Seen, item: str) -> bool:
        return (self.item, self.handle, self.reason, self.changed_at) == (
            item,
            seen.handle,
            seen.reason,
            seen.changed_at,
        )


class Entry(_Strict):
    """A batch in the record. *forge_at* is the first live read of its forge side (a read
    repo's flight; seeded or carried state is none): a forge fact that already held then is
    first seen at the earliest then (`≥`), as a session's fact at its first good read. A
    first-seen time of None is not known."""

    flight: Flight
    sessions: dict[str, Session] = Field(default_factory=dict)
    waits: tuple[Wait, ...] = ()
    first_seen: dict[str, AwareDatetime | None] = Field(default_factory=dict)
    forge_at: AwareDatetime | None = None


class Record(_Strict):
    schema_: Literal[1] = Field(default=SCHEMA, alias="schema")
    observed_at: AwareDatetime | None = None  # the last observation
    read_at: AwareDatetime | None = None  # the last good read of any session
    batches: dict[str, Entry] = Field(default_factory=dict)
    # The last notice's orchestrator: its terminal, and what the runner said with it (why
    # there was none, or that two terminals carry the label)
    orchestrator: str | None = None
    orchestrator_note: str | None = None


@dataclass(frozen=True)
class Change:
    """A wait that `observe` opened, ended or found again."""

    batch: str
    how: Literal["opened", "ended", "reopened"]
    wait: Wait
    entry: Entry


# ------------------------------------------------------------------ observe


def _clamp(at: datetime | None, now: datetime) -> datetime | None:
    """A runner's time in the future counts as now."""
    return None if at is None else min(at, now)


def _session(old: Session | None, seen: Seen, now: datetime, unknown: bool = False) -> Session:
    """*seen* as the session's last good observation; with *unknown* (a first look at a batch
    no record holds), a status with no runner time has no known start."""
    exact = _clamp(seen.changed_at, now)
    prev = old.seen if old is not None else None
    same = prev is not None and (prev.status, prev.reason) == (seen.status, seen.reason)
    since: datetime | None = None if unknown else now
    is_exact = False
    if exact is not None:
        since, is_exact = exact, True
    elif same and old is not None:
        since, is_exact = old.since, old.exact
    first = old.first_read_at if old is not None and old.first_read_at is not None else now
    return Session(seen=seen, seen_at=now, since=since, exact=is_exact, first_read_at=first)


def _ended_how(wait: Wait, seen: Seen) -> str | None:
    """How a good read *seen* ends *wait*; None when it is the same wait."""
    if seen.status == "blocked" and seen.reason is not None:
        if wait.same(seen, wait.item):
            return None
        return "replaced" if seen.handle != wait.handle else "another question"
    if seen.status == "absent":
        return "gone"
    return "blocked, reason unknown" if seen.status == "blocked" else seen.status


def _waits(
    batch: str, entry: Entry, item: str, seen: Seen, now: datetime, changes: list[Change]
) -> tuple[Wait, ...]:
    waits = list(entry.waits)
    for i, wait in enumerate(waits):
        if wait.item == item and wait.ended is None:
            how = _ended_how(wait, seen)
            if how is None:
                waits[i] = wait.model_copy(update={"confirmed_at": now})
                return tuple(waits)
            waits[i] = wait.model_copy(update={"ended_at": now, "ended": how})
            changes.append(Change(batch, "ended", waits[i], entry))
    if seen.status != "blocked" or seen.reason is None:
        return tuple(waits)
    again = next(
        (
            i
            for i, w in enumerate(waits)
            if w.ended is not None and w.changed_at is not None and w.same(seen, item)
        ),
        None,
    )
    if again is not None:
        waits[again] = waits[again].model_copy(
            update={"ended": None, "ended_at": None, "confirmed_at": now}
        )
        changes.append(Change(batch, "reopened", waits[again], entry))
        return tuple(waits)
    start = _clamp(seen.changed_at, now)
    wait = Wait(
        item=item,
        handle=seen.handle,
        reason=seen.reason,
        changed_at=seen.changed_at,
        start=start or now,
        exact=start is not None,
        confirmed_at=now,
    )
    changes.append(Change(batch, "opened", wait, entry))
    return (*waits, wait)


def _keep_ended(waits: Iterable[Wait]) -> tuple[Wait, ...]:
    """The open waits and the newest `ENDED_KEPT` ended ones, in their order."""
    waits = tuple(waits)
    ended = [w for w in waits if w.ended is not None][-ENDED_KEPT:]
    return tuple(w for w in waits if w.ended is None or w in ended)


def _first_seen(entry: Entry, now: datetime, unknown: bool = False) -> dict[str, datetime | None]:
    """When each first-seen fact was first seen holding (None with *unknown*); a fact that
    stopped is forgotten."""
    forge = entry.flight.forge
    holding = [
        f"ci:{forge.head}" if forge.ci_running else None,
        f"queue:{forge.queue}" if forge.queue in QUEUE_STATES else None,
        "approval" if forge.awaiting_approval else None,
        "delivered" if forge.delivered else None,
        *(
            f"gone:{item.id}"
            for item in entry.flight.items
            if (s := entry.sessions.get(item.id)) is not None
            and s.seen is not None
            and s.seen.status == "absent"
        ),
    ]
    return {
        key: entry.first_seen[key] if key in entry.first_seen else (None if unknown else now)
        for key in holding
        if key is not None
    }


def _observed(
    batch: str,
    entry: Entry,
    reads: Mapping[str, Seen],
    now: datetime,
    changes: list[Change],
    unknown: bool = False,
) -> Entry:
    sessions = dict(entry.sessions)
    for item in entry.flight.items:
        seen = reads.get(item.id)
        old = sessions.get(item.id)
        if seen is None or seen.status == "unknown":  # no positive read: nothing changes (R6)
            kept = old or Session()
            sessions[item.id] = kept.model_copy(update={"failing_since": kept.failing_since or now})
            continue
        sessions[item.id] = _session(old, seen, now, unknown)
        entry = entry.model_copy(
            update={"waits": _waits(batch, entry, item.id, seen, now, changes)}
        )
    entry = entry.model_copy(update={"sessions": sessions, "waits": _keep_ended(entry.waits)})
    return entry.model_copy(update={"first_seen": _first_seen(entry, now, unknown)})


def carried(old: Flight, new: Flight) -> Flight:
    """*old* once a pass that did not read its repo handed over *new*: what the last read saw
    of the forge stays, and the sessions and whether it counts are the pass's."""
    return old.model_copy(update={"items": new.items, "counted": new.counted})


def _flown(
    batch: str, old: Entry | None, flight: Flight, read: bool, now: datetime, changes: list[Change]
) -> Entry:
    """*old* as *flight* says it is now: a read repo's flight replaces it, and ends the open
    waits of the sessions it no longer lists (none of them is read again); another repo's
    keeps the old forge side and takes the new sessions; a batch the record lacks is added."""
    if old is None:
        return Entry(flight=flight, forge_at=now if read else None)
    if read:
        if flight.forge.step is None and old.flight.forge.step is not None:  # a hint unread
            forge = flight.forge.model_copy(
                update={
                    "step": old.flight.forge.step,
                    "step_read_at": old.flight.forge.step_read_at,
                }
            )
            flight = flight.model_copy(update={"forge": forge})
        listed = {item.id for item in flight.items}
        waits = []
        for wait in old.waits:
            if wait.ended is None and wait.item not in listed:
                wait = wait.model_copy(update={"ended_at": now, "ended": "no longer watched"})
                changes.append(Change(batch, "ended", wait, old))
            waits.append(wait)
        forge_at = old.forge_at or now
        return old.model_copy(
            update={"flight": flight, "waits": tuple(waits), "forge_at": forge_at}
        )
    return old.model_copy(update={"flight": carried(old.flight, flight)})


def observe(
    record: Record,
    published: Published | None,
    reads: Mapping[str, Seen],
    now: datetime,
    *,
    unknown_ages: bool = False,
) -> tuple[Record, tuple[Change, ...]]:
    """The record after *reads* (item id -> a good read; an item left out was not read) at
    *now*, and the waits that opened, ended or came back. *published* (a pass's) moves the
    batches as `Published` says; without it the record's own flights are read. With
    *unknown_ages* (a page with no record of a batch) the facts of a batch the record lacks
    have no known start: nothing says how long they held before this look."""
    changes: list[Change] = []
    entries = dict(record.batches)
    new: set[str] = set()
    if published is not None:
        flown = {f.batch: f for f in published.flights}
        for batch, entry in list(entries.items()):
            if batch in flown or entry.flight.repo not in published.read_repos:
                continue
            for wait in entry.waits:
                if wait.ended is None:
                    gone = wait.model_copy(update={"ended_at": now, "ended": "no longer in flight"})
                    changes.append(Change(batch, "ended", gone, entry))
            del entries[batch]
        for batch, flight in flown.items():
            new |= {batch} if batch not in entries else set()
            read = flight.repo in published.read_repos
            entries[batch] = _flown(batch, entries.get(batch), flight, read, now, changes)
    observed = {
        b: _observed(b, e, reads, now, changes, unknown_ages and b in new)
        for b, e in entries.items()
    }
    final = tuple(replace(c, entry=observed.get(c.batch, c.entry)) for c in changes)
    good = any(seen.status != "unknown" for seen in reads.values())
    read_at = now if good else record.read_at
    update = {"observed_at": now, "read_at": read_at, "batches": observed}
    return record.model_copy(update=update), final


def open_waits(entry: Entry) -> tuple[Wait, ...]:
    return tuple(w for w in entry.waits if w.ended is None)


# ------------------------------------------------------------------ notices


LEVELS: tuple[Level, ...] = ("new", "reminder", "escalation")
LEVEL_AFTER: Mapping[Level, timedelta] = {
    "new": timedelta(0),
    "reminder": timedelta(minutes=5),
    "escalation": timedelta(minutes=15),
}
"""When each notice of a wait is due, from the wait's own age (R9)."""
LOST_INTENT = "the driver stopped while it sent this notice"


def _rank(level: Level | None) -> int:
    return -1 if level is None else LEVELS.index(level)


def reached(wait: Wait, now: datetime) -> Level:
    """The highest level *wait* has reached at *now*; a clock behind the wait's start is age 0."""
    age_now = max(now - wait.start, timedelta(0))
    return [level for level in LEVELS if age_now >= LEVEL_AFTER[level]][-1]


@dataclass(frozen=True)
class Delivery:
    """How a notice to the orchestrator went, as a runner's `AlertDelivery` says."""

    outcome: Outcome
    reason: str | None = None
    terminal: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class Owed:
    """A notice owed now for *wait* of *batch* at *level*: a message to the orchestrator
    (*send*), or with no message only the alert command (an unsure notice found again)."""

    batch: str
    wait: Wait
    level: Level
    send: bool = True


def alert_owed(wait: Wait, level: Level, outcome: Outcome | None) -> bool:
    """The alert command runs for an escalation and for a notice that did not arrive or may not
    have, once per wait and level (R15)."""
    wanted = level == "escalation" or outcome in ("undelivered", "uncertain")
    return wanted and _rank(wait.alerted) < _rank(level)


def due(record: Record, now: datetime, retry_after: timedelta = timedelta(0)) -> tuple[Owed, ...]:
    """The one rule that a notice is owed (R9, R10, R14): per open wait, the highest level it
    reached that no notice was given at, at once; or the level of one that did not arrive, tried
    again *retry_after* its last try, until it arrives, a higher level replaces it or the wait
    ends. An unsure notice is never sent again at its level; one in flight (`sending`, or its
    alert command, `alerting`) owes nothing. The alert command of a notice whose outcome is
    known is owed on its own (`send=False`)."""
    owed = []
    for batch, entry in sorted(record.batches.items()):
        for wait in open_waits(entry):
            if wait.sending is not None or wait.alerting is not None:
                continue
            level = reached(wait, now)
            if _rank(level) > _rank(wait.level):
                owed.append(Owed(batch, wait, level))
            elif wait.level is not None and wait.delivery == "undelivered":
                since = None if wait.tried_at is None else now - wait.tried_at
                # a try time ahead of the clock (it stepped back) holds no retry back
                if since is None or since < timedelta(0) or since >= retry_after:
                    owed.append(Owed(batch, wait, wait.level))
                elif alert_owed(wait, wait.level, wait.delivery):
                    owed.append(Owed(batch, wait, wait.level, send=False))
            elif wait.level is not None and alert_owed(wait, wait.level, wait.delivery):
                owed.append(Owed(batch, wait, wait.level, send=False))
    return tuple(owed)


def _with_waits(record: Record, change: Callable[[str, Wait], Wait]) -> Record:
    batches = {
        batch: entry.model_copy(update={"waits": tuple(change(batch, w) for w in entry.waits)})
        for batch, entry in record.batches.items()
    }
    return record.model_copy(update={"batches": batches})


def intend(record: Record, owed: Iterable[Owed]) -> Record:
    """*record* with the intent of each notice to send saved before the send (R14)."""
    levels = {(o.batch, o.wait.key): o.level for o in owed if o.send}
    return _with_waits(
        record,
        lambda b, w: (
            w.model_copy(update={"sending": levels[b, w.key]}) if (b, w.key) in levels else w
        ),
    )


def given(record: Record, owed: Iterable[Owed], delivery: Delivery, now: datetime) -> Record:
    """*record* once a notice's outcome is known: each wait sent to (*owed* with `send`) takes
    the level, the outcome, the terminal, why, and when it was tried. The orchestrator is the
    delivery's terminal, a valid target only; without one, why there is none."""
    owed = tuple(owed)
    sent = {(o.batch, o.wait.key): o.level for o in owed if o.send}
    delivered = delivery.outcome == "delivered"
    update = {
        "delivery": delivery.outcome, "to": delivery.terminal, "sending": None,
        "why": None if delivered else delivery.reason, "tried_at": now,
    }  # fmt: skip
    record = _with_waits(
        record,
        lambda b, w: (
            w.model_copy(update={**update, "level": sent[b, w.key]}) if (b, w.key) in sent else w
        ),
    )
    if not sent or delivery.reason == LOST_INTENT:
        return record
    note = delivery.note if delivery.terminal else (delivery.reason or delivery.note)
    return record.model_copy(update={"orchestrator": delivery.terminal, "orchestrator_note": note})


def alerting(
    record: Record,
    owed: Iterable[Owed],
    state: Literal["intent", "ran", "dropped"],
    failure: str | None = None,
) -> Record:
    """*record* with the alert command's intent for *owed*, saved before it runs (R15); once
    it `ran`, each wait's level counts as alerted, with the *failure* of that run; `dropped`
    (it never started) clears the intent, so it is owed again."""
    levels = {(o.batch, o.wait.key): o.level for o in owed}
    updates: Mapping[str, Callable[[Level], dict[str, object]]] = {
        "intent": lambda level: {"alerting": level},
        "ran": lambda level: {"alerted": level, "alerting": None, "alert_failure": failure},
        "dropped": lambda level: {"alerting": None},
    }

    def change(batch: str, wait: Wait) -> Wait:
        level = levels.get((batch, wait.key))
        return wait if level is None else wait.model_copy(update=updates[state](level))

    return _with_waits(record, change)


def lost(record: Record) -> tuple[Record, tuple[Owed, ...], tuple[Owed, ...]]:
    """Intents with no outcome (the driver died or its stop gave up in between): a notice is
    unsure and never sent again at its level (R14); an alert command is not run again (R15).
    Returns the record, the cut notices and the cut alert commands."""
    sent = tuple(
        Owed(batch, wait, wait.sending)
        for batch, entry in sorted(record.batches.items())
        for wait in entry.waits
        if wait.sending is not None
    )
    alerts = tuple(
        Owed(batch, wait, wait.alerting, send=False)
        for batch, entry in sorted(record.batches.items())
        for wait in entry.waits
        if wait.alerting is not None
    )
    tried = record.observed_at or datetime.min.replace(tzinfo=UTC)  # the last it can have been
    record = given(record, sent, Delivery("uncertain", LOST_INTENT), tried)
    return alerting(record, alerts, "ran"), sent, alerts


def _next(level: Level) -> str:
    """What a notice at *level* says comes next: the next level and its time, by the rule's
    own `LEVEL_AFTER`; at the last one, that level."""
    after = LEVELS[LEVELS.index(level) + 1 :]
    return f"{after[0]} at {span(LEVEL_AFTER[after[0]].total_seconds(), False)}" if after else level


def notice_text(scope_id: str, owed: Iterable[Owed], record: Record, now: datetime) -> str:
    """The one text of a notice (R9, R17): each wait with its batch, issues, reason, age, level,
    tab and command, and when it was last confirmed when its session's reads fail. Never a word
    the session said."""
    owed = tuple(owed)
    workers = "1 worker waits" if len(owed) == 1 else f"{len(owed)} workers wait"
    lines = [f"fr driver (scope {scope_id}): {workers} for the operator."]
    for o in owed:
        entry = record.batches.get(o.batch)
        if entry is None:
            continue
        fact = wait_fact(entry, o.wait, now)
        said = f"{o.wait.reason}, {age(fact.since, now, fact.at_least)}, {_next(o.level)}"
        if fact.last_seen is not None:
            said += f", last confirmed {stamp(fact.last_seen, now)}"
        place = locator(_seen(entry, o.wait.item), sentences=True)
        lines.append(f"- {named(o.batch, entry)}: {said}. {place}")
    lines.append(
        "Tell the operator now. Do not answer, dismiss or type into these sessions yourself."
    )
    return "\n".join(lines)


def notice_state(wait: Wait) -> str | None:
    """How *wait*'s last notice went, as the row, the card and `drive status` show it (R14);
    None before any notice. While a notice that did not arrive is tried again, its reason."""
    retry = wait.delivery == "undelivered" and wait.level == wait.sending
    if wait.sending is not None and not retry:
        return f"{wait.sending} notice being sent"
    if wait.level is None or wait.delivery is None:
        return None
    if wait.delivery == "delivered":
        return f"{wait.level} notice delivered" + (f" to {wait.to}" if wait.to else "")
    word = "undelivered" if wait.delivery == "undelivered" else "unsure"
    return f"{wait.level} notice {word}: {wait.why or 'no reason given'}"


# ------------------------------------------------------------------ the facts


@dataclass(frozen=True)
class Fact:
    """One fact of a batch: its kind, its words, since when it holds (None: not known) and
    whether that is a first look (`at_least`); *step_read_at* when its words name a run's step
    that is old; *last_seen* when reads of its session fail."""

    kind: FactKind
    text: str
    since: datetime | None
    at_least: bool = False
    item: str | None = None
    last_seen: datetime | None = None
    wait: Wait | None = None
    step_read_at: datetime | None = None


def _step_word(step: str | None) -> str:
    if step is None:
        return "working"
    if step.startswith("implement"):
        return "working: implementing"
    return "working: reviewing" if "review" in step else f"working: {step}"


def stale(session: Session | None, now: datetime) -> bool:
    """No good read of the session for `STALE_AFTER`: what it last said is no current fact."""
    if session is None or session.seen is None or session.seen_at is None:
        return True
    return now - session.seen_at > STALE_AFTER


def _last_seen(session: Session | None, at: datetime | None, now: datetime) -> datetime | None:
    """*at* when the session's reads fail or are stale: the time a fact was last confirmed."""
    if session is None or (session.failing_since is None and not stale(session, now)):
        return None
    return at


def _read(entry: Entry, now: datetime) -> list[tuple[Item, Session, Seen]]:
    """Each session of *entry* with a current good observation, in the flight's order."""
    return [
        (item, s, s.seen)
        for item in entry.flight.items
        if (s := entry.sessions.get(item.id)) is not None
        and s.seen is not None
        and not stale(s, now)
    ]


def _of(kind: FactKind, text: str, item: Item, session: Session, now: datetime) -> Fact:
    """A fact of a session's observation: its age from the observation, and when the reads
    of that session fail, the time of the last good one."""
    last = _last_seen(session, session.seen_at, now)
    return Fact(kind, text, session.since, not session.exact, item.id, last)


def _first(entry: Entry, key: str, kind: FactKind, text: str, item: str | None = None) -> Fact:
    """A first-seen fact: `≥` when it already held at its side's first live read, the forge's
    (`forge_at`) or, for a session's, that session's first good read. A fact seen only in
    state that was never read live is at least as old as that state."""
    since = entry.first_seen.get(key)
    session = entry.sessions.get(item) if item is not None else None
    look = session.first_read_at if session is not None else entry.forge_at
    first = since is not None and (look is None or since <= look)
    return Fact(kind, text, since, first, item)


def _idle_now(seen: Seen) -> bool:
    return seen.status in ("idle", "done") and not seen.background


def wait_fact(entry: Entry, wait: Wait, now: datetime) -> Fact:
    """*wait* as a fact of *entry*: its age from its start, and when the reads of its session
    fail or are stale, the time it was last confirmed. A wait stays open on no read (R6)."""
    last = _last_seen(entry.sessions.get(wait.item), wait.confirmed_at, now)
    text = f"waits for your answer ({wait.reason})"
    return Fact("wait", text, wait.start, not wait.exact, wait.item, last, wait)


def _wait_facts(entry: Entry, now: datetime) -> list[Fact]:
    return [wait_fact(entry, wait, now) for wait in open_waits(entry)]


def _blocked_facts(entry: Entry, now: datetime) -> list[Fact]:
    return [
        _of("blocked", "blocked, reason unknown", item, s, now)
        for item, s, seen in _read(entry, now)
        if seen.status == "blocked" and seen.reason is None
    ]


def _working_facts(entry: Entry, now: datetime) -> list[Fact]:
    """`working`, and idle with background work, with the run's step when it is known, and
    when that was read once the forge was read again `STALE_AFTER` later without it."""
    forge = entry.flight.forge
    word, read_at = _step_word(forge.step), forge.step_read_at
    old = read_at if read_at is not None and forge.read_at - read_at > STALE_AFTER else None
    return [
        replace(_of("working", word, item, s, now), step_read_at=old)
        for item, s, seen in _read(entry, now)
        if seen.status == "working" or (seen.status in ("idle", "done") and seen.background)
    ]


def _ci_facts(entry: Entry, now: datetime) -> list[Fact]:
    forge = entry.flight.forge
    if not forge.ci_running:
        return []
    return [_first(entry, f"ci:{forge.head}", "ci", "CI running")]


def _queue_facts(entry: Entry, now: datetime) -> list[Fact]:
    state = entry.flight.forge.queue
    if state not in QUEUE_STATES:
        return []
    return [_first(entry, f"queue:{state}", "queue", f"in the merge queue ({state})")]


def _approval_facts(entry: Entry, now: datetime) -> list[Fact]:
    if not entry.flight.forge.awaiting_approval:
        return []
    return [_first(entry, "approval", "approval", "waits for your approval")]


def _completed_facts(entry: Entry, now: datetime) -> list[Fact]:
    """The run delivered; `activities` drops it when a fact above it holds."""
    if not entry.flight.forge.delivered:
        return []
    return [_first(entry, "delivered", "completed", "completed")]


def _owes(item: Item, now: datetime) -> bool:
    """`batch_drive.idle_session`'s verdict, as the pass recorded it in `owes_from`."""
    return item.owes_from is not None and item.owes_from <= now


def _stalled_facts(entry: Entry, now: datetime) -> list[Fact]:
    if entry.flight.forge.delivered:
        return []
    return [
        _of("stalled", "stalled", item, s, now)
        for item, s, seen in _read(entry, now)
        if _idle_now(seen) and _owes(item, now)
    ]


def _idle_facts(entry: Entry, now: datetime) -> list[Fact]:
    if entry.flight.forge.delivered:
        return []
    return [
        _of("idle", "idle", item, s, now)
        for item, s, seen in _read(entry, now)
        if _idle_now(seen) and not _owes(item, now)
    ]


def _gone_facts(entry: Entry, now: datetime) -> list[Fact]:
    """The batch's or close-out's session is gone and the run has not delivered (a conflict
    session that ended is no news)."""
    if entry.flight.forge.delivered:
        return []
    return [
        _first(entry, f"gone:{item.id}", "gone", "session gone", item.id)
        for item, _, seen in _read(entry, now)
        if seen.status == "absent" and item.role in ("batch", "closeout")
    ]


def _unknown_facts(entry: Entry, now: datetime) -> list[Fact]:
    """A session with no current good read: never read well, or not for `STALE_AFTER` (then
    with when it was last seen). An open wait of it stays a wait instead."""
    read = {item.id for item, _, _ in _read(entry, now)}
    waiting = {w.item for w in open_waits(entry)}
    out = []
    for item in entry.flight.items:
        if item.id in read or item.id in waiting:
            continue
        session = entry.sessions.get(item.id)
        last = session.seen_at if session is not None else None
        out.append(Fact("unknown", "unknown", None, item=item.id, last_seen=last))
    return out


_FACTS: Mapping[FactKind, Callable[[Entry, datetime], list[Fact]]] = {
    "wait": _wait_facts,
    "blocked": _blocked_facts,
    "working": _working_facts,
    "ci": _ci_facts,
    "queue": _queue_facts,
    "approval": _approval_facts,
    "completed": _completed_facts,
    "stalled": _stalled_facts,
    "idle": _idle_facts,
    "gone": _gone_facts,
    "unknown": _unknown_facts,
}
"""One function per fact, in the spec's table order: the first that holds is the headline."""

ORDER: tuple[FactKind, ...] = tuple(_FACTS)


def activities(entry: Entry, now: datetime) -> tuple[Fact, ...]:
    """Every fact of *entry* at *now*, in `ORDER`. A delivered run is `completed` only when no
    fact above that one holds."""
    found: list[Fact] = []
    for kind, find in _FACTS.items():
        if kind != "completed" or not found:
            found += find(entry, now)
    return tuple(found)


def headline(entry: Entry, now: datetime) -> Fact:
    """The first of *entry*'s facts; `unknown` for a batch with none."""
    found = activities(entry, now)
    return found[0] if found else Fact("unknown", "unknown", None)


# ------------------------------------------------------------------ words


def age(since: datetime | None, now: datetime, at_least: bool = False) -> str:
    """`5m`, `≥5m` from fr's first look, `age unknown` when the time is not known."""
    return "age unknown" if since is None else span((now - since).total_seconds(), at_least)


def stamp(at: datetime, now: datetime) -> str:
    """A time a person reads beside an age: the time of day, with the date when not today."""
    fmt = "%H:%M UTC" if at.date() == now.date() else "%Y-%m-%d %H:%M UTC"
    return at.strftime(fmt)


def named(batch: str, entry: Entry) -> str:
    """A batch with its issues: `a (o/r#1)`."""
    return f"{batch} ({', '.join(entry.flight.issues)})"


def locator(seen: Seen | None, sentences: bool = False) -> str:
    """Where a person reads a session and the command that reaches it (R8); as *sentences* in
    a notice: `Tab: "…". Reach it: …`."""
    tab, reach = "no tab known", "no way to reach it known"
    if seen is not None:
        tab = f'tab{":" if sentences else ""} "{seen.where}"' if seen.where else "no tab"
        reach = f"reach it: {seen.reach}" if seen.reach else reach
    if not sentences:
        return f"{tab}; {reach}"
    return ". ".join(part[0].upper() + part[1:] for part in (tab, reach))


def fact_line(fact: Fact, now: datetime) -> str:
    """`<words> <age>`, `step read <age> ago` when the step it names is old, and `last seen
    <time>` when the reads of its session fail."""
    if fact.since is None:
        line = f"{fact.text}, {age(None, now)}"
    else:
        line = f"{fact.text} {age(fact.since, now, fact.at_least)}"
    if fact.step_read_at is not None:
        line += f", step read {age(fact.step_read_at, now)} ago"
    return line if fact.last_seen is None else f"{line}, last seen {stamp(fact.last_seen, now)}"


def _seen(entry: Entry, item: str) -> Seen | None:
    session = entry.sessions.get(item)
    return session.seen if session is not None else None


def _wait_text(entry: Entry, wait: Wait, now: datetime) -> str:
    """*wait*'s fact with its age, the tab a person reads and the command that reaches it."""
    return f"{fact_line(wait_fact(entry, wait, now), now)}; {locator(_seen(entry, wait.item))}"


def describe_wait(batch: str, entry: Entry, wait: Wait, now: datetime) -> str:
    """The one description of a wait, in a row, a line and the log: its batch, its issues and
    `_wait_text`."""
    return f"{named(batch, entry)} {_wait_text(entry, wait, now)}"


@dataclass(frozen=True)
class WaitRow:
    """One open wait as "Needs you now" lists it (R8)."""

    batch: str
    item: str
    reason: str
    text: str


def _noticed(line: str, wait: Wait) -> str:
    """*line* of *wait* with how its last notice went (R14), and why the alert command failed
    for that notice (R15)."""
    state = notice_state(wait)
    line = f"{line}; {state}" if state else line
    if wait.alert_failure is not None and wait.alerted == wait.level:
        line += f"; the alert command failed: {wait.alert_failure}"
    return line


def wait_rows(record: Record, now: datetime) -> tuple[WaitRow, ...]:
    """Each open wait of *record*: the batch, its issues, the fact with its age, the tab a
    person reads, the command that reaches the session and how its last notice went."""
    return tuple(
        WaitRow(
            batch,
            wait.item,
            wait.reason,
            _noticed(f"batch {describe_wait(batch, entry, wait, now)}", wait),
        )
        for batch, entry in sorted(record.batches.items())
        for wait in open_waits(entry)
    )


def card_lines(record: Record, now: datetime) -> dict[str, str]:
    """Each batch's facts as its card shows them, one age per fact (R1, R8), a wait with how
    its last notice went."""
    return {
        batch: " · ".join(
            _noticed(fact_line(f, now), f.wait) if f.wait is not None else fact_line(f, now)
            for f in activities(entry, now)
        )
        for batch, entry in record.batches.items()
    }


def orchestrator_line(record: Record) -> str:
    """The orchestrator of the last notice, or why there was none (R14)."""
    if record.orchestrator is not None:
        line = f"orchestrator: terminal {record.orchestrator}"
        return line + (f" ({record.orchestrator_note})" if record.orchestrator_note else "")
    if record.orchestrator_note is not None:
        return f"orchestrator: none ({record.orchestrator_note})"
    return "orchestrator: not looked up yet"


def status_lines(record: Record, now: datetime) -> list[str]:
    """`fr triage drive status`'s account of the record: when a session was last read, then
    each batch in flight with its facts, an open wait with its locator (R8)."""
    if record.observed_at is None:
        return ["sessions: no record of them on this host"]
    when = "never" if record.read_at is None else f"{age(record.read_at, now)} ago"
    out = [f"sessions: last read {when}"]
    out.append(orchestrator_line(record))
    for batch, entry in sorted(record.batches.items()):
        out.append(f"  {named(batch, entry)}")
        for fact in activities(entry, now):
            wait = fact.wait
            line = fact_line(fact, now)
            if wait is not None:
                line = _noticed(_wait_text(entry, wait, now), wait)
            out.append(f"    {line}")
    return out


_GROUPS: Mapping[FactKind, str] = {
    "wait": "wait for your answer",
    "blocked": "blocked (reason unknown)",
    "working": "working",
    "ci": "CI running",
    "queue": "in the merge queue",
    "approval": "wait for your approval",
    "completed": "completed",
    "stalled": "stalled",
    "idle": "idle",
    "gone": "session gone",
    "unknown": "unknown",
}


def counted(record: Record) -> frozenset[str]:
    """The batches the record holds as counted in the drive's in-flight figure."""
    return frozenset(b for b, e in record.batches.items() if e.flight.counted)


def breakdown(record: Record, ids: Collection[str], now: datetime) -> str:
    """The summary's breakdown of the batches *ids* (exactly those `Summary.in_flight`
    counts) by headline (R3), the waits last with the longest of them: `1 working, 3 wait for
    your answer, longest 17h 2m`. A batch the record lacks is `unknown`, so the groups add up.
    Open waits of batches outside *ids* (a close-out, another selection, an unread repo) are
    named after them, never counted in. With no session read for `STALE_AFTER` it says so: what
    it names may be over."""
    heads = [
        headline(record.batches[b], now) if b in record.batches else Fact("unknown", "", None)
        for b in sorted(ids)
    ]
    counts = {kind: sum(f.kind == kind for f in heads) for kind in ORDER}
    parts = [f"{counts[k]} {_GROUPS[k]}" for k in ORDER if k != "wait" and counts[k]]
    waits = [f for f in heads if f.kind == "wait" and f.since is not None]
    if counts["wait"]:
        parts.append(f"{counts['wait']} {_GROUPS['wait']}")
    if waits:
        longest = min(waits, key=lambda f: f.since or now)
        parts.append(f"longest {age(longest.since, now, longest.at_least)}")
    outside = [
        f"{batch} {age(f.since, now, f.at_least)}"
        for batch, entry in sorted(record.batches.items())
        if batch not in ids
        for f in _wait_facts(entry, now)
    ]
    said = [", ".join(parts)] if parts else []
    read_at = record.read_at
    if (said or outside) and read_at is not None and now - read_at > STALE_AFTER:
        said.append(f"no session read for {age(read_at, now)}")
    if outside:
        said.append(f"also waiting for your answer: {', '.join(outside)}")
    return "; ".join(said)


# ------------------------------------------------------------------ the file


def load(state_dir: Path) -> tuple[Record, str | None]:
    """The record in *state_dir*, and a warning when the file was there but unusable: an
    unreadable or newer-shaped record starts over, its waits found again from the runner's
    times (only the memory of their notices is lost)."""
    path = state_dir / ACTIVITY_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Record(), None
    except (OSError, ValueError) as exc:
        return Record(), f"{path}: unreadable, the activity record starts over ({exc})"
    try:
        return Record.model_validate_json(text), None
    except ValidationError as exc:
        errors = exc.errors()
        where = ".".join(str(p) for p in errors[0]["loc"]) if errors else ""
        why = f"{where or '(file)'}: {errors[0]['msg'] if errors else 'invalid'}"
        return Record(), f"{path}: not usable, the activity record starts over ({why})"


def save(state_dir: Path, record: Record) -> None:
    """Replace the record atomically, readable by its owner alone."""
    state_dir.mkdir(parents=True, exist_ok=True)
    text = record.model_dump_json(by_alias=True, indent=2)
    write_text_atomic(state_dir / ACTIVITY_FILE, text + "\n", mode=0o600)


Reader = Callable[[Iterable[Item]], Mapping[str, "Seen | str"]]
"""How a watcher or a page reads a runner's sessions: per item a good read, or why it could
not be read. Raising is a failed read of them all."""
