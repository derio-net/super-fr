# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""The record a driver leaves of its limits, the pages and `drive status` that read it, and
the quiet pass a freed worker slot wakes (spec 2026-12-batch-worker-capacity R9, R11, R12)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import drive_limits
from fr.triage.drive_limits import WORKING, Record, load_record, save_record
from fr.triage.kanban import build_board
from fr.triage.page_notes import limits_notes
from fr.triage.views import next_up

from tests.unit.test_triage_batch_dispatch import FakeRunner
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
from tests.unit.test_triage_driver_status import _env, _lease, _status  # noqa: F401
from tests.unit.test_triage_quota_loop import Meter
from tests.unit.test_triage_quota_passes import LOW, Rig, _settled
from tests.unit.triage_board_fixtures import batch, dispatch, issue
from tests.unit.triage_driver_helpers import make_driver


def _record(**kw: Any) -> Record:
    kw.setdefault("at", NOW - timedelta(minutes=1))
    kw.setdefault("max_inflight", 4)
    kw.setdefault("max_workers", 1)
    kw.setdefault("outstanding", {"b1": "its PR is open"})
    kw.setdefault("workers", {"b1": WORKING})
    kw.setdefault("held", {"b2": ("worker",)})
    return Record(**kw)


class ReadingRunner(FakeRunner):
    def __init__(self, status: str) -> None:
        super().__init__()
        self.status = status

    def session_statuses(self, items: Any) -> dict[str, str]:
        return {i.id: self.status for i in items}


def _held_world(world: World, tmp_path: Path, status: str, monkeypatch: Any) -> ReadingRunner:
    """b1 in flight with an open PR, b2 waiting for a slot, and b1's worker as *status*."""
    world.issues[1] = world.issues[2] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")), _batch("b2", 2))
    fake = ReadingRunner(status)
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


# ------------------------------------------------------------------ the quiet pass (R12)


@pytest.mark.parametrize(
    ("status", "args", "record", "meter", "wakes"),
    [
        # the worker the record saw went idle: its slot is free, so the pass plans
        ("idle", ["--max-workers", "1"], {}, Meter(), True),
        # it still works: the worker limit is still full, so the pass stays quiet
        ("working", ["--max-workers", "1"], {}, Meter(), False),
        # held by the outstanding limit alone: nothing on the forge moved, so it is still full
        (
            "idle",
            [],
            {
                "outstanding": dict.fromkeys("abcd", "its PR is open"),
                "held": {"b2": ("outstanding",)},
            },
            Meter(),
            False,
        ),  # fmt: skip
        # the operator raised the limit the record says was full
        (
            "idle",
            ["--max-inflight", "5"],
            {"outstanding": dict.fromkeys("abcd", "x"), "held": {"b2": ("outstanding",)}},
            Meter(),
            True,
        ),  # fmt: skip
        # below the quota floor a freed slot never wakes a pass
        ("idle", ["--max-workers", "1"], {}, Meter(LOW), False),
    ],
    ids=["freed", "still-full", "outstanding-alone", "limit-changed", "below-floor"],
)
def test_a_quiet_pass_plans_when_a_held_batchs_slot_frees_and_stays_quiet_when_not(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any,
    status: str, args: list[str], record: dict[str, Any], meter: Meter, wakes: bool,
) -> None:  # fmt: skip
    fake = _held_world(world, tmp_path, status, monkeypatch)
    rig = Rig(monkeypatch, world, meter)
    rig.scope_args = ["--repo", REPO, *args]
    _settled(tmp_path, rig)
    save_record(tmp_path, _record(**record))

    code, out = rig.drive(tmp_path)

    assert ("quiet:" not in out) is wakes, out
    assert bool(rig.collects) is wakes
    if wakes:
        assert [i.id for i in fake.dispatched] == [f"{REPO}/run/batch-b2"], out


# ------------------------------------------------------------------ the record (R11)


def test_a_pass_ends_with_both_counts_and_leaves_the_record(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any
) -> None:
    _held_world(world, tmp_path, "working", monkeypatch)
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=["b1", "b2"],
        checkouts={REPO.lower(): checkout.path}, max_inflight=4, max_workers=1, yes=True,
    )  # fmt: skip
    driver.run_pass()
    record, note = load_record(tmp_path)
    assert note is None and record is not None
    assert (record.max_inflight, record.max_workers, record.named) == (4, 1, ("b1", "b2"))
    assert record.at == NOW
    assert record.outstanding == {"b1": "its PR is open"}
    assert record.workers == {"b1": WORKING}
    assert record.held == {"b2": ("worker",)}


