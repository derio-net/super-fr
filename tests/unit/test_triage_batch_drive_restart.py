"""`fr triage batch drive` restarts idle sessions once per pass (driver-sessions §B, R6).

The world, clone and runner are `test_triage_batch_drive_cmd`'s; the restarting runner is a
`FakeRunner` that is also a `SessionRestarter`.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 — fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _drive_named,
    _state,
    _StopError,
    checkout_fixture,
    runner_fixture,
    sleeps_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import installed_as, make_driver


@pytest.fixture
def execs(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    out: list[list[str]] = []

    def _exec(argv: list[str]) -> None:
        out.append(argv)
        raise _StopError

    monkeypatch.setattr(triage_batch_cmd, "_exec", _exec)
    return out


POST_MERGE = ["./scripts/install.sh"]


class RestartingRunner(FakeRunner):
    """A FakeRunner that can also restart idle sessions; records every call in `calls`."""

    def __init__(self) -> None:
        super().__init__()
        self.restarts: list[tuple[str, ...]] = []
        self.summary: Any = None
        self.raises: Exception | None = None

    def restart_idle(self, *, exclude: Any = ()) -> Any:
        from fr_dispatch.protocols import RestartSummary

        self.calls.append("restart_idle")
        self.restarts.append(tuple(exclude))
        if self.raises is not None:
            raise self.raises
        return self.summary or RestartSummary(ok=2, skipped=1, failed=())


@pytest.fixture(name="rrunner")
def rrunner_fixture(monkeypatch: pytest.MonkeyPatch) -> RestartingRunner:
    fake = RestartingRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _two_merged(world: World, tmp_path: Path) -> None:
    for n in (1, 2):
        world.issues[n] = "closed"
        world.pr(100 + n, f"feat/batch-b{n}", [n], state="MERGED",
                 merged_at=(NOW - timedelta(minutes=2)).isoformat())  # fmt: skip
    _state(
        tmp_path, world,
        _batch("b1", 1, events=_dispatch_event("b1")),
        _batch("b2", 2, events=_dispatch_event("b2")),
    )  # fmt: skip


def _opted_in(world: World) -> None:
    world.config = {"post_merge": POST_MERGE, "post_merge_restart": "idle"}


def test_two_closeouts_in_one_pass_restart_once_after_both_started(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert len(rrunner.dispatched) == 1  # one collected close-out takes both (R15)
    assert rrunner.restarts == [("w2:p1K",)]  # the close-out it just started is spared
    last_dispatch = max(i for i, c in enumerate(rrunner.calls) if c == "dispatch")
    assert rrunner.calls.index("restart_idle") > last_dispatch
    assert "restart: 2 ok, 1 skipped, 0 failed" in out


def test_a_failed_pane_is_named(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    from fr_dispatch.protocols import RestartSummary

    rrunner.summary = RestartSummary(ok=1, skipped=0, failed=(("w1:p2", "did not exit"),))
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert "restart: 1 ok, 0 skipped, 1 failed" in out
    assert "restart failed w1:p2: did not exit" in out


def test_the_default_config_never_restarts(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    world.config = {"post_merge": POST_MERGE}
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert rrunner.restarts == [] and "restart:" not in out


def test_a_failed_post_merge_never_restarts(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    from fr.triage.errors import TriageError

    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True

    def _boom(command: list[str]) -> None:
        raise TriageError("install failed")

    checkout.run_command = _boom  # type: ignore[method-assign]
    _drive(tmp_path, "--once", "--yes")
    assert rrunner.restarts == []


def test_a_runner_that_cannot_restart_is_reported_once_and_closeouts_still_start(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    sleeps: list[float], monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert len(runner.dispatched) == 1  # one collected close-out takes both (R15)
    assert out.count("cannot restart sessions") == 1


def test_a_runner_that_refuses_preflight_is_reported_and_not_restarted(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    real = rrunner.preflight
    probes: list[Any] = []

    def _preflight(items: Any) -> str | None:
        # the restart's probe is the close-out identity in the wave's group, with no
        # `kind`; the close-out dispatch itself carries `payload.kind: closeout`
        mine = [i for i in items if i.payload.get("kind") is None]
        probes.extend(mine)
        return "no herdr" if mine else real(items)

    rrunner.preflight = _preflight  # type: ignore[method-assign]
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert rrunner.restarts == []
    assert len(rrunner.dispatched) == 1  # one collected close-out takes both (R15)
    assert out.count("cannot restart sessions: no herdr") == 1
    assert probes and all(i.id.startswith(f"{REPO}/run/closeout-") for i in probes)
    assert all(str(i.payload["group"]).endswith("-wave-1") for i in probes)


def test_a_restart_that_raises_is_reported_and_the_exit_code_is_unaffected(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    rrunner.raises = RuntimeError("herdr gone")
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert "herdr gone" in out
    assert len(rrunner.dispatched) == 1  # one collected close-out takes both (R15)


def test_the_restart_happens_before_the_exec_restart(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    monkeypatch: pytest.MonkeyPatch, execs: list[list[str]], sleeps: list[float],
) -> None:  # fmt: skip
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    monkeypatch.setattr(triage_batch_cmd, "installed_identity", lambda: installed_as("99.0.0"))
    seen: list[int] = []
    real_exec = triage_batch_cmd._exec

    def _exec(argv: list[str]) -> None:
        seen.append(len(rrunner.restarts))
        real_exec(argv)

    monkeypatch.setattr(triage_batch_cmd, "_exec", _exec)
    result = _drive_named(tmp_path, "--yes")
    assert isinstance(result.exception, _StopError), result.output
    assert seen == [1]


def _driver(tmp_path: Path, **kw: Any) -> Any:
    return make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=kw.get("named"),
        checkouts={REPO.lower(): None},
        max_inflight=4, yes=True,
    )  # fmt: skip


def test_a_runner_that_cannot_restart_is_reported_once_across_passes(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    driver = _driver(tmp_path, named=["b1"])
    driver.run_pass()
    driver.named = ["b2"]  # a second pass whose post_merge is owed again
    driver.run_pass()
    seen = capsys.readouterr()
    assert (seen.out + seen.err).count("cannot restart sessions") == 1
    assert len(runner.dispatched) == 1  # one collected close-out takes both (R15)


def test_a_refusal_is_reported_once_across_passes(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    real = rrunner.preflight
    rrunner.preflight = lambda items: (  # type: ignore[method-assign]
        "no herdr" if any(i.payload.get("kind") is None for i in items) else real(items)
    )
    driver = _driver(tmp_path, named=["b1"])
    driver.run_pass()
    driver.named = ["b2"]
    driver.run_pass()
    seen = capsys.readouterr()
    assert (seen.out + seen.err).count("cannot restart sessions: no herdr") == 1
    assert rrunner.restarts == []


def test_a_recorded_closeout_never_restarts(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    # the close-out tab is already live: it is recorded, and no post_merge ran this pass
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    rrunner.live.update({f"{REPO}/run/closeout-b1", f"{REPO}/run/closeout-b2"})
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert rrunner.dispatched == [] and rrunner.restarts == []


def test_a_post_merge_that_is_not_owed_never_restarts(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    first = _driver(tmp_path)
    first.run_pass()  # post_merge runs, close-outs start, one restart
    rrunner.restarts.clear()
    rrunner.calls.clear()
    second = _driver(tmp_path)
    second.run_pass()  # the PostMergeEvent exists: not owed again
    assert rrunner.restarts == [] and "restart_idle" not in rrunner.calls


def test_a_pass_that_aborts_after_a_post_merge_still_restarts_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    # p2-r1: both post_merges succeed; the runner then refuses the collected close-out
    # (`_fail`), aborting the pass. The restart is owed and must still run.
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    rrunner.can_dispatch = lambda item: False  # type: ignore[method-assign]
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code != 0, out
    assert rrunner.dispatched == []
    assert rrunner.restarts == [()]


# ------------------------------------------- spec 2026-11-30-batch-driver-resilience R3, R5


def _newer_state_pass(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Every pass's collect meets a judgements.yaml a newer fr wrote (R5)."""
    import yaml
    from fr.triage.errors import NewerStateSchema
    from fr.triage.model import JUDGEMENTS_SCHEMA, load_judgements
    from fr.triage.wave_driver_reach import ForgeReadError

    path = tmp_path / "newer-judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": JUDGEMENTS_SCHEMA + 1}))

    def one_pass(driver: Any, **kw: Any) -> Any:
        try:
            load_judgements(path)
        except NewerStateSchema as exc:
            raise ForgeReadError(str(exc), code=2) from exc
        raise AssertionError("unreachable")

    monkeypatch.setattr(triage_batch_cmd, "one_pass", one_pass)


