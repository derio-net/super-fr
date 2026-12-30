"""The two limits for the planner and the executor (spec 2026-12-batch-worker-capacity R1-R10;
spec 2026-11-30-batch-driver-truth R1, R2): the outstanding limit counts the drive's own
batches in flight, the worker limit every active worker, and the executor counts from the
plan's sets, this pass's starts and hand-backs."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import batch_drive, drive_limits
from fr.triage.batch_drive import Action, Pass, Snapshot, Summary, drive_pass
from fr.triage.drive_limits import WORKING
from fr.triage.model import RedHandbackEvent, load_judgements
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive import _batch, _dispatched, _kinds, _snap
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 — fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _dispatch_event,
    _drive,
    _lines,
    _queue_stub,
    _sandbox,
    _state,
    _summary,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.test_triage_batch_drive_cmd import (
    _batch as _cmd_batch,
)
from tests.unit.test_wave_queue_drive import _queued, _record
from tests.unit.triage_driver_helpers import make_driver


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


def test_the_planner_dispatches_both_and_reports_its_sets() -> None:
    snap, ids = _wave28_snapshot()
    got = drive_pass(snap)
    assert ("dispatch", "p1") in _kinds(got.actions)
    assert ("dispatch", "p2") in _kinds(got.actions)
    assert set(got.outstanding) == set(ids)  # before this pass's own dispatches
    assert got.workers == {}


# ------------------------------------------------------------ wave 40 (R1-R3, R8)

WAVE40 = ("work", "train", "done1", "done2", "idle")


def _wave40(**kw: Any) -> Snapshot:
    """Wave 40 as the driver met it: one worker working, one batch in the merge train, two
    delivered whose workers are done, one idle batch the operator took out of the drive, and
    the new batch. Only the working one's worker is active."""
    batches = [
        _dispatched("work", 1, wave=40),
        _dispatched("train", 2, wave=40),
        _dispatched("done1", 3, wave=40),
        _dispatched("done2", 4, wave=40),
        _dispatched("idle", 5, wave=40),
        *kw.pop("extra", ()),
        _batch("new", 6, wave=40),
    ]
    stages = {b.id: "proposed" for b in batches}
    stages.update(work="dispatched", train="pr-open", done1="pr-open", done2="dispatched",
                  idle="dispatched")  # fmt: skip
    driven = frozenset(b.id for b in batches) - {"idle"}
    kw.setdefault("workers", {"work": WORKING})
    return _snap(batches, stages, selected=driven, drive=driven, approvals={}, **kw)


def test_the_wave_40_mix_starts_the_sixth_batch_once() -> None:
    got = drive_pass(_wave40(max_inflight=5))
    assert [a.batch for a in got.actions if a.kind == "dispatch"] == ["new"]
    # the idle batch outside the selection holds no outstanding slot (the operator's q5)
    assert set(got.outstanding) == {"work", "train", "done1", "done2"}
    assert got.workers == {"work": WORKING}


def test_the_outstanding_limit_full_alone_holds_and_names_only_itself() -> None:
    got = drive_pass(_wave40(max_inflight=4))
    (held,) = [a for a in got.actions if a.batch == "new"]
    assert held.kind == "held"
    assert held.detail.startswith("the outstanding limit (--max-inflight 4) is full: done1")
    assert "worker limit" not in held.detail
    assert drive_limits.limits_named(held.detail) == ("outstanding",)


def test_the_worker_limit_full_alone_holds_and_names_only_itself() -> None:
    got = drive_pass(_wave40(max_inflight=5, max_workers=1))
    (held,) = [a for a in got.actions if a.batch == "new"]
    assert held.kind == "held"
    assert held.detail == (
        "the worker limit (--max-workers 1) is full: work (working); a slot frees when one of "
        "them goes idle, finishes or is gone"
    )


def test_a_worker_outside_the_selection_that_works_counts_against_the_worker_limit_only() -> None:
    got = drive_pass(_wave40(max_inflight=5, max_workers=2,
                             workers={"work": WORKING, "idle": WORKING}))  # fmt: skip
    (held,) = [a for a in got.actions if a.batch == "new"]
    assert drive_limits.limits_named(held.detail) == ("worker",)
    assert "idle (working)" in held.detail
    assert "idle" not in got.outstanding


def test_a_dependent_batch_still_waits_and_takes_no_slot() -> None:
    first = _batch("dep", 7, wave=40, order=1, after=["train"])  # planned before `new`
    got = drive_pass(_wave40(max_inflight=5, extra=(first,)))
    assert [a.batch for a in got.actions if a.kind == "dispatch"] == ["new"]
    assert not [a for a in got.actions if a.batch == "dep"]  # waits, pending, no slot
    assert got.summary.pending >= 1


