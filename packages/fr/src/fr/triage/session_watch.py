"""The watcher that keeps `activity.json` while a driver runs (spec
2026-12-batch-operator-wait-alerts R3, R4, R9-R16, R18, R19).

`SessionWatch.tick()` reads the sessions of every batch in flight, runs `activity.observe`,
saves, and says each wait that opened or ended on its own line. A looping `--yes` driver runs it
in a thread every 15 seconds, inside `drive.lock`; `--once --yes` and plan mode tick once, at
the end of the pass (`breakdown`), and plan mode saves nothing.

With a scope id and `write`, a tick also gives the notices `activity.due` owes: it saves their
intent with the observation, then hands them to the orchestrator through a runner's alerter
and, when one is due, runs the scope's `alert` command. In the thread that happens in a sender
thread of its own, so a send that hangs (hc holds one while a person types) delays no
observation; its outcome is saved by the next tick, or by `stop` within its limit, never after.
An intent found with no outcome at the start was cut by a stop or a crash: that notice is
unsure, and never sent again at its level (R14).

The pass and the thread share one value: after each snapshot and each dispatch the pass
`publish`es the batches in flight (`project`) as an immutable `activity.Published`. The watcher
reads no forge, no judgements and no clone; the record keeps the last flights, so it works
from the saved record before the first pass and through a pass that fails or never ends. It is
the only writer of `activity.json`. Its clock, its sleep and its runner loader are arguments:
the seam the tests and the scenario use.

`session_items` is the one list of a batch's sessions: the watcher's, and the board's probes.
This module imports no command module, no `fr_dispatch` and no `typer`; a runner is read
through the `activity.Reader` its loader gives.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from fr.artifacts.paths import REPO
from fr.triage import activity
from fr.triage.activity import Item, Seen
from fr.triage.approval import is_approved
from fr.triage.batch import batch_item_id, batch_workflow, derive_batch_stage, last_dispatch
from fr.triage.batch_drive import (
    IN_FLIGHT,
    LANDED,
    Pass,
    Snapshot,
    closeout_event,
    event_item_id,
    idle_session,
    is_finished,
    wave_group,
)
from fr.triage.cursor import cursor_position, fold_positions
from fr.triage.handback_rules import fresh_sessions
from fr.triage.model import load_judgements
from fr.triage.wave_queue import state_kind
from fr.yamlio import StrictLoader

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView
    from fr.triage.batch import BatchStage
    from fr.triage.model import Batch, Facts, Judgements
    from fr.triage.wave_driver_ports import DriverState

INTERVAL_S = 15.0
STOP_LIMIT_S = 65.0  # one hc call may take 60 seconds
SETTLE_S = 5.0  # how long a summary waits for the thread to take what the pass published
_FAR = datetime.max.replace(tzinfo=UTC) - timedelta(days=2)

Say = Callable[[str, str], None]
"""`say(kind, line)`: `wait` for a wait that opened or ended and for a notice, `transient` for
a warning."""
LoadReader = Callable[[str], "activity.Reader | str"]
"""A runner's reader by its name, or why it has none."""
Alert = Callable[[str, str], activity.Delivery]
"""`alert(scope_id, text)`: a runner's notice to the scope's orchestrator."""
LoadAlerter = Callable[[str], "Alert | str"]
"""A runner's alerter by its name, or why it has none."""
AlertCommand = Callable[[activity.Level, int, str], "str | None"]
"""`alert_command(level, count, text)`: the scope's `alert` command; the cause of its failure."""


# ------------------------------------------------------------------ what a pass publishes


def _owes_from(
    batch: Batch, repo: str, stage: BatchStage, archives: Any, threshold: int, closeout: bool
) -> datetime | None:
    """When an idle session of *batch* starts to owe work: `idle_session`'s own rule, asked
    with a clock far ahead, plus its threshold; None when the session owes none."""
    idle = idle_session(
        batch,
        repo=repo,
        closeout=closeout,
        status="idle",
        stage=stage,
        archives=archives,
        now=_FAR,
        threshold=threshold,
    )
    return None if idle is None else idle.since + timedelta(minutes=threshold)


