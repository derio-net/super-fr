"""`fr.triage.session_watch`: the watcher that keeps `activity.json` while a driver runs, and
what a pass publishes to it (spec 2026-12-batch-operator-wait-alerts R3, R4, R16, R18, R19).

The clock, the sleep and the runner loader are the watcher's arguments: every test passes
fakes, and no runner, forge or clone is reached.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.triage import activity as act
from fr.triage.batch_drive import Pass, Snapshot, Summary, drive_pass
from fr.triage.batch_drive_types import LivePr
from fr.triage.model import Batch, CursorPosition
from fr.triage.session_watch import (
    RunnerAccess,
    SessionWatch,
    project,
    read_step,
    seed,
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


def _access(read: Any, alert: Any = "no orchestrator here") -> Any:
    """A runner loader that gives every runner *read* and *alert*."""
    return lambda name: RunnerAccess(read, alert)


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
        return RunnerAccess(runners.get(name, f"no runner {name}"), "no orchestrator here")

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


@pytest.mark.parametrize("closeout", ["cloud", "hand"])
def test_the_watch_reads_the_sessions_the_driver_shows_on_the_same_runners(closeout: str) -> None:
    """A session shown in a tab and not watched could ask with no notice. After a close-out by
    hand, a fresh archive-conflict session's events name no runner."""
    from fr.triage.session_tabs import batch_sessions

    batch = _batch(
        "a",
        {"kind": "conflict", "at": AT, "head": "h2", "paths": ["x"], "delivered": "fresh"},
        {"kind": "closeout", "at": AT, "runner": closeout, "handle": "t5"},
        {"kind": "archive_conflict", "at": AT, "head": "h3", "pr": 9, "delivered": "fresh"},
    )
    watched = [(i.id, i.runner) for i in session_items(REPO, batch, "drive")]
    assert watched == [(r.item, r.runner or "hc") for r in batch_sessions(REPO, batch)]
    assert (f"{REPO}/run/archive-conflict-a-1", "hc" if closeout == "hand" else "cloud") in watched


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


def _facts(*repos: str, skipped: tuple[str, ...] = ()) -> Any:
    return SimpleNamespace(
        config_for=lambda repo: SimpleNamespace(idle_session_minutes=60),
        repos=list(repos or (REPO,)),
        skipped=[SimpleNamespace(repo=r) for r in skipped],
    )


FACTS: Any = _facts()


def _project(
    snap: Snapshot, plan: Pass | None = None, facts: Any = FACTS, **kw: Any
) -> act.Published:
    kw.setdefault("unread", ())
    kw.setdefault("step_of", lambda repo, b: None)
    plan = replace(plan or _plan(), in_flight=drive_pass(snap).in_flight)
    return project(snap, plan, facts, prefix="drive", now=T0, **kw)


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


def test_an_approved_pr_a_gate_holds_does_not_wait_for_your_approval() -> None:
    """p1-r11: `plan.awaiting` holds approved, gated PRs too; only an unapproved one waits."""
    from fr.triage.approval import Approved, Unlabelled

    delivered = CursorPosition(run="r", step="deliver", kind="deliver-done")
    pr = LivePr(number=7, state="OPEN", draft=False, head="h7", checks="green")
    view = QueueView(repo=REPO, base="main", entries=(("a", "gated: gate:ops-pre"),))
    plan = _plan(awaiting=frozenset({"a"}), queues=(QueuePlan(REPO, (), view=view),))
    for verdict, waits in ((Approved(approved_head="h7"), False), (Unlabelled(), True)):
        snap = _snap(
            _batch("a"), stages={"a": "pr-open"}, live={"a": pr},
            cursors={"a": ("h7", delivered, "read")}, approvals={"a": verdict},
        )  # fmt: skip
        (flight,) = _project(snap, plan).flights
        assert flight.forge.awaiting_approval is waits


def test_a_repo_the_pass_did_not_read_publishes_its_batches_as_additions_only() -> None:
    """p1-r1: a carried repo is not read, so nothing leaves the record; its batches (one just
    dispatched there) are still handed over."""
    snap = _snap(_batch("a"), stages={"a": "dispatched"})
    published = _project(snap, unread={REPO})
    assert ([f.batch for f in published.flights], published.read_repos) == (["a"], frozenset())


