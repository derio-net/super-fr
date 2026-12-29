"""`fr.triage.session_watch`: the watcher that keeps `activity.json` while a driver runs, and
what a pass publishes to it (spec 2026-12-batch-operator-wait-alerts R3, R4, R16, R18, R19).

The clock, the sleep and the runner loader are the watcher's arguments: every test passes
fakes, and no runner, forge or clone is reached.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.triage import activity as act
from fr.triage.batch_drive import Pass, Snapshot, Summary
from fr.triage.batch_drive_types import LivePr
from fr.triage.model import Batch, CursorPosition
from fr.triage.session_watch import (
    SessionWatch,
    project,
    session_items,
    wait_line,
)
from fr.triage.wave_queue import QueuePlan, QueueView

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
REPO = "o/r"
AT = "2026-12-29T09:00:00Z"


def _batch(bid: str = "a", *events: dict[str, Any]) -> Batch:
    return Batch.model_validate(
        {
            "id": bid,
            "title": bid,
            "ids": ["r#1"],
            "wave": 3,
            "events": [
                {
                    "kind": "dispatch",
                    "at": AT,
                    "runner": "hc",
                    "handle": "t1",
                    "branch": f"feat/{bid}",
                },
                *events,
            ],
        }
    )


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class Runner:
    """A reader per runner name: its answers, the items it was asked, and a failure."""

    def __init__(self, answers: dict[str, act.Seen] | None = None) -> None:
        self.answers = answers or {}
        self.asked: list[list[str]] = []
        self.fail: Exception | None = None

    def __call__(self, items: Iterable[act.Item]) -> Mapping[str, act.Seen]:
        wanted = [i.id for i in items]
        self.asked.append(wanted)
        if self.fail is not None:
            raise self.fail
        return {k: v for k, v in self.answers.items() if k in wanted}


class Said(list[tuple[str, str]]):
    def __call__(self, kind: str, line: str) -> None:
        self.append((kind, line))

    def kinds(self, kind: str) -> list[str]:
        return [line for k, line in self if k == kind]


def _watch(
    tmp_path: Path, runners: dict[str, Runner | str], **kw: Any
) -> tuple[SessionWatch, Clock, Said]:
    clock, said = Clock(), Said()
    loads: dict[str, int] = {}

    def load(name: str) -> Any:
        loads[name] = loads.get(name, 0) + 1
        return runners.get(name, f"no runner {name}")

    watch = SessionWatch(tmp_path, clock, clock.sleep, load, said, **kw)
    watch.loads = loads  # type: ignore[attr-defined]
    return watch, clock, said


def _flight(bid: str = "a", runner: str = "hc", **forge: Any) -> act.Flight:
    return act.Flight(
        batch=bid,
        repo=REPO,
        issues=(f"{REPO}#1",),
        forge=act.Forge(read_at=T0, **forge),
        items=(act.Item(id=f"{REPO}/run/batch-{bid}", runner=runner, repo=REPO),),
    )


def _asks(at: datetime = T0) -> act.Seen:
    return act.Seen(
        status="blocked", reason="question", changed_at=at, handle="t1",
        where="drive-wave-3 / batch-a", reach="hc attach t1",
    )  # fmt: skip


ITEM_A = f"{REPO}/run/batch-a"


# ------------------------------------------------------------------ the sessions of a batch


def test_session_items_are_its_session_its_fresh_conflicts_and_a_runner_closeout() -> None:
    batch = _batch(
        "a",
        {"kind": "conflict", "at": AT, "head": "h1", "paths": ["x"], "delivered": "session"},
        {"kind": "conflict", "at": AT, "head": "h2", "paths": ["x"], "delivered": "fresh"},
        {"kind": "closeout", "at": AT, "runner": "hc", "handle": "t5"},
        {"kind": "archive_conflict", "at": AT, "head": "h3", "pr": 9, "delivered": "fresh"},
    )
    items = session_items(REPO, batch, "drive")
    assert [(i.id, i.role, i.runner) for i in items] == [
        (f"{REPO}/run/batch-a", "batch", "hc"),
        (f"{REPO}/run/closeout-a", "closeout", "hc"),
        (f"{REPO}/run/conflict-a-1", "conflict", "hc"),
        (f"{REPO}/run/archive-conflict-a-1", "archive-conflict", "hc"),
    ]
    assert {i.group for i in items} == {"drive-wave-3"}


def test_a_closeout_by_hand_has_no_session() -> None:
    batch = _batch("a", {"kind": "closeout", "at": AT, "runner": "hand", "handle": "-"})
    assert [i.role for i in session_items(REPO, batch, "drive")] == ["batch"]


# ------------------------------------------------------------------ what a pass publishes


def _snap(*batches: Batch, stages: dict[str, str], **kw: Any) -> Snapshot:
    return Snapshot(
        batches=batches,
        stages=stages,  # type: ignore[arg-type]
        queue=(),
        live=kw.pop("live", {}),
        repos={b.id: kw.pop("repo", REPO) for b in batches},
        now=T0,
        **kw,
    )


def _plan(**kw: Any) -> Pass:
    return Pass(actions=(), summary=Summary(0, 0, 0, 0), **kw)


FACTS: Any = SimpleNamespace(config_for=lambda repo: SimpleNamespace(idle_session_minutes=60))


def _project(snap: Snapshot, plan: Pass | None = None, **kw: Any) -> act.Published:
    kw.setdefault("unread", ())
    kw.setdefault("step_of", lambda repo, b: None)
    return project(snap, plan or _plan(), FACTS, prefix="drive", now=T0, **kw)


def test_project_publishes_the_batches_in_flight_with_their_forge_side() -> None:
    a, b, c = _batch("a"), _batch("b"), _batch("c")
    delivered = CursorPosition(run="r", step="deliver", kind="deliver-done")
    view = QueueView(repo=REPO, base="main", entries=(("b", "in train abc slot 1"),))
    snap = _snap(
        a, b, c,
        stages={"a": "dispatched", "b": "pr-open", "c": "merged"},
        live={"b": LivePr(number=7, state="OPEN", draft=False, head="h7", checks="green")},
        cursors={"b": ("h7", delivered, "read")},
        selected=frozenset({"a"}),
    )  # fmt: skip
    plan = _plan(awaiting=frozenset({"b"}), queues=(QueuePlan(REPO, (), view=view),))
    published = _project(snap, plan, step_of=lambda repo, batch: "implement-phase")
    by_id = {f.batch: f for f in published.flights}
    assert set(by_id) == {"a", "b"}  # c landed: not in flight
    assert (by_id["a"].forge.step, by_id["a"].counted) == ("implement-phase", True)
    b_forge = by_id["b"].forge
    assert (b_forge.head, b_forge.queue, b_forge.delivered, b_forge.awaiting_approval) == (
        "h7",
        "in train",
        True,
        True,
    )
    assert by_id["b"].counted is False  # outside this drive's selection
    assert by_id["a"].items[0].owes_from == datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    assert published.read_repos == {REPO}


def test_a_repo_the_pass_did_not_read_publishes_nothing_and_is_not_read() -> None:
    snap = _snap(_batch("a"), stages={"a": "dispatched"})
    published = _project(snap, unread={REPO})
    assert (published.flights, published.read_repos) == ((), frozenset())


def test_ci_running_is_a_pending_verdict_at_the_head_read() -> None:
    pr = LivePr(number=7, state="OPEN", draft=False, head="h7", checks="pending")
    (flight,) = _project(_snap(_batch("a"), stages={"a": "pr-open"}, live={"a": pr})).flights
    assert (flight.forge.ci_running, flight.forge.awaiting_approval) == (True, False)


# ------------------------------------------------------------------ tick


def test_tick_reads_every_item_of_every_flight_once_per_runner(tmp_path: Path) -> None:
    hc, cloud = Runner({ITEM_A: _asks()}), Runner()
    watch, _, said = _watch(tmp_path, {"hc": hc, "cloud": cloud})
    watch.publish(act.Published((_flight("a"), _flight("b", runner="cloud")), frozenset({REPO})))
    assert watch.tick()
    assert hc.asked == [[ITEM_A]] and cloud.asked == [[f"{REPO}/run/batch-b"]]
    assert act.open_waits(watch.record.batches["a"])
    (line,) = said.kinds("wait")
    assert line == (
        f'wait: a ({REPO}#1) waits for your answer (question, 0m); tab "drive-wave-3 / batch-a"; '
        "reach it: hc attach t1"
    )
    assert act.load(tmp_path)[0] == watch.record  # saved


def test_one_runners_failure_leaves_the_others_and_is_one_warning_per_cause(
    tmp_path: Path,
) -> None:
    broken, fine = Runner(), Runner({ITEM_A: _asks()})
    broken.fail = RuntimeError("hc ls broke")
    watch, clock, said = _watch(tmp_path, {"hc": fine, "cloud": broken})
    watch.publish(act.Published((_flight("a"), _flight("b", runner="cloud")), frozenset({REPO})))
    for _ in range(3):
        assert watch.tick()
        clock.sleep(15)
    assert said.kinds("transient") == [
        "session watch: runner `cloud` could not be read: hc ls broke"
    ]
    assert act.open_waits(watch.record.batches["a"])
    assert watch.record.batches["b"].sessions[f"{REPO}/run/batch-b"].failing_since == T0


def test_an_exception_in_tick_is_one_warning_and_the_next_tick_runs(tmp_path: Path) -> None:
    blocked = tmp_path / "state"
    blocked.write_text("a file where the state directory should be")
    watch, _, said = _watch(blocked, {"hc": Runner({ITEM_A: _asks()})})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert not watch.tick() and not watch.tick()
    assert len(said.kinds("transient")) == 2  # the unreadable record, then one save failure
    blocked.unlink()
    blocked.mkdir()
    assert watch.tick()


def test_the_watch_works_from_the_saved_record_before_the_first_pass(tmp_path: Path) -> None:
    first, _, _ = _watch(tmp_path, {"hc": Runner({ITEM_A: _asks()})})
    first.publish(act.Published((_flight(),), frozenset({REPO})))
    first.tick()
    hc = Runner({ITEM_A: act.Seen(status="working", changed_at=T0 + timedelta(minutes=1))})
    again, clock, said = _watch(tmp_path, {"hc": hc})  # a restart: nothing published yet
    clock.sleep(120)
    assert again.tick()
    assert hc.asked == [[ITEM_A]]
    assert said.kinds("wait") == [f"wait ended: a ({REPO}#1): question, working, after 2m"]
    assert again.loads == {"hc": 1}  # type: ignore[attr-defined]  # loaded once, at the start


def test_without_write_nothing_is_saved(tmp_path: Path) -> None:
    watch, _, _ = _watch(tmp_path, {"hc": Runner({ITEM_A: _asks()})}, write=False)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert watch.breakdown(1) == "1 wait for your answer, longest 0m"  # one look, no thread
    assert not (tmp_path / act.ACTIVITY_FILE).exists()


def test_a_wait_that_opens_or_ends_is_one_line_and_owes_the_pages(tmp_path: Path) -> None:
    hc = Runner({ITEM_A: _asks()})
    watch, clock, said = _watch(tmp_path, {"hc": hc})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    clock.sleep(15)
    watch.tick()  # the same wait: nothing new
    assert len(said.kinds("wait")) == 1 and watch.take_pages_owed()
    assert not watch.take_pages_owed()
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=clock.now)
    watch.tick()
    assert len(said.kinds("wait")) == 2 and watch.take_pages_owed()


def test_wait_line_of_a_wait_that_came_back() -> None:
    entry = act.Entry(flight=_flight())
    wait = act.Wait(
        item=ITEM_A, handle="t1", reason="permission", changed_at=None, start=T0, exact=False,
        confirmed_at=T0,
    )  # fmt: skip
    line = wait_line(act.Change("a", "reopened", wait, entry), T0 + timedelta(minutes=3))
    assert line.startswith(f"wait: a ({REPO}#1) waits again for your answer (permission, ≥3m)")


# ------------------------------------------------------------------ the thread


def test_the_thread_ticks_until_it_is_stopped(tmp_path: Path) -> None:
    ticked = threading.Event()
    hc = Runner({ITEM_A: _asks()})
    watch, _, _ = _watch(tmp_path, {"hc": hc}, interval=0.01)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    real = watch.tick

    def tick() -> bool:
        done = real()
        if len(hc.asked) >= 3:
            ticked.set()
        return done

    watch.tick = tick  # type: ignore[method-assign]
    watch._sleep = lambda s: watch._stopping.wait(s)
    watch.start()
    assert ticked.wait(5)
    assert watch.stop()
    asked = len(hc.asked)
    assert not watch._thread or not watch._thread.is_alive()
    assert len(hc.asked) == asked


def test_a_read_that_hangs_past_the_stop_limit_records_nothing_more(tmp_path: Path) -> None:
    entered, release = threading.Event(), threading.Event()

    def hangs(items: Iterable[act.Item]) -> Mapping[str, act.Seen]:
        entered.set()
        release.wait(5)
        return {ITEM_A: _asks()}

    watch, _, said = _watch(tmp_path, {"hc": hangs}, stop_limit=0.05)  # type: ignore[dict-item]
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)
    assert watch.stop() is False
    assert "a read still runs after 0s" in said.kinds("transient")[-1]
    release.set()
    watch._thread.join(5)  # type: ignore[union-attr]
    assert not (tmp_path / act.ACTIVITY_FILE).exists()  # it gave and saved nothing more
    assert said.kinds("wait") == []


@pytest.mark.parametrize("stopped_twice", [False, True])
def test_stop_without_a_thread_is_a_no_op(tmp_path: Path, stopped_twice: bool) -> None:
    watch, _, _ = _watch(tmp_path, {})
    assert watch.stop()
    if stopped_twice:
        assert watch.stop()