def session_items(
    repo: str,
    batch: Batch,
    prefix: str,
    owes_from: Callable[[bool], datetime | None] = lambda closeout: None,
) -> tuple[Item, ...]:
    """Every session of *batch*: its own (its latest dispatch's runner), its fresh conflict
    and archive-conflict sessions, and a close-out a runner started (a `hand` one has none).
    *owes_from(closeout)* is when an idle one of them owes work."""
    group = wave_group(prefix, batch.wave)
    workflow = batch_workflow(batch)

    def item(item_id: str, role: activity.Role, runner: str, owes: datetime | None) -> Item:
        return Item(
            id=item_id,
            role=role,
            runner=runner,
            repo=repo,
            workflow=workflow,
            group=group,
            owes_from=owes,
        )

    out: list[Item] = []
    if (dispatch := last_dispatch(batch)) is not None:
        out.append(item(batch_item_id(repo, batch.id), "batch", dispatch.runner, owes_from(False)))
    event = closeout_event(batch)
    if event is not None and event.runner != "hand":
        closeout = event_item_id(repo, batch.id, event)
        out.append(item(closeout, "closeout", event.runner, owes_from(True)))
    for item_id, runner in fresh_sessions(repo, batch):
        if runner is not None:
            role: activity.Role = "conflict" if "/run/conflict-" in item_id else "archive-conflict"
            out.append(item(item_id, role, runner, None))
    return tuple(out)


def _issues(repo: str, batch: Batch) -> tuple[str, ...]:
    """The batch's members as `<owner>/<repo>#<n>`."""
    owner = repo.split("/", 1)[0]
    return tuple(f"{owner}/{key}" for key in batch.ids)


def read_step(view: ArtifactView | None, batch: Batch) -> str | None:
    """The run's cursor step, found by the batch's branch, so it is known before there is a
    PR: under `repo` at the branch as fetched, under quiet and stealth on the placement branch.
    None when it cannot be told: a step is a hint, never a reason to fail."""
    dispatch = last_dispatch(batch)
    if view is None or dispatch is None:
        return None
    branch = dispatch.branch
    try:
        commit = f"origin/{branch}" if view.placement == REPO else None
        files = view.files("run", branch=branch, commit=commit)
        found = []
        for name, text in sorted(files.items()):
            if "/" in name or not name.endswith(".yaml"):
                continue
            position = cursor_position(yaml.load(text, Loader=StrictLoader), branch)
            if position is not None:
                found.append(position)
    except Exception:  # noqa: BLE001 - an unread step is an unknown step
        return None
    folded = fold_positions(found)
    return folded.step if folded is not None else None


def counted_ids(snap: Snapshot, plan: Pass | None) -> frozenset[str]:
    """The batches `drive_pass` counts in `Summary.in_flight`: the selection's batches in
    flight outside a refused repo, and the dispatches *plan* orders (a caller takes away those
    that did not start, as `settle` does)."""
    from fr.triage.placement_gate import refused_repos

    refused = refused_repos(snap)
    base = {
        b.id
        for b in snap.batches
        if (snap.selected is None or b.id in snap.selected)
        and snap.stages.get(b.id) in IN_FLIGHT
        and snap.repos.get(b.id) not in refused
    }
    planned = {a.batch for a in plan.actions if a.kind == "dispatch"} if plan is not None else ()
    return frozenset({*base, *planned})


_AFTER_LANDING: frozenset[activity.Role] = frozenset({"closeout", "archive-conflict"})


def _closing(b: Batch, repo: str, stage: BatchStage | None, snap: Snapshot) -> bool:
    """A landed batch whose close-out or archive conflict a runner's session still works on."""
    if stage not in LANDED or is_finished(b, stage, snap.archives.get(repo, ())):
        return False
    event = closeout_event(b)
    runner_closeout = event is not None and event.runner != "hand"
    return runner_closeout or any(runner for _, runner in fresh_sessions(repo, b))