def test_a_newer_state_restart_says_so_and_execs_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    execs: list[list[str]], sleeps: list[float],
) -> None:  # fmt: skip
    """p1-r1: the R5 restart reaches `_run_driver`, prints R3's newer-state line, and execs."""
    _newer_state_pass(monkeypatch, tmp_path)
    monkeypatch.setattr(triage_batch_cmd, "installed_identity", lambda: installed_as("99.0.0"))
    result = _drive_named(tmp_path, "--yes")
    assert isinstance(result.exception, _StopError), result.output
    assert len(execs) == 1
    assert "restart: the state needs newer code, and fr 99.0.0 is installed" in result.output


def test_an_unfingerprintable_start_runs_on_without_restarting(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    execs: list[list[str]], sleeps: list[float],
) -> None:  # fmt: skip
    """p1-r6: an OSError fingerprinting the running code warns and leaves start_code None, so
    a newer-state pass stops as a refusal instead of restarting or crashing."""
    from fr.commands import triage_drive_loop

    def boom() -> Any:
        raise OSError("a file vanished mid-reinstall")

    monkeypatch.setattr(triage_drive_loop, "running", boom)
    _newer_state_pass(monkeypatch, tmp_path)
    monkeypatch.setattr(triage_batch_cmd, "installed_identity", lambda: installed_as("99.0.0"))
    result = _drive_named(tmp_path, "--yes")
    assert execs == []
    assert result.exit_code == 2, result.output
    assert "could not be fingerprinted" in result.output
    assert "Traceback" not in result.output