def test_the_repos_read_are_the_scopes_less_the_skipped_ones() -> None:
    """p1-r14: a repo read with no batch left is read (its old batch leaves the record);
    p1-r15: a repo collect skipped is neither read nor published, its facts being unread."""
    a, b = _batch("a"), _batch("b")
    snap = _snap(a, b, stages={"a": "dispatched", "b": "dispatched"}, selected=frozenset({"a"}))
    snap = replace(snap, repos={"a": REPO, "b": "o/skipped"})
    facts = _facts(REPO, "o/empty", "o/skipped", skipped=("o/skipped",))
    published = _project(snap, facts=facts)
    assert published.read_repos == {REPO, "o/empty"}
    assert [f.batch for f in published.flights] == ["a"]


def test_a_landed_batch_with_a_runner_closeout_is_watched_and_never_counted() -> None:
    """p1-r7: the close-out's and archive conflict's sessions outlive the batch's flight."""
    closing = _batch(
        "a",
        {"kind": "closeout", "at": AT, "runner": "hc", "handle": "t5"},
        {"kind": "archive_conflict", "at": AT, "head": "h3", "pr": 9, "delivered": "fresh"},
    )
    by_hand = _batch("b", {"kind": "closeout", "at": AT, "runner": "hand", "handle": "-"})
    archived = _batch("c", {"kind": "closeout", "at": AT, "runner": "hc", "handle": "t6",
                            "archived": 12})  # fmt: skip
    snap = _snap(closing, by_hand, archived, stages=dict.fromkeys("abc", "merged"))
    (flight,) = _project(snap).flights
    assert (flight.batch, flight.counted) == ("a", False)
    assert [i.role for i in flight.items] == ["closeout", "archive-conflict"]
    assert drive_pass(snap).in_flight == frozenset()


def test_an_idle_closeout_session_owes_its_archive_pr_a_threshold_after_it_started() -> None:
    """l-tests-r14: so a close-out that stops without its archive PR shows as stalled."""
    closing = _batch("a", {"kind": "closeout", "at": AT, "runner": "hc", "handle": "t5"})
    snap = _snap(closing, stages={"a": "merged"})
    (flight,) = _project(snap).flights
    assert [i.owes_from for i in flight.items] == [datetime(2026, 12, 29, 10, 0, tzinfo=UTC)]
    archive = LivePr(number=9, state="OPEN", draft=False, head="h9", trusted=True,
                     head_ref="chore/closeout-feat-a")  # fmt: skip
    (flight,) = _project(replace(snap, archives={REPO: (archive,)})).flights
    assert [i.owes_from for i in flight.items] == [None]


def test_a_landed_batch_with_only_a_fresh_conflict_session_is_not_watched() -> None:
    """p1-r17: a fresh conflict session ends with the batch's landing; such a batch is no
    longer published, so its waits end as no longer in flight."""
    conflicted = _batch(
        "a", {"kind": "conflict", "at": AT, "head": "h1", "paths": ["x"], "delivered": "fresh"}
    )
    assert _project(_snap(conflicted, stages={"a": "merged"})).flights == ()


def test_the_pass_names_the_batches_its_summary_counts() -> None:
    """p1-r6: the selection's batches in flight outside a refused repo, and planned dispatches."""
    a, b, c = _batch("a"), _batch("b"), _batch("c").model_copy(update={"events": []})
    snap = _snap(
        a, b, c, stages={"a": "dispatched", "b": "pr-open", "c": "proposed"},
        selected=frozenset({"a", "c"}),
    )  # fmt: skip
    plan = drive_pass(snap)
    assert plan.in_flight == {"a", "c"}
    assert len(plan.in_flight) == plan.summary.in_flight


def test_read_step_finds_the_runs_cursor_step_by_the_batchs_branch() -> None:
    cursor = (
        "run: r1\nbranch: feat/a\ncursor: review-impl\nsteps:\n  review-impl: {state: running}\n"
    )
    other = "run: r2\nbranch: feat/other\ncursor: deliver\nsteps: {}\n"

    class View:
        def __init__(self, files: dict[str, str] | Exception, placement: str = "repo") -> None:
            self.got, self.placement = files, placement
            self.asked: list[tuple[str, str | None]] = []

        def files(self, kind: str, *, branch: str, commit: str | None = None) -> dict[str, str]:
            self.asked.append((branch, commit))
            if isinstance(self.got, Exception):
                raise self.got
            return self.got

    view = View({"r1.yaml": cursor, "r2.yaml": other})
    assert read_step(view, _batch("a")) == "review-impl"  # type: ignore[arg-type]
    assert view.asked == [("feat/a", "origin/feat/a")]
    for placement in ("quiet", "stealth"):  # l-tests-r12: on the placement branch, no commit
        view = View({"r1.yaml": cursor}, placement)
        assert read_step(view, _batch("a")) == "review-impl"  # type: ignore[arg-type]
        assert view.asked == [("feat/a", None)]
    # l-simplicity-r15: another run's broken file hides no step
    view = View({"r0.yaml": "a: [", "r1.yaml": cursor})
    assert read_step(view, _batch("a")) == "review-impl"  # type: ignore[arg-type]
    assert read_step(View({"r2.yaml": other}), _batch("a")) is None  # type: ignore[arg-type]
    assert read_step(View(OSError("no clone")), _batch("a")) is None  # type: ignore[arg-type]
    assert read_step(None, _batch("a")) is None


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
        f'wait: a ({REPO}#1) waits for your answer (question) 0m; tab "drive-wave-3 / batch-a"; '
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


