# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""The session watch with its real thread inside the looping drive (spec
2026-12-batch-operator-wait-alerts R3, R4; review p1-r1, r2, r3, r5, r6, r12).

The looping drive runs for real over the `World` of `test_triage_batch_drive_cmd`, paced as in
`test_triage_quota_passes`; the watch runs its own thread, ticking every 10 ms on the drive's
clock, and its runner observes the sessions this file sets. Each summary waits for the thread
to take what its pass published, so what a line says is what the thread saw.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import activity, pacing_state, session_watch
from fr.triage.pacing_state import PacingState
from fr.triage.probe import issues_probe
from fr.triage.session_watch import SessionWatch
from fr_dispatch.protocols import SessionObservation

from tests.unit.test_session_watch_drive import ASKS, WORKS, Observing
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _sandbox,
    _state,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.test_triage_quota_loop import Meter
from tests.unit.test_triage_quota_passes import LOW, SUMMARY, Rig, _pr_open, _settled

B1, B2 = f"{REPO}/run/batch-b1", f"{REPO}/run/batch-b2"


@pytest.fixture(name="observing")
def observing_fixture(monkeypatch: pytest.MonkeyPatch, runner: Any) -> Observing:
    fake = Observing()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _rig(monkeypatch: pytest.MonkeyPatch, world: World, meter: Meter) -> Rig:
    """`Rig`, but with the watch's real thread, ticking every 10 ms."""
    real_start = SessionWatch.start
    rig = Rig(monkeypatch, world, meter)
    monkeypatch.setattr(SessionWatch, "start", real_start)
    monkeypatch.setattr(session_watch, "INTERVAL_S", 0.01)
    return rig


def _until(done: Any, timeout: float = 5.0) -> bool:
    pause = threading.Event()
    for _ in range(int(timeout / 0.01)):
        if done():
            return True
        pause.wait(0.01)
    return bool(done())


def _summaries(out: str) -> list[str]:
    return re.findall(r"(?:^|; )(in flight \d+(?: \([^)]*\))?)", out, re.M)


def _open_wait(state: Path, batch: str) -> bool:
    entry = activity.load(state)[0].batches.get(batch)
    return entry is not None and bool(activity.open_waits(entry))


def test_a_dispatch_in_a_carried_repo_is_watched_on_the_partial_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """p1-r1, a partial pass: the repo is carried, the batch dispatched there asks at once."""
    world.issues[2] = "open"
    _state(tmp_path, world, _batch("b2", 2))
    rig = _rig(monkeypatch, world, Meter())
    rig.forge.probe_etags = {issues_probe(REPO): "E-0"}
    pacing_state.save(
        tmp_path,
        PacingState(
            etags={REPO: {issues_probe(REPO): "E-0"}},
            full_at=NOW - timedelta(minutes=1),
            judgements_digest="the judgements of another pass",
            summary=SUMMARY,
        ),
    )
    observing.seen[B2] = ASKS

    code, out = rig.drive(tmp_path)

    assert rig.collects == [frozenset()], "the repo is carried"
    assert len(observing.dispatched) == 1, out
    assert _summaries(out) == ["in flight 1 (1 wait for your answer, longest 7m)"], out
    assert re.search(r"^wait: b2 \(.*\) waits for your answer \(question\) 7m", out, re.M), out
    assert _open_wait(tmp_path, "b2")


