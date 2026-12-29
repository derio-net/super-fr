# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""The session watch in the drive (spec 2026-12-batch-operator-wait-alerts R3, R4, R18, R19):
what a pass publishes, the summary's breakdown, and the thread's life inside `drive.lock`.

The drive runs for real over the `World` of `test_triage_batch_drive_cmd`; its runner observes
the sessions this file sets.
"""

from __future__ import annotations

import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import typer
from fr.commands import triage_batch_cmd, triage_drive_loop
from fr.commands.triage_drive_loop import LoopEnd, SupervisorGone
from fr.triage import activity, scope_config, session_watch
from fr.triage.errors import TriageError
from fr.triage.model import Scope
from fr.triage.scope_config import scope_id
from fr.triage.session_watch import SessionWatch
from fr.triage.wave_driver_ports import RestartCause
from fr_dispatch.protocols import AlertDelivery, SessionObservation

from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    FakeRunner,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _lines,
    _proposed,
    _sandbox,
    _state,
    _summary,
    checkout_fixture,
    world_fixture,
)

ITEM = f"{REPO}/run/batch-b1"
ASKS = SessionObservation(
    status="blocked",
    reason="question",
    changed_at=NOW - timedelta(minutes=7),
    handle="t12",
    where="drive-wave-1 / batch-b1",
    reach="hc attach t12",
)
WORKS = SessionObservation(status="working", changed_at=NOW - timedelta(minutes=2), handle="t12")


class Observing(FakeRunner):
    """The drive's runner, reporting each session as this test sets it, and taking each notice
    to the orchestrator (terminal t0)."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: dict[str, SessionObservation] = {}
        self.notices: list[tuple[str, str]] = []

    def alert_orchestrator(self, scope_id: str, text: str) -> AlertDelivery:
        self.notices.append((scope_id, text))
        return AlertDelivery("delivered", terminal="t0")

    def session_statuses(self, items: Any) -> dict[str, str]:
        return {i.id: self.seen[i.id].status for i in items if i.id in self.seen}

    def observe_sessions(self, items: Any) -> dict[str, SessionObservation]:
        return {i.id: self.seen[i.id] for i in items if i.id in self.seen}


@pytest.fixture(name="runner")
def observing_fixture(monkeypatch: pytest.MonkeyPatch) -> Observing:
    fake = Observing()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


