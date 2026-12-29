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
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
from fr.commands import triage_batch_cmd
from fr.triage import activity, pacing_state, session_watch
from fr.triage.pacing_state import PacingState
from fr.triage.probe import issues_probe
from fr.triage.session_watch import SessionWatch
from fr.triage.wave_driver import WaveDriver
from fr_dispatch.protocols import AlertDelivery, SessionObservation

from tests.unit.test_session_watch import _until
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


def test_a_seeded_watch_counts_the_selection_and_names_a_wait_outside_it(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """l-tests-r16: no record, and `drive b2` whose first pass is quiet."""
    world.issues[1] = "open"
    world.issues[2] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(
        tmp_path, world,
        _batch("b1", 1, events=_dispatch_event("b1")),
        _batch("b2", 2, events=_dispatch_event("b2")),
    )  # fmt: skip
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")
    rig = _rig(monkeypatch, world, Meter())
    rig.scope_args = ["b2", "--repo", REPO]
    _settled(tmp_path, rig)
    observing.seen[B1] = ASKS
    observing.seen[B2] = WORKS

    code, out = rig.drive(tmp_path)

    assert rig.collects == [], out
    assert _summaries(out) == ["in flight 1 (1 working; also waiting for your answer: b1 7m)"], out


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

    assert "quiet: 3 probes unchanged; in flight 1 (1 unknown; no session read for 20m)" in out, out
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


# ------------------------------------------------------------------ the alert command (R15)

LATE = replace(ASKS, changed_at=NOW - timedelta(minutes=16))


def _lost(monkeypatch: pytest.MonkeyPatch, observing: Observing) -> None:
    gone = AlertDelivery("undelivered", "no live terminal is labelled")
    monkeypatch.setattr(observing, "alert_orchestrator", lambda scope_id, text: gone)


def test_the_looping_drive_runs_the_scopes_alert_command_once_for_an_escalation(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """l-tests-r1: `scope.yaml`'s own command, through the driver's wiring and the thread."""
    ran = tmp_path / "alert.log"
    code = "import sys; open(sys.argv[1], 'a').write(' '.join(sys.argv[2:]) + '\\n')"
    argv = [sys.executable, "-c", code, str(ran), "{level}", "{count}"]
    (tmp_path / "scope.yaml").write_text(json.dumps({"alert": argv}), "utf-8")
    _pr_open(world, tmp_path)
    rig = _rig(monkeypatch, world, Meter())
    _lost(monkeypatch, observing)
    observing.seen[B1] = LATE
    alerted: list[bool] = []

    def was_alerted() -> bool:
        waits = activity.load(tmp_path)[0].batches["b1"].waits
        return ran.exists() and [w.alerted for w in waits] == ["escalation"]

    def nap(seconds: float) -> None:
        alerted.append(_until(was_alerted))
        raise KeyboardInterrupt

    monkeypatch.setattr(triage_batch_cmd, "_sleep", nap)

    _, out = rig.drive(tmp_path)

    assert alerted == [True], out
    assert ran.read_text() == "escalation 1\n"
    assert "alert command" not in out, out


def test_a_scope_file_broken_while_the_drive_runs_is_one_warning_that_quotes_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any
) -> None:
    """l-tests-r1: the file's own error quotes the value it refuses, which may be a secret."""
    secret = "hook-token-5f2c"
    _pr_open(world, tmp_path)
    rig = _rig(monkeypatch, world, Meter())
    _lost(monkeypatch, observing)
    log = tmp_path / "drive.log"
    warned: list[bool] = []

    def nap(seconds: float) -> None:
        (tmp_path / "scope.yaml").write_text(f"alert: {{token: {secret}}}\n", "utf-8")
        observing.seen[B1] = LATE
        warned.append(_until(lambda: "the alert command was not read" in log.read_text("utf-8")))
        raise KeyboardInterrupt

    monkeypatch.setattr(triage_batch_cmd, "_sleep", nap)

    _, out = rig.drive(tmp_path)

    warning = f"the alert command was not read: {tmp_path / 'scope.yaml'} is not usable"
    assert warned == [True], out
    assert (out.count(warning), log.read_text("utf-8").count(warning)) == (1, 1), out
    assert secret not in out and secret not in log.read_text("utf-8")


# ------------------------------------------------------------------ what a pass read (R4)


@pytest.mark.parametrize("how", ["read", "carried", "no clone", "refused"])
def test_only_a_repo_the_pass_read_replaces_what_the_watch_knows_of_it(
    tmp_path: Path, world: World, checkout: DriveCheckout, observing: Observing, monkeypatch: Any,
    how: str,
) -> None:  # fmt: skip
    """l-tests-r2: a pass that read the repo finds CI over, the PR ready and no session that
    waits; one that carried it, had no clone of it or refused it knows nothing of either."""
    _pr_open(world, tmp_path)
    other = f"{REPO}/run/conflict-b1-1"
    items = tuple(activity.Item(id=i, runner="fake", repo=REPO) for i in (B1, other))
    forge = activity.Forge(read_at=NOW, head="sha-101", ci_running=True, queue="in train")
    flight = activity.Flight(batch="b1", repo=REPO, forge=forge, items=items)
    asked = activity.Seen(status="blocked", reason="question", changed_at=NOW, handle="t7")
    published = activity.Published((flight,), frozenset({REPO}))
    activity.save(tmp_path, activity.observe(activity.Record(), published, {other: asked}, NOW)[0])
    if how == "refused":
        world.config = {"queue": {"ci": "push", "release": "workflow"}}
    if how == "no clone":
        real = WaveDriver.snapshot

        def snapshot(driver: WaveDriver, *args: Any, **kw: Any) -> Any:
            driver.checkout_paths = {}  # the repo left the scope at the start and is back
            return real(driver, *args, **kw)

        monkeypatch.setattr(WaveDriver, "snapshot", snapshot)
    rig = _rig(monkeypatch, world, Meter())
    if how == "carried":
        _settled(tmp_path, rig, digest="the judgements of another pass")

    _, out = rig.drive(tmp_path)

    assert rig.collects == [frozenset() if how == "carried" else None], out
    entry = activity.load(tmp_path)[0].batches["b1"]
    knows = (entry.flight.forge.ci_running, entry.flight.forge.queue)
    if how == "read":
        assert knows == (False, "ready") and not activity.open_waits(entry), out
    else:
        assert knows == (True, "in train"), out
        assert [w.item for w in activity.open_waits(entry)] == [other], out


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


class Showing(Observing):
    """A runner that is watched and also shows its workers, which fails each time."""

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[list[str]] = []

    def show_sessions(self, items: Any) -> dict[str, Any]:
        self.shown.append([i.id for i in items])
        raise RuntimeError("no window")


@pytest.mark.parametrize("fails", [False, True], ids=["quiet", "failing"])
def test_every_pass_shows_its_workers_beside_the_watch(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runner: Any,
    monkeypatch: Any,
    fails: bool,
) -> None:
    """Both steps run on a quiet pass and after one that failed, each soft: a show that fails
    costs one warning and takes away neither the breakdown, the owed pages nor the pass's own
    error."""
    showing = Showing()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: showing)
    _pr_open(world, tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")
    rig = _rig(monkeypatch, world, Meter())
    rig.stop_after = 2
    if fails:
        rig.fail_after_write = ["the forge broke"]
    else:
        _settled(tmp_path, rig)
    showing.seen[B1] = ASKS

    _, out = rig.drive(tmp_path)

    assert showing.shown == [[B1], [B1]], out
    assert " ".join(out.split()).count("could not show its workers: RuntimeError: no window") == 1
    assert _open_wait(tmp_path, "b1")
    assert ("the forge broke" in out) is fails
    waits = [f"in flight 1 (1 wait for your answer, longest {n}m)" for n in (7, 9)]
    assert _summaries(out) == (waits[1:] if fails else waits), out
    assert rig.boards == rig.pages >= 1, out  # the notice's outcome may owe them once more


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
