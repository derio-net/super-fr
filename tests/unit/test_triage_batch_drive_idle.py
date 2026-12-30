"""`fr triage batch drive` reports idle sessions (driver-sessions §D, R7).

The world, clone and runner are `test_triage_batch_drive_cmd`'s; the inspecting runner is a
`FakeRunner` that also answers `session_statuses`. Nothing here touches a real herdr pane.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd, triage_drive_loop
from fr.triage.session_watch import RunnerAccess, SessionWatch

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 — fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _lines,
    _state,
    checkout_fixture,
    runner_fixture,
    sleeps_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import make_driver

BATCH_ITEM = f"{REPO}/run/batch-b1"
CLOSEOUT_ITEM = f"{REPO}/run/closeout-b1"


class InspectingRunner(FakeRunner):
    """A runner that reports session state (`SessionInspector`)."""

    def __init__(self) -> None:
        super().__init__()
        self.status: dict[str, str] = {}
        self.asked: list[list[str]] = []

    def session_statuses(self, items: Any) -> dict[str, str]:
        self.calls.append("session_statuses")
        self.asked.append([i.id for i in items])
        return {i.id: self.status.get(i.id, "absent") for i in items}


@pytest.fixture(autouse=True)
def _idle_probe_reads_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the runner is asked here is the idle probe's alone: the session watch, which reads
    every session in flight at the pass's end (test_session_watch_drive.py), reads none, and
    neither does the worker limit's reading before each plan (test_triage_driver_cap.py)."""
    monkeypatch.setattr(
        triage_batch_cmd, "observe", lambda runner, items: dict.fromkeys((i.id for i in items),
                                                                          "not read here")
    )  # fmt: skip

    def watch(driver: object, target: Path, yes: bool) -> SessionWatch:
        return SessionWatch(
            target, triage_batch_cmd._now, None,
            lambda name: RunnerAccess("not read here", "not reached here"),
            lambda kind, line: None, write=yes,
        )  # fmt: skip

    monkeypatch.setattr(triage_drive_loop, "_session_watch", watch)


@pytest.fixture(name="inspector")
def inspector_fixture(monkeypatch: pytest.MonkeyPatch) -> InspectingRunner:
    fake = InspectingRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _dispatched(world: World, tmp_path: Path, *, pr: bool = False) -> None:
    world.issues[1] = "open"
    if pr:
        world.pr(101, "feat/batch-b1", [1])
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))


def _driver(tmp_path: Path) -> Any:
    return make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={REPO.lower(): None},
        max_inflight=4, yes=True, scope_args=["--repo", REPO, "--dir", str(tmp_path)],
    )  # fmt: skip