def test_a_failed_save_keeps_the_publication_for_the_next_tick(tmp_path: Path) -> None:
    """p1-r5: a publication is taken away only once an observation holding it was saved."""
    state = tmp_path / "state"
    state.write_text("a file where the state directory should be")
    watch, _, _ = _watch(state, {"hc": Runner({ITEM_A: _asks()})})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert not watch.tick()
    state.unlink()
    assert watch.tick()
    assert act.open_waits(watch.record.batches["a"])


def test_two_publications_before_a_tick_are_merged_per_repo(tmp_path: Path) -> None:
    """p1-r5: one repo's publication does not overwrite another's, and a carried repo's adds
    to a read one."""
    other = "o/other"
    flight_b = _flight("b").model_copy(update={"repo": other})
    watch, _, _ = _watch(tmp_path, {"hc": Runner()})
    watch.publish(act.Published((_flight("a"),), frozenset({REPO})))
    watch.publish(act.Published((flight_b,), frozenset({other})))
    watch.publish(act.Published((_flight("c"),), frozenset()))  # a dispatch, the repo carried
    assert watch.tick()
    assert set(watch.record.batches) == {"a", "b", "c"}


def test_a_batch_handed_over_again_unread_keeps_its_forge_and_takes_its_sessions(
    tmp_path: Path,
) -> None:
    """l-tests-r17: a session started before the next tick, its repo carried, is watched."""
    conflict = act.Item(id=f"{REPO}/run/conflict-a-1", role="conflict", runner="hc", repo=REPO)
    first = _flight("a", head="h1", ci_running=True)
    again = _flight("a")
    again = again.model_copy(update={"items": (*again.items, conflict), "counted": False})
    hc = Runner()
    watch, _, _ = _watch(tmp_path, {"hc": hc})
    watch.publish(act.Published((first,), frozenset({REPO})))
    watch.publish(act.Published((again,), frozenset()))
    assert watch.tick()
    assert hc.asked == [[ITEM_A, conflict.id]]
    flight = watch.record.batches["a"].flight
    assert (flight.forge.head, flight.forge.ci_running, flight.counted) == ("h1", True, False)
    assert flight.items == again.items
    watch.publish(act.Published((_flight("a"),), frozenset()))  # and over the record
    assert watch.tick()
    flight = watch.record.batches["a"].flight
    assert (flight.forge.head, flight.counted, len(flight.items)) == ("h1", True, 1)


def test_an_exception_in_tick_is_one_warning_and_the_next_tick_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, broken = act.observe, [True]

    def observe(*args: Any, **kw: Any) -> Any:
        if broken[0]:
            raise RuntimeError("odd state")
        return real(*args, **kw)

    monkeypatch.setattr(act, "observe", observe)
    watch, _, said = _watch(tmp_path, {"hc": Runner({ITEM_A: _asks()})})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert not watch.tick() and not watch.tick()
    assert said.kinds("transient") == ["session watch: odd state; it looks again in 15s"]
    broken[0] = False
    assert watch.tick() and act.open_waits(watch.record.batches["a"])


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
    assert watch.breakdown({"a"}) == "1 wait for your answer, longest 0m"  # one look, no thread
    assert not (tmp_path / act.ACTIVITY_FILE).exists()


def test_an_output_that_fails_ends_neither_the_tick_nor_the_pages_owed(tmp_path: Path) -> None:
    """p1-r10: a wait line or a warning that cannot be written is lost, nothing more."""
    clock = Clock()

    def say(kind: str, line: str) -> None:
        raise OSError("no space left on device")

    watch = SessionWatch(tmp_path, clock, clock.sleep, _access(Runner({ITEM_A: _asks()})), say)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert watch.tick()
    assert watch.take_pages_owed()
    assert act.load(tmp_path)[0].batches["a"].waits


