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
        ("missing", "runner `fake` could not be loaded (RuntimeError: not installed)"),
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


# ------------------------------------------------------------ review p1 (phase review)


class Messaging(ReadingRunner):
    """A reading runner that takes messages (`SessionMessenger`) and records them."""

    def __init__(self) -> None:
        super().__init__("idle")
        self.messages: list[str] = []

    def message(self, item: Any, text: str) -> None:
        self.messages.append(item.id)


def _driver(tmp_path: Path, **kw: Any) -> Any:
    kw.setdefault("max_inflight", 4)
    return make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={}, yes=True, **kw
    )


def test_a_batch_rehomed_this_pass_is_handed_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r1: a red hand-back to a batch `_drift` re-homed in this pass sends nothing, writes
    no event and says why; the conflict hand-backs ask the same `_offer`."""
    from types import SimpleNamespace

    from fr.triage.wave_driver_recovery import REHOMING

    fake = Messaging()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    world.issues[1] = "open"
    world.pr(101, "feat/batch-d1", [1])
    _state(tmp_path, world, _cmd_batch("d1", 1, events=_dispatch_event("d1")))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 3\n", "schema: 9\n", 1))
    real = batch_drive.drive_pass

    def plan(snap: Snapshot) -> Pass:
        red = Action("warn", "d1", "CI failing", pr=101, head="sha-101", red=True)
        got = real(snap)
        return replace(got, actions=(red, *got.actions))

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", plan)
    monkeypatch.setattr(WaveDriver, "_drift", lambda self, facts, snap: frozenset({"d1"}))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert "its session is being re-homed: nothing sent, retried later" in out, out
    assert fake.messages == []
    (d1,) = load_judgements(path).batches
    assert "red_handback" not in [e.kind for e in d1.events]
    driver = _driver(tmp_path)
    driver._rehomed_now = frozenset({"d1"})
    target = SimpleNamespace(id=f"{REPO}/run/batch-d1")
    assert driver._offer("fake", target, "the brief", d1) == (REHOMING, "")
    assert fake.messages == []


def test_a_runner_that_failed_to_load_is_read_again_on_the_next_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r2: one failed load does not keep its workers' slots for the life of the driver."""
    fake = ReadingRunner("idle")
    tries: list[str] = []

    def load(name: str) -> Any:
        tries.append(name)
        if len(tries) == 1:
            raise RuntimeError("not yet")
        return fake

    monkeypatch.setattr(triage_batch_cmd, "load_runner", load)
    _one_live_two_proposed(world, tmp_path)
    driver = _driver(tmp_path)
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    first = driver._read_workers(facts, judgements)
    assert first["d1"].startswith("state unknown: runner `fake` could not be loaded"), first
    assert driver._read_workers(facts, judgements) == {}


def test_a_batch_in_flight_whose_repo_the_facts_cut_keeps_its_worker_slot(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """p1-r3: a repo list cut at its limit says nothing of the batch's worker."""
    from fr.triage.model import Truncation

    reading.status = "working"
    _one_live_two_proposed(world, tmp_path)
    cut = world.facts().model_copy(
        update={
            "repos": [],
            "warnings": [Truncation(source="repos", target="derio-net", limit=100)],
        }  # fmt: skip
    )
    got = _driver(tmp_path)._read_workers(cut, load_judgements(tmp_path / "judgements.yaml"))
    assert got == {"d1": "state unknown: its repo is not in the facts"}


def test_a_runner_that_started_none_of_two_batches_is_not_asked_again_this_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    """p1-r4: two starts in a row did not happen on one runner: the pass asks it no more."""
    for i in range(1, 6):
        world.issues[i] = "open"
    _state(tmp_path, world, *(_cmd_batch(f"p{i}", i) for i in range(1, 6)))
    runner.fail = RuntimeError("tab busy")
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "1")
    assert code == 1, out
    assert runner.calls.count("dispatch") == 2, out
    assert out.count("did not start two batches in a row") == 1, out
    assert len([ln for ln in out.splitlines() if "is not asked again this pass" in ln]) == 3, out