def project(
    snap: Snapshot,
    plan: Pass,
    facts: Facts,
    *,
    prefix: str,
    counted: Collection[str],
    unread: Iterable[str],
    step_of: Callable[[str, Batch], str | None],
    now: datetime,
) -> activity.Published:
    """The batches of *snap* the watch keeps, with their forge side as this pass read it: those
    in flight (*counted*: the ids the summary counts), and a landed batch whose close-out or
    archive conflict a runner's session works on (never counted). The repos read are the
    scope's repos less *unread* (carried or not read live by this pass) and those collect
    skipped; a batch of a skipped repo is not published at all, since its facts are not read.
    The run's step comes from the cursor at the PR's head when the pass read one, else from
    *step_of* (the batch's branch)."""
    skipped = {s.repo for s in facts.skipped}
    read = frozenset(facts.repos) - skipped - set(unread)
    states = {
        key: state_kind(state)
        for q in plan.queues
        if q.view is not None
        for key, state in q.view.entries
    }
    flights = []
    for b in snap.batches:
        repo, stage = snap.repos.get(b.id), snap.stages.get(b.id)
        if repo is None or repo in skipped:
            continue
        if stage not in IN_FLIGHT:
            items = tuple(i for i in session_items(repo, b, prefix) if i.role in _AFTER_LANDING)
            if items and _closing(b, repo, stage, snap):  # a fresh conflict ends with landing
                flights.append(
                    activity.Flight(batch=b.id, repo=repo, issues=_issues(repo, b),
                                    forge=activity.Forge(read_at=now), items=items, counted=False)
                )  # fmt: skip
            continue
        pr = snap.live.get(b.id)
        position = snap.cursors.get(b.id, ("", None, None))[1]
        delivered = position is not None and position.kind == "deliver-done"
        step = position.step if position is not None else step_of(repo, b)
        threshold = facts.config_for(repo).idle_session_minutes
        owes = partial(_owes_from, b, repo, stage, snap.archives.get(repo, ()), threshold)
        verdict = snap.approvals.get(b.id)
        unapproved = b.id in plan.awaiting and (verdict is None or not is_approved(verdict))
        forge = activity.Forge(
            read_at=now,
            head=pr.head if pr is not None else None,
            ci_running=pr is not None and pr.checks == "pending",
            queue=states.get(b.id),
            awaiting_approval=delivered and pr is not None and pr.checks == "green" and unapproved,
            delivered=delivered,
            step=step,
            step_read_at=now if step is not None else None,
        )
        flights.append(
            activity.Flight(
                batch=b.id,
                repo=repo,
                issues=_issues(repo, b),
                forge=forge,
                items=session_items(repo, b, prefix, owes),
                counted=b.id in counted,
            )
        )
    return activity.Published(flights=tuple(flights), read_repos=read)


def offline_flights(
    facts: Facts,
    judgements: Judgements,
    *,
    prefix: str,
    now: datetime,
    named: Collection[str] | None = None,
    read: bool = True,
    **reads: Any,
) -> tuple[activity.Published, frozenset[str]]:
    """The batches the watch keeps as `facts.json` and `judgements.yaml` alone say, through the
    board's offline snapshot (`views.drive_snapshot`, *reads* its inputs) and the counted ids.
    *read* False publishes them as additions only: nothing the record holds is removed."""
    from fr.triage.batch_drive import drive_pass
    from fr.triage.views import drive_snapshot

    snap = drive_snapshot(facts, judgements, **reads)
    if named:
        snap = replace(snap, selected=frozenset(n.lower() for n in named))
    ids = counted_ids(snap, None)
    published = project(
        snap, drive_pass(snap), facts, prefix=prefix, counted=ids,
        unread=() if read else facts.repos, step_of=lambda repo, batch: None, now=now,
    )  # fmt: skip
    return published, ids


def seed(watch: SessionWatch, target: Path, *, prefix: str, named: Collection[str] | None) -> None:
    """At a driver's start with no record (a first run, or a record that started over), the
    batches as the state on disk says, handed to *watch* in the caller's thread (the pass's):
    so quiet passes, which publish nothing, watch them too. A state that cannot be read seeds
    nothing, with one warning."""
    from fr.triage.model import load_facts

    if watch.record.observed_at is not None:
        return
    try:
        facts = load_facts(target / "facts.json")
        judgements = load_judgements(target / "judgements.yaml")
        published, ids = offline_flights(
            facts, judgements, prefix=prefix, now=watch.now(), named=named, read=False
        )
    except Exception as exc:  # noqa: BLE001 - the watch starts empty and the passes fill it
        watch.warn(f"the batches on disk were not read at the start: {_one_line(exc)}")
        return
    watch.publish(published)
    watch.counted = ids