def test_a_scope_nobody_collected_seeds_nothing_and_a_broken_state_warns(tmp_path: Path) -> None:
    watch, _, said = _watch(tmp_path, {})
    seed(watch, tmp_path, prefix="", named=None)
    assert list(said) == []
    (tmp_path / "facts.json").write_text("{", encoding="utf-8")
    seed(watch, tmp_path, prefix="", named=None)
    assert ["not read at the start" in line for _, line in said] == [True]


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


def test_a_restart_with_batches_on_record_owes_the_pages(tmp_path: Path) -> None:
    """l-errors-r15: what the last driver owed the pages died with it."""
    hc = Runner({ITEM_A: _asks()})
    fresh, _, _ = _watch(tmp_path, {"hc": hc})
    assert not fresh.take_pages_owed(), "nothing on record, nothing to show"
    fresh.publish(act.Published((_flight(),), frozenset({REPO})))
    fresh.tick()
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=T0)
    fresh.tick()  # the wait ended, and the driver restarts before its next pass
    again, _, _ = _watch(tmp_path, {"hc": hc})
    again.tick()
    assert again.take_pages_owed()
    again.tick()
    assert not again.take_pages_owed()


def test_wait_line_of_a_wait_that_came_back() -> None:
    entry = act.Entry(flight=_flight())
    wait = act.Wait(
        item=ITEM_A, handle="t1", reason="permission", changed_at=None, start=T0, exact=False,
        confirmed_at=T0,
    )  # fmt: skip
    line = wait_line(act.Change("a", "reopened", wait, entry), T0 + timedelta(minutes=3))
    assert line.startswith(f"wait again: a ({REPO}#1) waits for your answer (permission) ≥3m")


# ------------------------------------------------------------------ the thread


def test_the_thread_ticks_until_it_is_stopped_and_not_after(tmp_path: Path) -> None:
    hc = Runner({ITEM_A: _asks()})
    clock = Clock()
    watch = SessionWatch(tmp_path, clock, None, _access(hc), Said(), interval=0.01)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert _until(lambda: len(hc.asked) >= 3)
    assert watch.stop()
    asked = len(hc.asked)
    threading.Event().wait(0.1)  # ten intervals: a live thread would have read again
    assert len(hc.asked) == asked