def test_an_idle_batch_session_with_no_pr_is_reported_with_its_focus_command(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    (warn,) = [ln for ln in _lines(out, "warn") if "focus it" in ln]
    assert f"{BATCH_ITEM} is idle, dispatched " in warn and "min ago, with no PR" in warn
    assert "fr triage batch focus b1" in warn


def test_it_is_reported_once_across_passes_and_never_ends_the_drive(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"
    driver = _driver(tmp_path)
    driver.run_pass()
    driver.run_pass()
    seen = capsys.readouterr()
    assert (seen.out + seen.err).count("is idle, dispatched") == 1


@pytest.mark.parametrize("status", ["working", "blocked", "absent", "unknown"])
def test_a_session_that_is_not_idle_is_not_reported(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner,
    status: str,
) -> None:  # fmt: skip
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = status
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out


def test_only_candidates_are_probed(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    # a PR exists: the session is not a candidate, so the runner is never asked
    _dispatched(world, tmp_path, pr=True)
    inspector.status[BATCH_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out and inspector.asked == []


def test_a_young_dispatch_is_not_a_candidate(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"
    world.config = {"idle_session_minutes": 60 * 24 * 365}
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out and inspector.asked == []


def test_without_yes_no_runner_is_read(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once")
    assert code in (0, 3), out
    assert inspector.asked == []


def test_a_runner_that_cannot_inspect_is_skipped(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _dispatched(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out


def test_a_refusing_runner_is_soft_and_reported_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"
    inspector.preflight = lambda items: "no herdr"  # type: ignore[method-assign]
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out and inspector.asked == []
    assert out.count("cannot report session status: no herdr") == 1


def test_a_raising_runner_reports_nothing_idle_and_the_failure_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = "idle"

    def boom(items: Any) -> Any:
        raise RuntimeError("tab list failed")

    inspector.session_statuses = boom  # type: ignore[method-assign]
    driver = _driver(tmp_path)
    driver.run_pass()
    driver.run_pass()
    seen = capsys.readouterr()
    text = seen.out + seen.err
    assert "focus it" not in text and "is idle" not in text
    assert text.count("cannot report session status: tab list failed") == 1


def test_a_runner_that_will_not_load_says_what_is_lost_not_closing(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Said once, with what the first reader loses: the worker limit reads before the idle
    probe (batch-worker-capacity R3), and an unread worker keeps its slot."""
    import typer

    def refuse(name: str) -> Any:
        raise typer.Exit(code=2)

    monkeypatch.setattr(triage_batch_cmd, "load_runner", refuse)
    _dispatched(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert out.count("could not be loaded") == 1
    assert "its workers are not read, so each keeps its slot" in out
    assert "sessions are not closed" not in out


@pytest.mark.parametrize("status", ["idle", "done"])
def test_an_idle_or_done_session_is_reported(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner,
    status: str,
) -> None:  # fmt: skip
    _dispatched(world, tmp_path)
    inspector.status[BATCH_ITEM] = status
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    (warn,) = [ln for ln in _lines(out, "warn") if "focus it" in ln]
    assert f"{BATCH_ITEM} is {status}, dispatched " in warn


def test_a_cancelled_batch_with_a_leftover_idle_session_is_not_probed_or_reported(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    world.issues[1] = "open"
    cancel = "      - {kind: cancel, at: 2026-10-01T11:00:00Z}\n"
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + cancel))
    inspector.status[BATCH_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out and inspector.asked == []


def test_one_session_statuses_call_per_runner_per_pass_with_two_candidates(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    world.issues[1] = world.issues[2] = "open"
    _state(
        tmp_path, world,
        _batch("b1", 1, events=_dispatch_event("b1")),
        _batch("b2", 2, events=_dispatch_event("b2")),
    )  # fmt: skip
    inspector.status[BATCH_ITEM] = inspector.status[f"{REPO}/run/batch-b2"] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert inspector.calls.count("session_statuses") == 1
    assert len(inspector.asked) == 1 and sorted(inspector.asked[0]) == [
        BATCH_ITEM, f"{REPO}/run/batch-b2",
    ]  # fmt: skip
    assert len([ln for ln in _lines(out, "warn") if "focus it" in ln]) == 2


def test_a_finished_closeout_is_not_probed_or_reported(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    world.issues[1] = "closed"
    world.pr(101, "feat/batch-b1", [1], state="MERGED",
             merged_at=(NOW - timedelta(hours=3)).isoformat())  # fmt: skip
    closeout = (
        f"      - {{kind: closeout, at: {(NOW - timedelta(hours=2)).isoformat()}, "
        "runner: fake, handle: h, archived: 5}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + closeout))
    inspector.status[CLOSEOUT_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "focus it" not in out


def test_an_idle_closeout_with_no_archive_pr_is_reported(
    tmp_path: Path, world: World, checkout: DriveCheckout, inspector: InspectingRunner
) -> None:
    world.issues[1] = "closed"
    world.pr(101, "feat/batch-b1", [1], state="MERGED",
             merged_at=(NOW - timedelta(hours=3)).isoformat())  # fmt: skip
    closeout = (
        f"      - {{kind: closeout, at: {(NOW - timedelta(hours=2)).isoformat()}, "
        "runner: fake, handle: h}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + closeout))
    inspector.status[CLOSEOUT_ITEM] = "idle"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    (warn,) = [ln for ln in _lines(out, "warn") if "focus it" in ln]
    assert f"{CLOSEOUT_ITEM} is idle, close-out started " in warn
    assert "min ago, with no archive PR" in warn
    assert "fr triage batch focus b1 --closeout" in warn