def dispatched(snap: Snapshot, batches: Iterable[Batch], facts: Facts) -> Snapshot:
    """*snap* with *batches* as now recorded, each staged again: what the pass publishes after
    a dispatch, so the watcher reads every session this pass started before the next snapshot."""
    batches = tuple(batches)
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    return replace(snap, batches=batches, stages={**snap.stages, **stages})


def page_record(
    target: Path,
    facts: Facts,
    judgements: Judgements,
    observed: Mapping[str, Seen],
    *,
    prefix: str,
    now: datetime,
    failed: bool,
    **reads: Any,
) -> tuple[activity.Record, list[str]]:
    """The record as a page shows it (R8, R19): `activity.json` observed in memory with the
    page's own facts (`offline_flights`, *reads* the page's inputs to the board's snapshot)
    and its own session reads, never saved. A batch the record lacks has no known ages. When a
    session read was tried here and *failed*, a page note says how old the driver's record is:
    its facts stand, each with when it was last seen."""
    record, note = activity.load(target)
    notes = [note] if note is not None else []
    published, _ = offline_flights(facts, judgements, prefix=prefix, now=now, **reads)
    seen, _ = activity.observe(record, published, observed, now, unknown_ages=True)
    if failed and record.read_at is not None:
        notes.append(
            "some sessions could not be read here: they show the driver's record, last read "
            f"{activity.age(record.read_at, now)} ago"
        )
    return seen, notes


# ------------------------------------------------------------------ the watcher


@dataclass(frozen=True)
class _RepoPub:
    """What the passes handed over for one repo and no saved observation has taken yet."""

    read: bool
    flights: tuple[activity.Flight, ...]


WaitKey = tuple[str, tuple[object, ...]]
"""A wait in the record: its batch and `Wait.key`."""


@dataclass(frozen=True)
class _Given:
    """A notice's outcome: the delivery (None with nothing to send), the waits the alert
    command ran for, and the causes of its failures."""

    delivery: activity.Delivery | None
    alerted: frozenset[WaitKey]
    failures: tuple[str, ...] = ()


@dataclass
class _Notice:
    """A notice being given: what is owed, the record and the time its text is written from,
    the opened waits whose line is its line, and its outcome once known."""

    owed: tuple[activity.Owed, ...]
    record: activity.Record
    now: datetime
    opened: frozenset[WaitKey]
    done: threading.Event = field(default_factory=threading.Event)
    given: _Given | None = None
    thread: threading.Thread | None = None


def _merged(old: _RepoPub | None, new: _RepoPub) -> _RepoPub:
    """*new* over *old*: a read replaces it; a flight of a repo not read is added, or gives
    the flight already handed over its new sessions."""
    if old is None or new.read:
        return new
    flights = {f.batch: f for f in old.flights}
    for f in new.flights:
        kept = flights.get(f.batch)
        flights[f.batch] = (
            f if kept is None else kept.model_copy(update={"items": f.items, "counted": f.counted})
        )
    return _RepoPub(old.read, tuple(flights.values()))