# ------------------------------------------------------------ the executor (R6, R7, R10)


class ReadingRunner(FakeRunner):
    """A `FakeRunner` that says what each session does (`SessionInspector`)."""

    def __init__(self, status: str = "idle") -> None:
        super().__init__()
        self.status = status

    def session_statuses(self, items: Any) -> dict[str, str]:
        return {i.id: self.status for i in items}


@pytest.fixture(name="reading")
def reading_fixture(monkeypatch: pytest.MonkeyPatch) -> ReadingRunner:
    fake = ReadingRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _one_live_two_proposed(world: World, tmp_path: Path) -> None:
    for i in range(1, 4):
        world.issues[i] = "open"
    _state(
        tmp_path, world,
        _cmd_batch("d1", 1, events=_dispatch_event("d1")), _cmd_batch("p1", 2),
        _cmd_batch("p2", 3),
    )  # fmt: skip


def test_the_executor_counts_the_plans_sets_not_the_live_stages(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """#1821: four live batches, two of them delivered PRs, under a limit of 6: the planner,
    run for real over that snapshot, plans both dispatches and the executor makes both."""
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


def test_an_outstanding_count_the_plan_disagrees_with_is_a_warning_naming_the_plan(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _one_live_two_proposed(world, tmp_path)
    real = batch_drive.drive_pass
    monkeypatch.setattr(triage_batch_cmd, "drive_pass",
                        lambda snap: real(replace(snap, max_inflight=10)))  # fmt: skip
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "2")
    assert code == 0, out
    (warn,) = [ln for ln in _lines(out, "warn") if "planned, but" in ln]
    assert warn == ("warn p2: planned, but the executor counts 2 outstanding against "
                    "--max-inflight 2 (plan: d1)")  # fmt: skip
    assert _lines(out, "held") == []


class RefusesFirst(FakeRunner):
    """Refuses the first batch it is asked to start, in its preflight; takes the rest."""

    def preflight(self, items: Any) -> str | None:
        super().preflight(items)
        return "no herdr" if any(i.id.endswith("batch-p1") for i in items) else None


def test_a_refused_start_leaves_its_slot_to_the_next_batch_in_the_same_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = RefusesFirst()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    _one_live_two_proposed(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "2")
    assert code == 1, out  # a failed start, never a refusal of the driver
    assert _lines(out, "dispatch") == [
        "dispatch p1: not started: runner `fake` refused: no herdr; it holds no slot and is "
        "tried again on a later pass",
        f"dispatch p2: dispatched to fake as {REPO}/run/batch-p2",
    ]
    assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-p2"]
    # the summary counts what runs: d1 and p2 in flight, p1 pending
    assert _summary(out).startswith("in flight 2 (2 unknown), merged 0, pending 1")
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and set(record.outstanding) == {"d1", "p2"}
    assert record.held == {}


@pytest.mark.parametrize(
    ("how", "said"),
    [
        ("preflight", "refused: no herdr"),
        ("can_dispatch", "does not take run-unit work"),
        ("dispatch", "failed to dispatch"),
    ],
)
def test_a_runner_that_refuses_or_fails_holds_no_slot_and_is_tried_again(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    how: str, said: str,
) -> None:  # fmt: skip
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("p1", 1))
    runner.refusal = "no herdr" if how == "preflight" else None
    runner.accepts = how != "can_dispatch"
    runner.fail = RuntimeError("tab busy") if how == "dispatch" else None
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 1, out
    (line,) = _lines(out, "dispatch")
    assert said in line and line.endswith("it holds no slot and is tried again on a later pass")
    assert "limit" not in out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and record.outstanding == {} and record.workers == {}
    runner.refusal, runner.accepts, runner.fail = None, True, None  # the next pass takes it
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 0, out
    assert [i.id for i in runner.dispatched] == [f"{REPO}/run/batch-p1"]


def test_a_live_session_with_no_recorded_dispatch_still_ends_the_driver(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("p1", 1))
    runner.live = {f"{REPO}/run/batch-p1"}
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 2, out
    assert "already holds" in out


class RaisingRunner(FakeRunner):
    def session_statuses(self, items: Any) -> dict[str, str]:
        raise RuntimeError("tab list failed")


