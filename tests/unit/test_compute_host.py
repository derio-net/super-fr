"""The CPU port and its file adapter over a scratch directory (spec
2026-12-batch-compute-admission R1, R5, R6, R8-R10, R12)."""

from __future__ import annotations

import fcntl
import json
import multiprocessing
import os
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.capacity import host_compute as host_compute_mod
from fr.capacity.alive import Processes
from fr.capacity.compute_config import Budget
from fr.capacity.host_compute import (
    FileHostCompute,
    Grant,
    Killed,
    ReleaseRefused,
    ask_for,
    take,
    wait_seconds,
    working_directory,
)
from fr.capacity.ledger import FileHostCapacity
from fr.capacity.model import (
    CapacityError,
    ComputeAsk,
    Container,
    Request,
    Sample,
    SessionRef,
    Slots,
    Unread,
)
from fr.capacity.sessions import Answer
from fr.capacity.store import LOCK_RETRY, Store
from fr.file_lock import FileLockHeld, FileLockUnconfirmed

T0 = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
_n = iter(range(1, 10**6))


def _id() -> str:
    return f"cpu-{next(_n):016x}"


def _ask(asked: int, **kw: object) -> ComputeAsk:
    fields: dict[str, object] = {
        "id": _id(),
        "command": "pytest",
        "tool": "pytest",
        "directory": "/work/a",
        "key": f"k-{asked}",
        "asked": asked,
        "lowerable": True,
        "workers": asked,
    }
    fields.update(kw)
    return ComputeAsk.model_validate(fields)


class Time:
    """A clock and a monotonic counter that the injected sleep moves on together."""

    def __init__(self) -> None:
        self.now = T0
        self.mono = 0.0
        self.sleeps: list[float] = []
        self.during: Callable[[], None] | None = None

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += timedelta(seconds=seconds)
        self.mono += seconds
        if self.during is not None:
            self.during()


def _budget(budget: int = 9, share: int = 5) -> Callable[[], Budget]:
    return lambda: Budget(budget, share, "test", "test", Path("/cfg/compute.yaml"))


def _compute(
    root: Path,
    *,
    time: Time | None = None,
    processes: Callable[[], Processes | Unread] = dict,
    memory: Callable[[], float | Unread] = lambda: 0.6,
    container: Callable[[], int | Unread] = lambda: Unread(reason="no docker"),
    budget: int = 9,
    share: int = 5,
    rand: Callable[[], float] = lambda: 0.0,
) -> FileHostCompute:
    t = time or Time()
    return FileHostCompute(
        root,
        budget=_budget(budget, share),
        container=container,
        memory=memory,
        processes=processes,
        clock=lambda: t.now,
        sleep=t.sleep,
        monotonic=lambda: t.mono,
        rand=rand,
    )


def _said(lines: list[str]) -> Callable[[str], None]:
    return lines.append


def _granted(cap: FileHostCompute, ask: ComputeAsk) -> Grant:
    got = cap.claim(ask, wait=0, report=_said([]))
    assert got.grant is not None, got.reason
    return got.grant


def _lock_of(root: Path, hold_id: str) -> Path:
    return root / "compute" / f"{hold_id}.lock"


def _ledger(root: Path) -> dict:  # type: ignore[type-arg]
    return json.loads((root / "compute.json").read_text())