def test_an_essential_pass_leaves_the_record_too(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any
) -> None:
    world.issues[2] = "open"
    _state(tmp_path, world, _batch("b2", 2))
    rig = Rig(monkeypatch, world, Meter(LOW))
    code, out = rig.drive(tmp_path)
    assert "essential-only pass" in " ".join(out.split()), out
    record, _ = load_record(tmp_path)
    assert record is not None and record.held == {}  # the quota held it, not a limit


def test_a_record_that_cannot_be_written_is_one_warning_and_never_fails_the_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _held_world(world, tmp_path, "working", monkeypatch)
    (tmp_path / drive_limits.RECORD_FILE).mkdir()  # in the way of the file
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
        checkouts={REPO.lower(): checkout.path}, max_inflight=4, yes=True,
    )  # fmt: skip
    driver.run_pass()
    driver.run_pass()
    seen = capsys.readouterr()
    assert (seen.out + seen.err).count(f"{drive_limits.RECORD_FILE} not written") == 1
    assert not driver.failed_write


# ------------------------------------------------------------------ the pages (R11)


def _board_world() -> Any:
    from tests.unit.test_triage_kanban import _world

    running = batch("r1", [1], wave=1, events=[dispatch("r1")])
    return _world([running, batch("late", [2], wave=1)], [issue(1), issue(2)])


def test_with_a_record_the_board_and_next_up_plan_with_its_limits_and_name_the_limit() -> None:
    f, jd = _board_world()
    record = _record(outstanding={"r1": "dispatched, no PR yet"}, workers={"r1": WORKING},
                     held={})  # fmt: skip
    board = build_board(f, jd, {}, limits=record)
    assert board.card("late").hint == "held by the worker limit"
    (late,) = [r for r in next_up(f, jd, limits=record) if r.ref == "late"]
    assert late.waiting and late.reason == (
        "the worker limit (--max-workers 1) is full: r1 (working); a slot frees when one of "
        "them goes idle, finishes or is gone"
    )


def test_with_a_record_whose_worker_went_idle_the_board_starts_it() -> None:
    f, jd = _board_world()
    record = _record(outstanding={"r1": "dispatched, no PR yet"}, workers={}, held={})
    assert build_board(f, jd, {}, limits=record).card("late").hint == "dispatch next"


def test_the_pages_start_batches_in_the_drivers_order_after_a_failed_start() -> None:
    """p1-r15: p1's start failed, so the driver tries p2 and p3 first; the pages say the same."""
    from tests.unit.test_triage_kanban import _world

    f, jd = _world([batch(f"p{n}", [n], wave=1) for n in (1, 2, 3)], [issue(n) for n in (1, 2, 3)])
    record = _record(max_inflight=1, outstanding={}, workers={}, held={},
                     failed={"p1": datetime(2026, 12, 30, 11, 0, tzinfo=UTC)})  # fmt: skip
    board = build_board(f, jd, {}, limits=record)
    assert board.card("p2").hint == "dispatch next"
    assert board.card("p1").hint == "held by the outstanding and worker limits"
    assert [r.ref for r in next_up(f, jd, limits=record)] == ["p2", "p3", "p1"]


def test_the_page_note_names_both_limits_both_counts_who_is_in_each_and_when() -> None:
    record = _record(at=datetime(2026, 12, 30, 11, 59, tzinfo=UTC))
    (note,) = limits_notes(record, None)
    assert note.kind == "info"
    assert note.text.startswith(
        "Limits as the driver ran at 2026-12-30T11:59:00+00:00: outstanding 1 of 4, workers 1 "
        "of 1; the worker limit is full. No action is needed"
    )
    assert note.details == (
        "limits as the driver ran at 2026-12-30T11:59:00+00:00: --max-inflight 4, --max-workers 1",
        "outstanding 1 of 4: b1 (its PR is open)",
        "workers 1 of 1: b1 (working)",
        "held: b2 (worker limit)",
    )


def test_without_a_record_the_page_note_says_so_and_names_the_defaults() -> None:
    (note,) = limits_notes(None, None)
    assert (note.kind, note.text) == ("info", (
        "Limits: no driver has run on this host, so the pages use the defaults "
        "(--max-inflight 4, --max-workers 4) and read no worker. No action is needed."
    ))  # fmt: skip