class SessionWatch:
    """The owner of `activity.json` while a driver runs. *write* False (plan mode, R19)
    observes in memory and saves nothing.

    The passes' publications are merged per repo under a small lock, and one is taken away
    only once an observation that holds it was saved: a tick that fails, or a pass that
    publishes twice before a tick, loses nothing (R4). A publication wakes the thread."""

    def __init__(
        self,
        target: Path,
        now: Callable[[], datetime],
        sleep: Callable[[float], None] | None,
        load_runner: LoadReader,
        say: Say,
        *,
        write: bool = True,
        interval: float | None = None,
        stop_limit: float = STOP_LIMIT_S,
        settle: float | None = None,
        scope_id: str | None = None,
        load_alerter: LoadAlerter | None = None,
        alert_command: AlertCommand | None = None,
    ) -> None:
        self.target, self._now, self._load, self._say = target, now, load_runner, say
        self.write, self.stop_limit = write, stop_limit
        self.scope_id, self._load_alerter, self._alert_command = (
            scope_id,
            load_alerter,
            alert_command,
        )
        self.notices = write and scope_id is not None  # plan mode and pages give none (R19)
        self._alerters: dict[str, Alert | str] = {}
        self._notice: _Notice | None = None
        self.interval = INTERVAL_S if interval is None else interval
        self.settle = SETTLE_S if settle is None else settle
        self._stopping = threading.Event()
        self._wake = threading.Event()
        self._sleep = sleep if sleep is not None else self._nap
        self._lock = threading.Lock()  # one tick at a time
        self._pub_lock = threading.Condition()  # the publications, and their being taken
        self._pending: dict[str, _RepoPub] = {}
        self._thread: threading.Thread | None = None
        self._stopped: bool | None = None
        self._halted = False  # a thread still busy past its stop: it gives and saves nothing
        self._readers: dict[str, activity.Reader | str] = {}
        self._warned: set[str] = set()
        self.pages_owed = False  # a wait opened or ended since the pages were written
        self.record, note = activity.load(target)
        if note is not None:
            self._safe_say("transient", note)
        self.counted = activity.counted(self.record)  # the ids the last summary counted
        self._resolve(self.record.batches.values())
        if self.notices:
            self._found_lost()

    def now(self) -> datetime:
        return self._now()

    # -- the pass's side

    def _resolve(self, entries: Iterable[activity.Entry | activity.Flight]) -> None:
        """Load each runner's reader, and its alerter when notices are given, in the caller's
        thread (the pass's): a loader may print."""
        for value in entries:
            flight = value.flight if isinstance(value, activity.Entry) else value
            for item in flight.items:
                if item.runner is not None and item.runner not in self._readers:
                    self._readers[item.runner] = self._load(item.runner)
                if (
                    self.notices
                    and self._load_alerter is not None
                    and item.runner is not None
                    and item.runner not in self._alerters
                ):
                    self._alerters[item.runner] = self._load_alerter(item.runner)

    def publish(self, published: activity.Published) -> None:
        """Hand the watcher the batches as the pass read them, merged per repo with what it
        has not taken yet, and wake it."""
        self._resolve(published.flights)
        by_repo: dict[str, list[activity.Flight]] = {}
        for flight in published.flights:
            by_repo.setdefault(flight.repo, []).append(flight)
        with self._pub_lock:
            for repo in {*by_repo, *published.read_repos}:
                new = _RepoPub(repo in published.read_repos, tuple(by_repo.get(repo, ())))
                self._pending[repo] = _merged(self._pending.get(repo), new)
        self._wake.set()

    def breakdown(self, ids: Collection[str] | None = None) -> str:
        """The summary's breakdown of the batches *ids* the summary counts (None: those the
        last full pass counted, for a quiet one). With no thread (`--once`, plan mode) this is
        the one look, at the end of the pass; with one, it waits up to `settle` seconds for
        the thread to take what was published."""
        if ids is not None:
            self.counted = frozenset(ids)
        if self._thread is None:
            self.tick()
        else:
            with self._pub_lock:
                self._pub_lock.wait_for(lambda: not self._pending, timeout=self.settle)
        return activity.breakdown(self.record, self.counted, self._now())

    def take_pages_owed(self) -> bool:
        owed, self.pages_owed = self.pages_owed, False
        return owed

    # -- the watcher's side

    def _safe_say(self, kind: str, line: str) -> None:
        """Output never ends the watch (R18): a line that cannot be written is lost."""
        try:
            self._say(kind, line)
        except Exception:  # noqa: BLE001, S110 - nowhere left to say it
            pass

    def warn(self, cause: str) -> None:
        if cause not in self._warned:
            self._warned.add(cause)
            self._safe_say("transient", f"session watch: {cause}")

    def _nap(self, seconds: float) -> None:
        self._wake.wait(seconds)
        self._wake.clear()

    def _read(self, items: Iterable[Item]) -> dict[str, Seen]:
        """One read per runner; a runner that cannot be loaded or fails leaves its items out
        (unread: nothing changes for them) and the others stay."""
        by_runner: dict[str, list[Item]] = {}
        for item in items:
            if item.runner is not None:
                by_runner.setdefault(item.runner, []).append(item)
        out: dict[str, Seen] = {}
        for name, wanted in sorted(by_runner.items()):
            reader = self._readers.get(name)
            if reader is None:
                reader = self._readers[name] = self._load(name)
            if isinstance(reader, str):
                continue  # a runner that cannot say: its sessions stay unknown
            try:
                out.update(reader(wanted))
            except Exception as exc:  # noqa: BLE001 - one runner's failure leaves the others
                self.warn(f"runner `{name}` could not be read: {_one_line(exc)}")
        return out

    def tick(self) -> bool:
        """Read, observe, save, say: whether it did. An exception is one warning per cause,
        and the next tick runs (R18). What it took of the publications is taken away only once
        its observation is saved, and only where no newer one came meanwhile."""
        with self._lock:
            if self._halted:
                return False
            try:
                with self._pub_lock:
                    taken = dict(self._pending)
                published = (
                    activity.Published(
                        flights=tuple(f for p in taken.values() for f in p.flights),
                        read_repos=frozenset(r for r, p in taken.items() if p.read),
                    )
                    if taken
                    else None
                )
                flights = {b: e.flight for b, e in self.record.batches.items()}
                flights.update({f.batch: f for f in published.flights} if published else {})
                reads = self._read(item for f in flights.values() for item in f.items)
                now = self._now()
                record, changes = activity.observe(self.record, published, reads, now)
                settled = self._notice if self._notice and self._notice.done.is_set() else None
                lines: list[str] = []
                if settled is not None:
                    record, lines = self._settle(record, settled, now)
                owed: tuple[activity.Owed, ...] = ()
                if self.notices and (self._notice is None or settled is not None):
                    owed = activity.due(record, now)
                    record = activity.intend(record, owed)  # saved before the send (R14)
                if self._halted:
                    return False
                if self.write:
                    activity.save(self.target, record)
                self.record = record
                if settled is not None:
                    self._notice = None
                with self._pub_lock:
                    for repo, pub in taken.items():
                        if self._pending.get(repo) is pub:
                            del self._pending[repo]
                    self._pub_lock.notify_all()
                self.pages_owed = self.pages_owed or bool(changes) or bool(lines)
                sending = {(o.batch, o.wait.key) for o in owed if o.send}
                opened = (
                    frozenset((c.batch, c.wait.key) for c in changes if c.how == "opened") & sending
                )
                for change in changes:
                    if (change.batch, change.wait.key) not in opened:  # its notice's line
                        self._safe_say("wait", wait_line(change, now))
                for line in lines:
                    self._safe_say("wait", line)
                if owed:
                    self._give(_Notice(owed, record, now, opened))
                return True
            except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
                self.warn(f"{_one_line(exc)}; it looks again in {int(self.interval)}s")
                return False

    # -- the notices (R9-R15)

    def _found_lost(self) -> None:
        """At the start: an intent saved with no outcome is an unsure notice (R14)."""
        try:
            record, found = activity.lost(self.record)
            if not found:
                return
            if self.write:
                activity.save(self.target, record)
            self.record = record
        except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
            self.warn(f"the notices cut at the last stop were not read: {_one_line(exc)}")
            return
        now = self._now()
        for o in found:
            self._safe_say("wait", notice_line(o.batch, _wait_of(record, o), record, now))

    def _give(self, notice: _Notice) -> None:
        """Give *notice*: in a sender thread beside the watcher's, else here and at once."""
        self._notice = notice
        if self._thread is None:
            notice.given = self._deliver(notice)
            notice.done.set()
            self._finish(notice)
            return
        notice.thread = threading.Thread(
            target=self._send, args=(notice,), name="fr-session-notice", daemon=True
        )
        notice.thread.start()

    def _send(self, notice: _Notice) -> None:
        try:
            notice.given = self._deliver(notice)
        except BaseException as exc:  # noqa: BLE001 - the thread's end: unsure, never silent
            unsure = activity.Delivery("uncertain", f"the notice failed ({type(exc).__name__})")
            notice.given = _Given(unsure, frozenset())
        notice.done.set()
        self._wake.set()

    def _alerter(self, owed: Iterable[activity.Owed], record: activity.Record) -> Alert | str:
        """The alerter of the first runner of *owed*'s sessions that has one, else why none."""
        why = "no runner of these sessions can reach an orchestrator"
        for o in owed:
            entry = record.batches.get(o.batch)
            items = entry.flight.items if entry is not None else ()
            runner = next((i.runner for i in items if i.id == o.wait.item), None)
            found = self._alerters.get(runner) if runner is not None else None
            if found is None:
                continue
            if not isinstance(found, str):
                return found
            why = found
        return why

    def _deliver(self, notice: _Notice) -> _Given:
        """Send the message, then run the alert command where it is owed (R14, R15). Reads only
        *notice*, never the record the watcher writes."""
        sends = [o for o in notice.owed if o.send]
        delivery: activity.Delivery | None = None
        scope = self.scope_id or ""
        if sends:
            text = activity.notice_text(scope, sends, notice.record, notice.now)
            alert = self._alerter(sends, notice.record)
            if isinstance(alert, str):
                delivery = activity.Delivery("undelivered", alert)
            else:
                try:
                    delivery = alert(scope, text)
                except Exception as exc:  # noqa: BLE001 - it may have typed: unsure
                    why = f"the notice failed ({type(exc).__name__})"
                    delivery = activity.Delivery("uncertain", why)
        due = [
            o
            for o in notice.owed
            if activity.alert_owed(
                o.wait,
                o.level,
                delivery.outcome if o.send and delivery is not None else o.wait.delivery,
            )
        ]
        failures = []
        if due and self._alert_command is not None:
            level = max((o.level for o in due), key=activity.LEVELS.index)
            text = activity.notice_text(scope, due, notice.record, notice.now)
            try:
                cause = self._alert_command(level, len(due), text)
            except Exception as exc:  # noqa: BLE001 - its failure is one warning (R15)
                cause = _one_line(exc)
            if cause:
                failures.append(cause)
        return _Given(delivery, frozenset((o.batch, o.wait.key) for o in due), tuple(failures))

    def _settle(
        self, record: activity.Record, notice: _Notice, now: datetime
    ) -> tuple[activity.Record, list[str]]:
        """*record* with *notice*'s outcome, and its lines: one per wait sent to, except an
        undelivered one whose level and reason were said already (R14)."""
        given = notice.given or _Given(None, frozenset())
        delivery = given.delivery
        before = {
            (b, w.key): w for b, e in record.batches.items() for w in e.waits
        }  # fmt: skip
        record = activity.given(record, notice.owed, delivery, given.alerted)
        lines = []
        for o in notice.owed:
            old = before.get((o.batch, o.wait.key))
            if not o.send or delivery is None or old is None:
                continue
            said = (old.level, old.delivery, old.why) == (o.level, "undelivered", delivery.reason)
            if delivery.outcome == "undelivered" and said:
                continue
            opened = (o.batch, o.wait.key) in notice.opened
            wait = _wait_of(record, o)
            lines.append(notice_line(o.batch, wait, record, now, opened, delivery.note))
        for cause in given.failures:
            self.warn(f"the alert command failed: {cause}")
        return record, lines

    def _finish(self, notice: _Notice) -> None:
        """Save *notice*'s outcome and say its lines, with the tick's lock held."""
        now = self._now()
        record, lines = self._settle(self.record, notice, now)
        if self._halted:
            return
        if self.write:
            activity.save(self.target, record)
        self.record, self._notice = record, None
        self.pages_owed = self.pages_owed or bool(lines)
        for line in lines:
            self._safe_say("wait", line)

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.tick()
                self._sleep(self.interval)
            except Exception:  # noqa: BLE001 - nothing the watch does ends it (R18)
                self._stopping.wait(self.interval)

    def start(self) -> None:
        """Tick every `interval` seconds in a thread, until `stop`."""
        self._thread = threading.Thread(target=self._run, name="fr-session-watch", daemon=True)
        self._thread.start()

    def stop(self) -> bool:
        """Stop the thread, waiting up to `stop_limit` for a tick in progress; whether it
        stopped. One still busy is reported, and gives and saves nothing more. A second stop
        waits no more and says nothing again."""
        if self._stopped is not None:
            return self._stopped
        self._stopping.set()
        self._wake.set()
        self._stopped = True
        if self._thread is None:
            return True
        deadline = time.monotonic() + self.stop_limit
        self._thread.join(self.stop_limit)
        if self._thread.is_alive():
            return self._abandon("a read still runs")
        notice = self._notice
        if notice is None:
            return True
        if notice.thread is not None:
            notice.thread.join(max(0.0, deadline - time.monotonic()))
        if not notice.done.is_set():
            return self._abandon("a notice is still being sent")
        with self._lock:
            try:
                self._finish(notice)
            except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
                self.warn(f"the last notice's outcome was not saved: {_one_line(exc)}")
        return True

    def _abandon(self, what: str) -> bool:
        """Past the stop limit: report it, and give and save nothing more."""
        self._halted, self._stopped = True, False
        self._safe_say(
            "transient",
            f"session watch: {what} after {int(self.stop_limit)}s; it records nothing more",
        )
        return False


