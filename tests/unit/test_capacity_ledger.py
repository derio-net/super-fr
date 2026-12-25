"""The host ledger under its lock (spec 2026-12-batch-host-capacity R1-R3, R10)."""

from __future__ import annotations

import multiprocessing
import stat
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr import file_lock
from fr.capacity import ledger as ledger_mod
from fr.capacity.ledger import FileHostCapacity, ledger_dir
from fr.capacity.model import (
    CapacityError,
    Container,
    Holder,
    NoSlot,
    Request,
    Sample,
    SessionRef,
    Slots,
)
from fr.capacity.sessions import Answer

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
CALM = Sample(load=0.1, memory=0.6, container=Container(cpus=8, memory=16 * 1024**3))

Answers = Callable[[Sequence[Holder]], Mapping[str, Answer]]


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def tick(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class Said:
    """A fake runner: what it says per item, and a hook run while it is being asked."""

    def __init__(self, default: str = "present") -> None:
        self.state: dict[str, str] = {}
        self.default = default
        self.during: Callable[[], None] | None = None
        self.calls = 0

    def __call__(self, holders: Sequence[Holder]) -> dict[str, Answer]:
        self.calls += 1
        if self.during is not None:
            hook, self.during = self.during, None
            hook()
        return {
            h.token: Answer(self.state.get(h.session.item, self.default), "fake")  # type: ignore[arg-type]
            for h in holders
        }


def _req(item: str, container: bool = False) -> Request:
    return Request(
        session=SessionRef(runner="herdr", item=item), container=container, owner="t", place=None
    )


def _cap(
    root: Path, said: Said, clock: Clock, slots: int = 1, sleeps: list[float] | None = None
) -> FileHostCapacity:
    return FileHostCapacity(
        root=root,
        slots=lambda: Slots(count=slots, source="test"),
        sample=lambda: CALM,
        answers=said,
        clock=clock,
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    )


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "host"


# -- one slot, many callers ---------------------------------------------------------------


def _race(root: str, item: str, barrier: object, out: object) -> None:
    import time

    cap = FileHostCapacity(
        root=Path(root),
        slots=lambda: Slots(count=1, source="test"),
        sample=lambda: CALM,
        answers=lambda holders: {h.token: Answer("present") for h in holders},
        clock=lambda: datetime.now(UTC),
        sleep=time.sleep,
    )
    barrier.wait()  # type: ignore[attr-defined]
    out.put(cap.reserve(_req(item)).state)  # type: ignore[attr-defined]


def test_four_processes_race_for_one_slot_and_one_wins(root: Path) -> None:
    ctx = multiprocessing.get_context("spawn")
    barrier, out = ctx.Barrier(4), ctx.Queue()
    procs = [ctx.Process(target=_race, args=(str(root), f"i{n}", barrier, out)) for n in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
    assert all(p.exitcode == 0 for p in procs)
    states = sorted(out.get(timeout=5) for _ in procs)
    assert states == ["reserved", "wait", "wait", "wait"]
    snapshot = _cap(root, Said(), Clock()).settle()
    assert len(snapshot.holders) == 1 and len(snapshot.queue) == 3


# -- the lock and the file ----------------------------------------------------------------


def test_a_held_lock_is_retried_then_refused(root: Path) -> None:
    sleeps: list[float] = []
    cap = _cap(root, Said(), Clock(), sleeps=sleeps)
    with file_lock.exclusive_file_lock(root / "capacity.lock"):
        with pytest.raises(CapacityError, match="capacity.lock"):
            cap.reserve(_req("a"))
    assert sleeps == [0.2] * 50
    assert not (root / "capacity.json").exists()


@pytest.mark.parametrize(
    "error",
    [
        file_lock.FileLockError("filesystem does not enforce lock"),
        file_lock.FileLockUnconfirmed("probe died"),
    ],
)
def test_an_unusable_lock_is_refused_at_once(
    root: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    @contextmanager
    def broken(path: Path) -> Iterator[None]:
        raise error
        yield

    monkeypatch.setattr(ledger_mod, "exclusive_file_lock", broken)
    sleeps: list[float] = []
    with pytest.raises(CapacityError, match=str(error)):
        _cap(root, Said(), Clock(), sleeps=sleeps).reserve(_req("a"))
    assert sleeps == []


def test_an_unsafe_lock_is_refused_at_once_and_left_as_it_is(root: Path) -> None:
    """2026-12-batch-forge-writes R2: a link at the lock path is no lock to wait on."""
    root.mkdir()
    target = root.parent / "elsewhere"
    target.write_text("keep")
    (root / "capacity.lock").symlink_to(target)
    sleeps: list[float] = []
    with pytest.raises(CapacityError, match="capacity.lock"):
        _cap(root, Said(), Clock(), sleeps=sleeps).reserve(_req("a"))
    assert sleeps == [] and target.read_text() == "keep"
    assert not (root / "capacity.json").exists()


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"version": 1, "holders": [], "waiters": [], "spare": 1}',
        '{"version": 2, "holders": [], "waiters": []}',
        "{}",
        '{"version": 1, "waiters": []}',
        '{"version": 1, "holders": []}',
        '{"holders": [], "waiters": []}',
    ],
)
def test_a_broken_ledger_is_refused_and_left_as_it_is(root: Path, text: str) -> None:
    root.mkdir()
    (root / "capacity.json").write_text(text)
    with pytest.raises(CapacityError, match=r"capacity.json.*(moved aside|upgrade fr)"):
        _cap(root, Said(), Clock()).reserve(_req("a"))
    assert (root / "capacity.json").read_text() == text


