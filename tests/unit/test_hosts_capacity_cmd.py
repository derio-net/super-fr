"""`fr hosts capacity` and `fr hosts release` (spec 2026-12-batch-host-capacity R9, R10)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.capacity.ledger import FileHostCapacity, ledger_dir
from fr.capacity.model import Container, Holder, Request, Sample, SessionRef, Slots, Unread
from fr.capacity.sessions import Answer, RunnerMissing
from fr.cli import app
from fr.commands import hosts_capacity_cmd as cmd
from typer.testing import CliRunner

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
GIB = 1024**3
CALM = Sample(load=0.4, memory=0.6, container=Container(cpus=2, memory=2055487488))
SOCK = "/run/herdr/a.sock"
A = "derio-net/super-fr/run/a"
B = "derio-net/super-fr/run/b"
C = "derio-net/super-fr/run/c"


@dataclass
class FakeRunner:
    said: dict[str, str] = field(default_factory=dict)
    fail: bool = False

    def preflight(self, items: Sequence[Any]) -> str | None:
        return None

    def session_statuses(self, items: Sequence[Any]) -> dict[str, str]:
        if self.fail:
            raise RuntimeError("tab list broke")
        return {i.id: self.said.get(i.id, "absent") for i in items}


class World:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self.now = T0
        self.sample = CALM
        self.runners: dict[str, object] = {"herdr": FakeRunner()}
        self.alive = True
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        monkeypatch.setenv("HERDR_SOCKET_PATH", SOCK)
        monkeypatch.setattr(cmd, "now", lambda: self.now)
        monkeypatch.setattr(cmd, "sample_host", lambda: self.sample)
        monkeypatch.setattr(cmd, "load_runner", self._load)
        monkeypatch.setattr(cmd, "server_alive", lambda place: self.alive)
        monkeypatch.setattr(cmd, "server_place", lambda runner, env=None: SOCK)
        self.config = tmp_path / "config" / "fr"
        self.config.mkdir(parents=True)
        (self.config / "hosts.yaml").write_text("schema_version: 1\nslots: 2\n")

    def _load(self, name: str) -> object:
        found = self.runners.get(name)
        if found is None:
            raise RunnerMissing(f"runner `{name}` is not installed")
        return found

    @property
    def herdr(self) -> FakeRunner:
        runner = self.runners["herdr"]
        assert isinstance(runner, FakeRunner)
        return runner

    def reserve(
        self, item: str, *, runner: str = "herdr", container: bool = False, place: str | None = SOCK
    ) -> Holder | None:
        cap = FileHostCapacity(
            root=ledger_dir(),
            slots=lambda: Slots(count=2, source="test"),
            sample=lambda: self.sample,
            answers=lambda holders: {h.token: Answer("present") for h in holders},
            clock=lambda: self.now,
            sleep=lambda s: None,
        )
        request = Request(
            session=SessionRef(runner=runner, item=item),
            container=container,
            owner="tester",
            place=place,
        )
        return cap.reserve(request).holder

    def run(self, *args: str) -> Any:
        return CliRunner().invoke(app, ["hosts", *args])


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> World:
    return World(monkeypatch, tmp_path)


def test_an_empty_ledger(world: World) -> None:
    out = world.run("capacity")
    assert out.exit_code == 0, out.output
    assert "0 of 2 slots held" in out.output
    assert "`slots:` in" in out.output
    assert "only sessions that were reserved" in out.output


def test_the_samples_and_their_limits(world: World) -> None:
    out = world.run("capacity").output
    assert "load 0.40 per CPU" in out and "1.5" in out
    assert "60% available" in out and "15%" in out
    assert "2 CPUs" in out and "1 container session" in out


def test_an_unreadable_sample_prints_its_reason(world: World) -> None:
    world.sample = Sample(load=0.4, memory=0.6, container=Unread(reason="docker is not installed"))
    out = world.run("capacity").output
    assert "docker is not installed" in out and "limits nothing" in out


def test_holders_waiters_and_the_container_warning(world: World) -> None:
    world.herdr.said = {A: "idle", C: "working"}
    world.reserve(A, container=True)
    world.now += timedelta(minutes=5)
    assert world.reserve(B, container=True) is None  # the container limit is 1: B waits
    world.now += timedelta(minutes=1)
    assert world.reserve(C) is not None  # B, held back by the container, does not block C
    world.now += timedelta(minutes=1)
    out = world.run("capacity")
    assert out.exit_code == 0, out.output
    text = out.output
    assert "2 of 2 slots held" in text
    assert f"herdr  {A}" in text and "present (idle)" in text and "7m" in text
    assert "present (working)" in text and "1m" in text
    assert f"1. herdr {B}" in text and "container" in text and "2m" in text
    assert "warning" not in text.lower()


def test_the_overcommitted_container_warning(world: World) -> None:
    world.herdr.said = {A: "idle", B: "idle"}
    big = Sample(load=0.4, memory=0.6, container=Container(cpus=8, memory=16 * GIB))
    world.sample = big
    world.reserve(A, container=True)
    world.reserve(B, container=True)
    world.sample = CALM  # the runtime shrank to 1 container session
    out = world.run("capacity").output
    assert "warning" in out.lower() and "2 container sessions" in out


def test_an_absent_holder_is_freed_and_reported(world: World) -> None:
    world.reserve(A)
    world.now += timedelta(minutes=16)
    out = world.run("capacity").output
    assert "freed" in out.lower() and A in out
    assert "0 of 2 slots held" in out


def test_a_gone_server_proposes_the_release_at_once(world: World) -> None:
    world.reserve(A)
    world.alive = False
    out = world.run("capacity").output
    assert "no longer runs" in out
    assert f"fr hosts release {A} --yes" in out


def test_a_runner_failing_proposes_the_release_only_after_an_hour(world: World) -> None:
    world.herdr.fail = True
    world.reserve(A)
    out = world.run("capacity").output
    assert "tab list broke" in out and "fr hosts release" not in out
    world.now += timedelta(hours=1)
    out = world.run("capacity").output
    assert "tab list broke" in out and f"fr hosts release {A} --yes" in out


def test_a_runner_missing_here_while_its_server_runs_proposes_nothing(world: World) -> None:
    world.runners = {}
    world.reserve(A)
    world.now += timedelta(hours=2)
    out = world.run("capacity").output
    assert "not installed" in out and SOCK in out
    assert "fr hosts release" not in out


def test_a_serverless_runner_missing_is_silent_and_proposed_after_an_hour(world: World) -> None:
    world.runners = {}
    world.reserve(A, runner="cncd", place=None)
    assert "fr hosts release" not in world.run("capacity").output
    world.now += timedelta(hours=1)
    out = world.run("capacity").output
    assert "not installed" in out and f"fr hosts release {A} --yes" in out


def test_the_release_command_quotes_the_item(world: World) -> None:
    odd = "derio-net/super-fr/run/it's"
    world.reserve(odd)
    world.alive = False
    assert (
        "fr hosts release 'derio-net/super-fr/run/it'\"'\"'s' --yes" in world.run("capacity").output
    )


def test_json_carries_the_same_values(world: World) -> None:
    world.herdr.said = {A: "idle"}
    world.reserve(A)
    world.alive = True
    out = world.run("capacity", "--json")
    assert out.exit_code == 0, out.output
    data = json.loads(out.output)
    assert data["slots"]["count"] == 2 and data["held"] == 1
    assert data["load"] == {"per_cpu": 0.4, "limit": 1.5}
    assert data["memory"]["available"] == 0.6 and data["container"]["limit"] == 1
    (holder,) = data["holders"]
    assert holder["item"] == A and holder["state"] == "present" and holder["release"] is None
    assert data["waiters"] == [] and data["freed"] == []
    assert "reserved" in data["counts"]


# -- release ------------------------------------------------------------------------------


def test_release_without_yes_changes_nothing(world: World) -> None:
    world.herdr.fail = True
    world.reserve(A)
    out = world.run("release", A)
    assert out.exit_code == 0, out.output
    assert "--yes" in out.output
    assert "1 of 2 slots held" in world.run("capacity").output


def test_release_without_yes_frees_nobody_else_either(world: World) -> None:
    for item in (A, B):
        world.reserve(item)
    world.now += timedelta(minutes=20)  # past the launch window: absent would free both
    before = (ledger_dir() / "capacity.json").read_bytes()
    out = world.run("release", A)
    assert out.exit_code == 0 and "will be freed" in out.output
    assert (ledger_dir() / "capacity.json").read_bytes() == before


def test_release_refuses_a_slot_whose_launch_ended_while_it_was_asked(world: World) -> None:
    holder = world.reserve(A)
    assert holder is not None
    said = world.herdr.session_statuses

    def launched_meanwhile(items: Sequence[Any]) -> dict[str, str]:
        cmd._capacity().launch_over(holder)
        return said(items)  # absent, asked before the launch ended

    world.herdr.session_statuses = launched_meanwhile  # type: ignore[method-assign]
    out = world.run("release", A, "--yes")
    assert out.exit_code == 1 and "ask again" in out.output
    world.herdr.session_statuses = said  # type: ignore[method-assign]
    world.herdr.said = {A: "working"}
    assert "1 of 2" in world.run("capacity").output


def test_release_with_yes_frees_a_silent_slot(world: World) -> None:
    world.herdr.fail = True
    world.reserve(A)
    out = world.run("release", A, "--yes")
    assert out.exit_code == 0, out.output
    assert "released" in out.output.lower()
    assert "0 of 2 slots held" in world.run("capacity").output


def test_release_with_yes_frees_an_absent_slot_kept_until_the_launch_is_over(
    world: World,
) -> None:
    world.reserve(A)  # absent, but within the launch window: kept
    assert "1 of 2" in world.run("capacity").output
    out = world.run("release", A, "--yes")
    assert out.exit_code == 0, out.output
    assert "0 of 2" in world.run("capacity").output


def test_release_refuses_a_present_session(world: World) -> None:
    world.herdr.said = {A: "working"}
    world.reserve(A)
    out = world.run("release", A, "--yes")
    assert out.exit_code == 1 and "present" in out.output
    assert "1 of 2" in world.run("capacity").output


def test_release_refuses_a_session_that_cannot_be_asked_from_here(world: World) -> None:
    world.runners = {}
    world.reserve(A)
    out = world.run("release", A, "--yes")
    assert out.exit_code == 1 and SOCK in out.output
    assert "1 of 2" in world.run("capacity").output


def test_an_item_held_by_two_runners_needs_runner(world: World) -> None:
    world.runners["other"] = FakeRunner(fail=True)
    world.herdr.fail = True
    world.reserve(A)
    world.reserve(A, runner="other", place=None)
    out = world.run("release", A, "--yes")
    assert out.exit_code == 1 and "herdr" in out.output and "other" in out.output
    out = world.run("release", A, "--runner", "other", "--yes")
    assert out.exit_code == 0, out.output
    assert "1 of 2" in world.run("capacity").output


def test_release_of_an_unknown_session(world: World) -> None:
    out = world.run("release", A, "--yes")
    assert out.exit_code == 1 and "no slot" in out.output


def test_a_broken_ledger_exits_2_with_one_line(world: World) -> None:
    ledger_dir().mkdir(parents=True)
    (ledger_dir() / "capacity.json").write_text("not json")
    for args in (("capacity",), ("release", A, "--yes")):
        out = world.run(*args)
        assert out.exit_code == 2
        assert "capacity.json" in out.output and "Traceback" not in out.output
        assert len(out.output.strip().splitlines()) == 1


def test_a_busy_lock_exits_2(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.file_lock import exclusive_file_lock

    monkeypatch.setattr(cmd, "sleep", lambda s: None)
    with exclusive_file_lock(ledger_dir() / "capacity.lock"):
        out = world.run("capacity")
    assert out.exit_code == 2 and "locked" in out.output and "Traceback" not in out.output


def test_a_bad_hosts_yaml_exits_2(world: World) -> None:
    (world.config / "hosts.yaml").write_text("schema_version: 1\nslots: 0\n")
    out = world.run("capacity")
    assert out.exit_code == 2 and "hosts.yaml" in out.output
    assert "Traceback" not in out.output
