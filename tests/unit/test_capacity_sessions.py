"""What a runner says about a holder (spec 2026-12-batch-host-capacity R3, R10)."""

from __future__ import annotations

import shutil
import socket
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.capacity.model import Holder, SessionRef, Unread
from fr.capacity.sessions import (
    Answer,
    RunnerAnswers,
    RunnerMissing,
    server_alive,
    server_place,
)

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
HERE = "/run/herdr/a.sock"


@dataclass
class Item:
    id: str


@dataclass
class FakeRunner:
    said: dict[str, str] = field(default_factory=dict)
    refusal: str | None = None
    raise_in: str | None = None
    asked: list[list[str]] = field(default_factory=list)

    def preflight(self, items: Sequence[Item]) -> str | None:
        if self.raise_in == "preflight":
            raise RuntimeError("preflight broke")
        return self.refusal

    def session_statuses(self, items: Sequence[Item]) -> dict[str, str]:
        self.asked.append([i.id for i in items])
        if self.raise_in == "status":
            raise RuntimeError("tab list broke")
        return {i.id: self.said[i.id] for i in items if i.id in self.said}


class Nothing(FakeRunner):
    """Answers with no mapping at all."""

    def session_statuses(self, items: Sequence[Item]) -> dict[str, str]:
        return None  # type: ignore[return-value]


class Blind:
    def preflight(self, items: Sequence[Item]) -> str | None:
        return None


def _holder(item: str, runner: str = "herdr", place: str | None = HERE) -> Holder:
    return Holder(
        session=SessionRef(runner=runner, item=item),
        container=False,
        owner="t",
        place=place,
        token=f"tok-{runner}-{item}",
        reserved_at=T0,
    )


def _answers(
    runners: dict[str, object],
    *,
    here: str | None = HERE,
    alive: bool | Unread = True,
    loads: list[str] | None = None,
) -> RunnerAnswers:
    def load(name: str) -> object:
        if loads is not None:
            loads.append(name)
        found = runners.get(name)
        if found is None:
            raise RunnerMissing(f"runner `{name}` is not installed")
        if isinstance(found, Exception):
            raise found
        return found

    return RunnerAnswers(load=load, item=Item, place=lambda runner: here, alive=lambda place: alive)


def _one(runner: object, holder: Holder, **kw: object) -> Answer:
    return _answers({holder.session.runner: runner}, **kw)([holder])[holder.token]  # type: ignore[arg-type]


@pytest.mark.parametrize("status", ["idle", "working", "blocked", "done"])
def test_live_states_are_present(status: str) -> None:
    assert _one(FakeRunner(said={"a": status}), _holder("a")).state == "present"


def test_absent_from_the_same_server_is_absent() -> None:
    assert _one(FakeRunner(said={"a": "absent"}), _holder("a")).state == "absent"


@pytest.mark.parametrize(
    ("runner", "words"),
    [
        (FakeRunner(said={"a": "unknown"}), "unknown"),
        (FakeRunner(said={}), "did not report"),
        (FakeRunner(said={"a": "sleeping"}), "sleeping"),
        (FakeRunner(raise_in="preflight"), "preflight broke"),
        (FakeRunner(refusal="herdr is not on PATH"), "not on PATH"),
        (FakeRunner(raise_in="status"), "tab list broke"),
        (Nothing(), "runner `herdr` failed to report"),
        (RuntimeError("from_env exploded"), "from_env exploded"),
        (Blind(), "cannot report"),
    ],
)
def test_silences_carry_their_reason(runner: object, words: str) -> None:
    got = _one(runner, _holder("a"))
    assert got.state == "silent" and words in got.detail


def test_a_preflight_refusal_with_no_server_known_is_silent() -> None:
    got = _one(FakeRunner(refusal="herdr is not on PATH"), _holder("a", place=None))
    assert got.state == "silent" and "not on PATH" in got.detail


def test_a_runner_not_installed_while_its_server_runs_is_elsewhere() -> None:
    got = _answers({})([_holder("a")])["tok-herdr-a"]
    assert got.state == "elsewhere" and "not installed" in got.detail and HERE in got.detail


def test_a_serverless_runner_not_installed_is_silent() -> None:
    holder = _holder("a", runner="cncd", place=None)
    got = _answers({})([holder])[holder.token]
    assert got.state == "silent" and "not installed" in got.detail


