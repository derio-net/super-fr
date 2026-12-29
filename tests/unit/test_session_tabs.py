"""Workers shown in tabs by the driver and the batch commands (spec
2026-12-batch-herdr-visible-workers R4, R7-R9).

The world, clone and runner are the drive, dispatch, adopt and replace tests' own; the
presenting runner is their `FakeRunner` that also implements `SessionPresenter` and records
what it was asked to show. No runner, hc or window is real.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.commands import triage_batch_cmd
from fr.triage import session_tabs
from fr.triage.drive_errors import DriverRefusal
from fr.triage.model import Batch, load_judgements
from fr.triage.wave_driver_reach import ForgeReadError
from fr_dispatch.protocols import SessionView

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 — fixtures
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _state,
    checkout_fixture,
    sleeps_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import make_driver


class Presenting(FakeRunner):
    """A FakeRunner that is also a `SessionPresenter`: every item is visible unless *views*
    says otherwise; *raises* makes the call fail."""

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[list[tuple[str, str]]] = []
        self.views: dict[str, SessionView] = {}
        self.raises: Exception | None = None
        self.on_show: Any = None

    def show_sessions(self, items: Any) -> dict[str, SessionView]:
        self.calls.append("show_sessions")
        self.shown.append([(i.id, i.payload["tab"]) for i in items])
        if self.on_show is not None:
            self.on_show()
        if self.raises is not None:
            raise self.raises
        return {
            i.id: self.views.get(i.id) or SessionView(i.id, "t7", True, tab="x", space="main")
            for i in items
        }


@pytest.fixture(name="presenter")
def presenter_fixture(monkeypatch: pytest.MonkeyPatch) -> Presenting:
    fake = Presenting()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _batches(text: str) -> list[Batch]:
    return [Batch.model_validate(b) for b in yaml.safe_load(text)]


# --- the items and their tab names (R4) ------------------------------------------------

EVENTS = """
- id: b1
  title: b1
  ids: ["super-fr#7", "super-fr#9"]
  launch: {runner: fake, harness: claude, model: m}
  events:
    - {kind: dispatch, at: 2026-10-01T10:00:00Z, runner: herdr-core, handle: t1, branch: feat/batch-b1}
    - {kind: conflict, at: 2026-10-02T11:57:00Z, head: sha-1, paths: [a.py], delivered: fresh}
    - {kind: closeout, at: 2026-10-02T11:58:00Z, runner: herdr-core, handle: h, run: r1}
    - {kind: archive_conflict, at: 2026-10-02T11:59:00Z, head: sha-2, pr: 201, delivered: fresh}