def test_a_runner_that_cannot_be_loaded_is_not_started_and_the_pass_goes_on(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r6: R10's one exception is the live session with no recorded dispatch."""

    def load(name: str) -> Any:
        raise RuntimeError("not installed")

    monkeypatch.setattr(triage_batch_cmd, "load_runner", load)
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("p1", 1))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 1, out
    (line,) = _lines(out, "dispatch")
    assert "not started: runner `fake` could not be loaded" in line, out


def test_a_substitute_whose_claim_is_lost_is_left_alone(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The spec's owed case: p1 is refused, so p2 takes its slot, but p2's claim was lost."""
    from tests.unit.test_triage_batch_drive_cmd import _put, _stale_claims

    fake = RefusesFirst()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    _one_live_two_proposed(world, tmp_path)
    _put(world, 3, "s-22222222", "theirs", cid=5)
    _stale_claims(world)
    _one_live_two_proposed(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "2")
    assert fake.dispatched == [], out
    assert any(
        ln.startswith("dispatch p2: held: super-fr#3 is claimed by triage scope s-22222222")
        for ln in _lines(out, "dispatch")
    ), out


def test_held_batches_after_a_failed_start_read_the_judgements_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r9: nothing writes between holds, so the file is parsed once, not once a batch."""
    from fr.triage import wave_driver_slots

    for i in range(1, 31):
        world.issues[i] = "open"
    _state(tmp_path, world, *(_cmd_batch(f"p{i}", i) for i in range(1, 31)))
    driver = _driver(tmp_path, max_inflight=1)
    full = {"x": "its PR is open"}
    driver.last_pass = Pass(actions=(), summary=Summary(in_flight=1, merged=0, pending=0,
                                                        closing=0), outstanding=full)  # fmt: skip
    driver._slots_begin(driver.last_pass, ())
    driver._unstarted.add("p1")
    loads: list[Path] = []
    real = wave_driver_slots.load_judgements
    monkeypatch.setattr(wave_driver_slots, "load_judgements",
                        lambda p: loads.append(p) or real(p))  # fmt: skip
    detail = drive_limits.full_line("outstanding", 1, full)
    for i in range(2, 31):
        driver._substitute(Action("held", f"p{i}", detail), world.facts())
    assert len(loads) == 1


class NeverP1P2(FakeRunner):
    """Takes every batch but p1 and p2, which it can never start (a harness it lacks)."""

    def can_dispatch(self, item: Any) -> bool:
        super().can_dispatch(item)
        return not item.id.endswith(("batch-p1", "batch-p2"))


def test_two_batches_that_never_start_do_not_keep_a_third_from_starting(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r12: a failed start goes to the back of the order, in the record, so the next pass
    of a new driver process starts p3 though p1 and p2 come first and never start."""
    fake = NeverP1P2()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    for i in (1, 2, 3):
        world.issues[i] = "open"
    _state(tmp_path, world, *(_cmd_batch(f"p{i}", i) for i in (1, 2, 3)))
    args = ("--once", "--yes", "--single-pass", "--max-inflight", "1")
    code, out = _drive(tmp_path, *args)
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and set(record.failed) == {"p1", "p2"}, out
    code, out = _drive(tmp_path, *args)  # a new driver: it rotates from the record
    assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-p3"], out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and set(record.failed) == {"p1", "p2"}


class AskRaises(FakeRunner):
    """Raises while asked whether it holds p1 live, as herdr does when its server is down."""

    def existing_dispatches(self, items: Any) -> set[str]:
        if any(i.id.endswith("batch-p1") for i in items):
            raise RuntimeError("herdr did not answer")
        return super().existing_dispatches(items)


def test_a_runner_that_raises_while_asked_does_not_start_and_the_pass_goes_on(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r1: a raise from `existing_dispatches` is a start that did not happen."""
    fake = AskRaises()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    for i in (1, 2):
        world.issues[i] = "open"
    _state(tmp_path, world, _cmd_batch("p1", 1), _cmd_batch("p2", 2))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "1")
    assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-p2"], out
    assert "herdr did not answer" in out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and set(record.failed) == {"p1"}


def test_a_pass_that_aborts_after_a_start_still_leaves_the_record(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-errors-r1: the record holds what is known when the pass aborts after acting."""

    def boom(*args: Any, **kw: Any) -> None:
        raise RuntimeError("the release could not be recorded")

    monkeypatch.setattr(WaveDriver, "_record_released", boom)  # after the pass's actions
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("p1", 1))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code != 0, out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and "p1" in record.outstanding, out


def test_an_unusable_record_is_said_once_with_what_is_lost(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """l-errors-r3."""
    _one_live_two_proposed(world, tmp_path)
    (tmp_path / drive_limits.RECORD_FILE).write_text("{", encoding="utf-8")
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert out.count("drive-limits.json: cannot be read") == 1, out
    assert "a worker it saw past 24 hours is not read" in out


CANCELLED_LONG_AGO = _dispatch_event("c1") + "      - {kind: cancel, at: 2026-10-01T11:00:00Z}\n"


def test_the_worker_reading_prefers_the_record_it_could_not_write(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """l-errors-r3: a worker seen working past 24 hours is read from the kept record."""
    reading.status = "working"
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("c1", 1, events=CANCELLED_LONG_AGO))
    driver = _driver(tmp_path)
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    assert driver._read_workers(facts, judgements) == {}  # past 24 hours, not seen before
    driver._kept_limits = drive_limits.Record(
        at=NOW, max_inflight=4, max_workers=4, outstanding={}, workers={"c1": WORKING}
    )
    assert driver._read_workers(facts, judgements) == {"c1": WORKING}


class Rehoming(ReadingRunner):
    def rehome(self, item: Any, brief: str) -> str:
        return "pending"


def test_an_unreadable_ledger_keeps_a_rehoming_runners_batch_in_flight_as_unknown(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r4: a re-home under 5 minutes may be in the ledger fr cannot read."""
    _one_live_two_proposed(world, tmp_path)
    (tmp_path / "rehomes.yaml").write_text("rehomes: [\n", encoding="utf-8")
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: Rehoming())
    got = _driver(tmp_path)._read_workers(facts, judgements)
    assert got == {"d1": "state unknown: the re-homes ledger cannot be read"}
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: ReadingRunner())
    assert _driver(tmp_path)._read_workers(facts, judgements) == {}


