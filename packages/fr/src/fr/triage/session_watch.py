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
through the `RunnerAccess` its loader gives.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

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
    drive_pass,
    event_item_id,
    is_finished,
    owed_since,
    wave_group,
)
from fr.triage.cursor import cursor_position, fold_positions
from fr.triage.drift import branch_cursors
from fr.triage.handback_rules import fresh_sessions
from fr.triage.model import load_judgements
from fr.triage.wave_queue import state_kind
from fr.yamlio import StrictLoader

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView
    from fr.triage.batch import BatchStage
    from fr.triage.model import Batch, Facts, Judgements
    from fr.triage.page_notes import Note
    from fr.triage.wave_driver_ports import DriverState

INTERVAL_S = 15.0
STOP_LIMIT_S = 65.0  # one hc call may take 60 seconds
SETTLE_S = 5.0  # how long a summary waits for the thread to take what the pass published

Say = Callable[[str, str], None]
"""`say(kind, line)`: `wait` for a wait that opened or ended and for a notice, `transient` for
a warning."""
Alert = Callable[[str, str], activity.Delivery]
"""`alert(scope_id, text)`: a runner's notice to the scope's orchestrator."""


@dataclass(frozen=True)
class RunnerAccess:
    """What the watch asks of one runner: *read* its sessions, and *alert* the scope's
    orchestrator; each what does it, or why the runner has none. *failed*: it could not be
    loaded, which a later pass tries again; a runner that by design cannot is no failure."""

    read: activity.Reader | str
    alert: Alert | str
    failed: bool = False


LoadRunner = Callable[[str], RunnerAccess]
"""A runner's access by its name."""
AlertRun = Callable[[activity.Level, int, str], "str | None"]
"""`run(level, count, text)`: the scope's `alert` command; the cause of its failure."""
AlertCommand = Callable[[], "AlertRun | None"]
"""The scope's `alert` command as its settings say now, read for each notice; None without
one."""


# ------------------------------------------------------------------ what a pass publishes


def _owes_from(
    batch: Batch, stage: BatchStage, archives: Any, threshold: int, closeout: bool
) -> datetime | None:
    """When an idle session of *batch* starts to owe work, by `idle_session`'s own rule: its
    threshold after `owed_since`; None when the session owes none."""
    since = owed_since(batch, closeout=closeout, stage=stage, archives=archives)
    return None if since is None else since + timedelta(minutes=threshold)


def session_items(
    repo: str,
    batch: Batch,
    prefix: str,
    owes_from: Callable[[bool], datetime | None] = lambda closeout: None,
) -> tuple[Item, ...]:
    """Every session of *batch*: its own (its latest dispatch's runner), its fresh conflict
    and archive-conflict sessions, and a close-out a runner started (a `hand` one has none):
    the sessions `session_tabs.pass_items` shows, on the same runners, so a fresh session
    whose event names no runner (an archive conflict after a `hand` close-out) is on the
    dispatch's.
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
    dispatch = last_dispatch(batch)
    if dispatch is not None:
        out.append(item(batch_item_id(repo, batch.id), "batch", dispatch.runner, owes_from(False)))
    event = closeout_event(batch)
    if event is not None and event.runner != "hand":
        closeout = event_item_id(repo, batch.id, event)
        out.append(item(closeout, "closeout", event.runner, owes_from(True)))
    for item_id, recorded in fresh_sessions(repo, batch):
        runner = recorded or (dispatch.runner if dispatch is not None else None)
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
    None when it cannot be told: a step is a hint, never a reason to fail. Another run's file
    that cannot be parsed hides nothing (`branch_cursors`)."""
    dispatch = last_dispatch(batch)
    if view is None or dispatch is None:
        return None
    branch = dispatch.branch
    try:
        commit = f"origin/{branch}" if view.placement == REPO else None
        found = [
            position
            for _, text in sorted(branch_cursors(view, branch, commit).items())
            if (position := cursor_position(yaml.load(text, Loader=StrictLoader), branch))
        ]
    except Exception:  # noqa: BLE001 - an unread step is an unknown step
        return None
    folded = fold_positions(found)
    return folded.step if folded is not None else None


_AFTER_LANDING: frozenset[activity.Role] = frozenset({"closeout", "archive-conflict"})