"""  # noqa: E501


def test_a_batch_names_each_of_its_sessions() -> None:
    (batch,) = _batches(EVENTS)
    refs = session_tabs.batch_sessions(REPO, batch)
    assert [(r.item.rsplit("/", 1)[1], r.runner, r.tab) for r in refs] == [
        ("batch-b1", "herdr-core", "b1 #7 #9"),
        ("closeout-b1", "herdr-core", "b1 #7 #9 close-out"),
        ("conflict-b1-1", "herdr-core", "b1 #7 #9 conflict 1"),
        ("archive-conflict-b1-1", "herdr-core", "b1 #7 #9 archive conflict 1"),
    ]


def test_a_collected_closeout_is_named_by_its_own_run() -> None:
    (batch,) = _batches(
        EVENTS.replace("run: r1}", "run: r1, archive: chore/closeout-2026-10-02-3}")
    )
    closeout = session_tabs.batch_sessions(REPO, batch)[1]
    assert closeout.item == f"{REPO}/run/closeout-2026-10-02-3"
    assert closeout.tab == "closeout-2026-10-02-3"


def test_a_closeout_by_hand_has_no_session() -> None:
    (batch,) = _batches(EVENTS.replace("runner: herdr-core, handle: h", "runner: hand, handle: h"))
    assert not [r for r in session_tabs.batch_sessions(REPO, batch) if "closeout" in r.item]


def test_new_lines_says_each_reason_once_until_the_worker_is_seen() -> None:
    said: session_tabs.Said = {}
    hidden = {"i": SessionView("i", "t7", False, reason="no window")}
    other = {"i": SessionView("i", "t7", False, reason="no pane")}
    seen = {"i": SessionView("i", "t7", True, warnings=("keep stays on",))}
    assert session_tabs.new_lines(hidden, said) == ["i is not visible in a Herdr tab: no window"]
    assert session_tabs.new_lines(hidden, said) == []
    assert session_tabs.new_lines(other, said) == ["i is not visible in a Herdr tab: no pane"]
    assert session_tabs.new_lines(hidden, said) == []  # said already, the worker never seen
    assert session_tabs.new_lines(seen, said) == ["i: keep stays on"]
    assert session_tabs.new_lines(seen, said) == []
    assert session_tabs.new_lines(hidden, said) == ["i is not visible in a Herdr tab: no window"]


# --- the driver's pass (R8) ------------------------------------------------------------


def _world(world: World, tmp_path: Path) -> None:
    """b1 dispatched with its PR open; b2 dispatched, then cancelled; b3 of wave 2 never
    dispatched."""
    for n in (1, 2, 3):
        world.issues[n] = "open"
    world.pr(101, "feat/batch-b1", [1], draft=True)
    cancel = "      - {kind: cancel, at: 2026-10-01T11:00:00Z}\n"
    _state(tmp_path, world,
           _batch("b1", 1, events=_dispatch_event("b1")),
           _batch("b2", 2, events=_dispatch_event("b2") + cancel),
           _batch("b3", 3, wave=2))  # fmt: skip


def test_a_yes_pass_shows_the_dispatched_batches_workers_only(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting
) -> None:
    _world(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 0, out
    shown = presenter.shown[0]
    assert (f"{REPO}/run/batch-b1", "b1 #1") in shown
    assert not [i for i, _ in shown if i.endswith("batch-b2")]  # cancelled
    dispatched = "dispatch" in presenter.calls  # b3 is dispatched by this pass, then shown
    assert (f"{REPO}/run/batch-b3", "b3 #3") in shown if dispatched else len(shown) == 1
    assert presenter.calls.index("show_sessions") == len(presenter.calls) - 1  # after the pass


def test_a_dry_run_shows_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting
) -> None:
    _world(world, tmp_path)
    code, out = _drive(tmp_path, "--once")
    assert code == 0, out
    assert presenter.shown == []


def test_a_hidden_worker_is_said_once_per_reason_and_a_runner_error_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting
) -> None:
    _world(world, tmp_path)
    item = f"{REPO}/run/batch-b1"
    presenter.views[item] = SessionView(
        item, "t7", False, reason="no Herdr window is open; reach terminal t7 with `hc attach t7`"
    )
    driver = make_driver(triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
                         checkouts={}, max_inflight=4, yes=True)  # fmt: skip
    driver._run_pass = lambda: (False, None, [])  # type: ignore[method-assign,assignment]
    lines: list[str] = []
    driver.ports = driver.ports.__class__(
        **{**driver.ports.__dict__, "err_console": lambda text, **_: lines.append(str(text))}
    )
    driver.run_pass()
    driver.run_pass()
    assert len(presenter.shown) == 2
    assert lines == [f"warning: {item} is not visible in a Herdr tab: no Herdr window is open; "
                     "reach terminal t7 with `hc attach t7`"]  # fmt: skip
    presenter.raises = RuntimeError("hc gone")
    driver.run_pass()
    driver.run_pass()
    assert sum("could not show its workers: hc gone" in line for line in lines) == 1


def test_a_new_driver_process_says_it_again(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting
) -> None:
    _world(world, tmp_path)
    item = f"{REPO}/run/batch-b1"
    presenter.views[item] = SessionView(item, "t7", False, reason="no pane")
    for _ in range(2):  # two processes: two drivers
        code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
        assert code == 0, out
        assert out.count("is not visible in a Herdr tab: no pane") == 1


@pytest.mark.parametrize(
    "outcome",
    [
        "quiet",  # nothing changed: the pass returns its last summary
        ForgeReadError("a forge read failed: 502", code=1),
        DriverRefusal("runner-refused:fake", "runner `fake` refused: no herdr"),
        RuntimeError("anything else"),
        __import__("typer").Exit(2),  # a refusal exits through typer: still an Exception
    ],
)
def test_every_way_out_of_a_yes_pass_shows_and_keeps_its_own_error(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting, outcome: Any
) -> None:
    _world(world, tmp_path)
    driver = make_driver(triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
                         checkouts={}, max_inflight=4, yes=True)  # fmt: skip

    def _run_pass() -> Any:
        if isinstance(outcome, Exception):
            raise outcome
        return False, None, []

    driver._run_pass = _run_pass  # type: ignore[method-assign]
    presenter.raises = RuntimeError("the show failed too")  # never replaces the pass's error
    if isinstance(outcome, Exception):
        with pytest.raises(type(outcome)) as caught:
            driver.run_pass()
        assert caught.value is outcome
    else:
        assert driver.run_pass() == (False, None, [])
    assert len(presenter.shown) == 1


def test_a_drive_of_named_batches_shows_only_their_workers(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting
) -> None:
    """p1-r7: `fr triage batch drive b1` shows b1's workers, never another batch's."""
    for n in (1, 2):
        world.issues[n] = "open"
    _state(tmp_path, world,
           _batch("b1", 1, events=_dispatch_event("b1")),
           _batch("b2", 2, events=_dispatch_event("b2")))  # fmt: skip
    for named, want in ((["b1"], ["b1"]), (None, ["b1", "b2"])):
        presenter.shown.clear()
        driver = make_driver(triage_batch_cmd._scope(REPO, None), tmp_path, named=named,
                             checkouts={}, max_inflight=4, yes=True)  # fmt: skip
        driver._run_pass = lambda: (False, None, [])  # type: ignore[method-assign,assignment]
        driver.run_pass()
        assert [i.rsplit("-", 1)[1] for i, _ in presenter.shown[0]] == want


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), SystemExit(143)])
def test_a_pass_stopped_by_a_signal_or_ctrl_c_shows_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, presenter: Presenting, stop: Any
) -> None:
    """p1-r2: a stop request ends the pass at once: no label writes and no 10-second wait that
    could outlast the supervisor's grace period and keep the lease."""
    _world(world, tmp_path)
    driver = make_driver(triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
                         checkouts={}, max_inflight=4, yes=True)  # fmt: skip

    def _run_pass() -> Any:
        raise stop

    driver._run_pass = _run_pass  # type: ignore[method-assign]
    with pytest.raises(type(stop)):
        driver.run_pass()
    assert presenter.shown == []