@pytest.mark.parametrize(
    ("kind", "why"),
    [
        ("cannot", "runner `fake` cannot report session status"),
        ("raises", "runner `fake` could not be read (tab list failed)"),
        ("missing", "runner `fake` could not be loaded"),
        ("unknown", "the runner cannot tell"),
    ],
)
def test_a_worker_fr_cannot_read_keeps_its_slot(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    kind: str, why: str,
) -> None:  # fmt: skip
    loaded: dict[str, Any] = {
        "cannot": FakeRunner(), "raises": RaisingRunner(), "unknown": ReadingRunner("unknown")
    }  # fmt: skip

    def load(name: str) -> Any:
        if kind == "missing":
            raise RuntimeError("not installed")
        return loaded[kind]

    monkeypatch.setattr(triage_batch_cmd, "load_runner", load)
    _one_live_two_proposed(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--max-workers", "1")  # the plan reads them too
    assert code == 0, out
    assert f"held p1: the worker limit (--max-workers 1) is full: d1 (state unknown: {why})" in out


def test_a_driver_started_directly_after_a_dispatch_counts_it(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """R7: the runner does not list the session yet, but it started a minute ago."""
    reading.status = "absent"
    for i in (1, 2):
        world.issues[i] = "open"
    at = (NOW - timedelta(minutes=1)).isoformat()
    started = (
        f"      - {{kind: dispatch, at: '{at}', runner: fake, handle: h, branch: feat/batch-d1}}\n"
    )
    _state(tmp_path, world, _cmd_batch("d1", 1, events=started), _cmd_batch("p1", 2))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-workers", "1")
    assert code == 3, out
    assert "held p1: the worker limit (--max-workers 1) is full: d1 (just started)" in out
    assert reading.dispatched == []


def test_a_red_hand_back_in_the_pass_takes_the_slot_of_a_planned_start(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """R6: the hand-back's worker counts at once, so the start the plan made room for (its
    worker was idle) waits, `held` with the plan's words."""
    for i in (1, 2):
        world.issues[i] = "open"
    _state(tmp_path, world, _cmd_batch("d1", 1, events=_dispatch_event("d1")), _cmd_batch("p1", 2))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 3\n", "schema: 9\n", 1))
    real = batch_drive.drive_pass

    def plan(snap: Snapshot) -> Pass:
        got = real(snap)
        red = Action("warn", "d1", "CI failing", pr=101, head="sha-101", red=True)
        return replace(got, actions=(red, *got.actions))

    def recover(self: WaveDriver, action: Action, facts: Any) -> tuple[str, bool]:
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = next(b for b in judgements.batches if b.id == action.batch)
        event = RedHandbackEvent(kind="red_handback", at=NOW, pr=101, head="sha-101",
                                 checks=["test"], delivered="session")  # fmt: skip
        self._append(judgements, facts, batch, event)
        return "handed back to its session", True

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", plan)
    monkeypatch.setattr(WaveDriver, "_recover", recover)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-workers", "1")
    assert code == 0, out
    assert _lines(out, "held") == [
        "held p1: the worker limit (--max-workers 1) is full: d1 (just handed work); a slot "
        "frees when one of them goes idle, finishes or is gone"
    ]
    assert reading.dispatched == []
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and record.held == {"p1": ("worker",)}


def _executor(tmp_path: Path, world: World, *, max_workers: int) -> Any:
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={},
        max_inflight=5, max_workers=max_workers, yes=True,
    )  # fmt: skip
    plan = Pass(actions=(), summary=Summary(in_flight=0, merged=0, pending=0, closing=0))
    driver.last_pass = plan
    return driver, plan


def test_a_rehome_takes_a_slot_before_any_start(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("r1", 1, events=_dispatch_event("r1")))
    driver, plan = _executor(tmp_path, world, max_workers=1)
    driver._slots_begin(plan, frozenset({"r1"}))
    held = driver._slot_hold(load_judgements(tmp_path / "judgements.yaml"))
    assert (
        held is not None and "the worker limit (--max-workers 1) is full: r1 (just started)" in held
    )


def test_an_archive_conflict_hand_back_takes_a_slot_before_any_start(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    world.issues[1] = "closed"
    handed = (
        f"      - {{kind: archive_conflict, at: '{NOW.isoformat()}', head: h1, pr: 7, "
        "delivered: fresh}\n"
    )
    _state(tmp_path, world, _cmd_batch("a1", 1, events=_dispatch_event("a1") + handed))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 3\n", "schema: 11\n", 1))
    driver, plan = _executor(tmp_path, world, max_workers=1)
    driver._slots_begin(plan, frozenset())
    held = driver._slot_hold(load_judgements(path))
    assert held is not None and "a1 (just handed work)" in held