def _one_line(exc: BaseException) -> str:
    return " ".join(str(exc).split()) or type(exc).__name__


def _wait_of(record: activity.Record, owed: activity.Owed) -> activity.Wait:
    """*owed*'s wait as *record* holds it now."""
    entry = record.batches.get(owed.batch)
    waits = entry.waits if entry is not None else ()
    return next((w for w in waits if w.key == owed.wait.key), owed.wait)


def notice_line(
    batch: str,
    wait: activity.Wait,
    record: activity.Record,
    now: datetime,
    opened: bool = False,
    note: str | None = None,
) -> str:
    """The line of a notice to the orchestrator (R14, R15): the wait as its own line says it
    (`wait:` for the first line of a wait that just opened), and how the notice went."""
    entry = record.batches.get(batch)
    head = "wait" if opened else "notice"
    if entry is None:
        return f"{head}: {batch}: {activity.notice_state(wait)}"
    line = f"{head}: {_described(batch, entry, wait, now)}; {activity.notice_state(wait)}"
    if wait.delivery == "undelivered":
        line += "; fr tries again"
    elif wait.delivery == "uncertain":
        line += "; not sent again at this level"
    return line + (f" ({note})" if note else "")


def wait_line(change: activity.Change, now: datetime) -> str:
    """The one line of a wait that opened, came back or ended (R3, R16)."""
    wait, entry = change.wait, change.entry
    if change.how == "ended":
        lasted = activity.age(wait.start, wait.ended_at or now, not wait.exact)
        what = f"{change.batch} ({', '.join(entry.flight.issues)})"
        return f"wait ended: {what}: {wait.reason}, {wait.ended}, after {lasted}"
    head = "wait" if change.how == "opened" else "wait again"
    return f"{head}: {_described(change.batch, entry, wait, now)}"