def test_classic_herdr_workers_keep_their_slots_through_an_unreadable_pane(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r8, r9: through the classic herdr runner, an idle worker whose pane cannot
    be read keeps its slot as unread, one with background work counts as working, and a
    working and a blocked one keep their status."""
    from fr_herdr.runner import HerdrRunner

    from tests.unit.test_session_activity import _agent, _Herdr, _screen, _tab

    item = f"{REPO}/run/batch-{{}}".format
    _Herdr(
        tabs=[_tab(item("d1"), "t1", "idle"), _tab(item("d2"), "t2", "working"),
              _tab(item("d3"), "t3", "blocked"), _tab(item("d4"), "t4", "idle")],
        agents=[_agent(f"t{n}", f"p{n}") for n in range(1, 5)],
        screens={"p1": "RAISE", "p4": _screen("screen-background.json")},
    ).install(monkeypatch)  # fmt: skip
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: HerdrRunner())
    for i in range(1, 5):
        world.issues[i] = "open"
    _state(tmp_path, world, *(_cmd_batch(f"d{i}", i, events=_dispatch_event(f"d{i}"))
                              for i in range(1, 5)))  # fmt: skip
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    assert _driver(tmp_path)._read_workers(facts, judgements) == {
        "d1": "state unknown: herdr pane read failed (RuntimeError)",
        "d2": WORKING,
        "d3": drive_limits.BLOCKED,
        "d4": WORKING,
    }


def test_herdrs_own_output_never_reaches_the_drivers_lines_or_the_record(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r11: a failed `pane read` is said in fr's own words, on one line."""
    import subprocess
    from types import SimpleNamespace

    from fr_herdr import _herdr
    from fr_herdr import runner as herdr_runner
    from fr_herdr.runner import HerdrRunner

    from tests.unit.test_session_activity import _agent, _tab

    def run(argv: list[str], **kw: Any) -> Any:
        raise subprocess.CalledProcessError(1, argv, stderr="PANESECRET shown\nsecond line")

    monkeypatch.setattr(
        herdr_runner, "_list_tabs", lambda: [_tab(f"{REPO}/run/batch-d1", "t1", "idle")]
    )
    monkeypatch.setattr(herdr_runner, "_list_agents", lambda: [_agent("t1", "p1")])
    real = {k: getattr(subprocess, k) for k in ("CalledProcessError", "TimeoutExpired")}
    monkeypatch.setattr(_herdr, "subprocess", SimpleNamespace(run=run, **real))  # herdr's alone
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: HerdrRunner())
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("d1", 1, events=_dispatch_event("d1")))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    text = (tmp_path / drive_limits.RECORD_FILE).read_text()
    assert "PANESECRET" not in out and "PANESECRET" not in text, out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None
    assert record.workers == {"d1": "state unknown: herdr pane read failed (exit 1)"}