def _held(path: Path) -> bool:
    fd = os.open(path, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "host"


# -- a claim ------------------------------------------------------------------------------------


def test_a_claim_holds_its_lock_writes_itself_and_returns_the_grant(root: Path) -> None:
    outer = "cpu-00000000000000ff"
    ask = _ask(8, chain=(outer,), outer_cpus=6)
    got = _compute(root).claim(ask, wait=0, report=_said([]))
    assert got.state == "granted" and got.grant is not None
    grant = got.grant
    try:
        assert grant.hold.granted == 5
        assert os.get_inheritable(grant.fd)
        lock = root / "compute" / f"{ask.id}.lock"
        assert _held(lock)
        assert os.fstat(grant.fd).st_ino == lock.stat().st_ino
        assert grant.env == {"FR_COMPUTE_HOLD": f"{outer},{ask.id}", "FR_COMPUTE_CPUS": "5"}
        assert [h["id"] for h in _ledger(root)["holds"]] == [ask.id]
    finally:
        os.close(grant.fd)


def test_a_refused_claim_leaves_no_trace(root: Path) -> None:
    ask = _ask(6, lowerable=False)
    got = _compute(root).claim(ask, wait=60, report=_said([]))
    assert got.state == "refused" and "per_command" in got.reason
    assert not (root / "compute.json").exists()
    assert list((root / "compute").iterdir()) == []


def test_a_budget_that_cannot_be_read_grants_nothing(root: Path) -> None:
    def broken() -> Budget:
        raise CapacityError("/cfg/compute.yaml: `budget`: must be a whole number")

    cap = _compute(root)
    cap._budget = broken  # noqa: SLF001 - the one reader a test replaces after building
    with pytest.raises(CapacityError, match="compute.yaml"):
        cap.claim(_ask(2), wait=0, report=_said([]))
    assert not (root / "compute.json").exists()


# -- waiting ------------------------------------------------------------------------------------


def _hold_all(root: Path, t: Time) -> tuple[int, int]:
    """Two live holds that take 9 of 9; their descriptors, kept open, keep them running."""
    cap = _compute(root, time=t)
    a = cap.claim(_ask(5), wait=0, report=_said([]))
    b = cap.claim(_ask(4), wait=0, report=_said([]))
    assert a.grant is not None and b.grant is not None
    return a.grant.fd, b.grant.fd


def _close(fds: tuple[int, ...]) -> None:
    for fd in fds:
        os.close(fd)


def test_a_wait_runs_out_with_its_reason_said_when_it_changes_and_each_minute(
    root: Path,
) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        said: list[str] = []
        ask = _ask(4)
        got = _compute(root, time=t).claim(ask, wait=150, report=_said(said))
        assert got.state == "waited-out" and "0 of 9 CPUs are free" in got.reason
        assert len(said) == 3 and all("0 of 9 CPUs are free" in s for s in said)  # 0, 60, 120 s
        assert t.mono >= 150
        assert _ledger(root)["waiters"] == []
        assert not (root / "compute" / f"{ask.id}.lock").exists()
    finally:
        _close(fds)


def test_intervals_grow_from_3_to_10_seconds_with_a_random_part(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        _compute(root, time=t, rand=lambda: 1.0).claim(_ask(4), wait=120, report=_said([]))
        assert 3.0 <= t.sleeps[0] <= 3.0 * 1.25
        assert max(t.sleeps) <= 10.0 and t.sleeps[-2] == 10.0
        t2 = Time()
        _compute(root, time=t2, rand=lambda: 0.0).claim(_ask(4), wait=60, report=_said([]))
        assert t2.sleeps[0] == 3.0 and t2.sleeps[1] > t2.sleeps[0]
    finally:
        _close(fds)


def test_wait_0_asks_once(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        got = _compute(root, time=t).claim(_ask(4), wait=0, report=_said([]))
        assert got.state == "waited-out" and t.sleeps == []
    finally:
        _close(fds)


@pytest.mark.parametrize(
    ("given", "env", "seconds"),
    [
        (5.0, {"FR_COMPUTE_WAIT": "9"}, 5.0),
        (None, {"FR_COMPUTE_WAIT": "9"}, 9.0),
        (None, {}, 1800.0),
    ],
)
def test_the_wait_is_the_option_else_fr_compute_wait_else_30_minutes(
    given: float | None, env: dict[str, str], seconds: float
) -> None:
    assert wait_seconds(given, env) == seconds


@pytest.mark.parametrize("value", ["soon", "-1", "nan", "inf"])
def test_a_fr_compute_wait_that_is_no_number_of_seconds_grants_nothing(value: str) -> None:
    with pytest.raises(CapacityError, match="FR_COMPUTE_WAIT"):
        wait_seconds(None, {"FR_COMPUTE_WAIT": value})


@pytest.mark.parametrize("value", [-1.0, float("nan"), float("inf")])
def test_a_wait_option_that_is_no_number_of_seconds_grants_nothing(value: float) -> None:
    with pytest.raises(CapacityError, match="--wait"):
        wait_seconds(value, {"FR_COMPUTE_WAIT": "9"})


def test_an_interrupted_wait_leaves_the_queue(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        ask = _ask(4)

        def interrupt() -> None:
            raise KeyboardInterrupt

        t.during = interrupt
        with pytest.raises(KeyboardInterrupt):
            _compute(root, time=t).claim(ask, wait=600, report=_said([]))
        assert _ledger(root)["waiters"] == []
        assert not (root / "compute" / f"{ask.id}.lock").exists()
    finally:
        _close(fds)


def test_a_killed_waiter_keeps_its_place_and_an_interrupted_one_gives_it_up(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        for ending, places in ((Killed(15), 1), (KeyboardInterrupt(), 0)):
            ask = _ask(4)

            def end(ending: BaseException = ending) -> None:
                raise ending

            t.during = end
            with pytest.raises(type(ending)):
                _compute(root, time=t).claim(ask, wait=600, report=_said([]))
            raw = _ledger(root)
            assert raw["waiters"] == [] and len(raw["left"]) == places
            assert not _lock_of(root, ask.id).exists()
            (root / "compute.json").write_text(json.dumps({**raw, "left": []}))
    finally:
        _close(fds)


def test_a_wait_that_ran_out_names_a_reading_that_could_not_be_taken(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        got = _compute(root, time=t, memory=lambda: Unread(reason="sysctl failed")).claim(
            _ask(4), wait=0, report=_said([])
        )
        assert got.state == "waited-out" and "sysctl failed" in " ".join(got.notes)
    finally:
        _close(fds)


# -- a reservation in the way that fr cannot judge (l-errors-r1) ----------------------------------


def _stuck_missing(root: Path, t: Time) -> tuple[str, Callable[[], Processes | Unread], str]:
    grant = _granted(_compute(root, time=t), _ask(4))
    os.close(grant.fd)
    _lock_of(root, grant.hold.id).unlink()
    return grant.hold.id, dict, "is missing"


def _stuck_unread(root: Path, t: Time) -> tuple[str, Callable[[], Processes | Unread], str]:
    grant = _granted(_compute(root, time=t), _ask(4))
    os.close(grant.fd)
    return grant.hold.id, lambda: Unread(reason="ps exited 1: boom"), "ps exited 1: boom"


def _stuck_container(root: Path, t: Time) -> tuple[str, Callable[[], Processes | Unread], str]:
    grant = _granted(_compute(root, time=t), _ask(4, container=True))
    os.close(grant.fd)
    return grant.hold.id, dict, "the container may still run"


def _stuck_nested(root: Path, t: Time) -> tuple[str, Callable[[], Processes | Unread], str]:
    """Its outer command ended, and only it keeps the outer hold."""
    cap = _compute(root, time=t)
    outer = _granted(cap, _ask(4, lowerable=False, workers=1))
    inner = _granted(cap, _ask(1, chain=(outer.hold.id,)))
    os.close(outer.fd)
    os.close(inner.fd)
    _lock_of(root, inner.hold.id).unlink()
    return inner.hold.id, dict, "is missing"


@pytest.mark.parametrize("make", [_stuck_missing, _stuck_unread, _stuck_container, _stuck_nested])
def test_a_wait_names_each_reservation_in_its_way_that_fr_cannot_judge(
    root: Path,
    make: Callable[[Path, Time], tuple[str, Callable[[], Processes | Unread], str]],
) -> None:
    t = Time()
    live = _granted(_compute(root, time=t), _ask(5))
    stuck, processes, why = make(root, t)
    said: list[str] = []
    try:
        got = _compute(root, time=t, processes=processes).claim(_ask(4), wait=5, report=_said(said))
    finally:
        os.close(live.fd)
    assert got.state == "waited-out"
    for line in (said[0], got.reason):
        assert "0 of 9 CPUs are free" in line
        assert stuck in line and why in line and f"`fr hosts release {stuck} --yes`" in line
        assert live.hold.id not in line
    assert stuck in [h["id"] for h in _ledger(root)["holds"]]


def test_a_wait_does_not_name_a_stuck_reservation_of_another_pool(root: Path) -> None:
    t = Time()
    cap = _compute(root, time=t)
    outer = _granted(cap, _ask(5, lowerable=False, workers=1))
    inside = _granted(cap, _ask(1, chain=(outer.hold.id,)))
    other = _granted(cap, _ask(4))
    os.close(inside.fd)
    _lock_of(root, inside.hold.id).unlink()
    try:
        host = cap.claim(_ask(4), wait=0, report=_said([]))
        assert host.state == "waited-out" and inside.hold.id not in host.reason
        nested = cap.claim(
            _ask(5, lowerable=False, chain=(outer.hold.id,)), wait=0, report=_said([])
        )
        assert nested.state == "waited-out" and inside.hold.id in nested.reason
    finally:
        _close((outer.fd, other.fd))


def test_a_container_command_is_told_of_the_stuck_one_in_the_runtime(root: Path) -> None:
    """It counts there also when it is nested in a live command of another pool."""
    t = Time()
    cap = _compute(root, time=t, container=lambda: 2)
    outer = _granted(cap, _ask(4, lowerable=False, workers=1))
    stuck = _granted(cap, _ask(2, lowerable=False, container=True, chain=(outer.hold.id,)))
    os.close(stuck.fd)
    try:
        got = cap.claim(_ask(2, lowerable=False, container=True), wait=0, report=_said([]))
        assert "container runtime's 2 CPUs" in got.reason and stuck.hold.id in got.reason
    finally:
        os.close(outer.fd)


# -- the ledger's own lock ----------------------------------------------------------------------


def _failing_lock(
    monkeypatch: pytest.MonkeyPatch, error: Exception, fails: Callable[[int], bool]
) -> None:
    """The host lock, raising *error* on each call whose number, from 1, *fails* names."""
    real, calls = host_compute_mod.exclusive_file_lock, [0]

    @contextmanager
    def lock(path: Path) -> Iterator[None]:
        calls[0] += 1
        if fails(calls[0]):
            raise error
        with real(path):
            yield

    monkeypatch.setattr(host_compute_mod, "exclusive_file_lock", lock)


@pytest.mark.parametrize(
    ("error", "why"),
    [
        (FileLockHeld("locked"), "capacity.lock is busy"),
        (FileLockUnconfirmed("its probe timed out"), "its probe timed out"),
    ],
)
def test_a_ledger_lock_that_cannot_be_had_later_is_the_reason_of_the_wait_not_its_end(
    root: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, why: str
) -> None:
    """l-errors-r3, l-errors-r4: said when it becomes the reason, each minute, and at the end."""
    t = Time()
    fds = _hold_all(root, t)
    try:
        _failing_lock(monkeypatch, error, lambda n: n > 1)
        said: list[tuple[float, str]] = []
        got = _compute(root, time=t).claim(
            _ask(4), wait=150, report=lambda line: said.append((t.mono, line))
        )
        assert got.state == "waited-out" and why in got.reason
        assert "CPUs are free" in said[0][1]
        assert [why in line for _, line in said[1:]] == [True] * 3
        first, second, third = (at for at, _ in said[1:])
        assert first == 3.0 and 60 <= second - first < 71 and 60 <= third - second < 71
    finally:
        _close(fds)


@pytest.mark.parametrize("error", [FileLockHeld("locked"), FileLockUnconfirmed("probe died")])
def test_a_claim_goes_on_after_one_round_without_the_ledger_lock(
    root: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    t = Time()
    fds = _hold_all(root, t)
    _failing_lock(monkeypatch, error, lambda n: n == 2)
    ask = _ask(4)

    def free_the_four() -> None:
        if len(t.sleeps) == 2:
            assert [w["id"] for w in _ledger(root)["waiters"]] == [ask.id]  # its place is kept
            os.close(fds[1])

    t.during = free_the_four
    got = _compute(root, time=t).claim(ask, wait=60, report=_said([]))
    assert got.grant is not None and LOCK_RETRY not in t.sleeps  # it never queues for the lock
    _close((fds[0], got.grant.fd))


def test_a_lock_that_cannot_be_confirmed_after_the_readings_does_not_end_the_claim(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = Time()
    ended = _granted(_compute(root, time=t), _ask(5))
    os.close(ended.fd)
    _failing_lock(monkeypatch, FileLockUnconfirmed("probe died"), lambda n: n == 2)
    got = _compute(root, time=t).claim(_ask(5), wait=60, report=_said([]))
    assert got.grant is not None
    os.close(got.grant.fd)


def test_the_first_round_waits_for_a_busy_ledger_lock(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = Time()
    _failing_lock(monkeypatch, FileLockHeld("locked"), lambda n: n <= 3)
    grant = _granted(_compute(root, time=t), _ask(2))
    assert t.sleeps == [LOCK_RETRY] * 3
    os.close(grant.fd)


def _counting(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    taken: list[Path] = []
    real = host_compute_mod.exclusive_file_lock

    def counted(path: Path) -> AbstractContextManager[None]:
        taken.append(path)
        return real(path)

    monkeypatch.setattr(host_compute_mod, "exclusive_file_lock", counted)
    return taken


def test_one_lock_per_round_while_no_hold_may_have_ended(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        taken = _counting(monkeypatch)
        reads: list[int] = []
        cap = _compute(root, time=t, processes=lambda: reads.append(1) or {})
        cap.claim(_ask(4), wait=30, report=_said([]))
        rounds = len(t.sleeps) + 1
        assert len(taken) == rounds + 1  # and one to leave the queue
        assert reads == []
    finally:
        _close(fds)


def test_a_lock_that_cannot_be_used_is_an_error(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.file_lock import FileLockError

    @contextmanager
    def broken(path: Path) -> Iterator[None]:
        raise FileLockError("filesystem does not enforce lock")
        yield

    monkeypatch.setattr(host_compute_mod, "exclusive_file_lock", broken)
    with pytest.raises(CapacityError, match="does not enforce"):
        _compute(root).claim(_ask(1), wait=0, report=_said([]))


# -- holds that end -----------------------------------------------------------------------------


def test_an_ended_hold_is_freed_after_two_readings_outside_the_lock(root: Path) -> None:
    t = Time()
    cap = _compute(root, time=t)
    a = cap.claim(_ask(5), wait=0, report=_said([]))
    b = cap.claim(_ask(4), wait=0, report=_said([]))
    assert a.grant is not None and b.grant is not None
    readings: list[bool] = []

    def processes() -> Processes:
        store = Store(root, "compute.json", dict, "", "", sleep=lambda s: None)  # type: ignore[arg-type]
        with store.locked(wait=False):  # the ledger lock is free while processes are read
            readings.append(True)
        return {}

    try:
        os.close(a.grant.fd)  # the first command ended
        waiter = _compute(root, time=t, processes=processes)
        got = waiter.claim(_ask(4), wait=0, report=_said([]))
        assert got.state == "granted" and got.grant is not None
        os.close(got.grant.fd)
        assert len(readings) == 2
        assert [h["id"] for h in _ledger(root)["holds"]] == [b.grant.hold.id, got.grant.hold.id]
        assert not (root / "compute" / f"{a.grant.hold.id}.lock").exists()
        assert (root / "compute" / f"{b.grant.hold.id}.lock").exists()  # a live one's never
    finally:
        os.close(b.grant.fd)


def test_a_carrier_in_one_reading_keeps_the_hold(root: Path) -> None:
    t = Time()
    cap = _compute(root, time=t)
    a = cap.claim(_ask(5), wait=0, report=_said([]))
    b = cap.claim(_ask(4), wait=0, report=_said([]))
    assert a.grant is not None and b.grant is not None
    seen = iter([{}, {4242: (a.grant.hold.id,)}])
    try:
        os.close(a.grant.fd)
        got = _compute(root, time=t, processes=lambda: next(seen, {})).claim(
            _ask(4), wait=0, report=_said([])
        )
        assert got.state == "waited-out"
        assert a.grant.hold.id in [h["id"] for h in _ledger(root)["holds"]]
    finally:
        os.close(b.grant.fd)


def test_a_hold_that_gets_a_nested_one_while_its_processes_are_read_is_kept(root: Path) -> None:
    t = Time()
    cap = _compute(root, time=t)
    a = cap.claim(_ask(5), wait=0, report=_said([]))
    assert a.grant is not None
    os.close(a.grant.fd)
    inner_fd: list[int] = []

    def processes() -> Processes:
        if not inner_fd:  # a command inside it, which sees it run, asks while it is read
            seen: Callable[[], Processes] = lambda: {4242: (a.grant.hold.id,)}  # noqa: E731
            inner = _compute(root, time=t, processes=seen).claim(
                _ask(1, chain=(a.grant.hold.id,)), wait=0, report=_said([])
            )
            assert inner.grant is not None
            inner_fd.append(inner.grant.fd)
        return {}

    try:
        snap = _compute(root, time=t, processes=processes).settle()
        assert a.grant.hold.id in [h.id for h in snap.holds]
        assert snap.alive[a.grant.hold.id].state == "running"
    finally:
        for fd in inner_fd:
            os.close(fd)


def test_a_gone_waiter_leaves_and_its_lock_file_is_removed(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)
    try:
        # a waiter that was killed: its entry is written, its lock is free
        gone = _ask(4)
        raw = _ledger(root)
        raw["waiters"] = [{**gone.model_dump(mode="json"), "since": T0.isoformat()}]
        (root / "compute.json").write_text(json.dumps(raw))
        lock = root / "compute" / f"{gone.id}.lock"
        os.close(os.open(lock, os.O_CREAT | os.O_RDWR, 0o600))
        snap = _compute(root, time=t).settle()
        assert snap.queue == ()
        assert not lock.exists()
        assert datetime.fromisoformat(_ledger(root)["left"][0]["since"]) == T0
    finally:
        _close(fds)


def test_a_waiter_whose_lock_file_is_missing_blocks_nobody(root: Path) -> None:
    """l-tests-r4: it holds no CPUs, and no operator could release it."""
    cap = _compute(root)
    holder = _granted(cap, _ask(5))
    gone = _ask(5, lowerable=False)
    raw = _ledger(root)
    raw["waiters"] = [{**gone.model_dump(mode="json"), "since": T0.isoformat()}]
    (root / "compute.json").write_text(json.dumps(raw))
    got = _granted(cap, _ask(1))
    assert _ledger(root)["waiters"] == []
    _close((holder.fd, got.fd))


def test_a_sweep_never_removes_the_lock_file_of_a_claimer_that_is_not_in_the_ledger_yet(
    root: Path,
) -> None:
    """l-tests-r5: another fr frees and sweeps while the claimer reads the processes."""
    t = Time()
    cap = _compute(root, time=t)
    ended = _granted(cap, _ask(2))
    os.close(ended.fd)
    ask = _ask(1)

    def processes() -> Processes:
        _compute(root, time=t).settle()
        assert not _lock_of(root, ended.hold.id).exists() and _lock_of(root, ask.id).exists()
        return {}

    got = _granted(_compute(root, time=t, processes=processes), ask)
    assert cap.settle().alive[ask.id].state == "running"
    os.close(got.fd)


def test_a_hold_with_a_missing_lock_file_that_a_process_carries_is_running(root: Path) -> None:
    cap = _compute(root)
    grant = _granted(cap, _ask(2))
    _lock_of(root, grant.hold.id).unlink()
    alive = _compute(root, processes=lambda: {7: (grant.hold.id,)}).settle().alive[grant.hold.id]
    assert (alive.state, alive.pids) == ("running", (7,))
    os.close(grant.fd)


def test_a_hold_with_a_missing_lock_file_and_a_nested_one_is_running(root: Path) -> None:
    cap = _compute(root)
    outer = _granted(cap, _ask(4, workers=1))
    inner = _granted(cap, _ask(1, chain=(outer.hold.id,)))
    os.close(outer.fd)
    _lock_of(root, outer.hold.id).unlink()
    alive = cap.settle().alive[outer.hold.id]
    assert alive.state == "running" and alive.nested == (inner.hold.id,)
    os.close(inner.fd)


def test_the_runtime_is_asked_when_only_a_waiter_needs_a_container(root: Path) -> None:
    waiter = _ask(4, container=True, lowerable=False)
    root.mkdir()
    (root / "compute").mkdir()
    fd = os.open(_lock_of(root, waiter.id), os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    entry = {**waiter.model_dump(mode="json"), "since": T0.isoformat()}
    raw = {"version": 1, "holds": [], "waiters": [entry], "left": []}
    (root / "compute.json").write_text(json.dumps(raw))
    ((_, _, why),) = _compute(root, container=lambda: 2).settle().queue
    assert "container runtime's 2 CPUs" in why
    os.close(fd)


# -- a claim that is given up -------------------------------------------------------------------


def test_a_claim_given_up_while_the_ledger_cannot_be_written_ends_by_itself(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r7: the interrupt is what the caller sees, and the lock file stays, or the hold
    would be unknown for good."""

    def full(*_a: object) -> None:
        raise CapacityError("No space left on device")

    ask = _ask(2)
    with monkeypatch.context() as patched:

        def interrupted(self: FileHostCompute, ledger: object) -> None:
            patched.setattr(Store, "write", full)
            raise KeyboardInterrupt

        patched.setattr(FileHostCompute, "_sweep", interrupted)
        with pytest.raises(KeyboardInterrupt):
            _compute(root).claim(ask, wait=0, report=_said([]))
    assert _lock_of(root, ask.id).exists()
    assert [h.id for h in _compute(root).settle().freed] == [ask.id]


@pytest.mark.parametrize("container", [False, True])
def test_a_line_that_cannot_be_said_after_the_grant_frees_it(root: Path, container: bool) -> None:
    """l-errors-r2: stderr is closed, and nothing was started."""

    def closed(line: str) -> None:
        raise BrokenPipeError(32, "Broken pipe")

    cap = _compute(root, memory=lambda: Unread(reason="sysctl failed"))
    ask = _ask(4, container=container)
    with pytest.raises(BrokenPipeError):
        take(cap, ask, 0, closed)
    assert _ledger(root)["holds"] == [] and not _lock_of(root, ask.id).exists()


def test_the_end_of_a_claim_never_fails_on_a_ledger_it_cannot_use(root: Path) -> None:
    cap = _compute(root)
    grant = _granted(cap, _ask(2))
    (root / "compute.json").write_text("not json")
    cap.end(grant)
    assert (root / "compute.json").read_text() == "not json"


# -- text that is not UTF-8 (l-errors-r8) ---------------------------------------------------------


def test_a_command_line_that_is_not_utf_8_is_reserved_and_kept_apart_from_its_like(
    root: Path,
) -> None:
    def ask(name: bytes) -> ComputeAsk:
        text = os.fsdecode(name)
        return ask_for(
            [text],
            {},
            f"/work/{text}",
            command=text,
            tool=None,
            asked=1,
            lowerable=False,
            workers=1,
        )

    one, other = ask(b"a\xff"), ask(b"a\xfe")
    assert one.key != other.key
    grant = _granted(_compute(root), one)
    (hold,) = _ledger(root)["holds"]
    assert hold["command"] == "a?" and hold["directory"] == "/work/a?"
    os.close(grant.fd)


def test_a_working_directory_that_is_gone_is_a_capacity_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    with pytest.raises(CapacityError, match="working directory"):
        working_directory()


# -- release ------------------------------------------------------------------------------------


def test_a_release_looks_again_under_the_lock(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """l-tests-r7: a nested command that started since then keeps its outer hold."""
    cap = _compute(root)
    outer = _granted(cap, _ask(4, workers=1))
    os.close(outer.fd)
    _lock_of(root, outer.hold.id).unlink()
    real, inner = FileHostCompute.settle, []

    def settle(self: FileHostCompute) -> object:
        snap = real(self)
        inner.append(_granted(cap, _ask(1, chain=(outer.hold.id,))))
        return snap

    monkeypatch.setattr(FileHostCompute, "settle", settle)
    with pytest.raises(ReleaseRefused, match="changed meanwhile"):
        cap.release(outer.hold.id)
    assert outer.hold.id in [h["id"] for h in _ledger(root)["holds"]]
    os.close(inner[0].fd)


def test_a_released_hold_leaves_no_lock_file(root: Path) -> None:
    cap = _compute(root)
    grant = _granted(cap, _ask(2, container=True))
    os.close(grant.fd)  # its fr was killed
    cap.release(grant.hold.id)
    assert list((root / "compute").iterdir()) == []


def test_release_refuses_a_running_hold_frees_an_unknown_one(root: Path) -> None:
    t = Time()
    cap = _compute(root, time=t)
    got = cap.claim(_ask(2), wait=0, report=_said([]))
    assert got.grant is not None
    hold = got.grant.hold
    try:
        with pytest.raises(ReleaseRefused, match="runs"):
            cap.release(hold.id)
    finally:
        os.close(got.grant.fd)
    (root / "compute" / f"{hold.id}.lock").unlink()  # unknown: its lock file is missing
    snap = cap.look()
    assert snap.alive[hold.id].state == "unknown"
    assert snap.release_command(hold) == f"fr hosts release {hold.id} --yes"
    released = cap.release(hold.id)
    assert released.hold.id == hold.id and released.how == "released"
    assert _ledger(root)["holds"] == []


def test_release_refuses_a_hold_with_a_nested_one(root: Path) -> None:
    cap = _compute(root)
    outer = cap.claim(_ask(4), wait=0, report=_said([]))
    assert outer.grant is not None
    os.close(outer.grant.fd)
    (root / "compute" / f"{outer.grant.hold.id}.lock").unlink()
    inner = cap.claim(_ask(1, chain=(outer.grant.hold.id,)), wait=0, report=_said([]))
    assert inner.grant is not None
    try:
        with pytest.raises(ReleaseRefused, match=inner.grant.hold.id):
            cap.release(outer.grant.hold.id)
    finally:
        os.close(inner.grant.fd)


def test_release_of_an_ended_hold_says_it_ended(root: Path) -> None:
    cap = _compute(root)
    got = cap.claim(_ask(2), wait=0, report=_said([]))
    assert got.grant is not None
    os.close(got.grant.fd)
    assert cap.release(got.grant.hold.id).how == "ended"
    with pytest.raises(ReleaseRefused, match="no CPU reservation"):
        cap.release(got.grant.hold.id)


def test_a_container_command_that_returned_is_freed(root: Path) -> None:
    cap = _compute(root)
    got = cap.claim(_ask(2, container=True), wait=0, report=_said([]))
    assert got.grant is not None
    cap.returned(got.grant)
    assert _ledger(root)["holds"] == []
    assert not (root / "compute" / f"{got.grant.hold.id}.lock").exists()


def test_a_container_hold_whose_fr_was_ended_is_unknown(root: Path) -> None:
    cap = _compute(root)
    got = cap.claim(_ask(2, container=True), wait=0, report=_said([]))
    assert got.grant is not None
    os.close(got.grant.fd)
    snap = cap.settle()
    assert snap.alive[got.grant.hold.id].state == "unknown"


# -- the session ledger beside it ---------------------------------------------------------------


def test_capacity_json_keeps_its_bytes_and_sessions_reserve_beside_cpus(root: Path) -> None:
    calm = Sample(load=0.1, memory=0.6, container=Container(cpus=8, memory=16 * 1024**3))
    sessions = FileHostCapacity(
        root=root,
        slots=lambda: Slots(count=2, source="test"),
        sample=lambda: calm,
        answers=lambda holders: {h.token: Answer("present") for h in holders},
        clock=lambda: T0,
        sleep=lambda s: None,
    )

    def request(item: str) -> Request:
        return Request(
            session=SessionRef(runner="herdr", item=f"o/r/{item}"),
            container=False,
            owner="t",
            place=None,
        )

    assert sessions.reserve(request("a")).state == "reserved"
    before = (root / "capacity.json").read_bytes()
    t = Time()
    fds = _hold_all(root, t)
    try:
        _compute(root, time=t).claim(_ask(4), wait=10, report=_said([]))
        assert (root / "capacity.json").read_bytes() == before
        assert sessions.reserve(request("b")).state == "reserved"
    finally:
        _close(fds)


# -- real processes race for the last CPU -------------------------------------------------------


def _race(root: str, n: int, barrier: object, out: object) -> None:
    import time

    from fr.capacity.alive import read_processes
    from fr.capacity.host_compute import FileHostCompute

    cap = FileHostCompute(
        Path(root),
        budget=_budget(),
        container=lambda: Unread(reason="no docker"),
        memory=lambda: 0.6,
        processes=read_processes,
        clock=lambda: datetime.now(UTC),
        sleep=time.sleep,
    )
    barrier.wait()  # type: ignore[attr-defined]
    got = cap.claim(_ask(1, lowerable=False, id=f"cpu-{n + 0xA000:016x}"), wait=0, report=print)
    total = sum(h["granted"] for h in _ledger(Path(root))["holds"] if h["parent"] is None)
    out.put((got.state, total))  # type: ignore[attr-defined]
    barrier.wait()  # type: ignore[attr-defined] - hold until every racer has answered


def test_processes_released_together_race_for_the_last_cpu(root: Path) -> None:
    keepers = [_compute(root).claim(_ask(n), wait=0, report=_said([])) for n in (5, 3)]
    fds = tuple(k.grant.fd for k in keepers if k.grant is not None)
    assert len(fds) == 2
    ctx = multiprocessing.get_context("spawn")
    barrier, out = ctx.Barrier(4), ctx.Queue()
    procs = [ctx.Process(target=_race, args=(str(root), n, barrier, out)) for n in range(4)]
    try:
        for p in procs:
            p.start()
        answers = [out.get(timeout=60) for _ in procs]
        for p in procs:
            p.join(60)
        assert all(p.exitcode == 0 for p in procs)
        assert sorted(s for s, _ in answers) == [
            "granted",
            "waited-out",
            "waited-out",
            "waited-out",
        ]
        assert all(total <= 9 for _, total in answers)
    finally:
        for p in procs:
            if p.is_alive():
                p.kill()
                p.join(10)
        _close(fds)


def test_look_leaves_the_ledger_and_every_lock_file_as_they_are(root: Path) -> None:
    cap = _compute(root)
    got = cap.claim(_ask(2), wait=0, report=_said([]))
    assert got.grant is not None
    os.close(got.grant.fd)  # ended: the next settle frees it
    lock = root / "compute" / f"{got.grant.hold.id}.lock"
    before = (root / "compute.json").read_bytes()
    snap = cap.look()
    assert [h.id for h in snap.freed] == [got.grant.hold.id]
    assert (root / "compute.json").read_bytes() == before and lock.exists()
    assert [h.id for h in cap.settle().freed] == [got.grant.hold.id]
    assert not lock.exists()


# -- what may end, and when (review p1-r1 to p1-r4, p1-r12, p1-r17) ------------------------------


def test_a_returned_container_command_keeps_its_hold_while_a_nested_one_runs(root: Path) -> None:
    cap = _compute(root)
    outer = cap.claim(_ask(5, lowerable=False, container=True, workers=1), wait=0, report=_said([]))
    assert outer.grant is not None
    inner = cap.claim(
        _ask(5, lowerable=False, chain=(outer.grant.hold.id,)), wait=0, report=_said([])
    )
    assert inner.grant is not None
    cap.returned(outer.grant)
    try:
        snap = cap.settle()
        assert {h.id for h in snap.holds} == {outer.grant.hold.id, inner.grant.hold.id}
        assert snap.alive[outer.grant.hold.id].state == "running"
        other = cap.claim(_ask(5, lowerable=False), wait=0, report=_said([]))
        assert other.state == "waited-out" and "4 of 9 CPUs are free" in other.reason
    finally:
        os.close(inner.grant.fd)
    snap = cap.settle()  # the inner one ended: the returned outer one ends with it
    assert snap.holds == () and {h.id for h in snap.freed} == {
        outer.grant.hold.id,
        inner.grant.hold.id,
    }


def test_an_outer_and_its_nested_hold_that_both_ended_are_freed_in_one_pass(root: Path) -> None:
    cap = _compute(root)
    outer = cap.claim(_ask(5, lowerable=False, workers=1), wait=0, report=_said([]))
    assert outer.grant is not None
    inner = cap.claim(
        _ask(2, lowerable=False, chain=(outer.grant.hold.id,)), wait=0, report=_said([])
    )
    assert inner.grant is not None
    os.close(inner.grant.fd)
    os.close(outer.grant.fd)
    got = cap.claim(_ask(5, lowerable=False), wait=0, report=_said([]))
    assert got.state == "granted", got.reason
    assert got.grant is not None
    os.close(got.grant.fd)


def test_settle_never_frees_a_hold_whose_lock_was_held_when_its_processes_were_read(
    root: Path,
) -> None:
    cap = _compute(root)
    got = cap.claim(_ask(2), wait=0, report=_said([]))
    assert got.grant is not None
    calls: list[int] = []

    def processes() -> Processes:
        calls.append(1)
        if len(calls) == 2:  # its launcher drops the lock once both readings are taken
            os.close(got.grant.fd)  # type: ignore[union-attr]
        return {}

    other = cap.claim(_ask(1), wait=0, report=_said([]))  # a free lock elsewhere: readings run
    assert other.grant is not None
    os.close(other.grant.fd)
    snap = _compute(root, processes=processes).settle()
    assert got.grant.hold.id in {h.id for h in snap.holds}
    assert snap.alive[got.grant.hold.id].state == "running"


def test_an_interrupt_right_after_the_grant_is_written_leaves_no_hold(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = FileHostCompute._sweep
    raised: list[int] = []

    def interrupted(self: FileHostCompute, ledger: object) -> None:
        if not raised:
            raised.append(1)
            raise KeyboardInterrupt
        real(self, ledger)  # type: ignore[arg-type]

    monkeypatch.setattr(FileHostCompute, "_sweep", interrupted)
    ask = _ask(2)
    with pytest.raises(KeyboardInterrupt):
        _compute(root).claim(ask, wait=0, report=_said([]))
    raw = _ledger(root)
    assert ask.id not in [h["id"] for h in raw["holds"]] + [w["id"] for w in raw["waiters"]]
    assert not (root / "compute" / f"{ask.id}.lock").exists()


def test_a_waiter_reads_the_budget_every_round_and_the_container_runtime_once(root: Path) -> None:
    t = Time()
    fds = _hold_all(root, t)  # 5 + 4 of 9
    budget = [9]
    asked: list[int] = []

    def container() -> int:
        asked.append(1)
        return 8

    def lower_it() -> None:
        if budget[0] == 9:
            os.close(fds[1])  # the 4 end ...
            budget[0] = 6  # ... and the operator lowers the budget to 6: 1 is free

    t.during = lower_it
    cap = FileHostCompute(
        root,
        budget=lambda: Budget(budget[0], 5, "test", "test", Path("/cfg/compute.yaml")),
        container=container,
        memory=lambda: 0.6,
        processes=dict,
        clock=lambda: t.now,
        sleep=t.sleep,
        monotonic=lambda: t.mono,
        rand=lambda: 0.0,
    )
    try:
        got = cap.claim(_ask(2, container=True), wait=60, report=_said([]))
        assert got.grant is not None and got.grant.hold.granted == 1
        os.close(got.grant.fd)
        assert asked == [1]
    finally:
        os.close(fds[0])


def test_a_wait_of_many_hours_ends_without_an_overflow(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import nullcontext

    t = Time()
    fds = _hold_all(root, t)
    monkeypatch.setattr(host_compute_mod, "exclusive_file_lock", lambda path: nullcontext())
    try:
        got = _compute(root, time=t).claim(_ask(4), wait=28_000, report=_said([]))
        assert got.state == "waited-out" and max(t.sleeps) <= 10.0
    finally:
        _close(fds)