def project(
    snap: Snapshot,
    plan: Pass,
    facts: Facts,
    *,
    prefix: str,
    unread: Iterable[str],
    step_of: Callable[[str, Batch], str | None],
    now: datetime,
) -> activity.Published:
    """The batches of *snap* the watch keeps, with their forge side as this pass read it: those
    in flight (counted as the summary counts them, `Pass.in_flight`), and a landed batch whose
    close-out or archive conflict a runner's session works on (never counted). The repos read
    are the scope's repos less *unread* (carried or not read live by this pass) and those
    collect skipped; a batch of a skipped repo is not published at all: its facts are not read.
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
        archives = snap.archives.get(repo, ())
        threshold = facts.config_for(repo).idle_session_minutes
        if stage not in IN_FLIGHT:
            if stage not in LANDED or is_finished(b, stage, archives):
                continue
            owes = partial(_owes_from, b, stage, archives, threshold)
            sessions = session_items(repo, b, prefix, owes)
            items = tuple(i for i in sessions if i.role in _AFTER_LANDING)
            if items:  # a fresh conflict session ends with the landing
                flights.append(
                    activity.Flight(batch=b.id, repo=repo, issues=_issues(repo, b),
                                    forge=activity.Forge(read_at=now), items=items, counted=False)
                )  # fmt: skip
            continue
        pr = snap.live.get(b.id)
        position = snap.cursors.get(b.id, ("", None, None))[1]
        delivered = position is not None and position.kind == "deliver-done"
        step = position.step if position is not None else step_of(repo, b)
        owes = partial(_owes_from, b, stage, archives, threshold)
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
                counted=b.id in plan.in_flight,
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
    as_of: datetime | None = None,
    **reads: Any,
) -> tuple[activity.Published, frozenset[str]]:
    """The batches the watch keeps as `facts.json` and `judgements.yaml` alone say, through the
    board's offline snapshot (`views.drive_snapshot`, *reads* its inputs) and the counted ids.
    *read* False publishes them as additions only: nothing the record holds is removed. *as_of* is
    the snapshot's "now"; None, the facts' own collect time, which must then be readable."""
    from fr.triage.views import drive_snapshot

    snap = drive_snapshot(facts, judgements, now=as_of, **reads)
    if named:
        snap = replace(snap, selected=frozenset(n.lower() for n in named))
    plan = drive_pass(snap)
    published = project(
        snap, plan, facts, prefix=prefix,
        unread=() if read else facts.repos, step_of=lambda repo, batch: None, now=now,
    )  # fmt: skip
    planned = {a.batch for a in plan.actions if a.kind == "dispatch"}  # none starts here
    return published, plan.in_flight - planned


def seed(watch: SessionWatch, target: Path, *, prefix: str, named: Collection[str] | None) -> None:
    """At a driver's start with no record (a first run, or a record that started over), the
    batches as the state on disk says, handed to *watch* in the caller's thread (the pass's):
    so quiet passes, which publish nothing, watch them too. A scope nobody collected yet has
    nothing to seed; a state that cannot be read seeds nothing, with one warning."""
    from fr.triage.model import load_facts

    if watch.record.observed_at is not None or not (target / "facts.json").exists():
        return
    try:
        facts = load_facts(target / "facts.json")
        judgements = load_judgements(target / "judgements.yaml")
        published, ids = offline_flights(
            facts, judgements, prefix=prefix, now=watch.now(), named=named, read=False
        )
    except Exception as exc:  # noqa: BLE001 - the watch starts empty and the passes fill it
        watch.warn("seed", f"the batches on disk were not read at the start: {_one_line(exc)}")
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
    missed: bool,
    **reads: Any,
) -> tuple[activity.Record, list[Note | str]]:
    """The record as a page shows it (R8, R19): `activity.json` observed in memory with the
    page's own facts (`offline_flights`, *reads* the page's inputs to the board's snapshot)
    and its own session reads, never saved. A batch the record lacks has no known ages. When
    the page *missed* a session the driver still looks at, a line of information says how old
    the driver's record is (`page_notes.fallback_note`, super-fr#2383 R11): its facts stand,
    each with when it was last seen. A page reads no run's step, so the forge side of a batch
    on record keeps the time of the driver's read: a step is as old here as in `drive
    status`."""
    from fr.triage.page_notes import fallback_note
    from fr.triage.views import page_now

    record, note = activity.load(target)
    notes: list[Note | str] = [note] if note is not None else []
    published, _ = offline_flights(
        facts, judgements, prefix=prefix, now=now, as_of=page_now(facts, now), **reads
    )
    read_at = {b: e.flight.forge.read_at for b, e in record.batches.items()}
    flights = tuple(
        f.model_copy(
            update={"forge": f.forge.model_copy(update={"read_at": read_at.get(f.batch, now)})}
        )
        for f in published.flights
    )
    published = replace(published, flights=flights)
    seen, _ = activity.observe(record, published, observed, now, unknown_ages=True)
    if missed and record.read_at is not None:
        notes.append(fallback_note(activity.age(record.read_at, now)))
    return seen, notes


# ------------------------------------------------------------------ the watcher


@dataclass(frozen=True)
class _RepoPub:
    """What the passes handed over for one repo and no saved observation has taken yet."""

    read: bool
    flights: tuple[activity.Flight, ...]


WaitKey = tuple[str, tuple[str, str | None, str, datetime | None, datetime]]
"""A wait in the record: its batch and `Wait.key`."""


@dataclass
class _Job:
    """A notice being sent (`send`) or the alert command being run (`alert`), beside the
    watcher: what is owed, the record and time its text is written from, the opened waits
    whose line is the send's line (said earlier when such a wait ends first), and its outcome
    once known: the delivery, or whether the command ran and the cause of its failure."""

    kind: Literal["send", "alert"]
    owed: tuple[activity.Owed, ...]
    record: activity.Record
    now: datetime
    opened: set[WaitKey] = field(default_factory=set)
    run: AlertRun | None = None
    done: threading.Event = field(default_factory=threading.Event)
    delivery: activity.Delivery | None = None
    ran: bool = False
    failure: str | None = None
    thread: threading.Thread | None = None


@dataclass
class _Step:
    """The next state of the record and what follows once it is saved (`_commit`): the lines to
    say with their kinds, whether it holds the running job's outcome (*settled*), whether a
    wait opened or ended in it (*moved*), the job whose intent it holds (*start*), to be given
    then, and the waits whose opening one of the lines says (*opened*)."""

    record: activity.Record
    lines: list[tuple[str, str]] = field(default_factory=list)
    settled: bool = False
    moved: bool = False
    start: _Job | None = None
    opened: set[WaitKey] = field(default_factory=set)


def _merged(old: _RepoPub | None, new: _RepoPub) -> _RepoPub:
    """*new* over *old*: a read replaces it; a flight of a repo not read is added, or gives
    the flight already handed over its new sessions."""
    if old is None or new.read:
        return new
    flights = {f.batch: f for f in old.flights}
    for f in new.flights:
        kept = flights.get(f.batch)
        flights[f.batch] = f if kept is None else activity.carried(kept, f)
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
        load_runner: LoadRunner,
        say: Say,
        *,
        write: bool = True,
        interval: float | None = None,
        stop_limit: float = STOP_LIMIT_S,
        settle: float | None = None,
        scope_id: str | None = None,
        alert_command: AlertCommand | None = None,
    ) -> None:
        self.target, self._now, self._load, self._say = target, now, load_runner, say
        self.write, self.stop_limit = write, stop_limit
        self.scope_id, self._alert_command = scope_id, alert_command
        self.notices = write and scope_id is not None  # plan mode and pages give none (R19)
        self._job: _Job | None = None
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
        self._runners: dict[str, RunnerAccess] = {}
        self._warned: dict[str, set[str]] = {}  # operation -> the causes said since it worked
        self.record, note = activity.load(target)
        # a wait or its notice changed since the pages were written; what the last driver
        # still owed them is not on record, so a start with batches owes them too
        self.pages_owed = bool(self.record.batches)
        if note is not None:
            self._safe_say("transient", note)
        self.counted = activity.counted(self.record)  # the ids the last summary counted
        self._resolve(e.flight for e in self.record.batches.values())
        if self.notices:
            self._found_lost()

    def now(self) -> datetime:
        return self._now()

    # -- the pass's side

    def _resolve(self, flights: Iterable[activity.Flight]) -> None:
        """Load each runner of *flights* once, and again each one that could not be loaded, in
        the caller's thread (the pass's): a loader may print. Every flight the watcher sees
        came through here."""
        names = {i.runner for f in flights for i in f.items if i.runner is not None}
        failed = {name for name, access in self._runners.items() if access.failed}
        for name in sorted((names - self._runners.keys()) | failed):
            access = self._runners[name] = self._load(name)
            if access.failed:
                self.warn(f"load {name}", f"{access.read}; a later pass loads it again")
            else:
                self._worked(f"load {name}")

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

    def warn(self, what: str, cause: str) -> None:
        """Say why the operation *what* failed, once per cause until it works (`_worked`). A
        cause never holds what differs at each try, a temporary file's name or a count."""
        said = self._warned.setdefault(what, set())
        if cause not in said:
            said.add(cause)
            self._safe_say("transient", f"session watch: {cause}")

    def _worked(self, what: str) -> None:
        self._warned.pop(what, None)

    def _nap(self, seconds: float) -> None:
        self._wake.wait(seconds)
        self._wake.clear()

    def _read(self, items: Iterable[Item]) -> dict[str, Seen]:
        """One read per runner; a runner that cannot be loaded or fails, and a session it could
        not read, leave their items out (unread: nothing changes for them) and the others stay."""
        by_runner: dict[str, list[Item]] = {}
        for item in items:
            if item.runner is not None:
                by_runner.setdefault(item.runner, []).append(item)
        out: dict[str, Seen] = {}
        for name, wanted in sorted(by_runner.items()):
            reader = self._runners[name].read
            if isinstance(reader, str):
                continue  # a runner that cannot say: its sessions stay unknown
            try:
                got = reader(wanted)
            except Exception as exc:  # noqa: BLE001 - one runner's failure leaves the others
                self.warn(f"read {name}", f"runner `{name}` could not be read: {_one_line(exc)}")
                continue
            self._worked(f"read {name}")
            for item_id, seen in got.items():
                if isinstance(seen, str):
                    cause = f"runner `{name}` could not read {item_id}: {seen}"
                    self.warn(f"read {item_id}", cause)
                else:
                    self._worked(f"read {item_id}")
                    out[item_id] = seen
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
                step = self._observe_and_plan(taken)
                if not self._commit(step):
                    return False
                self._taken(taken)
                if step.start is not None:
                    self._give(step.start)
                self._worked("look")
                return True
            except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
                self.warn("look", f"{_one_line(exc)}; it looks again in {int(self.interval)}s")
                return False

    def _observe_and_plan(self, taken: Mapping[str, _RepoPub]) -> _Step:
        """The record after the publications *taken* and one read of every session, with the
        finished job's outcome and the next job's intent in it, and the lines in the order
        they happened."""
        published = None
        if taken:
            published = activity.Published(
                flights=tuple(f for p in taken.values() for f in p.flights),
                read_repos=frozenset(r for r, p in taken.items() if p.read),
            )
        flights = {b: e.flight for b, e in self.record.batches.items()}
        flights.update({f.batch: f for f in published.flights} if published else {})
        reads = self._read(item for f in flights.values() for item in f.items)
        now = self._now()
        record, changes = activity.observe(self.record, published, reads, now)
        job = self._job
        lines: list[tuple[str, str]] = []
        early: set[WaitKey] = set()  # said open and ended by a line of `_opened_first`
        settled = job is not None and job.done.is_set()
        if job is not None and settled:
            record, lines = self._settle(record, job, now)
        elif job is not None:
            lines, early = self._opened_first(job, changes, now)
        start: _Job | None = None
        if self.notices and (job is None or settled) and not self._stopping.is_set():
            record, start = self._next_job(record, now)
        if start is not None and start.kind == "send":
            opened = {(c.batch, c.wait.key) for c in changes if c.how == "opened"}
            start.opened = opened & {(o.batch, o.wait.key) for o in start.owed}
        elsewhere = early | (start.opened if start is not None else set())  # or its notice's line
        lines += [
            ("wait", wait_line(c, now)) for c in changes if (c.batch, c.wait.key) not in elsewhere
        ]
        moved = bool(changes)
        return _Step(record, lines, settled=settled, moved=moved, start=start, opened=early)

    def _commit(self, step: _Step) -> bool:
        """The one way a look or a finished job moves the record on (`_found_lost` settles the
        loaded one before either): save it, then take the finished job away, owe the pages and
        say the lines. Whether it did; past a stop that gave up it does nothing."""
        if self._halted or not self._save(step.record):
            return False
        if step.settled:
            self._job = None
        elif self._job is not None:
            self._job.opened -= step.opened
        self.pages_owed = self.pages_owed or step.moved or bool(step.lines)
        for kind, line in step.lines:
            self._safe_say(kind, line)
        return True

    def _taken(self, taken: Mapping[str, _RepoPub]) -> None:
        """Take away the publications the saved record holds, unless a newer one came."""
        with self._pub_lock:
            for repo, pub in taken.items():
                if self._pending.get(repo) is pub:
                    del self._pending[repo]
            self._pub_lock.notify_all()

    # -- the notices (R9-R15)

    def _found_lost(self) -> None:
        """At the start: a notice's intent saved with no outcome is an unsure notice (R14); an
        alert command's is not run again (R15). Each is said once. Unlike `_commit`, the record
        goes on from there even when it cannot be saved now: the next tick saves it. The pages
        are owed already, since this record holds batches."""
        record, sent, alerts = activity.lost(self.record)
        if not sent and not alerts:
            return
        self.record = record
        self._save(record)
        now = self._now()
        for o in sent:
            self._safe_say("wait", notice_line(o.batch, _wait_of(record, o), record, now))
        for o in alerts:
            self._safe_say(
                "wait",
                f"notice: {o.batch}: the alert command for its {o.level} notice was cut at the "
                "last stop; it is not run again",
            )

    def _alert_run(self) -> AlertRun | None:
        """The scope's `alert` command as its settings say now (R15); a broken setting is one
        warning per cause, and no command."""
        if self._alert_command is None:
            return None
        try:
            run = self._alert_command()
        except Exception as exc:  # noqa: BLE001 - its failure is one warning (R15)
            self.warn("alert setting", f"the alert command was not read: {_one_line(exc)}")
            return None
        self._worked("alert setting")
        return run

    def _next_job(
        self, record: activity.Record, now: datetime
    ) -> tuple[activity.Record, _Job | None]:
        """The notice owed now, with its intent in *record* (R14): every message due in one
        send; else, with none to send, the alert command owed (R15), when the scope has one.
        A notice that did not arrive is due again `interval` after its last try."""
        owed = activity.due(record, now, timedelta(seconds=self.interval))
        sends = tuple(o for o in owed if o.send)
        if sends:
            record = activity.intend(record, sends)
            return record, _Job("send", sends, record, now)
        alerts = tuple(o for o in owed if not o.send)
        run = self._alert_run() if alerts else None
        if run is None:
            return record, None
        record = activity.alerting(record, alerts, "intent")
        return record, _Job("alert", alerts, record, now, run=run)

    def _opened_first(
        self, job: _Job, changes: Iterable[activity.Change], now: datetime
    ) -> tuple[list[tuple[str, str]], set[WaitKey]]:
        """The opening line of a wait whose notice is still being sent, said now with its end
        because this tick ends it: a wait is never said to end before it was said to open."""
        lines: list[tuple[str, str]] = []
        early: set[WaitKey] = set()
        for change in changes:
            key = (change.batch, change.wait.key)
            if change.how == "ended" and key in job.opened:
                early.add(key)
                opened = replace(change, how="opened", wait=_wait_of(job.record, _owed(job, key)))
                lines += [("wait", wait_line(opened, now)), ("wait", wait_line(change, now))]
        return lines, early

    def _give(self, job: _Job) -> None:
        """Run *job* in a thread beside the watcher's, else here and at once. A thread that
        cannot start gives nothing: the notice is undelivered, the command did not run."""
        self._job = job
        if self._thread is None:
            self._execute(job)
            if self._finish(job) and job.kind == "send":  # `--once`: its alert command too
                record, start = self._next_job(self.record, self._now())
                if start is not None and start.kind == "alert" and self._save(record):
                    self._give(start)
            return
        job.thread = threading.Thread(
            target=self._execute, args=(job,), name="fr-session-notice", daemon=True
        )
        try:
            job.thread.start()
        except RuntimeError as exc:
            job.thread = None
            why = f"its thread did not start ({_one_line(exc)})"
            if job.kind == "send":
                job.delivery = activity.Delivery("undelivered", f"the notice was not sent: {why}")
            else:
                job.failure = why
            job.done.set()
            self._finish(job)

    def _save(self, record: activity.Record) -> bool:
        """Save *record* and go on from it; whether it was saved. A failure is one warning per
        cause, and the watch goes on from the record it had."""
        if self.write:
            try:
                activity.save(self.target, record)
            except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
                why = (exc.strerror if isinstance(exc, OSError) else None) or _one_line(exc)
                self.warn(
                    "save",
                    f"{activity.ACTIVITY_FILE} could not be saved ({why}): no wait is said and "
                    "no notice goes out until it is",
                )
                return False
            self._worked("save")
        self.record = record
        return True

    def _execute(self, job: _Job) -> None:
        """Send the message, or run the alert command; never raises, and wakes the watcher."""
        try:
            if job.kind == "send":
                job.delivery = self._deliver(job)
            else:
                job.failure = self._alert(job)
                job.ran = True
        except Exception as exc:  # noqa: BLE001 - it may have typed or run: never again
            if job.kind == "send":
                why = f"the notice failed ({type(exc).__name__})"
                job.delivery = activity.Delivery("uncertain", why)
            else:
                job.failure, job.ran = type(exc).__name__, True
        except BaseException:
            if self._thread is None or threading.current_thread() is not job.thread:
                raise  # a kill in the driver's own thread: the intent stays (R14)
            job.delivery = activity.Delivery("uncertain", "the notice's thread ended")
        job.done.set()
        self._wake.set()

    def _alerter(self, owed: Iterable[activity.Owed], record: activity.Record) -> Alert | str:
        """The alerter of the first runner of *owed*'s sessions that has one, else why none."""
        why = "no runner of these sessions can reach an orchestrator"
        for o in owed:
            entry = record.batches.get(o.batch)
            items = entry.flight.items if entry is not None else ()
            runner = next((i.runner for i in items if i.id == o.wait.item), None)
            if runner is None:
                continue
            found = self._runners[runner].alert
            if not isinstance(found, str):
                return found
            why = found
        return why

    def _deliver(self, job: _Job) -> activity.Delivery:
        """The message to the orchestrator (R14). Reads only *job*, never the record the
        watcher writes."""
        scope = self.scope_id or ""
        text = activity.notice_text(scope, job.owed, job.record, job.now)
        alert = self._alerter(job.owed, job.record)
        if isinstance(alert, str):
            return activity.Delivery("undelivered", alert)
        return alert(scope, text)

    def _alert(self, job: _Job) -> str | None:
        """The alert command for *job*'s waits (R15): the highest level among them."""
        assert job.run is not None
        level = max((o.level for o in job.owed), key=activity.LEVELS.index)
        text = activity.notice_text(self.scope_id or "", job.owed, job.record, job.now)
        return job.run(level, len(job.owed), text)

    def _settle(
        self, record: activity.Record, job: _Job, now: datetime
    ) -> tuple[activity.Record, list[tuple[str, str]]]:
        """*record* with *job*'s outcome, and its lines: one per wait sent to, except an
        undelivered one whose level and reason were said already (R14). An alert command that
        ran and failed is one warning that names each wait and level it ran for (R15); one
        that did not start is owed again, and one warning per cause."""
        if job.kind == "alert":
            state: Literal["ran", "dropped"] = "ran" if job.ran else "dropped"
            record = activity.alerting(record, job.owed, state, job.failure)
            if not job.ran:
                self.warn("alert start", f"the alert command did not run: {job.failure}")
                return record, []
            self._worked("alert start")
            if job.failure is None:
                return record, []
            waits = ", ".join(f"{o.batch} ({o.level})" for o in job.owed)
            failed = f"session watch: the alert command failed for {waits}: {job.failure}"
            return record, [("transient", failed)]
        delivery = job.delivery or activity.Delivery("uncertain", "the notice gave no outcome")
        before = {(b, w.key): w for b, e in record.batches.items() for w in e.waits}
        record = activity.given(record, job.owed, delivery, now)
        gone = activity.given(job.record, job.owed, delivery, now)  # a batch that left
        lines: list[tuple[str, str]] = []
        for o in job.owed:
            key = (o.batch, o.wait.key)
            old = before.get(key)
            said = old is not None and (old.level, old.delivery, old.why) == (
                o.level, "undelivered", delivery.reason,
            )  # fmt: skip
            if delivery.outcome == "undelivered" and said:
                continue
            left = o.batch not in record.batches  # its batch left the record: its wait ended
            shown = gone if left else record
            wait = _wait_of(shown, o)
            opened = key in job.opened
            line = notice_line(o.batch, wait, shown, now, opened, delivery.note, left)
            lines.append(("wait", line))
        return record, lines

    def _finish(self, job: _Job) -> bool:
        """Commit *job*'s outcome with no new look, with the tick's lock held."""
        record, lines = self._settle(self.record, job, self._now())
        return self._commit(_Step(record, lines, settled=True))

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.tick()
                self._sleep(self.interval)
            except Exception:  # noqa: BLE001 - nothing the watch does ends it (R18)
                self._stopping.wait(self.interval)

    def start(self) -> None:
        """Tick every `interval` seconds in a thread, until `stop`. When it cannot start the
        driver runs on, and each pass's summary looks once (`breakdown`), as with `--once`."""
        self._thread = threading.Thread(target=self._run, name="fr-session-watch", daemon=True)
        try:
            self._thread.start()
        except RuntimeError as exc:
            self._thread = None
            why = f"its thread did not start ({_one_line(exc)})"
            self.warn("thread", f"{why}: it looks once per pass")

    def stop(self) -> bool:
        """Stop the thread, waiting up to `stop_limit` for a tick in progress; whether it
        stopped. One still busy is reported, and gives and saves nothing more. With a thread or
        without, an outcome known and not saved yet is saved now, or said to be lost. A second
        stop waits no more and says nothing again."""
        if self._stopped is not None:
            return self._stopped
        self._stopping.set()
        self._wake.set()
        self._stopped = True
        deadline = time.monotonic() + self.stop_limit
        if self._thread is not None:
            self._thread.join(self.stop_limit)
            if self._thread.is_alive():
                return self._abandon("a read still runs")
        job = self._job
        if job is None or (self._thread is None and not job.done.is_set()):
            return True  # with no thread, a job not done was killed in this one: its intent stays
        if job.thread is not None:
            job.thread.join(max(0.0, deadline - time.monotonic()))
        if not job.done.is_set():
            what = "a notice is still being sent" if job.kind == "send" else "the alert runs"
            return self._abandon(what)
        with self._lock:
            if not self._finish(job):
                last = "alert command" if job.kind == "alert" else "notice"
                self.warn("stop", f"the outcome of the last {last} was not saved: the next start "
                          "calls it unsure")  # fmt: skip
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


def _owed(job: _Job, key: WaitKey) -> activity.Owed:
    return next(o for o in job.owed if (o.batch, o.wait.key) == key)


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
    left: bool = False,
) -> str:
    """The line of a notice to the orchestrator (R14, R15): the wait as its own line says it
    (`wait:` for the first line of a wait that just opened), and how the notice went. A wait
    that ended, or whose batch *left* the record, is said to have ended and is not tried
    again."""
    entry = record.batches.get(batch)
    ended = left or wait.ended is not None
    head = "wait" if opened else "notice"
    if ended and not opened:
        head = "notice for a wait that ended"
    if entry is None:
        return f"{head}: {batch}: {activity.notice_state(wait)}"
    line = f"{head}: {activity.describe_wait(batch, entry, wait, now)}"
    line += f"; {activity.notice_state(wait)}"
    if wait.delivery == "undelivered" and not ended:
        line += "; fr tries again"
    elif wait.delivery == "uncertain":
        line += "; not sent again at this level"
    return line + (f" ({note})" if note else "")


def wait_line(change: activity.Change, now: datetime) -> str:
    """The one line of a wait that opened, came back or ended (R3, R16)."""
    wait, entry = change.wait, change.entry
    if change.how == "ended":
        lasted = activity.age(wait.start, wait.ended_at or now, not wait.exact)
        what = activity.named(change.batch, entry)
        return f"wait ended: {what}: {wait.reason}, {wait.ended}, after {lasted}"
    head = "wait" if change.how == "opened" else "wait again"
    return f"{head}: {activity.describe_wait(change.batch, entry, wait, now)}"


# ------------------------------------------------------------------ the pass's calls


def publish_pass(
    driver: DriverState,
    snap: Snapshot,
    plan: Pass,
    facts: Facts,
    carried: Iterable[str],
    *,
    after_dispatch: bool = False,
) -> None:
    """Publish the batches of this pass to the driver's watch, after its snapshot and,
    *after_dispatch*, from the batches as now recorded. A repo this pass did not read live
    (carried, unread, refused) is not read for the watch either: its batches keep their forge
    side and new ones are added.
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
            project(snap, plan, facts, prefix=driver.workspace_prefix, unread=unread,
                    step_of=step_of, now=driver.ports.now())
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
