"""The watcher that keeps `activity.json` while a driver runs (spec
2026-12-batch-operator-wait-alerts R3, R4, R16, R18, R19).

`SessionWatch.tick()` reads the sessions of every batch in flight, runs `activity.observe`,
saves, and says each wait that opened or ended on its own line. A looping `--yes` driver runs it
in a thread every 15 seconds, inside `drive.lock`; `--once --yes` and plan mode tick once, at
the end of the pass (`breakdown`), and plan mode saves nothing.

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
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from fr.artifacts.paths import REPO
from fr.triage import activity
from fr.triage.activity import Item, Seen
from fr.triage.batch import (
    batch_item_id,
    batch_repo,
    batch_workflow,
    derive_batch_stage,
    last_dispatch,
)
from fr.triage.batch_drive import (
    IN_FLIGHT,
    Pass,
    Snapshot,
    closeout_event,
    event_item_id,
    idle_session,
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
_FAR = datetime.max.replace(tzinfo=UTC) - timedelta(days=2)

Say = Callable[[str, str], None]
"""`say(kind, line)`: `wait` for a wait that opened or ended, `transient` for a warning."""
LoadReader = Callable[[str], "activity.Reader | str"]
"""A runner's reader by its name, or why it has none."""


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
    """The batches in flight of *snap*, with their forge side as this pass read it. A repo in
    *unread* (not read, or carried by a paced pass) publishes nothing, so the watcher keeps its
    batches as they were. The run's step comes from the cursor at the PR's head when the pass
    read one, else from *step_of* (the batch's branch)."""
    skipped = set(unread)
    read = frozenset(r for r in snap.repos.values() if r not in skipped)
    states = {
        key: state_kind(state)
        for q in plan.queues
        if q.view is not None
        for key, state in q.view.entries
    }
    flights = []
    for b in snap.batches:
        repo, stage = snap.repos.get(b.id), snap.stages.get(b.id)
        if repo is None or repo not in read or stage not in IN_FLIGHT:
            continue
        pr = snap.live.get(b.id)
        position = snap.cursors.get(b.id, ("", None, None))[1]
        delivered = position is not None and position.kind == "deliver-done"
        step = position.step if position is not None else step_of(repo, b)
        threshold = facts.config_for(repo).idle_session_minutes
        owes = partial(_owes_from, b, repo, stage, snap.archives.get(repo, ()), threshold)
        forge = activity.Forge(
            read_at=now,
            head=pr.head if pr is not None else None,
            ci_running=pr is not None and pr.checks == "pending",
            queue=states.get(b.id),
            awaiting_approval=delivered
            and pr is not None
            and pr.checks == "green"
            and b.id in plan.awaiting,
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
                counted=snap.selected is None or b.id in snap.selected,
            )
        )
    return activity.Published(flights=tuple(flights), read_repos=read)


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
) -> tuple[activity.Record, list[str]]:
    """The record as a page shows it (R8, R19): `activity.json` observed in memory with the
    page's own session reads, never saved. A batch in flight the record lacks (no driver kept
    it) is read with its sessions alone; with no session read here the record's facts stand,
    each with when it was last seen, and a page note says how old they are."""
    record, note = activity.load(target)
    notes = [note] if note is not None else []
    flights = []
    for b in judgements.batches:
        repo = batch_repo(b, facts)
        if repo is None or derive_batch_stage(b, facts) not in IN_FLIGHT:
            continue
        kept = record.batches.get(b.id)
        flights.append(
            kept.flight
            if kept is not None
            else activity.Flight(
                batch=b.id,
                repo=repo,
                issues=_issues(repo, b),
                forge=activity.Forge(read_at=now),
                items=session_items(repo, b, prefix),
            )
        )
    read = frozenset(facts.repos) - {s.repo for s in facts.skipped}
    seen, _ = activity.observe(record, activity.Published(tuple(flights), read), observed, now)
    if not observed and record.observed_at is not None:
        notes.append(
            "no session could be read here: what the sessions do is the driver's record of "
            f"{activity.age(record.observed_at, now)} ago"
        )
    return seen, notes


# ------------------------------------------------------------------ the watcher


