"""One in-flight occupant rule for the planner and the executor (spec
2026-11-30-batch-driver-truth R1, R2)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import batch_drive
from fr.triage.batch_drive import Snapshot, cap_occupants, drive_pass

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive import _batch, _dispatched, _kinds, _snap
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 — fixtures
    DriveCheckout,
    World,
    _dispatch_event,
    _drive,
    _lines,
    _queue_stub,
    _sandbox,
    _state,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.test_triage_batch_drive_cmd import (
    _batch as _cmd_batch,
)
from tests.unit.test_wave_queue_drive import _queued, _record


def _wave28_snapshot() -> tuple[Snapshot, list[str]]:
    batches = [
        _dispatched("d1", 1, wave=27),
        _dispatched("d2", 2, wave=27),
        _dispatched("w28a", 3, wave=28),  # delivered: in the queue, holding its slot (R28)
        _dispatched("w28b", 4, wave=28),
        _batch("p1", 5, wave=28),
        _batch("p2", 6, wave=28),
    ]
    stages = {"d1": "dispatched", "d2": "dispatched", "w28a": "pr-open", "w28b": "pr-open",
              "p1": "proposed", "p2": "proposed"}  # fmt: skip
    snap = _queued(_snap(batches, stages, max_inflight=6, approvals={}),
                   queue_records=(_record(27),))  # fmt: skip
    return snap, ["d1", "d2", "w28a", "w28b"]


def test_cap_occupants_counts_every_batch_in_flight_a_delivered_pr_too() -> None:
    """gates-and-queue R28: no PR waits on a later queue, so none is spared its slot."""
    snap, ids = _wave28_snapshot()
    assert cap_occupants(snap, snap.stages) == frozenset(ids)


def test_the_planner_dispatches_both_and_reports_its_occupants() -> None:
    snap, ids = _wave28_snapshot()
    got = drive_pass(snap)
    assert ("dispatch", "p1") in _kinds(got.actions)
    assert ("dispatch", "p2") in _kinds(got.actions)
    assert got.occupants == frozenset(ids)  # before this pass's own dispatches


def _two_proposed_with_live(world: World, tmp_path: Path) -> None:
    for i in range(1, 5):
        world.issues[i] = "open"
    _state(
        tmp_path, world,
        _cmd_batch("d1", 1, events=_dispatch_event("d1")),
        _cmd_batch("p1", 2), _cmd_batch("p2", 3), _cmd_batch("p3", 4),
    )  # fmt: skip


def test_the_executor_counts_the_plans_occupants_not_the_live_stages(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """#1821: the executor counts the plan's occupants. Four live batches, two of them
    delivered PRs (which hold their slots since gates-and-queue R28), under a cap of 6: the
    planner, run for real over that snapshot, plans both dispatches and the executor makes
    both rather than refuse them."""
    for i in range(1, 7):
        world.issues[i] = "open"
    _state(
        tmp_path, world,
        *(_cmd_batch(b, i, events=_dispatch_event(b))
          for i, b in enumerate(("d1", "d2", "w28a", "w28b"), start=1)),
        _cmd_batch("p1", 5), _cmd_batch("p2", 6),
    )  # fmt: skip
    planned, _ = _wave28_snapshot()  # the same ids, with w28a/w28b pr-open
    monkeypatch.setattr(triage_batch_cmd, "drive_pass", lambda snap: drive_pass(planned))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "6")
    assert code == 0, out
    assert sorted(i.id.rsplit("-", 1)[-1] for i in runner.dispatched) == ["p1", "p2"], out
    assert "planned, but the executor counts" not in out
    assert _lines(out, "held") == []


def test_a_refused_dispatch_the_plan_ordered_is_a_warning_naming_the_plan(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _two_proposed_with_live(world, tmp_path)
    real = batch_drive.drive_pass

    def _plan(snap: Snapshot) -> Any:
        return real(replace(snap, max_inflight=10))  # the plan saw room the executor lacks

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", _plan)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "2")
    assert code == 0, out
    assert "planned, but the executor counts" in out
    assert "held: the in-flight cap" not in out
    assert any(line.startswith("warn ") and "planned, but" in line for line in out.splitlines())
    assert _lines(out, "held") == []