def _described(batch: str, entry: activity.Entry, wait: activity.Wait, now: datetime) -> str:
    """A wait as its lines name it: the batch, its issues, the fact with its age, the tab and
    the command that reaches the session."""
    session = entry.sessions.get(wait.item)
    seen = session.seen if session is not None else None
    fact = activity.fact_line(activity.wait_fact(entry, wait, now), now)
    return f"{batch} ({', '.join(entry.flight.issues)}) {fact}; {activity.locator(seen)}"


# ------------------------------------------------------------------ the pass's calls


def publish_pass(
    driver: DriverState,
    snap: Snapshot,
    plan: Pass,
    facts: Facts,
    carried: Iterable[str],
    counted: Collection[str],
    *,
    after_dispatch: bool = False,
) -> None:
    """Publish the batches of this pass to the driver's watch, after its snapshot and,
    *after_dispatch*, from the batches as now recorded; *counted* are the ids its summary
    counts (`counted_ids`). A repo this pass did not read live (carried, unread, refused) is
    not read for the watch either: its batches keep their forge side and new ones are added.
    Never fails the pass (R18): a failure is one warning per cause, and the watcher works
    from what it had."""
    watch = driver.watch
    if watch is None:
        return
    try:
        if after_dispatch:
            batches = load_judgements(driver.target / "judgements.yaml").batches
            snap = dispatched(snap, batches, facts)

        def step_of(repo: str, batch: Batch) -> str | None:
            try:
                return read_step(driver.view_of_repo(repo), batch)
            except Exception:  # noqa: BLE001 - an unread view is an unknown step
                return None

        unread = {*driver._unread, *carried, *facts.release_refusals()}
        watch.publish(
            project(snap, plan, facts, prefix=driver.workspace_prefix, counted=counted,
                    unread=unread, step_of=step_of, now=driver.ports.now())
        )  # fmt: skip
    except Exception as exc:  # noqa: BLE001 - the watch is a view of the pass
        cause = _one_line(exc)
        driver._report_once(
            f"session-watch\0{cause}", f"the batches in flight were not handed on: {cause}"
        )


def summary_breakdown(driver: DriverState, ids: Collection[str] | None) -> str:
    """The breakdown the pass's summary line carries of the batches *ids* it counts (None on a
    quiet pass: those the last full pass counted), "" with no watch."""
    return driver.watch.breakdown(ids) if driver.watch is not None else ""
