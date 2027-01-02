# ruff: noqa: F811 - the imported fixtures are parameters by design
"""Every driver write of the scope's state holds the state-write lock (spec
2026-11-30-queue-followups-2 R12, §F; review p4-r2, p4-r3).

A pass holds it from lease to save (`one_pass`); the writes outside a pass hold it for
themselves: the host loop's lease renewal while it waits, the cloud wake's lease-only
renewals, the lease release, `drive record`, a stopped driver's board, and the state-ref
fetch and push a driver command runs when it starts and ends. The lock is not re-entrant
(flock per open file description), so a write inside a driver hold of the same thread
takes nothing: no path takes it twice. The driver's own `driver.yaml` and failure ledger
are not state-ref files and no import reads or writes them, so they take no lock.

Each probe reads the lock's holder note: a held lock names its `what`, a free one None.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
from fr.commands import triage_batch_cmd, triage_cmd, triage_drive_cmd, triage_drive_loop
from fr.triage import operation_lock, wave_driver_reach
from fr.triage.drive_errors import DriverRefusal
from fr.triage.lease import load_lease, take_or_renew
from fr.triage.quota import Pace
from fr.triage.wave_driver import WaveDriver
from fr.triage.wave_driver_reach import LeaseTerms, ReachMixin

from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    DriveCheckout,
    World,
    checkout_fixture,
    world_fixture,
)
from tests.unit.test_triage_driver_pass import (  # noqa: F401 - fixtures
    REPO,
    SCOPE,
    Runners,
    _pass,
    _Private,
    _record,
    _workspace,
    _world,
    clock,
    remote,
    runners,
    visibility,
)
from tests.unit.triage_writer import confirm_writer


@pytest.fixture(autouse=True)
def lock_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "locks"
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(root))
    return root


def _what(target: Path) -> str | None:
    note = operation_lock.state_lock_holder(target)
    return None if note is None else str(note["what"])


@pytest.fixture
def takes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every real take of the lock, by `what`; a take while this process already holds the
    same lock (a nested take, which would contend with itself) fails the test."""
    seen: list[str] = []
    real = operation_lock._take

    def spy(target: Path, **kw: Any) -> Any:
        assert operation_lock.state_lock_holder(target) is None, (
            f"{kw['what']} took the lock inside {_what(target)}"
        )
        seen.append(kw["what"])
        return real(target, **kw)

    monkeypatch.setattr(operation_lock, "_take", spy)
    return seen


# ---------------------------------------------------- the cloud pass (p4-r3)


def test_the_cloud_pass_holds_the_lock_from_lease_to_save_and_takes_it_once_per_write(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    monkeypatch: pytest.MonkeyPatch,
    takes: list[str],
) -> None:
    _, state = _workspace(tmp_path, "a")
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    held: dict[str, str | None] = {}
    for name in ("take_lease", "run_pass", "save_pass"):
        real = getattr(WaveDriver, name)

        def spy(self: WaveDriver, _real: Any = real, _name: str = name) -> Any:
            held[_name] = _what(self.target)
            return _real(self)

        monkeypatch.setattr(WaveDriver, name, spy)
    pushes: list[str | None] = []
    real_push = triage_cmd.push_now

    def push(scope: Any, target: Path, **kw: Any) -> Any:
        pushes.append(_what(target))
        return real_push(scope, target, **kw)

    monkeypatch.setattr(triage_cmd, "push_now", push)
    monkeypatch.setattr(triage_batch_cmd, "push_now", push)  # the driver's ports read it here

    result = _pass(state, tmp_path / "outbox.json")

    assert result.exit_code == 0, result.output
    assert held == {"take_lease": "driver pass", "run_pass": "driver pass",
                    "save_pass": "driver pass"}  # fmt: skip
    assert pushes and all(p is not None for p in pushes), pushes
    assert takes.count("driver pass") == 1  # one pass, one take: nothing nested took again
    assert "state fetch" in takes  # the restore fetch held it for itself
    assert _what(state) is None