def test_a_ledger_that_cannot_be_read_is_not_an_empty_one(root: Path) -> None:
    root.mkdir()
    (root / "capacity.json").write_bytes(b"\xff\xfe")
    with pytest.raises(CapacityError, match=r"capacity.json cannot be read.*moved aside"):
        _cap(root, Said(), Clock()).reserve(_req("a"))
    assert (root / "capacity.json").read_bytes() == b"\xff\xfe"


def test_a_newer_ledger_is_named_as_such(root: Path) -> None:
    root.mkdir()
    (root / "capacity.json").write_text('{"version": 2}')
    with pytest.raises(CapacityError, match="newer fr"):
        _cap(root, Said(), Clock()).settle()


def test_the_ledger_is_private(root: Path) -> None:
    _cap(root, Said(), Clock()).reserve(_req("a"))
    assert stat.S_IMODE((root / "capacity.json").stat().st_mode) == 0o600


def test_ledger_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("FR_HOST_CACHE_DIR", str(tmp_path / "x"))
    assert ledger_dir() == tmp_path / "x"
    monkeypatch.delenv("FR_HOST_CACHE_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ledger_dir() == tmp_path / ".cache" / "fr" / "host"


# -- settle: when an absent ends a slot ---------------------------------------------------


def test_absent_before_launch_over_keeps_the_slot_until_15_minutes(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    assert cap.reserve(_req("a")).state == "reserved"
    clock.tick(minutes=14)
    assert len(cap.settle().holders) == 1
    clock.tick(minutes=1)
    snap = cap.settle()
    assert snap.holders == () and [h.session.item for h in snap.freed] == ["a"]


def test_absent_after_launch_over_frees_the_slot(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    holder = cap.reserve(_req("a")).holder
    assert holder is not None
    assert cap.launch_over(holder).note is None
    assert cap.settle().holders == ()


def test_the_15_minutes_count_to_when_the_asking_began(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    cap.reserve(_req("a"))
    clock.tick(minutes=14, seconds=59)
    said.during = lambda: clock.tick(minutes=5)  # the runner takes long to answer
    assert len(cap.settle().holders) == 1


def test_an_answer_asked_before_launch_over_ran_frees_nothing(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    holder = cap.reserve(_req("a")).holder
    assert holder is not None
    clock.tick(minutes=20)  # past the window, so only the interleaving keeps it
    said.during = lambda: cap.launch_over(holder)
    snap = cap.settle()
    assert [h.token for h in snap.holders] == [holder.token]
    assert snap.holders[0].launched_at == clock.now
    assert snap.answers == {}  # the answer that no longer applies is not reported either
    assert cap.settle().holders == ()  # asked after launch_over: now it counts


def test_an_answer_for_a_released_and_reserved_again_token_frees_nothing(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    old = cap.reserve(_req("a")).holder
    assert old is not None
    launched = cap.launch_over(old).holder
    fresh: list[Holder] = []

    def again() -> None:
        cap.release(launched)
        new = cap.reserve(_req("a")).holder
        assert new is not None
        fresh.append(new)

    said.during = again
    snap = cap.settle()
    assert [h.token for h in snap.holders] == [fresh[0].token]


def test_runners_are_asked_with_the_lock_free(root: Path) -> None:
    said, clock = Said("present"), Clock()
    cap = _cap(root, said, clock)
    cap.reserve(_req("a"))

    def take_the_lock() -> None:
        with file_lock.exclusive_file_lock(root / "capacity.lock"):
            pass

    said.during = take_the_lock
    assert len(cap.settle().holders) == 1
    assert said.during is None


def test_elsewhere_never_starts_the_hour(root: Path) -> None:
    said, clock = Said("elsewhere"), Clock()
    cap = _cap(root, said, clock)
    cap.reserve(_req("a"))
    clock.tick(hours=2)
    assert cap.settle().holders[0].silent_since is None
    clock.tick(hours=2)
    said.default = "silent"
    snap = cap.settle()
    assert snap.holders[0].silent_since == clock.now
    assert not snap.proposes_release(snap.holders[0])


def test_silent_sets_silent_since_once_and_an_answer_clears_it(root: Path) -> None:
    said, clock = Said("silent"), Clock()
    cap = _cap(root, said, clock)
    cap.reserve(_req("a"))
    first = clock.now
    said.during = lambda: clock.tick(seconds=30)
    assert cap.settle().holders[0].silent_since == first
    clock.tick(minutes=10)
    (holder,) = cap.settle().holders
    assert holder.silent_since == first and holder.silent_reason == "fake"
    said.default = "elsewhere"
    clock.tick(minutes=10)
    assert cap.settle().holders[0].silent_since == first  # elsewhere leaves the hour alone
    said.default = "present"
    (holder,) = cap.settle().holders
    assert holder.silent_since is None and holder.silent_reason is None


def test_release_is_proposed_after_an_hour_of_silence_or_at_once_when_the_server_is_gone(
    root: Path,
) -> None:
    said, clock = Said("silent"), Clock()
    cap = _cap(root, said, clock)
    cap.reserve(_req("a"))
    snap = cap.settle()
    assert not snap.proposes_release(snap.holders[0])
    clock.tick(minutes=59)
    snap = cap.settle()
    assert not snap.proposes_release(snap.holders[0])
    clock.tick(minutes=1)
    snap = cap.settle()
    assert snap.proposes_release(snap.holders[0])
    said.default = "elsewhere"
    snap = cap.settle()
    assert not snap.proposes_release(snap.holders[0])
    said.default = "server-gone"
    snap = cap.settle()
    assert snap.proposes_release(snap.holders[0]) and len(snap.holders) == 1


# -- reserve settles ----------------------------------------------------------------------


def test_reserve_on_a_full_ledger_takes_the_slot_of_an_ended_session(root: Path) -> None:
    said, clock = Said("present"), Clock()
    cap = _cap(root, said, clock)
    holder = cap.reserve(_req("a")).holder
    assert holder is not None
    cap.launch_over(holder)
    said.state["a"] = "absent"
    adm = cap.reserve(_req("b"))
    assert adm.state == "reserved"
    assert [h.session.item for h in cap.settle().holders] == ["b"]


def test_reserve_takes_the_container_place_of_an_ended_session(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = Said("present")
    cap = _cap(root, said, Clock(), slots=4)
    small = Sample(load=0.1, memory=0.6, container=Container(cpus=1, memory=1024**3))
    monkeypatch.setattr(cap, "_sample", lambda: small)
    holder = cap.reserve(_req("a", container=True)).holder
    assert holder is not None
    cap.launch_over(holder)
    assert cap.reserve(_req("b", container=True)).cause == "container"
    said.state["a"] = "absent"
    assert cap.reserve(_req("b", container=True)).state == "reserved"


@pytest.mark.parametrize("asker", ["a", "b"])
def test_a_caller_blocked_by_a_stuck_slot_is_told_why_and_how_to_free_it(
    root: Path, asker: str
) -> None:
    cap = _cap(root, Said("server-gone"), Clock())
    assert cap.reserve(_req("a")).notes == ()
    adm = cap.reserve(_req(asker))
    assert adm.state == ("held" if asker == "a" else "wait")
    (note,) = adm.notes
    assert "herdr a is stuck: fake" in note and "fr hosts release a --yes" in note


@pytest.mark.parametrize("state", ["silent", "elsewhere"])
def test_a_caller_is_told_at_once_that_a_runner_cannot_answer(root: Path, state: str) -> None:
    cap = _cap(root, Said(state), Clock())
    cap.reserve(_req("a"))
    (note,) = cap.reserve(_req("b")).notes
    assert "herdr a is kept" in note and "fake" in note and "fr hosts release" not in note


def test_a_caller_is_not_told_of_a_stuck_slot_that_does_not_block_it(root: Path) -> None:
    said = Said("present")
    cap = _cap(root, said, Clock(), slots=2)
    cap.reserve(_req("a"))
    cap.reserve(_req("b"))
    said.state["a"] = "server-gone"
    assert cap.reserve(_req("b")).notes == ()


def test_a_retry_after_a_failed_launch_reserves_again_while_slots_are_free(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock, slots=2)
    first = cap.reserve(_req("a")).holder
    assert first is not None
    cap.launch_over(first)  # the launch failed: no session ever started
    again = cap.reserve(_req("a"))
    assert again.state == "reserved"
    assert again.holder is not None and again.holder.token != first.token


def test_a_retry_while_the_session_runs_is_held(root: Path) -> None:
    said, clock = Said("present"), Clock()
    cap = _cap(root, said, clock, slots=2)
    first = cap.reserve(_req("a")).holder
    assert first is not None
    cap.launch_over(first)
    again = cap.reserve(_req("a"))
    assert again.state == "held" and again.holder is not None
    assert again.holder.token == first.token
    assert said.calls == 1


def test_a_busy_host_does_not_ask_the_runners(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = FileHostCapacity(
        root=root,
        slots=lambda: Slots(count=1, source="test"),
        sample=lambda: Sample(load=9.0, memory=0.6, container=CALM.container),
        answers=said,
        clock=clock,
        sleep=lambda s: None,
    )
    assert cap.reserve(_req("a")).cause == "busy"
    assert said.calls == 0


# -- launch_over and release --------------------------------------------------------------


def test_launch_over_records_a_lapsed_slot_again_above_the_limit(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock)
    late = cap.reserve(_req("a")).holder
    assert late is not None
    clock.tick(minutes=16)
    assert cap.reserve(_req("b")).state == "reserved"  # a's slot lapsed and b took it
    said.default = "present"
    done = cap.launch_over(late)
    assert done.note is not None and "lapsed" in done.note and "2 of 1" in done.note
    assert sorted(h.session.item for h in cap.settle().holders) == ["a", "b"]


def test_launch_over_records_a_lapsed_slot_again_within_the_limit(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock, slots=2)
    late = cap.reserve(_req("a")).holder
    assert late is not None
    clock.tick(minutes=16)
    assert cap.settle().holders == ()
    done = cap.launch_over(late)
    assert done.note is not None and "lapsed" in done.note and "above" not in done.note
    assert done.holder.token == late.token and done.holder.launched_at == clock.now


def test_launch_over_leaves_another_slot_of_the_session_alone(root: Path) -> None:
    said, clock = Said("absent"), Clock()
    cap = _cap(root, said, clock, slots=2)
    old = cap.reserve(_req("a")).holder
    assert old is not None
    clock.tick(minutes=16)
    new = cap.reserve(_req("a")).holder  # held, settled, reserved again
    assert new is not None and new.token != old.token
    done = cap.launch_over(old)
    assert done.note is not None and "left as it is" in done.note
    assert done.holder.token == new.token and done.holder.launched_at is None
    said.default = "present"
    assert [h.token for h in cap.settle().holders] == [new.token]


def test_release_drops_one_holder_by_its_token(root: Path) -> None:
    said, clock = Said("present"), Clock()
    cap = _cap(root, said, clock, slots=2)
    a = cap.reserve(_req("a")).holder
    cap.reserve(_req("b"))
    assert a is not None
    with pytest.raises(NoSlot):
        cap.release(a.model_copy(update={"token": "another-token"}))
    assert cap.release(a) == a
    assert [h.session.item for h in cap.settle().holders] == ["b"]
    with pytest.raises(NoSlot):
        cap.release(a)


def test_release_refuses_a_slot_whose_launch_ended_since_it_was_read(root: Path) -> None:
    cap = _cap(root, Said("absent"), Clock())
    holder = cap.reserve(_req("a")).holder
    assert holder is not None
    cap.launch_over(holder)
    with pytest.raises(NoSlot, match="ask again"):
        cap.release(holder)
    assert '"a"' in (root / "capacity.json").read_text()


# -- files that cannot be used ------------------------------------------------------------


def test_a_directory_that_cannot_be_made_is_a_capacity_error(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    with pytest.raises(CapacityError, match=r"capacity.lock.*FR_HOST_CACHE_DIR"):
        _cap(tmp_path / "file" / "host", Said(), Clock()).reserve(_req("a"))


def test_a_ledger_that_cannot_be_written_grants_nothing(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object, **kw: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ledger_mod, "write_text_atomic", full)
    with pytest.raises(CapacityError, match="No space left"):
        _cap(root, Said(), Clock()).reserve(_req("a"))