def test_an_unusable_record_says_only_that_it_cannot_be_read_and_the_defaults() -> None:
    """l-errors-r5: a record is there, so a driver has run."""
    (note,) = limits_notes(None, "drive-limits.json: cannot be read (x)")
    assert note.kind == "warning" and note.text.startswith(
        "Limits: drive-limits.json: cannot be read (x), so the pages use the defaults "
        "(--max-inflight 4, --max-workers 4) and read no worker."
    )


# ------------------------------------------------------------------ drive status (R11)


def test_drive_status_prints_both_limits_from_this_hosts_record(tmp_path: Path) -> None:
    save_record(tmp_path, _record())
    out = _status(tmp_path).output
    assert "limits as the driver ran at" in out
    assert "  outstanding 1 of 4: b1 (its PR is open)" in out
    assert "  workers 1 of 1: b1 (working)" in out
    assert "  held: b2 (worker limit)" in out


def test_drive_status_gives_one_unknown_cause_once_with_its_batches(tmp_path: Path) -> None:
    """super-fr#2383 R10: a cause many batches share is said once; the hold line keeps its
    form, one batch at a time."""
    cause = "state unknown: runner `herdr` could not be read (socket error)"
    workers = {"d1": WORKING, "a1": cause, "a2": cause, "b3": "state unknown: not read"}
    save_record(tmp_path, _record(max_workers=4, workers=workers, held={}))
    out = _status(tmp_path).output
    assert f"  workers 4 of 4: a1, a2 ({cause}), b3 (state unknown: not read), d1 (working)" in out
    assert out.count("socket error") == 1
    assert drive_limits.full_line("worker", 4, workers).startswith(
        f"the worker limit (--max-workers 4) is full: a1 ({cause}), a2 ({cause}), b3"
    )


def test_drive_status_with_no_record_says_so(tmp_path: Path) -> None:
    assert "limits: no driver has run on this host" in _status(tmp_path).output


def test_drive_status_with_an_unusable_record_says_only_that(tmp_path: Path) -> None:
    (tmp_path / "drive-limits.json").write_text("{", encoding="utf-8")
    out = _status(tmp_path).output
    assert "drive-limits.json: cannot be read" in out and "no driver has run" not in out


def test_drive_status_while_another_host_drives_says_where_the_reading_is(tmp_path: Path) -> None:
    _lease(tmp_path, host="h-bbbb2222")
    save_record(tmp_path, _record())  # an old reading of this host's: not the driver's
    out = _status(tmp_path).output
    assert "limits: read on the host that drives" in out and "h-bbbb2222" in out
    assert "outstanding 1 of 4" not in out


# ------------------------------------------------------------------ review p1 (phase review)


def _driver(tmp_path: Path, checkout: DriveCheckout, **kw: Any) -> Any:
    return make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
        checkouts={REPO.lower(): checkout.path}, max_inflight=4, yes=True, **kw,
    )  # fmt: skip


def test_a_held_batch_that_started_since_wakes_no_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any
) -> None:
    """p1-r5: the record's held batch is no longer proposed, so a free slot wakes nothing."""
    world.issues[1] = world.issues[2] = "open"
    events = {b: _dispatch_event(b) for b in ("b1", "b2")}
    _state(tmp_path, world, _batch("b1", 1, events=events["b1"]),
           _batch("b2", 2, events=events["b2"]))  # fmt: skip
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: ReadingRunner("idle"))
    save_record(tmp_path, _record())
    assert _driver(tmp_path, checkout, max_workers=1)._wake_repos() == frozenset()


def test_holds_the_record_could_not_keep_wake_from_the_drivers_memory(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any
) -> None:
    """p1-r5: the record cannot be written, so the driver wakes from what it held itself."""
    fake = _held_world(world, tmp_path, "working", monkeypatch)
    (tmp_path / drive_limits.RECORD_FILE).mkdir()  # in the way of the file
    driver = _driver(tmp_path, checkout, max_workers=1)
    driver.run_pass()
    assert driver._wake_repos() == frozenset()  # b1 still works
    fake.status = "idle"
    assert driver._wake_repos() == frozenset({REPO})


def test_the_record_names_the_batches_as_resolved(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any
) -> None:
    """p1-r7: ids typed in upper case are recorded as the batches' own ids."""
    from tests.unit.test_triage_batch_drive_cmd import _drive

    _held_world(world, tmp_path, "working", monkeypatch)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "B1", "B2")
    record, _ = load_record(tmp_path)
    assert record is not None and record.named == ("b1", "b2"), out