def test_a_runner_without_the_protocol_is_silent(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = FakeRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: plain)
    _world(world, tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code == 0, out
    assert "tab" not in out


def test_a_merged_batch_still_shows_its_closeout_until_archived(
    tmp_path: Path, world: World, presenter: Presenting
) -> None:
    from fr.triage.model import load_scope_facts

    world.issues[1] = "closed"
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at="2026-10-02T11:00:00+00:00")
    closeout = "      - {kind: closeout, at: 2026-10-02T11:59:00Z, runner: fake, handle: h}\n"
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + closeout))
    facts = load_scope_facts(tmp_path / "facts.json", triage_batch_cmd._scope(REPO, None))
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    items = session_tabs.pass_items(triage_batch_cmd.command_ports(), facts, batches)
    assert [i.payload["tab"] for i in items["fake"]] == ["b1 #1", "b1 #1 close-out"]
    archived = closeout.replace("handle: h}", "handle: h, archived: 301}")
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + archived))
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    assert session_tabs.pass_items(triage_batch_cmd.command_ports(), facts, batches) == {}


def test_a_batch_whose_pr_was_closed_unmerged_still_shows_its_worker(
    tmp_path: Path, world: World
) -> None:
    """p1-r9: an `abandoned` batch (its PR closed unmerged) can still have a live worker waiting
    on a form; it is asked for like any other dispatched batch."""
    from fr.triage.batch import derive_batch_stage
    from fr.triage.model import load_scope_facts

    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1], state="CLOSED")
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    facts = load_scope_facts(tmp_path / "facts.json", triage_batch_cmd._scope(REPO, None))
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    assert derive_batch_stage(batches[0], facts) == "abandoned"
    items = session_tabs.pass_items(triage_batch_cmd.command_ports(), facts, batches)
    assert [i.id for i in items["fake"]] == [f"{REPO}/run/batch-b1"]


# --- the batch commands (R9) -----------------------------------------------------------


def _dispatch_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Presenting:
    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_triage_batch_dispatch import MEMBERS, FakeCheckout
    from tests.unit.test_triage_batch_dispatch import _state as dispatch_state

    gh = FakeGhClient()
    for n in (*MEMBERS, 420):
        gh.add_issue(REPO, n)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: gh)
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda p: FakeCheckout(tmp_path / "c"))
    runner = Presenting()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    dispatch_state(tmp_path)
    return runner


def _dispatch(tmp_path: Path) -> tuple[int, str]:
    from tests.unit.test_triage_batch_dispatch import _dispatch as dispatch

    return dispatch(tmp_path, "lifecycle", "--yes")


def test_batch_dispatch_shows_its_worker_after_the_event_is_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = _dispatch_world(tmp_path, monkeypatch)
    events: list[int] = []
    runner.on_show = lambda: events.append(
        len(load_judgements(tmp_path / "judgements.yaml").batches[0].events)
    )
    item = f"{REPO}/run/batch-lifecycle"
    runner.views[item] = SessionView(item, "t7", False, reason="no window; `hc attach t7`")
    code, out = _dispatch(tmp_path)
    assert code == 0, out
    assert runner.shown == [[(item, "lifecycle #577 #575")]]
    assert events == [1]  # the dispatch event was saved before the show
    assert "not visible in a Herdr tab: no window; `hc attach t7`" in out