def test_a_wake_within_half_an_interval_renews_the_lease_under_the_lock(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    assert _pass(state, tmp_path / "o1.json").exit_code == 0
    clock[0] = NOW + timedelta(minutes=2)
    seen: list[str | None] = []
    real = triage_drive_cmd.acquire

    def acquire(target: Path, *args: Any, **kw: Any) -> Any:
        seen.append(_what(target))
        return real(target, *args, **kw)

    monkeypatch.setattr(triage_drive_cmd, "acquire", acquire)

    result = _pass(state, tmp_path / "o2.json", "--interval", "5")

    assert result.exit_code == 3 and "renewed" in result.output, result.output
    assert seen == ["lease renewal"]
    assert _what(state) is None


def test_a_rate_limited_wake_renews_the_lease_under_the_lock(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    assert _pass(state, tmp_path / "o1.json").exit_code == 0
    lease = load_lease(state)
    assert lease is not None
    clock[0] = lease.expires - timedelta(minutes=1)  # it would lapse before the next wake

    class Waiting:
        def __init__(self, *args: Any, **kw: Any) -> None: ...

        def before_pass(self) -> Pace:
            return Pace("wait", clock[0] + timedelta(hours=1), "budget")

        def line(self, pace: Pace) -> str:
            return "waiting on the rate budget"

    monkeypatch.setattr(triage_batch_cmd, "make_pacer", lambda *a, **kw: Waiting())
    seen: list[str | None] = []
    real = triage_drive_cmd.acquire

    def acquire(target: Path, *args: Any, **kw: Any) -> Any:
        seen.append(_what(target))
        return real(target, *args, **kw)

    monkeypatch.setattr(triage_drive_cmd, "acquire", acquire)

    result = _pass(state, tmp_path / "o2.json")

    assert result.exit_code == 3, result.output
    assert seen == ["lease renewal"]


def test_a_rate_limited_wake_whose_lock_is_held_warns_and_still_waits(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    assert _pass(state, tmp_path / "o1.json").exit_code == 0
    lease = load_lease(state)
    assert lease is not None
    clock[0] = lease.expires - timedelta(minutes=1)

    class Waiting:
        def before_pass(self) -> Pace:
            return Pace("wait", clock[0] + timedelta(hours=1), "budget")

        def line(self, pace: Pace) -> str:
            return "waiting on the rate budget"

    monkeypatch.setattr(triage_batch_cmd, "make_pacer", lambda *a, **kw: Waiting())
    real = operation_lock._take

    def take(target: Path, **kw: Any) -> Any:  # an import holds it past the renewal's wait
        if kw["what"] == "lease renewal":
            raise operation_lock.StateLockTimeout("locked by pid 1 (state import)")
        return real(target, **kw)

    monkeypatch.setattr(operation_lock, "_take", take)
    result = _pass(state, tmp_path / "o2.json")

    assert result.exit_code == 3, result.output
    assert "cannot renew the lease while waiting" in " ".join(result.output.split())
    renewed = load_lease(state)
    assert renewed is not None and renewed.expires == lease.expires  # nothing written


# ------------------------------------------------------------- drive record


def test_drive_record_fetches_records_and_pushes_under_the_lock(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, state = _workspace(tmp_path, "a")
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    requests = json.loads(outbox.read_text())["requests"]
    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": r["id"], "session": "s"} for r in requests]))
    seen: list[tuple[str, str | None]] = []
    real_record, real_push = triage_drive_cmd._record, triage_cmd.push_now

    def record(target: Path, *args: Any) -> None:
        seen.append(("record", _what(target)))
        real_record(target, *args)

    def push(scope: Any, target: Path, **kw: Any) -> Any:
        seen.append(("push", _what(target)))
        return real_push(scope, target, **kw)

    monkeypatch.setattr(triage_drive_cmd, "_record", record)
    monkeypatch.setattr(triage_cmd, "push_now", push)

    result = _record(state, outbox, results)

    assert result.exit_code == 0, result.output
    assert seen == [("record", "drive record"), ("push", "drive record")]
    assert _what(state) is None


def test_drive_record_whose_lock_stays_held_refuses_with_nothing_recorded(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    requests = json.loads(outbox.read_text())["requests"]
    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": requests[0]["id"], "session": "s"}]))
    monkeypatch.setattr(operation_lock, "PASS_WAIT", 0.0)

    with operation_lock.state_write_lock(state, wait=0, say=print, what="state import"):
        result = _record(state, outbox, results)

    flat = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "locked by pid" in flat and "(state import)" in flat
    assert runners.cloud.recorded == []


def test_drive_record_with_an_unwritable_lock_dir_refuses_with_the_reason(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r2: a lock root that cannot be made exits 2 naming FR_TRIAGE_LOCK_DIR."""
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    requests = json.loads(outbox.read_text())["requests"]
    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": requests[0]["id"], "session": "s"}]))
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(blocker / "locks"))

    result = _record(state, outbox, results)

    flat = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "FR_TRIAGE_LOCK_DIR" in flat and not isinstance(result.exception, OSError)
    assert runners.cloud.recorded == []


# ------------------------------------------------ the host driver's own writes


def _reach(target: Path, said: list[str]) -> Any:
    ports = SimpleNamespace(
        say=said.append,
        fetch_now=lambda scope, target: None,
        push_now=lambda scope, target: None,
        release_now=lambda scope, target, identity: ("pushed", ""),
        now=lambda: NOW,
        err_console=lambda line, **kw: said.append(line),
    )
    driver = SimpleNamespace(
        lease=LeaseTerms("host:x", timedelta(minutes=30), 0), scope=SCOPE, target=target,
        ports=ports, leased=False, yes=True,
    )  # fmt: skip
    driver.warn_unpushed_state = lambda: None  # R9's own check is batch-driver-resilience's
    return driver


def test_a_renewal_outside_a_pass_holds_the_lock_for_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, takes: list[str]
) -> None:
    """The host loop's `wait_out` renews through `take_lease` with no pass around it."""
    target = tmp_path / "state"
    target.mkdir()
    seen: list[str | None] = []
    monkeypatch.setattr(wave_driver_reach, "acquire", lambda t, *a, **kw: seen.append(_what(t)))
    driver = _reach(target, [])

    ReachMixin.take_lease(driver)

    assert seen == ["lease renewal"] and takes == ["lease renewal"] and driver.leased
    assert _what(target) is None


def test_a_renewal_inside_a_pass_takes_nothing_more(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, takes: list[str]
) -> None:
    target = tmp_path / "state"
    target.mkdir()
    seen: list[str | None] = []
    monkeypatch.setattr(wave_driver_reach, "acquire", lambda t, *a, **kw: seen.append(_what(t)))
    driver = _reach(target, [])

    with operation_lock.pass_state_lock(target, yes=True, say=print):
        ReachMixin.take_lease(driver)

    assert seen == ["driver pass"] and takes == ["driver pass"]


def test_a_renewal_whose_lock_stays_held_is_a_transient_state_lock_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.drive_errors import TransientPassFailure

    target = tmp_path / "state"
    target.mkdir()
    monkeypatch.setattr(operation_lock, "PASS_WAIT", 0.0)
    monkeypatch.setattr(wave_driver_reach, "acquire", lambda *a, **kw: pytest.fail("renewed"))
    driver = _reach(target, [])
    with operation_lock.state_write_lock(target, wait=0, say=print, what="state import"):
        with pytest.raises(TransientPassFailure) as raised:
            ReachMixin.take_lease(driver)
    assert raised.value.cause == "state-lock" and not driver.leased


def test_the_lease_release_holds_the_lock_and_a_held_one_is_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "state"
    target.mkdir()
    take_or_renew(target, "host:x", NOW, scope_id="s")
    seen: list[str | None] = []

    def release(t: Path, *a: Any, **kw: Any) -> bool:
        seen.append(_what(t))
        return True

    monkeypatch.setattr(wave_driver_reach, "release", release)
    said: list[str] = []
    driver = _reach(target, said)
    driver.ports.release_now = lambda scope, t, identity: (seen.append(_what(t)), ("pushed", ""))[1]
    driver.leased = True
    ReachMixin.release_lease(driver)
    assert seen == ["lease release", "lease release"] and _what(target) is None

    monkeypatch.setattr(operation_lock, "PASS_WAIT", 0.0)
    driver.leased = True
    with operation_lock.state_write_lock(target, wait=0, say=print, what="state import"):
        ReachMixin.release_lease(driver)  # never raises: the lease expires on its own
    assert seen == ["lease release", "lease release"]
    assert any("left to expire" in line for line in said)


def test_a_stopped_drivers_board_is_written_under_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "state"
    target.mkdir()
    seen: list[str | None] = []
    driver = SimpleNamespace(
        target=target, read_failures=set(),
        _write_board=lambda: seen.append(_what(target)),
    )  # fmt: skip
    monkeypatch.setattr(triage_drive_loop, "_log", lambda *a: None)

    triage_drive_loop._stop(driver, DriverRefusal("x", "stopped"))  # type: ignore[arg-type]

    assert seen == ["board render"] and _what(target) is None


def test_the_command_level_fetch_and_push_hold_the_lock_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`resolve_state_dir(..., locked=True)`: a driver command's start fetch and end push."""
    target = tmp_path / "state"
    target.mkdir()
    seen: list[tuple[str, str | None]] = []
    monkeypatch.setattr(triage_cmd, "push_now", lambda s, t, **kw: seen.append(("push", _what(t))))
    with triage_cmd._state_hold(target, True, "state push"):
        triage_cmd.push_now(SCOPE, target)
    with triage_cmd._state_hold(target, False, "state push"):
        triage_cmd.push_now(SCOPE, target)
    assert seen == [("push", "state push"), ("push", None)]


@pytest.mark.parametrize(
    "error",
    [
        operation_lock.StateLockTimeout("the state of s is locked by pid 1; waited 600s"),
        operation_lock.StateLockUnconfirmed("state-write lock l: cannot confirm the lock"),
        operation_lock.StateLockUnenforced("state-write lock l: does not enforce"),
    ],
    ids=["timeout", "unconfirmed", "unenforced"],
)
def test_a_state_lock_failure_on_the_end_push_says_the_work_is_done_and_how_to_send_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    error: Exception,
) -> None:  # fmt: skip
    """l-errors-r6: a lock failure on the command's end push is no bare error: the command's
    own work is done, the state stayed local, and `fr triage state push` sends it."""
    import typer
    from fr.triage import state_ref

    target = confirm_writer(tmp_path / "state", SCOPE)
    monkeypatch.setattr(triage_cmd, "load_durable", lambda t: SimpleNamespace(state_repo=REPO))
    monkeypatch.setattr(state_ref, "local_tree", lambda t, repo: "new")
    monkeypatch.setattr(state_ref, "read_base", lambda t, remote, ref: None)

    def refused(target: Path, locked: bool, what: str) -> Any:
        raise error

    monkeypatch.setattr(triage_cmd, "_state_hold", refused)
    with pytest.raises(typer.Exit) as raised:
        triage_cmd._push_if_changed(SCOPE, target, tmp_path, "old", locked=True)

    flat = " ".join(capsys.readouterr().err.split())
    assert raised.value.exit_code == 2
    assert str(error) in flat
    assert "own work is done" in flat and "stays local" in flat
    assert "fr triage state push" in flat