@pytest.fixture(name="ticks")
def ticks_fixture(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Each tick and thread start, in order."""
    out: list[str] = []
    real_tick, real_start = SessionWatch.tick, SessionWatch.start

    def tick(self: SessionWatch) -> bool:
        out.append("tick")
        return real_tick(self)

    def start(self: SessionWatch) -> None:
        out.append("start")
        real_start(self)

    monkeypatch.setattr(SessionWatch, "tick", tick)
    monkeypatch.setattr(SessionWatch, "start", start)
    return out


def _pr_open(world: World, tmp_path: Path) -> None:
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))


def test_once_yes_looks_once_with_no_thread_and_keeps_the_record(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Observing, ticks: list[str]
) -> None:
    _pr_open(world, tmp_path)
    runner.seen[ITEM] = ASKS
    code, out = _drive(tmp_path, "--once", "--yes")
    assert ticks == ["tick"], "one look, at the pass's end, and no thread"
    assert re.search(r"^in flight 1 \(1 wait for your answer, longest 7m\), merged 0", out, re.M)
    (line,) = _lines(out, "wait:")
    assert line == (
        f"wait: b1 ({REPO}#1) waits for your answer (question) 7m; "
        'tab "drive-wave-1 / batch-b1"; reach it: hc attach t12; reminder notice delivered to t0'
    )
    ((scope, text),) = runner.notices  # the notice R19 gives at the end of a `--once --yes` pass
    assert scope == scope_id(Scope(kind="repo", target=REPO))
    assert f"- b1 ({REPO}#1): question, 7m, escalation at 15m." in text
    path = tmp_path / activity.ACTIVITY_FILE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    record, _ = activity.load(tmp_path)
    (wait,) = activity.open_waits(record.batches["b1"])
    assert wait.start == NOW - timedelta(minutes=7)


def test_without_yes_the_current_state_is_shown_and_nothing_is_written(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Observing
) -> None:
    _pr_open(world, tmp_path)
    runner.seen[ITEM] = ASKS
    code, out = _drive(tmp_path)
    assert "in flight 1 (1 wait for your answer, longest 7m)" in out, out
    assert not (tmp_path / activity.ACTIVITY_FILE).exists()
    assert runner.notices == []  # R19: and gives no notice


def test_a_dispatch_is_published_and_read_before_the_next_snapshot(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Observing
) -> None:
    _proposed(world, tmp_path, 2)
    runner.seen[f"{REPO}/run/batch-b2"] = WORKS
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert _summary(out).startswith("in flight 2 (1 working, 1 unknown), merged 0"), out
    record, _ = activity.load(tmp_path)
    assert set(record.batches) == {"b1", "b2"}


def test_a_pass_whose_batches_cannot_be_handed_on_still_ends_with_its_summary(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Observing, monkeypatch: Any
) -> None:
    """l-tests-r13, R18."""

    def project(*args: Any, **kw: Any) -> Any:
        raise RuntimeError("odd state")

    _pr_open(world, tmp_path)
    monkeypatch.setattr(session_watch, "project", project)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert out.count("the batches in flight were not handed on: odd state") == 1, out
    assert _summary(out).startswith("in flight 1 (1 unknown), merged 0"), out


def test_a_scope_with_no_id_here_is_watched_without_notices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: Observing, capsys: Any
) -> None:
    """l-tests-r13, R18."""

    def no_id(scope: Any) -> str:
        raise TriageError("this host has no id")

    monkeypatch.setattr(scope_config, "scope_id", no_id)
    driver = SimpleNamespace(scope=Scope("repo", REPO), workspace_prefix="drive", named=None)
    watch = triage_drive_loop._session_watch(driver, tmp_path, True)  # type: ignore[arg-type]
    warned = " ".join(capsys.readouterr().err.split())
    assert "no notices, the scope has no id here: this host has no id" in warned
    runner.seen[ITEM] = ASKS
    item = activity.Item(id=ITEM, runner="fake", repo=REPO)
    flight = activity.Flight(
        batch="b1", repo=REPO, forge=activity.Forge(read_at=NOW), items=(item,)
    )
    watch.publish(activity.Published((flight,), frozenset({REPO})))
    assert "1 wait for your answer" in watch.breakdown({"b1"})
    assert runner.notices == []


def _plan_lines(out: str) -> list[str]:
    """The pass's output less what the sessions do: its actions and its counts."""
    return [
        re.sub(r"^in flight (\d+) \([^)]*\)", r"in flight \1", line)
        for line in out.splitlines()
        if not line.startswith("wait")
    ]


def test_a_waiting_session_changes_neither_the_plan_nor_the_counts(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Observing
) -> None:
    """R18: a wait keeps its slot and moves nothing; only the breakdown says it."""
    _pr_open(world, tmp_path)
    world.issues[2] = "open"
    runner.seen[ITEM] = WORKS
    _, working = _drive(tmp_path)
    runner.seen[ITEM] = ASKS
    _, waiting = _drive(tmp_path)
    assert _plan_lines(working) == _plan_lines(waiting)
    assert "1 working" in working and "1 wait for your answer" in waiting


# ------------------------------------------------------------------ the thread and the lock


class FakeWatch:
    """Says when it starts and stops; like the real one, a second stop does nothing."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.stopped = False

    def start(self) -> None:
        self.events.append("start")

    def stop(self) -> bool:
        if not self.stopped:
            self.stopped = True
            self.events.append("stop")
        return True


@pytest.fixture(name="life")
def life_fixture(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    events: list[str] = []

    @contextmanager
    def lock(path: Path) -> Iterator[None]:
        events.append("lock")
        try:
            yield
        finally:
            events.append("unlock")

    monkeypatch.setattr(triage_batch_cmd, "drive_lock", lock)
    monkeypatch.setattr(triage_drive_loop, "_session_watch", lambda d, t, yes: FakeWatch(events))
    monkeypatch.setattr(triage_drive_loop, "running", lambda: None)
    monkeypatch.setattr(triage_batch_cmd, "_driver_started", lambda d, s: None)
    monkeypatch.setattr(triage_batch_cmd, "_exec", lambda argv: events.append("exec"))
    return events


def _run(tmp_path: Path, *, once: bool = False, yes: bool = True, events: list[str]) -> Any:
    driver = SimpleNamespace(
        yes=yes,
        watch=None,
        release_lease=lambda: events.append("release"),
        warn_single_pass=lambda: None,
        warn_unpushed_state=lambda: None,
    )
    triage_drive_loop._run_driver(
        driver,  # type: ignore[arg-type]
        scope=Scope("repo", REPO),
        target=tmp_path,
        dir_override=tmp_path,
        once=once,
        yes=yes,
        interval=60,
        pacer=None,
        supervised_by=None,
    )
    return driver


def _ends(monkeypatch: pytest.MonkeyPatch, how: Any) -> None:
    def host_loop(driver: Any, **kw: Any) -> LoopEnd:
        if isinstance(how, BaseException):
            raise how
        return how

    monkeypatch.setattr(triage_batch_cmd, "_host_loop", host_loop)


@pytest.mark.parametrize(
    "how",
    [LoopEnd(0), LoopEnd(3), KeyboardInterrupt(), LoopEnd(0, RestartCause("post_merge", "fr 2"))],
    ids=["work done", "stalled", "sigterm", "restart"],
)
def test_the_thread_lives_inside_drive_lock_on_every_way_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, life: list[str], how: Any
) -> None:
    _ends(monkeypatch, how)
    with suppress(typer.Exit, KeyboardInterrupt):
        _run(tmp_path, events=life)
    assert life[:2] == ["lock", "start"]
    assert life.count("stop") == 1 and life.index("stop") < life.index("unlock")
    # p1-r9: the lease is released before a stop that may wait 65 s on a hung read
    assert life.index("release") < life.index("stop")
    assert "exec" not in life or life.index("exec") > life.index("unlock")


def test_a_refusal_stops_the_thread_before_the_lock_is_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, life: list[str]
) -> None:
    _ends(monkeypatch, LoopEnd(2))
    with pytest.raises(typer.Exit):
        _run(tmp_path, events=life)
    assert life == ["lock", "start", "stop", "unlock"]  # a refusal keeps its lease


def test_an_unexpected_error_stops_the_thread_before_the_lock_is_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, life: list[str]
) -> None:
    """l-tests-r15: a thread that outlives `drive.lock` would write beside the next driver."""
    _ends(monkeypatch, RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        _run(tmp_path, events=life)
    assert life == ["lock", "start", "stop", "unlock"]


def test_a_supervisor_that_is_gone_stops_the_thread_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, life: list[str]
) -> None:
    def gone(driver: Any, **kw: Any) -> LoopEnd:
        raise SupervisorGone

    monkeypatch.setattr(triage_drive_loop, "_loop", gone)
    monkeypatch.setattr(triage_batch_cmd, "_host_loop", triage_drive_loop._host_loop)
    _run(tmp_path, events=life)
    assert life == ["lock", "start", "release", "stop", "unlock"]


@pytest.mark.parametrize(("once", "yes"), [(True, True), (False, False), (True, False)])
def test_once_and_plan_mode_start_no_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, life: list[str], once: bool, yes: bool
) -> None:
    _ends(monkeypatch, LoopEnd(0))
    _run(tmp_path, once=once, yes=yes, events=life)
    assert "start" not in life and life[-1] == "unlock"


def test_the_supervisor_waits_longer_than_a_stop_may_take() -> None:
    """p1-r9: SIGTERM to SIGKILL outlasts the watch's stop limit."""
    from fr.triage import supervise
    from fr.triage.session_watch import STOP_LIMIT_S

    assert supervise.GRACE_S > STOP_LIMIT_S