def test_a_failure_to_show_never_fails_the_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = _dispatch_world(tmp_path, monkeypatch)
    runner.raises = RuntimeError("window gone")
    code, out = _dispatch(tmp_path)
    assert code == 0, out
    assert "could not show batch lifecycle's worker: window gone" in out
    assert len(load_judgements(tmp_path / "judgements.yaml").batches[0].events) == 1
    assert runner.calls.count("dispatch") == 1


def test_a_dispatch_whose_forge_write_fails_still_shows_its_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r5: the worker is shown once its dispatch event is saved; a failed member label
    after it keeps its own exit code and message."""
    from fr.triage import batch_dispatch

    runner = _dispatch_world(tmp_path, monkeypatch)
    monkeypatch.setattr(batch_dispatch, "_forge_writes", lambda *a: ["super-fr#577: HTTP 502"])
    code, out = _dispatch(tmp_path)
    assert code == 1 and "HTTP 502" in out, out
    assert runner.shown == [[(f"{REPO}/run/batch-lifecycle", "lifecycle #577 #575")]]


def test_a_repair_that_records_a_live_dispatch_shows_its_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_triage_batch_dispatch import _dispatch as dispatch

    runner = _dispatch_world(tmp_path, monkeypatch)
    runner.live = {f"{REPO}/run/batch-lifecycle"}
    code, out = dispatch(tmp_path, "lifecycle", "--repair", "--yes", "--handle", "w2:p1K")
    assert code == 0, out
    assert "dispatch" not in runner.calls
    assert runner.shown == [[(f"{REPO}/run/batch-lifecycle", "lifecycle #577 #575")]]


def test_an_adopt_whose_forge_write_fails_still_shows_its_worker(
    monkeypatch: pytest.MonkeyPatch, adopt_world: Any
) -> None:
    from fr.triage import batch_adopt

    from tests.unit.test_triage_batch_adopt import ITEM, AdoptRunner, _adopt, _args

    class AdoptPresenting(AdoptRunner, Presenting):
        pass

    tmp_path, gh, _, checkout, rename = adopt_world
    runner = AdoptPresenting()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    real = batch_adopt._forge_writes
    monkeypatch.setattr(batch_adopt, "_forge_writes", lambda *a: ["super-fr#577: HTTP 502"])
    gh.remote_branches.discard((REPO, "feat/hand-started"))
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 1 and "mark every member" in out, out
    assert runner.shown == [[(ITEM, "lifecycle #577 #575")]]
    monkeypatch.setattr(batch_adopt, "_forge_writes", real)
    code, out = _adopt(tmp_path, *_args("--yes"))  # the re-run finishes it, and shows again
    assert code == 0, out
    assert len(runner.shown) == 2


def test_batch_adopt_shows_the_adopted_worker(
    monkeypatch: pytest.MonkeyPatch, adopt_world: Any
) -> None:
    from tests.unit.test_triage_batch_adopt import ITEM, AdoptRunner, _adopt, _args

    class AdoptPresenting(AdoptRunner, Presenting):
        pass

    tmp_path, gh, _, checkout, rename = adopt_world
    runner = AdoptPresenting()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    gh.remote_branches.discard((REPO, "feat/hand-started"))
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert runner.shown == [[(ITEM, "lifecycle #577 #575")]]
    assert "shown: batch lifecycle in tab 'x' of space 'main' (terminal t7)" in out


@pytest.fixture(name="adopt_world")
def adopt_world_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """`test_triage_batch_adopt`'s world, for the adopt test only."""
    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_triage_batch_adopt import MEMBERS, OLD, AdoptCheckout, FakeRename
    from tests.unit.test_triage_batch_dispatch import _state as dispatch_state

    client = FakeGhClient()
    client.comment_author = "operator"
    for n in (*MEMBERS, 420):
        client.add_issue(REPO, n)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    checkout = AdoptCheckout(tmp_path / "clone", client.remote_branches)
    client.remote_branches.add((REPO, OLD))
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)
    from fr.triage import batch_adopt

    rename = FakeRename(checkout)
    monkeypatch.setattr(batch_adopt, "rename_branch", rename)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home" / ".config"))
    dispatch_state(tmp_path)
    return tmp_path, client, None, checkout, rename