class SessionWatch:
    """The owner of `activity.json` while a driver runs. *write* False (plan mode, R19)
    observes in memory and saves nothing."""

    def __init__(
        self,
        target: Path,
        now: Callable[[], datetime],
        sleep: Callable[[float], None] | None,
        load_runner: LoadReader,
        say: Say,
        *,
        write: bool = True,
        interval: float = INTERVAL_S,
        stop_limit: float = STOP_LIMIT_S,
    ) -> None:
        self.target, self._now, self._load, self._say = target, now, load_runner, say
        self.write, self.interval, self.stop_limit = write, interval, stop_limit
        self._stopping = threading.Event()
        self._sleep = sleep if sleep is not None else self._stopping.wait
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._halted = False  # a thread still busy past its stop: it gives and saves nothing
        self._published: activity.Published | None = None
        self._readers: dict[str, activity.Reader | str] = {}
        self._warned: set[str] = set()
        self.pages_owed = False  # a wait opened or ended since the pages were written
        self.record, note = activity.load(target)
        if note is not None:
            self._say("transient", note)
        self._resolve(self.record.batches.values())

    # -- the pass's side

    def _resolve(self, entries: Iterable[activity.Entry | activity.Flight]) -> None:
        """Load each runner's reader in the caller's thread (the pass's): a loader may print."""
        for value in entries:
            flight = value.flight if isinstance(value, activity.Entry) else value
            for item in flight.items:
                if item.runner is not None and item.runner not in self._readers:
                    self._readers[item.runner] = self._load(item.runner)

    def publish(self, published: activity.Published) -> None:
        """Hand the watcher the batches in flight as the pass read them."""
        self._resolve(published.flights)
        self._published = published

    def breakdown(self, in_flight: int) -> str:
        """The summary's breakdown of *in_flight* batches. With no thread (`--once`, plan
        mode) this is the one look, at the end of the pass."""
        if self._thread is None:
            self.tick()
        return activity.breakdown(self.record, in_flight, self._now())

    def take_pages_owed(self) -> bool:
        owed, self.pages_owed = self.pages_owed, False
        return owed

    # -- the watcher's side

    def _warn(self, cause: str) -> None:
        if cause not in self._warned:
            self._warned.add(cause)
            self._say("transient", f"session watch: {cause}")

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
                self._warn(f"runner `{name}` could not be read: {_one_line(exc)}")
        return out

    def tick(self) -> bool:
        """Read, observe, save, say: whether it did. An exception is one warning per cause,
        and the next tick runs (R18)."""
        with self._lock:
            if self._halted:
                return False
            try:
                published, self._published = self._published, None
                flights = (
                    published.flights
                    if published is not None
                    else [e.flight for e in self.record.batches.values()]
                )
                reads = self._read(item for f in flights for item in f.items)
                now = self._now()
                record, changes = activity.observe(self.record, published, reads, now)
                if self._halted:
                    return False
                if self.write:
                    activity.save(self.target, record)
                self.record = record
                for change in changes:
                    self._say("wait", wait_line(change, now))
                self.pages_owed = self.pages_owed or bool(changes)
                return True
            except Exception as exc:  # noqa: BLE001 - the watch never ends the driver
                self._warn(f"{_one_line(exc)}; it looks again in {int(self.interval)}s")
                return False

    def _run(self) -> None:
        while not self._stopping.is_set():
            self.tick()
            self._sleep(self.interval)

    def start(self) -> None:
        """Tick every `interval` seconds in a thread, until `stop`."""
        self._thread = threading.Thread(target=self._run, name="fr-session-watch", daemon=True)
        self._thread.start()

    def stop(self) -> bool:
        """Stop the thread, waiting up to `stop_limit` for a tick in progress; whether it
        stopped. One still busy is reported, and gives and saves nothing more."""
        self._stopping.set()
        if self._thread is None:
            return True
        self._thread.join(self.stop_limit)
        if self._thread.is_alive():
            self._halted = True
            self._say(
                "transient",
                f"session watch: a read still runs after {int(self.stop_limit)}s; "
                "it records nothing more",
            )
            return False
        return True


def _one_line(exc: BaseException) -> str:
    return " ".join(str(exc).split()) or type(exc).__name__


def wait_line(change: activity.Change, now: datetime) -> str:
    """The one line of a wait that opened, came back or ended (R3, R16)."""
    wait, entry = change.wait, change.entry
    what = f"{change.batch} ({', '.join(entry.flight.issues)})"
    if change.how == "ended":
        lasted = activity.age(wait.start, wait.ended_at or now, not wait.exact)
        return f"wait ended: {what}: {wait.reason}, {wait.ended}, after {lasted}"
    session = entry.sessions.get(wait.item)
    seen = session.seen if session is not None else None
    verb = "waits" if change.how == "opened" else "waits again"
    age = activity.age(wait.start, now, not wait.exact)
    return f"wait: {what} {verb} for your answer ({wait.reason}, {age}); " + activity.locator(seen)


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
    """Publish the batches in flight of this pass to the driver's watch, after its snapshot
    and, *after_dispatch*, from the batches as now recorded. Never fails the pass (R18): a
    failure is one warning per cause, and the watcher works from what it had."""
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


def summary_breakdown(driver: DriverState, in_flight: int) -> str:
    """The breakdown the pass's summary line carries, "" with no watch."""
    return driver.watch.breakdown(in_flight) if driver.watch is not None else ""
