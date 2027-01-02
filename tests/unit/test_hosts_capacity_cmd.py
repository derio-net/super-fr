"""`fr hosts capacity` and `fr hosts release` (spec 2026-12-batch-host-capacity R9, R10)."""

from __future__ import annotations

import json
import os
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
        assert "capacity.json" in out.stderr and "Traceback" not in out.output
        assert len(out.stderr.strip().splitlines()) == 1


def test_a_busy_lock_exits_2(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both counts are under it, and each says so."""
    import time

    from fr.file_lock import exclusive_file_lock

    monkeypatch.setattr(cmd, "sleep", lambda s: None)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    with exclusive_file_lock(ledger_dir() / "capacity.lock"):
        out = world.run("capacity")
    assert out.exit_code == 2 and "Traceback" not in out.output
    assert out.stdout == "" and [("locked" in x) for x in out.stderr.splitlines()] == [True, True]


# -- the CPUs beside the slots (spec 2026-12-batch-compute-admission R11, R12) ---------------

RUNNING, UNKNOWN, NESTED, BOXED = (f"cpu-{n:016x}" for n in (0xA1, 0xA2, 0xA3, 0xA4))
W_BOX, W_BUDGET, W_EARLIER, W_OUTER = (f"cpu-{n:016x}" for n in (0xB1, 0xB2, 0xB3, 0xB4))


class Cpus:
    """A CPU ledger written as fr writes it, each live lock held by a descriptor of the test."""

    def __init__(self, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
        from fr.capacity.compute_config import Budget
        from fr.capacity.host_compute import FileHostCompute
        from fr.commands import hosts_compute_cmd

        self.world = world
        self.fds: list[int] = []
        self.memory: float | Unread = 0.6
        self.processes: dict[int, tuple[str, ...]] = {}
        self.holds: list[dict[str, Any]] = []
        self.waiters: list[dict[str, Any]] = []
        monkeypatch.setattr(
            hosts_compute_cmd,
            "compute",
            lambda: FileHostCompute(
                ledger_dir(),
                budget=lambda: Budget(
                    9, 5, "`budget` in compute.yaml", "half the budget", Path("/c")
                ),
                container=lambda: 2,
                memory=lambda: self.memory,
                processes=lambda: self.processes,
                clock=lambda: world.now,
                sleep=lambda s: None,
            ),
        )

    def _lock(self, item_id: str, live: bool) -> None:
        import fcntl

        from fr.file_lock import open_lock_file

        fd = open_lock_file(ledger_dir() / "compute" / f"{item_id}.lock")
        if live:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.fds.append(fd)
        else:
            os.close(fd)

    def hold(
        self,
        item_id: str,
        granted: int,
        *,
        parent: str | None = None,
        container: bool = False,
        lock: str = "live",
        command: str = "uv (pytest)",
    ) -> None:
        self.holds.append(
            {
                "id": item_id,
                "parent": parent,
                "command": command,
                "tool": "pytest",
                "directory": "/work/a",
                "asked": granted + 3,
                "least": 1,
                "granted": granted,
                "jobs": granted,
                "container": container,
                "own": False,
                "granted_at": (T0 - timedelta(minutes=3)).isoformat(),
            }
        )
        if lock != "missing":
            self._lock(item_id, lock == "live")

    def measure(self, item_id: str, use: Any) -> None:
        """*use* written by a live helper of *item_id*."""
        from fr.capacity.use_file import hold_use_lock, write_use

        locks = ledger_dir() / "compute"
        fd = hold_use_lock(locks, item_id)
        assert fd is not None
        self.fds.append(fd)
        write_use(locks, item_id, use, 60, 10.0, self.world.now)

    def wait(self, item_id: str, asked: int, minutes: int, **kw: Any) -> None:
        self.waiters.append(
            {
                "id": item_id,
                "chain": [],
                "command": "make",
                "tool": "make",
                "directory": "/work/b",
                "key": item_id,
                "asked": asked,
                "least": None,
                "lowerable": True,
                "workers": asked,
                "container": False,
                "own": False,
                "outer_cpus": None,
                "since": (T0 - timedelta(minutes=minutes)).isoformat(),
                **kw,
            }
        )
        self._lock(item_id, True)

    def write(self) -> None:
        ledger_dir().mkdir(parents=True, exist_ok=True)
        (ledger_dir() / "compute.json").write_text(
            json.dumps({"version": 1, "holds": self.holds, "waiters": self.waiters, "left": []})
        )

    def close(self) -> None:
        for fd in self.fds:
            os.close(fd)


@pytest.fixture
def cpus(world: World, monkeypatch: pytest.MonkeyPatch) -> Any:
    made = Cpus(world, monkeypatch)
    yield made
    made.close()


def _every_kind(cpus: Cpus) -> None:
    cpus.hold(RUNNING, 5)
    cpus.hold(UNKNOWN, 2, lock="missing")
    cpus.hold(NESTED, 2, parent=RUNNING)  # with RUNNING's 5 jobs, its 1 more fills the grant
    cpus.hold(BOXED, 2, container=True, command="docker")
    cpus.wait(W_BOX, 2, 9, container=True)
    cpus.wait(W_BUDGET, 4, 8, lowerable=False)
    cpus.wait(W_EARLIER, 1, 7)
    cpus.wait(W_OUTER, 1, 6, chain=[RUNNING])
    cpus.write()


def test_capacity_shows_the_budget_its_holders_and_each_waiter_with_its_cause(
    world: World, cpus: Cpus
) -> None:
    _every_kind(cpus)
    cpus.processes = {4242: (RUNNING,)}
    out = world.run("capacity")
    assert out.exit_code == 0, out.output
    text = out.output
    assert "0 of 2 slots held" in text  # the session lines come first, as before
    assert "CPUs: 9 of 9 granted, 0 free (budget: `budget` in compute.yaml)" in text
    assert "one command gets at most 5 CPUs (half the budget)" in text
    assert "apart from the session slots, from a drive's limits and from open pull requests" in text
    assert "a command started without it is not counted" in text
    assert f"{RUNNING}  uv (pytest)  /work/a  asked 8, granted 5  3m  running" in text
    assert "4242" in text
    assert (
        f"{UNKNOWN}  uv (pytest)  /work/a  asked 5, granted 2  3m  unknown: its lock file" in text
    )
    assert f"release it: fr hosts release {UNKNOWN} --yes" in text
    assert f"inside {RUNNING}" in text
    assert f"{BOXED}  docker" in text and "[container]" in text
    lines = text.splitlines()
    order = [
        next(i for i, line in enumerate(lines) if w in line)
        for w in (W_BOX, W_BUDGET, W_EARLIER, W_OUTER)
    ]
    assert order == sorted(order)
    assert "1. " + W_BOX in text and "the container runtime: 0 of the container runtime's 2" in text
    assert "the CPU budget: 0 of 9 CPUs are free, and it needs 4" in text
    assert f"an earlier waiter: waits behind {W_BUDGET}" in text
    assert f"the outer grant: 0 CPUs of {RUNNING}" in text


def _uses(cpus: Cpus) -> None:
    from fr.capacity.use import Use

    cpus.hold(RUNNING, 1)
    cpus.hold(NESTED, 1, parent=RUNNING)
    cpus.hold(UNKNOWN, 5)
    cpus.hold(BOXED, 1, container=True)
    cpus.write()
    cpus.measure(RUNNING, Use("over", used=4.2, seconds=60, over_for=180))
    cpus.measure(UNKNOWN, Use("within", used=4.6, seconds=60))


def test_capacity_shows_what_each_holder_uses(world: World, cpus: Cpus) -> None:
    _uses(cpus)
    out = world.run("capacity")
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()

    def under(hold_id: str) -> list[str]:
        at = next(i for i, line in enumerate(lines) if line.startswith(f"  {hold_id}"))
        return [line.strip() for line in lines[at + 1 : at + 3]]

    assert (
        "over its grant for 3m: uses at least 4.2 CPUs of 1 granted (last 1m); start it again "
        "with `--cpus 1-5` and `{cpus}` where it takes its worker count, or make it run fewer "
        "workers"
    ) in under(RUNNING)
    assert f"inside {RUNNING}" in under(NESTED)
    assert f"use: measured in {RUNNING}, the reservation around it" in under(NESTED)
    assert "uses at least 4.6 CPUs of 5 granted (last 1m)" in under(UNKNOWN)
    boxed = " ".join(under(BOXED))
    assert "use unknown: it was started with --container" in boxed


def test_capacity_shows_a_holder_being_measured_and_one_nothing_measures(
    world: World, cpus: Cpus
) -> None:
    from fr.capacity.use import Use

    cpus.hold(RUNNING, 2)
    cpus.hold(UNKNOWN, 2)
    cpus.write()
    cpus.measure(RUNNING, Use("measuring", used=1.5, seconds=20))
    text = world.run("capacity").output
    assert "measuring: uses at least 1.5 CPUs of 2 granted (last 20s)" in text
    assert "use unknown: nothing measures it" in text


def test_capacity_shows_use_that_is_ending_without_a_contradiction(
    world: World, cpus: Cpus
) -> None:
    """p2-r11: over by R8, while the window no longer meets the conditions of going over."""
    from fr.capacity.use import Use

    cpus.hold(RUNNING, 1)
    cpus.write()
    cpus.measure(RUNNING, Use("over", used=0.8, seconds=60, over_for=300, ending=True))
    text = world.run("capacity").output
    assert (
        "was over its grant for 5m, and now uses at least 0.8 CPUs of 1 granted (last 1m)" in text
    )
    assert "start it again" not in text
    held = json.loads(world.run("capacity", "--json").output)["compute"]["holds"][0]["use"]
    assert held["state"] == "over" and held["ending"] is True and held["remedy"] is None


def test_capacity_json_has_the_use_of_each_hold(world: World, cpus: Cpus) -> None:
    _uses(cpus)
    data = json.loads(world.run("capacity", "--json").output)
    holds = {h["id"]: h for h in data["compute"]["holds"]}
    over = holds[RUNNING]["use"]
    assert over["state"] == "over" and over["cpus"] == 4.2 and over["seconds"] == 60
    assert over["ending"] is False
    assert over["since"] == (T0 - timedelta(seconds=180)).isoformat()
    assert "--cpus 1-5" in over["remedy"]
    assert holds[NESTED]["use"]["measured_in"] == RUNNING
    assert holds[UNKNOWN]["use"]["state"] == "within" and holds[UNKNOWN]["use"]["remedy"] is None
    assert holds[BOXED]["use"]["state"] == "unknown" and holds[BOXED]["use"]["reason"]
    # every key it had keeps its meaning
    assert holds[RUNNING]["state"] == "running" and holds[RUNNING]["granted"] == 1
    assert set(holds[RUNNING]) - {"use"} == {
        "id",
        "parent",
        "command",
        "tool",
        "directory",
        "asked",
        "least",
        "granted",
        "jobs",
        "container",
        "own",
        "granted_at",
        "age_seconds",
        "state",
        "detail",
        "pids",
        "release",
    }


def test_a_waiter_held_back_by_memory_names_it(world: World, cpus: Cpus) -> None:
    cpus.hold(RUNNING, 2)
    cpus.wait(W_BUDGET, 2, 1)
    cpus.write()
    cpus.memory = 0.05
    out = world.run("capacity").output
    assert "memory: 5% of memory is available, under 15%" in out


def test_capacity_json_carries_the_cpus_under_compute_and_every_earlier_key(
    world: World, cpus: Cpus
) -> None:
    _every_kind(cpus)
    out = world.run("capacity", "--json")
    assert out.exit_code == 0, out.output
    data = json.loads(out.output)
    assert {
        "slots",
        "held",
        "load",
        "memory",
        "container",
        "busy",
        "counts",
        "holders",
        "waiters",
        "freed",
        "warning",
    } <= set(data)
    assert data["held"] == 0 and data["waiters"] == []
    compute = data["compute"]
    assert compute["budget"] == {"cpus": 9, "source": "`budget` in compute.yaml"}
    assert compute["per_command"]["cpus"] == 5 and compute["granted"] == 9 and compute["free"] == 0
    states = {h["id"]: h["state"] for h in compute["holds"]}
    assert states == {RUNNING: "running", UNKNOWN: "unknown", NESTED: "running", BOXED: "running"}
    unknown = next(h for h in compute["holds"] if h["id"] == UNKNOWN)
    assert unknown["release"] == f"fr hosts release {UNKNOWN} --yes"
    assert next(h for h in compute["holds"] if h["id"] == NESTED)["parent"] == RUNNING
    causes = [(w["id"], w["cause"]) for w in compute["waiters"]]
    assert causes == [
        (W_BOX, "container"),
        (W_BUDGET, "budget"),
        (W_EARLIER, "earlier"),
        (W_OUTER, "outer"),
    ]
    assert "not counted" in compute["counts"]


@pytest.mark.parametrize("broken", ["hosts.yaml", "capacity.json"])
def test_a_session_count_that_cannot_be_read_still_shows_the_cpus_then_exits_2(
    world: World, cpus: Cpus, broken: str
) -> None:
    """l-errors-r5: the holders and the release command stay in reach."""
    cpus.hold(UNKNOWN, 2, lock="missing")
    cpus.write()
    if broken == "hosts.yaml":
        (world.config / broken).write_text("schema_version: 1\nslots: 0\n")
    else:
        (ledger_dir() / broken).write_text("not json")
    out = world.run("capacity")
    assert out.exit_code == 2 and "Traceback" not in out.output
    assert out.stdout.startswith("CPUs: 2 of 9 granted")
    assert f"fr hosts release {UNKNOWN} --yes" in out.stdout
    (line,) = out.stderr.splitlines()
    assert line.startswith("fr hosts:") and broken in line
    out = world.run("capacity", "--json")
    assert out.exit_code == 2
    shown = json.loads(out.stdout)
    assert set(shown) == {"unreadable", "compute"} and broken in shown["unreadable"]
    assert shown["compute"]["granted"] == 2


def test_two_counts_that_cannot_be_read_are_each_named(world: World) -> None:
    ledger_dir().mkdir(parents=True)
    for name in ("capacity.json", "compute.json"):
        (ledger_dir() / name).write_text("not json")
    out = world.run("capacity", "--json")
    assert out.exit_code == 2
    shown = json.loads(out.stdout)
    assert "capacity.json" in shown["unreadable"]
    assert "compute.json" in shown["compute"]["unreadable"]
    first, second = world.run("capacity").stderr.splitlines()
    assert "capacity.json" in first and "compute.json" in second


def test_release_of_a_cpu_id_refuses_a_running_one_with_or_without_yes(
    world: World, cpus: Cpus
) -> None:
    """l-simplicity-r1, l-docs-accuracy-r4: both say the same, and how to find the others."""
    cpus.hold(RUNNING, 2)
    cpus.write()
    cpus.processes = {4242: (RUNNING,)}
    said = [world.run("release", RUNNING, *args) for args in ((), ("--yes",))]
    assert [out.exit_code for out in said] == [1, 1] and said[0].output == said[1].output
    text = said[0].output
    assert "still runs" in text and "4242" in text
    assert f"`lsof {ledger_dir() / 'compute' / RUNNING}.lock`" in text
    assert "ps -Eww" in text and "/proc/<pid>/environ" in text


def test_release_of_a_cpu_id_refuses_one_with_a_nested_hold(world: World, cpus: Cpus) -> None:
    cpus.hold(RUNNING, 4, lock="missing")
    cpus.hold(NESTED, 1, parent=RUNNING)
    cpus.write()
    for args in ((), ("--yes",)):
        out = world.run("release", RUNNING, *args)
        assert out.exit_code == 1 and f"release {NESTED} first" in out.output


def test_release_of_an_unknown_cpu_hold_needs_yes(world: World, cpus: Cpus) -> None:
    cpus.hold(UNKNOWN, 2, lock="missing")
    cpus.write()
    out = world.run("release", UNKNOWN)
    assert out.exit_code == 0 and "would release the 2 CPUs" in out.output and "--yes" in out.output
    assert UNKNOWN in (ledger_dir() / "compute.json").read_text()
    out = world.run("release", UNKNOWN, "--yes")
    assert out.exit_code == 0 and "released the 2 CPUs" in out.output
    assert UNKNOWN not in (ledger_dir() / "compute.json").read_text()


def test_release_of_an_ended_cpu_hold_says_so(world: World, cpus: Cpus) -> None:
    cpus.hold(UNKNOWN, 2, lock="free")
    cpus.write()
    out = world.run("release", UNKNOWN)
    assert out.exit_code == 0 and "will be freed" in out.output
    out = world.run("release", UNKNOWN, "--yes")
    assert out.exit_code == 0 and "its CPUs are freed" in out.output


def test_release_of_an_absent_cpu_id(world: World, cpus: Cpus) -> None:
    cpus.write()
    for args in ((), ("--yes",)):
        out = world.run("release", UNKNOWN, *args)
        assert out.exit_code == 1 and "no CPU reservation" in out.output


def test_a_broken_compute_ledger_still_shows_the_session_slots_then_exits_2(
    world: World,
) -> None:
    ledger_dir().mkdir(parents=True)
    (ledger_dir() / "compute.json").write_text("not json")
    out = world.run("capacity")
    assert out.exit_code == 2, out.output
    assert "0 of 2 slots held" in out.output and "Traceback" not in out.output
    assert out.output.strip().splitlines()[-1].startswith("fr hosts:")
    assert "compute.json" in out.output.strip().splitlines()[-1]
    data = world.run("capacity", "--json")
    assert data.exit_code == 2
    shown = json.loads(data.stdout)
    assert shown["slots"]["count"] == 2 and "compute.json" in shown["compute"]["unreadable"]
    out = world.run("release", RUNNING, "--yes")
    assert out.exit_code == 2 and "compute.json" in out.output
    assert len(out.output.strip().splitlines()) == 1