def test_a_server_that_no_longer_runs_is_gone_at_once() -> None:
    runner = FakeRunner(said={"a": "idle"})
    got = _one(runner, _holder("a"), alive=False)
    assert got.state == "server-gone" and HERE in got.detail
    assert runner.asked == []


def test_absent_from_another_server_is_elsewhere_and_names_both() -> None:
    got = _one(FakeRunner(said={"a": "absent"}), _holder("a"), here="/run/herdr/b.sock")
    assert got.state == "elsewhere"
    assert HERE in got.detail and "/run/herdr/b.sock" in got.detail


def test_absent_asked_outside_any_server_is_elsewhere() -> None:
    got = _one(FakeRunner(said={"a": "absent"}), _holder("a"), here=None)
    assert got.state == "elsewhere" and HERE in got.detail


def test_absent_for_a_slot_reserved_outside_any_server_is_silent() -> None:
    got = _one(FakeRunner(said={"a": "absent"}), _holder("a", place=None))
    assert got.state == "silent"


@pytest.mark.parametrize("here", ["/run/herdr/b.sock", None])
@pytest.mark.parametrize(
    "runner",
    [
        FakeRunner(said={"a": "unknown"}),
        FakeRunner(said={}),
        FakeRunner(raise_in="preflight"),
        FakeRunner(refusal="not inside a herdr session"),
        FakeRunner(raise_in="status"),
        RuntimeError("from_env exploded"),
        Blind(),
    ],
)
def test_a_failure_seen_from_another_server_is_elsewhere(runner: object, here: str | None) -> None:
    got = _one(runner, _holder("a"), here=here)
    assert got.state == "elsewhere" and HERE in got.detail


@pytest.mark.parametrize("runner", [FakeRunner(said={"a": "absent"}), None])
def test_a_server_that_could_not_be_checked_is_silent_with_the_cause(runner: object) -> None:
    unsure = Unread(reason="AF_UNIX path too long")
    got = _one(runner, _holder("a"), here="/run/herdr/b.sock", alive=unsure)
    assert got.state == "silent" and "path too long" in got.detail and HERE in got.detail


def test_a_failed_server_check_does_not_overrule_the_slots_own_server() -> None:
    unsure = Unread(reason="timed out")
    assert _one(FakeRunner(said={"a": "absent"}), _holder("a"), alive=unsure).state == "absent"


def test_present_from_another_server_stays_present() -> None:
    got = _one(FakeRunner(said={"a": "idle"}), _holder("a"), here="/run/herdr/b.sock")
    assert got.state == "present"


def test_a_serverless_runner_absent_counts_as_it_is() -> None:
    holder = _holder("a", runner="cncd", place=None)
    got = _answers({"cncd": FakeRunner(said={"a": "absent"})}, here=None)([holder])
    assert got[holder.token].state == "absent"


def test_each_runner_is_loaded_and_asked_once_and_failures_stay_apart() -> None:
    herdr = FakeRunner(said={"a": "idle", "b": "absent"})
    loads: list[str] = []
    answers = _answers({"herdr": herdr, "hc": RuntimeError("broken")}, loads=loads)
    holders = [_holder("a"), _holder("b"), _holder("c", runner="hc")]
    got = answers(holders)
    assert sorted(loads) == ["hc", "herdr"]
    assert herdr.asked == [["a", "b"]]
    assert [got[h.token].state for h in holders] == ["present", "absent", "silent"]


def test_server_place_reads_the_terminal_socket(tmp_path: Path) -> None:
    sock = tmp_path / "s.sock"
    assert server_place("herdr", {"HERDR_SOCKET_PATH": str(sock)}) == str(sock.resolve())
    assert server_place("herdr-core", {"HC_TERMINAL_SOCKET": str(sock)}) == str(sock.resolve())
    assert server_place("herdr", {}) is None
    assert server_place("cncd", {"HERDR_SOCKET_PATH": str(sock)}) is None


def test_server_alive() -> None:
    # a short directory: a socket path is limited to about 100 bytes
    short = Path(tempfile.mkdtemp(prefix="cap", dir="/tmp"))
    path = short / "s.sock"
    assert server_alive(str(path)) is False
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(path))
        listener.listen(1)
        assert server_alive(str(path)) is True
        listener.close()
        assert server_alive(str(path)) is False  # the file is left, nobody listens: refused
        too_long = server_alive(str(short / ("s" * 200)))  # says nothing about the server
        assert isinstance(too_long, Unread) and "too long" in too_long.reason
    finally:
        listener.close()
        shutil.rmtree(short)
