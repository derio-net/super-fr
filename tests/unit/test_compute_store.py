"""`compute.json` under the host lock (spec 2026-12-batch-compute-admission R1)."""

from __future__ import annotations

import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.capacity.model import CapacityError, ComputeLedger, Hold
from fr.capacity.store import Store

T0 = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)


def _store(root: Path) -> Store[ComputeLedger]:
    return Store(
        root, "compute.json", ComputeLedger, "compute ledger", "its commands", sleep=lambda s: None
    )


def _hold() -> Hold:
    return Hold(
        id="cpu-0123456789abcdef",
        parent=None,
        command="uv (pytest)",
        tool="pytest",
        directory="/work/a",
        key="k",
        asked=8,
        least=3,
        granted=5,
        jobs=5,
        container=False,
        own=False,
        granted_at=T0,
    )


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"version": 1, "holds": [], "waiters": []}',
        '{"version": 1, "holds": [], "waiters": [], "left": [], "spare": 1}',
        '{"version": 2, "holds": [], "waiters": [], "left": []}',
        '{"version": 1, "holds": [{"id": "cpu-1"}], "waiters": [], "left": []}',
        "[]",
    ],
)
def test_a_compute_file_fr_cannot_use_is_refused_and_left_as_it_is(
    tmp_path: Path, text: str
) -> None:
    (tmp_path / "compute.json").write_text(text)
    store = _store(tmp_path)
    with pytest.raises(CapacityError, match=r"compute.json.*(moved aside|upgrade fr)"):
        with store.locked():
            store.read()
    assert (tmp_path / "compute.json").read_text() == text


def test_a_newer_compute_file_is_named_as_such(tmp_path: Path) -> None:
    (tmp_path / "compute.json").write_text('{"version": 2}')
    with pytest.raises(CapacityError, match="newer fr"):
        _store(tmp_path).read()


def test_an_absent_compute_file_is_an_empty_ledger(tmp_path: Path) -> None:
    assert _store(tmp_path).read() == ComputeLedger()


def test_the_compute_file_is_private_and_reads_back(tmp_path: Path) -> None:
    store = _store(tmp_path)
    ledger = ComputeLedger(holds=(_hold(),))
    with store.locked():
        store.write(ledger)
    assert stat.S_IMODE((tmp_path / "compute.json").stat().st_mode) == 0o600
    assert store.read() == ledger
    assert not (tmp_path / "capacity.json").exists()


@pytest.mark.parametrize(
    "bad", ["cpu-0123", "cpu-0123456789ABCDEF", "a/b", "cpu-0123456789abcdef0"]
)
def test_a_hold_id_is_cpu_and_16_hex_digits(bad: str) -> None:
    with pytest.raises(ValueError):
        _hold().model_validate({**_hold().model_dump(), "id": bad})


def test_the_session_ledger_and_the_compute_ledger_share_one_lock(tmp_path: Path) -> None:
    from fr.capacity.store import LockBusy

    one, other = _store(tmp_path), _store(tmp_path)
    with one.locked():
        with pytest.raises(LockBusy):
            with other.locked(wait=False):
                pass
    assert (tmp_path / "capacity.lock").exists()