def test_with_no_record_a_quiet_pass_shows_the_wait_the_seeded_watch_found(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """p1-r2: right after an upgrade (no activity.json) every pass is quiet, publishing
    nothing; the watch was seeded from the state on disk at the start."""
    _pr_open(world, tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")
    rig = _rig(monkeypatch, world, Meter())
    rig.stop_after = 2
    _settled(tmp_path, rig)
    observing.seen[B1] = ASKS

    code, out = rig.drive(tmp_path)

    assert rig.collects == [], out
    assert out.count("quiet: 3 probes unchanged; in flight 1 (1 wait for your answer") == 2, out


def test_sessions_unread_for_five_minutes_are_unknown_not_working(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """p1-r3: hc stopped answering 20 minutes ago; the session last read working is unknown."""
    _pr_open(world, tmp_path)
    flight = activity.Flight(
        batch="b1", repo=REPO, forge=activity.Forge(read_at=NOW),
        items=(activity.Item(id=B1, runner="fake", repo=REPO),),
    )  # fmt: skip
    seen = activity.Seen(status="working", changed_at=NOW - timedelta(minutes=30))
    before = NOW - timedelta(minutes=20)
    published = activity.Published((flight,), frozenset({REPO}))
    activity.save(tmp_path, activity.observe(activity.Record(), published, {B1: seen}, before)[0])

    def broken(items: Any) -> dict[str, SessionObservation]:
        raise RuntimeError("hc is not answering")

    monkeypatch.setattr(observing, "observe_sessions", broken)
    rig = _rig(monkeypatch, world, Meter())
    _settled(tmp_path, rig)

    code, out = rig.drive(tmp_path)

    assert "quiet: 3 probes unchanged; in flight 1 (1 unknown)" in out, out
    assert "1 working" not in out


def test_the_breakdown_counts_the_selection_and_names_a_wait_outside_it(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """p1-r6: a drive of b2 alone counts b2; b1's question is named, never counted in."""
    world.issues[1] = "open"
    world.issues[2] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(
        tmp_path, world,
        _batch("b1", 1, events=_dispatch_event("b1")),
        _batch("b2", 2, events=_dispatch_event("b2")),
    )  # fmt: skip
    rig = _rig(monkeypatch, world, Meter())
    rig.scope_args = ["b2", "--repo", REPO]
    observing.seen[B1] = ASKS
    observing.seen[B2] = WORKS

    code, out = rig.drive(tmp_path)

    assert _summaries(out) == ["in flight 1 (1 working; also waiting for your answer: b1 7m)"], out


def test_an_essential_only_pass_shows_the_wait(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    _pr_open(world, tmp_path)
    rig = _rig(monkeypatch, world, Meter(LOW))
    observing.seen[B1] = ASKS

    code, out = rig.drive(tmp_path)

    assert "essential-only pass" in " ".join(out.split()), out
    assert _summaries(out) == ["in flight 1 (1 wait for your answer, longest 7m)"], out
    assert (rig.boards, rig.pages) == (0, 0)


def test_the_watch_works_through_a_pass_that_fails(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    _pr_open(world, tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")
    rig = _rig(monkeypatch, world, Meter())
    rig.fail_after_write = ["the forge broke"]
    observing.seen[B1] = ASKS
    seen_during_backoff: list[bool] = []
    real_nap = rig.nap

    def nap(seconds: float) -> None:
        seen_during_backoff.append(_until(lambda: _open_wait(tmp_path, "b1")))
        real_nap(seconds)

    monkeypatch.setattr(triage_batch_cmd, "_sleep", nap)

    code, out = rig.drive(tmp_path)

    assert "the forge broke" in out, out
    assert seen_during_backoff == [True]


def test_the_watch_works_through_a_pass_that_never_ends(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """The pass hangs in its collect; the thread, seeded at the start, records the wait."""
    _pr_open(world, tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")
    rig = _rig(monkeypatch, world, Meter())
    observing.seen[B1] = ASKS
    seen_while_hung: list[bool] = []

    def hangs(scope: Any, target: Path, **kw: Any) -> None:
        seen_while_hung.append(_until(lambda: _open_wait(tmp_path, "b1")))
        raise KeyboardInterrupt  # the operator gives up on the hung pass

    monkeypatch.setattr(triage_batch_cmd, "recollect", hangs)

    rig.drive(tmp_path)

    assert seen_while_hung == [True]