class FlakyReading(ReadingRunner):
    """Reads working, or fails while `fail` is set."""

    fail = False

    def session_statuses(self, items: Any) -> dict[str, str]:
        if self.fail:
            raise RuntimeError("hc timed out")
        return super().session_statuses(items)


def test_a_worker_left_unread_is_saved_as_watched_and_read_again_by_the_next_driver(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r7: past 24 hours, a failed read leaves the batch in the record's `watched`,
    and the next driver process reads it again and counts it once it works."""
    fake = FlakyReading("working")
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("c1", 1, events=CANCELLED_LONG_AGO))
    drive_limits.save_record(tmp_path, drive_limits.Record(
        at=NOW, max_inflight=4, max_workers=4, outstanding={}, workers={"c1": WORKING}
    ))  # fmt: skip
    fake.fail = True
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and record.watched == ("c1",) and record.workers == {}, out
    fake.fail = False
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and record.workers == {"c1": WORKING}, out


class ConflictWorks(ReadingRunner):
    """The batch's own session idles while its fresh conflict session works."""

    def session_statuses(self, items: Any) -> dict[str, str]:
        return {i.id: "working" if "/run/conflict-" in i.id else "idle" for i in items}


FRESH_CONFLICT = (
    "      - {kind: conflict, at: 2026-10-02T11:50:00Z, head: sha-1, paths: [a.py], "
    "delivered: fresh}\n"
)


def test_a_working_conflict_session_holds_its_batchs_slot(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r1: every session of a batch is read, not only its own."""
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: ConflictWorks())
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("d1", 1, events=_dispatch_event("d1") + FRESH_CONFLICT))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 3", "schema: 5"))  # conflict events
    facts, judgements = world.facts(), load_judgements(path)
    assert _driver(tmp_path)._read_workers(facts, judgements) == {"d1": WORKING}


def test_a_batch_merged_an_hour_ago_is_read_from_its_landing(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """l-tests-r1: dispatched 26 hours ago, merged an hour ago, still working: it counts."""
    reading.status = "working"
    world.issues[1] = "closed"
    world.pr(101, "feat/batch-d1", [1], state="MERGED",
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    _state(tmp_path, world, _cmd_batch("d1", 1, events=_dispatch_event("d1")))
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    assert _driver(tmp_path)._read_workers(facts, judgements) == {"d1": WORKING}


def test_a_worker_the_last_record_saw_working_is_read_past_24_hours(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner
) -> None:
    """l-tests-r1: the record on disk keeps a long-landed working worker read."""
    reading.status = "working"
    world.issues[1] = "open"
    _state(tmp_path, world, _cmd_batch("c1", 1, events=CANCELLED_LONG_AGO))
    record = drive_limits.Record(
        at=NOW, max_inflight=4, max_workers=4, outstanding={}, workers={"c1": WORKING}
    )
    drive_limits.save_record(tmp_path, record)
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    assert _driver(tmp_path)._read_workers(facts, judgements) == {"c1": WORKING}


def test_a_batch_in_flight_on_a_runner_this_driver_does_not_carry_holds_a_slot(
    tmp_path: Path, world: World, checkout: DriveCheckout, reading: ReadingRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-tests-r1 (R3): a cloud batch under the host driver counts with its own words."""
    _one_live_two_proposed(world, tmp_path)
    driver = _driver(tmp_path)
    monkeypatch.setattr(type(driver.adapter), "carries", lambda self, name: False)
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    assert driver._read_workers(facts, judgements) == {"d1": drive_limits.elsewhere_words("fake")}


class FailsP1P3(FakeRunner):
    def dispatch(self, item: Any) -> str | None:
        if item.id.endswith(("batch-p1", "batch-p3")):
            raise RuntimeError("tab busy")
        return super().dispatch(item)


def test_a_start_that_worked_resets_the_runners_count(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: failed, started, failed is not two in a row: p4 is still tried."""
    fake = FailsP1P3()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    for i in range(1, 5):
        world.issues[i] = "open"
    _state(tmp_path, world, *(_cmd_batch(f"p{i}", i) for i in range(1, 5)))
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "4")
    assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-p{i}" for i in (2, 4)], out


def test_a_runner_that_fails_twice_does_not_stop_another_runner(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: each runner keeps its own count."""
    down, other = FakeRunner(), FakeRunner()
    down.fail = RuntimeError("tab busy")
    monkeypatch.setattr(triage_batch_cmd, "load_runner",
                        lambda name: {"fake": down, "other": other}[name])  # fmt: skip
    for i in range(1, 4):
        world.issues[i] = "open"
    q3 = _cmd_batch("q3", 3).replace("runner: fake", "runner: other")
    _state(tmp_path, world, _cmd_batch("p1", 1), _cmd_batch("p2", 2), q3)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "3")
    assert down.calls.count("dispatch") == 2, out
    assert [i.id for i in other.dispatched] == [f"{REPO}/run/batch-q3"], out


def test_the_pages_published_after_a_substituted_start_count_the_substitute(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r5: published with the set the summary counts: d1 and p2, never p1."""
    fake = AskRaises()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    published: list[set[str]] = []

    def publish(driver: Any, snap: Any, plan: Pass, *args: Any, after_dispatch: bool = False,
                **kw: Any) -> None:  # fmt: skip
        if after_dispatch:
            published.append(set(plan.in_flight))

    monkeypatch.setattr("fr.triage.wave_driver_execute.publish_pass", publish)
    _one_live_two_proposed(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-inflight", "2")
    assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-p2"], out
    assert published == [{"d1", "p2"}], out


class OldRunner(FakeRunner):
    """The old runner this host cannot read: every read raises, and each is counted."""

    def __init__(self) -> None:
        super().__init__()
        self.reads = 0

    def session_statuses(self, items: Any) -> dict[str, str]:
        self.reads += 1
        raise RuntimeError("herdr: socket error")


def _archived_world(world: World, tmp_path: Path) -> None:
    """super-fr#2383, wave 40: two batches landed and archived weeks ago on `herdr`, whose
    history ends in repeated archive records and claim releases a minute ago; two batches
    working on `fake`; and a new batch."""
    from tests.unit.test_triage_batch_drive_cmd import _COLLECTED

    landed = (NOW - timedelta(days=20)).isoformat()

    def events(b: str, n: int) -> str:
        old = (f"      - {{kind: dispatch, at: 2026-09-10T10:00:00Z, runner: herdr, handle: h, "
               f"branch: feat/batch-{b}}}\n")  # fmt: skip
        return old + "".join(
            f"      - {{kind: closeout, at: '{at}', runner: herdr, handle: h2, "
            f"archive: {_COLLECTED}, archived: 0}}\n"
            f"      - {{kind: claims_released, at: '{at}', keys: ['super-fr#{n}']}}\n"
            for at in ((NOW - timedelta(minutes=m)).isoformat() for m in range(200, 0, -1))
        )

    for n, b in ((1, "a1"), (2, "a2")):
        world.issues[n] = "closed"
        world.pr(100 + n, f"feat/batch-{b}", [n], state="MERGED", merged_at=landed)
    for n in (3, 4, 5):
        world.issues[n] = "open"
    _state(
        tmp_path, world,
        *(_cmd_batch(b, n, events=events(b, n)) for n, b in ((1, "a1"), (2, "a2"))),
        _cmd_batch("d1", 3, events=_dispatch_event("d1")),
        _cmd_batch("d2", 4, events=_dispatch_event("d2")),
        _cmd_batch("p1", 5),
    )  # fmt: skip
    path = tmp_path / "judgements.yaml"
    path.write_text(
        path.read_text("utf-8").replace("schema: 3\n", "schema: 10\n", 1)
        + f"closeouts:\n  - {{repo: {REPO}, item: {REPO}/run/"
        f"{_COLLECTED.removeprefix('chore/')}, branch: {_COLLECTED}, at: 2026-09-12T11:58:00Z, "
        "runner: herdr, pr: 201, closed: true}\n",
        "utf-8",
    )


def test_archived_batches_on_an_unread_runner_free_their_slots_across_passes_and_a_restart(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#2383 R3-R6: the driver never asks the old runner about the archived batches,
    two passes and a driver built fresh agree, the new batch starts in the slot they held,
    and the record and `drive status` carry the same counts."""
    from fr.cli import app
    from fr.commands import triage_kanban_cmd
    from typer.testing import CliRunner

    old, working = OldRunner(), ReadingRunner("working")
    runners = {"herdr": old, "fake": working}
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runners[name])
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name, *a: runners[name])
    _archived_world(world, tmp_path)
    facts, judgements = world.facts(), load_judgements(tmp_path / "judgements.yaml")
    for _ in range(2):  # a pass, a second one, and a driver built fresh
        got = _driver(tmp_path, max_workers=3)._read_workers(facts, judgements)
        assert got == {"d1": WORKING, "d2": WORKING} and old.reads == 0
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--max-workers", "3")
    assert [i.id for i in working.dispatched] == [f"{REPO}/run/batch-p1"], out
    assert "herdr" not in "\n".join(x for x in out.splitlines() if "workers" in x), out
    record, _ = drive_limits.load_record(tmp_path)
    assert record is not None and set(record.workers) == {"d1", "d2", "p1"}, out
    status = CliRunner().invoke(app, ["triage", "drive", "status", "--repo", REPO,
                                      "--dir", str(tmp_path)]).output  # fmt: skip
    assert "  workers 3 of 3: " in status and "a1" not in status.split("workers", 1)[1], status
    from tests.unit.test_triage_kanban_cmd import _both_pages, _notes

    for name, page in _both_pages(tmp_path).items():  # the board's own read of herdr stays
        notes = _notes(page)
        assert any(k == "info" and "workers 3 of 3" in t for k, t in notes), name
        assert not [t for k, t in notes if k == "warn" and ("a1" in t or "a2" in t)], name
        assert any(k == "info" and "`herdr`" in t and "a1 (wave 1)" in t for k, t in notes), name


def test_the_loop_command_carries_the_worker_limit() -> None:
    argv = triage_batch_cmd.loop_command(
        batch_ids=None, scope=triage_batch_cmd._scope(REPO, None), scope_args=["--repo", REPO],
        max_inflight=5, max_workers=2, interval=triage_batch_cmd.DEFAULT_INTERVAL,
        workspace_prefix="drive", keep_sessions=False, checkout=None, toplevel=None,
    )  # fmt: skip
    assert argv[argv.index("--max-workers") + 1] == "2"
    assert argv[argv.index("--max-inflight") + 1] == "5"
