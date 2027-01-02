"""`compute/<id>.use.json` and what `fr hosts capacity` reads of it (spec
2027-01-batch-custom-compute-budget R9, R12, R13)."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.capacity.compute_config import Budget
from fr.capacity.host_compute import FileHostCompute, _unlink_free, ask_for
from fr.capacity.use import Use
from fr.capacity.use_file import hold_use_lock, read_use, use_json, use_lock, write_use

T0 = datetime(2027, 1, 1, 9, 0, tzinfo=UTC)
ID = "cpu-00000000000000a1"


@pytest.fixture
def locks(tmp_path: Path) -> Path:
    path = tmp_path / "compute"
    path.mkdir(mode=0o700)
    return path


@pytest.fixture
def held(locks: Path) -> Iterator[int]:
    fd = hold_use_lock(locks, ID)
    assert fd is not None
    yield fd
    os.close(fd)


def _write(locks: Path, use: Use, at: datetime = T0, interval: float = 10.0) -> None:
    write_use(locks, ID, use, window=60, interval=interval, now=at)


def test_a_written_use_is_read_back_while_its_helper_lives(locks: Path, held: int) -> None:
    _write(locks, Use("over", used=4.2, seconds=60, over_for=180))
    got = read_use(locks, ID, T0 + timedelta(seconds=5))
    assert got == Use("over", used=4.2, seconds=60, over_for=185)
    assert stat.S_IMODE(use_json(locks, ID).stat().st_mode) == 0o600


def test_the_file_is_closed_world_with_version_1(locks: Path, held: int) -> None:
    _write(locks, Use("within", used=0.5, seconds=60))
    data = json.loads(use_json(locks, ID).read_text())
    assert data["version"] == 1
    data["extra"] = 1
    use_json(locks, ID).write_text(json.dumps(data))
    got = read_use(locks, ID, T0)
    assert got is not None and got.state == "unknown" and "cannot be read" in got.reason


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("{", "cannot be read"),
        ('{"version": 2}', "newer fr"),
    ],
)
def test_a_broken_or_newer_file_is_unknown(locks: Path, held: int, text: str, said: str) -> None:
    use_json(locks, ID).write_text(text)
    got = read_use(locks, ID, T0)
    assert got is not None and got.state == "unknown" and said in got.reason


def test_a_file_older_than_six_intervals_is_unknown(locks: Path, held: int) -> None:
    _write(locks, Use("within", used=0.5, seconds=60), interval=10.0)
    assert read_use(locks, ID, T0 + timedelta(seconds=60)).state == "within"  # type: ignore[union-attr]
    got = read_use(locks, ID, T0 + timedelta(seconds=61))
    assert got is not None and got.state == "unknown" and "1m" in got.reason


def test_a_free_lock_is_unknown_at_once(locks: Path) -> None:
    fd = hold_use_lock(locks, ID)
    assert fd is not None
    _write(locks, Use("within", used=0.5, seconds=60))
    os.close(fd)  # the helper was killed
    got = read_use(locks, ID, T0)
    assert got is not None and got.state == "unknown" and "helper" in got.reason


def test_no_lock_and_no_file_is_none_nothing_measures_it(locks: Path) -> None:
    assert read_use(locks, ID, T0) is None


def test_a_held_lock_and_no_file_yet_is_measuring(locks: Path, held: int) -> None:
    got = read_use(locks, ID, T0)
    assert got is not None and got.state == "measuring"


def test_one_helper_holds_the_lock_and_a_second_gets_none(locks: Path, held: int) -> None:
    assert hold_use_lock(locks, ID) is None


# -- in the snapshot -----------------------------------------------------------------------------


def _cap(root: Path, now: list[datetime]) -> FileHostCompute:
    return FileHostCompute(
        root,
        budget=lambda: Budget(9, 5, "t", "t", Path("/c")),
        container=lambda: 4,
        memory=lambda: 0.6,
        processes=dict,
        clock=lambda: now[0],
        sleep=lambda _s: None,
    )


def _claim(
    cap: FileHostCompute, chain: str = "", container: bool = False, cpus: int = 1
) -> tuple[str, int]:
    env = {"FR_COMPUTE_HOLD": chain, "FR_COMPUTE_CPUS": "5"} if chain else {}
    ask = ask_for(
        ["x"],
        env,
        "/w",
        command="x",
        tool=None,
        asked=cpus,
        lowerable=False,
        workers=1,
        container=container,
    )
    got = cap.claim(ask, 0, lambda _w: None)
    assert got.grant is not None, got.reason
    return got.grant.hold.id, got.grant.fd


def test_each_holds_use_is_in_the_snapshot(tmp_path: Path) -> None:
    now = [T0]
    cap = _cap(tmp_path, now)
    measured, fd1 = _claim(cap)
    bare, fd2 = _claim(cap)
    boxed, fd3 = _claim(cap, container=True)
    helper = hold_use_lock(tmp_path / "compute", measured)
    assert helper is not None
    write_use(tmp_path / "compute", measured, Use("within", used=0.4, seconds=60), 60, 10.0, T0)
    inner, fd4 = _claim(cap, chain=measured)
    try:
        snap = cap.look()
        assert snap.use[measured].state == "within"
        assert snap.use[bare] == Use("unknown", "nothing measures it")
        assert snap.use[boxed].state == "unknown" and "container" in snap.use[boxed].reason
        assert snap.use[inner].measured_in == measured
    finally:
        for fd in (fd1, fd2, fd3, fd4, helper):
            os.close(fd)


def test_a_nested_hold_whose_outer_helper_is_gone_is_not_said_to_be_measured(
    tmp_path: Path,
) -> None:
    """p2-r7: the outer helper was killed; its file is still there."""
    now = [T0]
    cap = _cap(tmp_path, now)
    outer, fd1 = _claim(cap)
    helper = hold_use_lock(tmp_path / "compute", outer)
    assert helper is not None
    write_use(tmp_path / "compute", outer, Use("within", used=0.4, seconds=60), 60, 10.0, T0)
    inner, fd2 = _claim(cap, chain=outer)
    try:
        assert cap.look().use[inner].measured_in == outer
        os.close(helper)  # killed
        got = cap.look().use[inner]
        assert got.measured_in is None and got.state == "unknown"
        assert got.reason == f"the helper of {outer}, which measured it, is gone"
    finally:
        os.close(fd1)
        os.close(fd2)


def test_a_hold_with_a_container_hold_nested_is_unknown_unless_over(tmp_path: Path) -> None:
    now = [T0]
    cap = _cap(tmp_path, now)
    outer, fd1 = _claim(cap, cpus=4)
    helper = hold_use_lock(tmp_path / "compute", outer)
    assert helper is not None
    boxed, fd2 = _claim(cap, chain=outer, container=True)
    try:
        write_use(tmp_path / "compute", outer, Use("within", used=0.4, seconds=60), 60, 10.0, T0)
        got = cap.look().use[outer]
        assert got.state == "unknown" and boxed in got.reason
        over = Use("over", used=9.0, seconds=60, over_for=60)
        write_use(tmp_path / "compute", outer, over, 60, 10.0, T0)
        assert cap.look().use[outer].state == "over"
    finally:
        for fd in (fd1, fd2, helper):
            os.close(fd)


def test_the_sweep_removes_the_use_files_of_a_gone_hold_and_never_a_live_ones(
    tmp_path: Path,
) -> None:
    now = [T0]
    cap = _cap(tmp_path, now)
    locks = tmp_path / "compute"
    live, fd = _claim(cap)
    helper = hold_use_lock(locks, live)
    assert helper is not None
    write_use(locks, live, Use("measuring"), 60, 10.0, T0)
    gone = "cpu-00000000000000ff"
    write_use(locks, gone, Use("measuring"), 60, 10.0, T0)
    use_lock(locks, gone).touch(mode=0o600)
    # what a helper killed between its write and its rename leaves, and one being written now
    stale = locks / f".{gone}.use.json.k2x9_a.fr-tmp"
    writing = locks / f".{live}.use.json.q7w1_b.fr-tmp"
    stale.touch(mode=0o600)
    writing.touch(mode=0o600)
    try:
        cap.settle()
        assert use_json(locks, live).exists() and use_lock(locks, live).exists()
        assert not use_json(locks, gone).exists() and not use_lock(locks, gone).exists()
        assert not stale.exists() and writing.exists()
        # the sweep of an fr before this one takes any unknown `*.lock` for its own: a held one
        # it leaves, as it cannot take its lock
        assert _unlink_free(use_lock(locks, live)) is False
        assert use_lock(locks, live).exists()
    finally:
        os.close(fd)
        os.close(helper)


def test_compute_json_keeps_its_shape(tmp_path: Path) -> None:
    now = [T0]
    cap = _cap(tmp_path, now)
    hold, fd = _claim(cap)
    helper = hold_use_lock(tmp_path / "compute", hold)
    assert helper is not None
    try:
        before = (tmp_path / "compute.json").read_bytes()
        write_use(tmp_path / "compute", hold, Use("measuring"), 60, 10.0, T0)
        cap.settle()
        assert (tmp_path / "compute.json").read_bytes() == before
        data = json.loads(before)
        assert set(data) == {"version", "holds", "waiters", "left"} and data["version"] == 1
    finally:
        os.close(fd)
        os.close(helper)