def test_the_thread_takes_publications_and_the_summary_waits_for_it(tmp_path: Path) -> None:
    """p1-r5 with the real thread: a publication made while a read hangs is merged, not lost;
    the summary's breakdown waits for the thread to take it."""
    entered, release = threading.Event(), threading.Event()
    seen: dict[str, act.Seen] = {}

    def reader(items: Iterable[act.Item]) -> Mapping[str, act.Seen]:
        entered.set()
        release.wait(5)
        return {i.id: seen[i.id] for i in items if i.id in seen}

    other = "o/other"
    flight_b = _flight("b").model_copy(update={"repo": other})
    seen[ITEM_A] = _asks()
    seen[f"{REPO}/run/batch-b"] = act.Seen(status="working", changed_at=T0, handle="t2")
    clock = Clock()
    watch = SessionWatch(tmp_path, clock, None, _access(reader), Said(), interval=60)
    watch.publish(act.Published((_flight("a"),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)  # the first tick hangs in its read
    watch.publish(act.Published((flight_b,), frozenset({other})))
    release.set()
    assert watch.breakdown({"a", "b"}) == "1 working, 1 wait for your answer, longest 0m"
    assert watch.stop()


def _until(done: Any, timeout: float = 5.0) -> bool:
    event = threading.Event()
    for _ in range(int(timeout / 0.01)):
        if done():
            return True
        event.wait(0.01)
    return bool(done())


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
    warned = len(said)
    assert watch.stop() is False  # p1-r9: a second stop waits no more and says nothing again
    assert len(said) == warned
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


# ------------------------------------------------------------------ what a failure says


def _warnings(said: Said) -> list[str]:
    return [line.removeprefix("session watch: ") for line in said.kinds("transient")]


def _ticks(watch: SessionWatch, clock: Clock, n: int) -> None:
    for _ in range(n):
        watch.tick()
        clock.sleep(15)


def test_a_read_that_fails_is_said_again_once_it_worked_in_between(tmp_path: Path) -> None:
    """l-errors-r5."""
    hc = Runner({ITEM_A: _asks()})
    watch, clock, said = _watch(tmp_path, {"hc": hc})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for fail in (RuntimeError("hc is not on PATH"), None, RuntimeError("hc is not on PATH")):
        hc.fail = fail
        _ticks(watch, clock, 3)
    assert _warnings(said) == ["runner `hc` could not be read: hc is not on PATH"] * 2


def test_a_session_left_unread_is_named_with_its_cause_and_the_others_stay(tmp_path: Path) -> None:
    """l-errors-r2: the watch says which session its runner could not read, and why, once."""
    from fr.commands.triage_kanban_cmd import runner_access
    from fr_dispatch.protocols import SessionObservation

    item_b = f"{REPO}/run/batch-b"
    broken = [True]

    class Observer:
        def observe_sessions(self, items: Any) -> dict[str, SessionObservation | str]:
            seen = {i.id: SessionObservation(status="working", changed_at=T0) for i in items}
            return {**seen, item_b: "no answer in time"} if broken[0] else {**seen}

    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, lambda name: runner_access(name, lambda n: Observer()), said
    )
    watch.publish(act.Published((_flight("a"), _flight("b")), frozenset({REPO})))
    for state in (True, False, True):
        broken[0] = state
        _ticks(watch, clock, 2)
    assert _warnings(said) == [f"runner `hc` could not read {item_b}: no answer in time"] * 2
    assert watch.record.batches["a"].sessions[ITEM_A].failing_since is None
    assert watch.record.batches["b"].sessions[item_b].failing_since is not None


def test_a_runner_that_cannot_be_loaded_is_said_and_loaded_again_by_a_later_pass(
    tmp_path: Path,
) -> None:
    """l-errors-r3: a failed load is no runner that by design cannot say."""
    from fr.commands.triage_kanban_cmd import runner_access
    from fr_dispatch.protocols import SessionObservation

    class Observer:
        def observe_sessions(self, items: Any) -> dict[str, SessionObservation]:
            return {i.id: SessionObservation(status="working", changed_at=T0) for i in items}

    loads: list[int] = []

    def load(name: str) -> Any:
        loads.append(threading.get_ident())
        if len(loads) < 3:
            raise ImportError("fr_herdr broken")
        return Observer()

    clock, said = Clock(), Said()
    watch = SessionWatch(tmp_path, clock, clock.sleep, lambda n: runner_access(n, load), said)
    published = act.Published((_flight(),), frozenset({REPO}))
    watch.publish(published)
    _ticks(watch, clock, 3)
    assert len(loads) == 1, "a tick never loads a runner"
    watch.publish(published)
    (line,) = _warnings(said)
    assert "runner `hc` could not be loaded (ImportError: fr_herdr broken)" in line
    watch.publish(act.Published((), frozenset()))  # a pass that says nothing of that runner
    _ticks(watch, clock, 1)
    assert watch.breakdown({"a"}) == "1 working"
    watch.publish(published)
    assert len(loads) == 3, "a loaded runner is kept"


def test_a_runner_that_by_design_reports_nothing_is_no_warning(tmp_path: Path) -> None:
    from fr.commands.triage_kanban_cmd import runner_access

    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, lambda n: runner_access(n, lambda m: object()), said
    )
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    _ticks(watch, clock, 2)
    assert said == [] and watch.breakdown({"a"}) == "1 unknown"


def test_a_save_that_fails_is_one_warning_that_names_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r5: each try names another temporary file, which is no other cause."""
    real, tries, broken = act.save, [0], [True]

    def save(state_dir: Path, record: act.Record) -> None:
        tries[0] += 1
        if broken[0]:
            path = str(state_dir / f".activity.json.{tries[0]}.fr-tmp")
            raise PermissionError(13, "Permission denied", path)
        real(state_dir, record)

    monkeypatch.setattr(act, "save", save)
    watch, clock, said = _watch(tmp_path, {"hc": Runner({ITEM_A: _asks()})})
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for state in (True, False, True):
        broken[0] = state
        _ticks(watch, clock, 4)
    assert len(_warnings(said)) == 2, said
    for line in _warnings(said):
        assert "Permission denied" in line and "no notice goes out until it is" in line
        assert "fr-tmp" not in line


def test_a_watch_thread_that_cannot_start_is_a_warning_and_one_look_per_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r8."""

    def start(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    hc = Runner({ITEM_A: _asks()})
    watch, clock, said = _watch(tmp_path, {"hc": hc})
    monkeypatch.setattr(threading.Thread, "start", start)
    watch.start()
    (line,) = _warnings(said)
    assert "can't start new thread" in line and "once per pass" in line
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert watch.breakdown({"a"}) == "1 wait for your answer, longest 0m"
    clock.sleep(60)
    assert watch.breakdown(None) == "1 wait for your answer, longest 1m"
    assert len(hc.asked) == 2
    assert watch.stop()