def test_a_refusal_stop_still_names_unpushed_state(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    execs: list[list[str]], sleeps: list[float],
) -> None:  # fmt: skip
    """lens l-errors-r2 / l-docs-accuracy-r1: a refusal (exit 2) keeps its lease but still
    runs the R9 check, so local state that stayed local is named."""
    from fr.triage.wave_driver import WaveDriver

    asked: list[int] = []
    monkeypatch.setattr(WaveDriver, "warn_unpushed_state", lambda self: asked.append(1))
    _newer_state_pass(monkeypatch, tmp_path)
    from fr import __version__

    # the installed code is the running code: nothing newer to restart on, so it refuses
    monkeypatch.setattr(triage_batch_cmd, "installed_identity", lambda: installed_as(__version__))
    result = _drive_named(tmp_path, "--yes")
    assert result.exit_code == 2, result.output
    assert execs == []
    assert asked == [1]


# ------------------------------------------- spec 2026-12-01-restart-fresh-sessions R1, R2


def test_the_restart_excludes_the_closeout_the_same_pass_started(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    rrunner.handle = "w1:p6"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    (exclude,) = rrunner.restarts
    assert "w1:p6" in exclude


def test_a_pass_longer_than_the_grace_still_excludes_what_it_started(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    clock = [NOW]
    monkeypatch.setattr(triage_batch_cmd, "_now", lambda: clock[0])
    real_dispatch = rrunner.dispatch

    def _slow(item: Any) -> Any:
        handle = real_dispatch(item)
        clock[0] = NOW + timedelta(minutes=20)  # the rest of the pass outlives the grace
        return handle

    rrunner.dispatch = _slow  # type: ignore[method-assign]
    rrunner.handle = "w1:p6"
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    (exclude,) = rrunner.restarts
    assert "w1:p6" in exclude


def test_an_unreadable_state_at_restart_time_restarts_nothing_and_says_so(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    from fr.triage import fresh_sessions
    from fr.triage.errors import TriageError

    def _unreadable(path: Any) -> Any:
        raise TriageError("judgements.yaml: truncated")

    monkeypatch.setattr(fresh_sessions, "load_judgements", _unreadable)
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert rrunner.restarts == []
    assert out.count("no session restarted") == 1
    assert "judgements.yaml: truncated" in out


# ------------------------------------------- spec 2026-12-01-restart-fresh-sessions R4, R5


def test_a_lost_name_is_named_and_counted_on_the_summary_line(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner
) -> None:
    from fr_dispatch.protocols import RestartSummary

    rrunner.summary = RestartSummary(
        ok=3, skipped=0, unnamed=(("w1:p2", "name still other"), ("w1:p3", "pane w1:p3 not listed"))
    )
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert "restart: 3 ok, 0 skipped, 0 failed, 2 name(s) not restored" in out
    assert "restart: name not restored w1:p2: name still other" in out
    assert "restart: name not restored w1:p3: pane w1:p3 not listed" in out


def test_unreadable_ages_are_said_once_per_process(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    from fr_dispatch.protocols import RestartSummary

    rrunner.summary = RestartSummary(ok=0, skipped=2, age_unreadable=2)
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    driver = _driver(tmp_path, named=["b1"])
    driver.run_pass()
    driver.named = ["b2"]  # a second pass whose post_merge is owed again
    driver.run_pass()
    seen = capsys.readouterr()
    said = seen.out + seen.err
    assert len(rrunner.restarts) == 2
    assert said.count("age could not be read") == 1
    assert "2 pane(s)" in said


def test_unknown_drafts_are_said_once_per_process_with_the_reason(
    tmp_path: Path, world: World, checkout: DriveCheckout, rrunner: RestartingRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    """herdr-core R7: the driver restarts no hc session (hc cannot show a draft), counts
    them in `drafts_unknown` and says why once."""
    from fr_dispatch.protocols import RestartSummary

    assert RestartSummary(ok=0, skipped=0).drafts_unknown == 0
    rrunner.summary = RestartSummary(ok=0, skipped=3, drafts_unknown=3)
    _opted_in(world)
    _two_merged(world, tmp_path)
    checkout.released = True
    driver = _driver(tmp_path, named=["b1"])
    driver.run_pass()
    driver.named = ["b2"]
    driver.run_pass()
    seen = capsys.readouterr()
    said = seen.out + seen.err
    assert len(rrunner.restarts) == 2
    assert said.count("a draft in its input box") == 1
    assert "3 session(s)" in said
    assert "--discard-drafts" in said
