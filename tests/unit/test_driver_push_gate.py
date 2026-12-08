"""The unattended driver under `git.push`/`git.pr: ask` (spec 2026-11-30-push-settings-gate
R8, Design §F).

The triage driver (`fr triage batch drive`, `drive pass`) and the queue in the foreground
(`fr triage batch merge`) cannot answer a question, so a repo whose effective settings, read
from the checkout the driver pushes from, say `ask` for either setting gets no slot push, no
landing, no close-out and no export: its queue is `queue-held`, its close-out stays owed and
its export is a warning, each naming the setting. Every other repo of the scope proceeds, and
a repo on `auto` behaves exactly as before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.ghclient import BaseRules
from fr.git_policy import writer
from fr.triage.model import load_judgements
from fr.triage.wave_queue import QueueAction, QueuePlan

from tests.unit.settings_repo import land_on_main, make_repo
from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures register by import
    COLLECTED,
    REPO,
    DriveCheckout,
    GitDriveCheckout,
    World,
    _cursor,
    _drive,
    _export_drive,
    _exports,
    _finished_wave,
    _git,
    _lines,
    _merged,
    _opened,
    _pr_open,
    _queue_stub,
    _sandbox,
    checkout_fixture,
    git_checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import make_driver

OTHER = "derio-net/other"
REASON = "git.push: ask"


# ------------------------------------------------------------------ the reader


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def test_auto_settings_hold_nothing(repo: Path) -> None:
    assert writer.refuse_unattended_under_ask(repo) is None
    land_on_main(repo, "git:\n  push: auto\n  pr: auto\n")
    assert writer.refuse_unattended_under_ask(repo) is None


@pytest.mark.parametrize(
    ("text", "named"),
    [("git:\n  push: ask\n", "git.push: ask"), ("git:\n  pr: ask\n", "git.pr: ask")],
)
def test_either_setting_on_ask_is_a_reason_naming_it(repo: Path, text: str, named: str) -> None:
    land_on_main(repo, text)
    why = writer.refuse_unattended_under_ask(repo)
    assert why is not None and named in why
    assert "unattended" in why


def test_unreadable_settings_hold_the_repo(repo: Path) -> None:
    """Fail closed: settings fr cannot read may say `ask`, and the driver cannot ask."""
    land_on_main(repo, "nope: 1\n")
    why = writer.refuse_unattended_under_ask(repo)
    assert why is not None and "settings" in why


# ------------------------------------------------------------------ the queue


class _Asks:
    """`refuse_unattended_under_ask`, answering `ask` for the paths in *asking*."""

    def __init__(self, *asking: Path) -> None:
        self.asking = set(asking)
        self.read: list[Path] = []

    def __call__(self, root: Path) -> str | None:
        self.read.append(Path(root))
        return f"{REASON}: held for the test" if Path(root) in self.asking else None


def test_a_queue_repo_under_ask_is_held_and_nothing_is_built_or_landed(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    asks = _Asks(checkout.path)
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", asks)
    _pr_open(world, tmp_path)
    world.config = {"queue": {"ci": "push", "land": "push"}, "merge_method": "merge"}
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "queue-held" in out and REASON in out
    assert not _opened(world) and world.queue_plans == [] and world.merged == []
    assert checkout.path in asks.read  # read from the checkout the driver pushes from


def test_a_queue_repo_on_auto_is_planned_exactly_as_before(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    asks = _Asks()
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", asks)
    _pr_open(world, tmp_path)
    world.config = {"queue": {"ci": "push", "land": "push"}, "merge_method": "merge"}
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code in (0, 3), out
    assert "queue-held" not in out
    assert _opened(world)  # the queue planned its work
    assert checkout.path in asks.read


def _two_repo_driver(
    tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch, asks: _Asks,
    checkouts: dict[str, DriveCheckout], *, queue_only: bool = False,
) -> Any:  # fmt: skip
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={}, max_inflight=4,
        yes=True,
    )  # fmt: skip
    driver.queue_only = queue_only
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", asks)
    monkeypatch.setattr(driver, "client", lambda facts, repo: world)
    monkeypatch.setattr(driver, "checkout", lambda repo: checkouts[repo])
    monkeypatch.setattr(driver, "_ci_none", lambda repo: False)
    monkeypatch.setattr(driver, "_base_rules", lambda facts, repo: BaseRules())
    monkeypatch.setattr(driver, "_landing_hold", lambda facts, repo: None)
    return driver


@pytest.mark.parametrize("queue_only", [False, True])
def test_only_the_repo_under_ask_is_held_and_the_other_proceeds(
    tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch, queue_only: bool
) -> None:
    """The drive and `fr triage batch merge` (`queue_only`) share `_queue_gate`: the repo
    under ask is held with the reason, the other's plan is untouched."""
    a = DriveCheckout(tmp_path / "a", world)
    b = DriveCheckout(tmp_path / "b", world)
    asks = _Asks(a.path)
    driver = _two_repo_driver(
        tmp_path, world, monkeypatch, asks, {REPO: a, OTHER: b}, queue_only=queue_only
    )
    facts = world.facts()
    assert REASON in (driver._queue_refusal(facts, REPO) or "")
    assert driver._queue_refusal(facts, OTHER) is None
    monkeypatch.setattr(driver, "_queue_executor", lambda facts, repo: None)
    build = QueueAction("queue-build", REPO, "build", wave=None)
    held = driver._queue_gate(
        QueuePlan(repo=REPO, phase="open", wave=None, actions=(build,)), facts
    )
    assert [x.kind for x in held.actions] == ["queue-held"]
    assert REASON in held.actions[0].detail
    other = QueuePlan(repo=OTHER, phase="open", wave=None, actions=(build,))
    assert driver._queue_gate(other, facts).actions == (build,)


def test_the_resume_pass_writes_nothing_to_a_repo_under_ask(
    tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A killed driver's half-done queue (R24) is not finished by pushes under ask."""
    a = DriveCheckout(tmp_path / "a", world)
    driver = _two_repo_driver(tmp_path, world, monkeypatch, _Asks(a.path), {REPO: a})
    resumed: list[str] = []
    monkeypatch.setattr(driver, "_queue_executor",
                        lambda facts, repo: resumed.append(repo))  # fmt: skip
    from fr.triage.model import Judgements, QueueRecord, Scope
    from fr.triage.scope_config import scope_id

    record = QueueRecord(repo=REPO, wave=None, base="m" * 40,
                         scope=scope_id(Scope(kind="repo", target=REPO)))  # fmt: skip
    judgements = Judgements.model_validate({"schema": 15, "queues": [record.model_dump()]})
    assert driver._queue_resume(world.facts(), judgements, ()) is False
    assert resumed == []


# ------------------------------------------------------------------ the close-out


def test_a_close_out_under_ask_stays_owed_with_the_reason_and_starts_no_session(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", _Asks(checkout.path))
    world.config = {"post_merge": ["./scripts/install.sh"]}
    _merged(world, tmp_path)
    _cursor(checkout, "2026-10-01-b1", "feat/batch-b1")
    checkout.released = True
    code, out = _drive(tmp_path, "--once", "--yes")
    assert runner.dispatched == [], out
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []
    (line,) = _lines(out, "closeout")
    assert "close-out held" in line and REASON in line
    # on a later pass, on auto, it starts: it stayed owed
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", _Asks())
    code, out = _drive(tmp_path, "--once", "--yes")
    assert [i.id for i in runner.dispatched] == [COLLECTED], out


# ------------------------------------------------------------------ the export


def test_an_export_under_ask_is_a_warning_and_pushes_and_opens_nothing(
    tmp_path: Path, world: World, git_checkout: GitDriveCheckout
) -> None:
    """The real reader, on the real clone the export pushes from."""
    land_on_main(git_checkout.path, "git:\n  push: ask\n")
    state = _finished_wave(tmp_path, world)
    code, out = _export_drive(state, "--once", "--yes")
    assert not any(c.startswith("pr_create") for c in world.calls), out
    assert _exports(state) == []
    heads = _git(git_checkout.path, "ls-remote", "--heads", "origin")
    assert "export" not in heads
    (line,) = [x for x in out.splitlines() if x.startswith("warn ") and "export" in x]
    assert "git.push: ask" in line


# ------------------------------------------------------------------ the read is this pass's


def test_a_repo_switched_to_ask_between_passes_is_held_the_very_next_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r2: the settings are read from the clone's remote default ref, so the hold
    fetches before it reads. A repo whose `main` turns `git.push: ask` between two passes is
    held by the first hold read of the next pass, before anything else of that pass fetched,
    never one pass late."""
    from fr.triage.gitseam import Checkout

    from tests.unit.settings_repo import git

    work = make_repo(tmp_path)
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path / "state", named=None, checkouts={},
        max_inflight=4, yes=True,
    )  # fmt: skip
    clone = Checkout(work)
    monkeypatch.setattr(driver, "checkout", lambda repo: clone)
    assert driver.unattended_hold(REPO) is None  # pass 1: auto

    other = tmp_path / "other"  # the operator turns the repo to ask, between the passes
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(other))
    land_on_main(other, "git:\n  push: ask\n")

    driver._forget_fetches()  # pass 2 starts: its per-pass reads are forgotten
    driver._under_ask.clear()
    why = driver.unattended_hold(REPO)  # the pass's first read of the repo
    assert why is not None and REASON in why


def test_a_failed_fetch_in_the_hold_read_is_the_passs_failed_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r2: the hold's fetch is the pass's one fetch of the repo (R19). When it
    fails, the settings are read from the last fetched ref, and every later fetch of the
    repo this pass raises the same failure, which holds the repo (default branch unknown)."""
    from fr.triage.gitseam import Checkout, GitError

    work = make_repo(tmp_path)
    land_on_main(work, "git:\n  pr: ask\n")  # what the last fetch saw
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path / "state", named=None, checkouts={},
        max_inflight=4, yes=True,
    )  # fmt: skip
    clone = Checkout(work)
    tries: list[int] = []

    def refuse() -> None:
        tries.append(1)
        raise GitError("origin unreachable")

    monkeypatch.setattr(clone, "fetch", refuse)
    monkeypatch.setattr(driver, "checkout", lambda repo: clone)
    why = driver.unattended_hold(REPO)
    assert why is not None and "git.pr: ask" in why
    with pytest.raises(GitError, match="origin unreachable"):
        driver._fetch_once(REPO, clone)
    assert tries == [1]  # one fetch per repo per pass, failed or not


# ------------------------------------------------------------------ the per-batch close-out


def _per_batch_close_out(
    tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch, asks: _Asks,
    checkout: DriveCheckout, *, recorded: bool,
) -> tuple[str, bool, list[str], Any]:  # fmt: skip
    """`_close_out` for one batch (the per-batch close-out, not a collected one), with the
    runner that would start its session recording what it was asked."""
    from fr.triage.batch_drive_types import Action
    from fr.triage.model import load_judgements as load

    from tests.unit.test_triage_batch_drive_cmd import _batch, _dispatch_event, _state

    _merged(world, tmp_path)
    state = _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    judgements = load(state / "judgements.yaml")
    (batch,) = judgements.batches
    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={}, max_inflight=4,
        yes=True,
    )  # fmt: skip
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", asks)
    monkeypatch.setattr(driver, "checkout", lambda repo: checkout)
    asked: list[str] = []

    class _Refuses:  # a runner that takes no run-unit work: the close-out stops at it
        def can_dispatch(self, item: Any) -> bool:
            return False

    monkeypatch.setattr(driver, "runner", lambda name: asked.append(name) or _Refuses())
    action = Action("closeout", "b1", "close out b1", recorded=recorded)
    line, did = driver._close_out(action, world.facts(), judgements, batch, REPO)
    return line, did, asked, load(state / "judgements.yaml")


def test_a_per_batch_close_out_under_ask_is_held_and_starts_no_session(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r6: the `not action.recorded` hold of `_close_out` (R8). Nothing is
    recorded and no runner is asked: the close-out stays owed for a later pass."""
    line, did, asked, after = _per_batch_close_out(
        tmp_path, world, monkeypatch, _Asks(checkout.path), checkout, recorded=False
    )
    assert line.startswith("close-out held: ") and REASON in line
    assert did is False and asked == []
    assert not [e for b in after.batches for e in b.events if e.kind == "closeout"]


def test_a_per_batch_close_out_on_auto_goes_on_to_its_runner(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: the same close-out on auto passes the hold and asks for its runner."""
    from fr.triage.drive_errors import DriverRefusal

    with pytest.raises(DriverRefusal, match="run-unit"):
        _per_batch_close_out(tmp_path, world, monkeypatch, _Asks(), checkout, recorded=False)


def test_a_live_close_out_tab_is_recorded_under_ask_it_writes_nothing_to_the_repo(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tab the runner already holds (`recorded`) is only recorded in the scope's state:
    the hold is for a session the driver would start, so it does not apply."""
    line, did, asked, after = _per_batch_close_out(
        tmp_path, world, monkeypatch, _Asks(checkout.path), checkout, recorded=True
    )
    assert did is True and line.startswith("recorded the live ") and asked == []
    assert [e.kind for b in after.batches for e in b.events if e.kind == "closeout"]


# ------------------------------------------------------------------ fr triage batch merge


def test_batch_merge_holds_a_repo_under_ask_end_to_end(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p3-r6: the foreground queue (`WaveDriver.queue_only`), through its command:
    a repo under ask is held with the setting, and nothing is built, pushed or merged."""
    from tests.unit.test_triage_batch_drive_cmd import _recording_queue
    from tests.unit.test_triage_batch_merge import _merge, _ready

    clone = DriveCheckout(tmp_path / "clone", world)
    clone.path.mkdir()
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: clone)
    _recording_queue(monkeypatch, world)
    asks = _Asks(clone.path)
    monkeypatch.setattr(writer, "refuse_unattended_under_ask", asks)
    _ready(world, tmp_path, 1)

    def _nap(seconds: float) -> None:  # a held repo stops at once; it never waits
        raise AssertionError("batch merge waited on a repo under ask")

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _nap)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 1, out
    assert REASON in out
    assert world.queue_plans == [] and world.merged == []
    assert not [c for c in world.calls if c.startswith("pr_merge")]
    assert load_judgements(tmp_path / "judgements.yaml").queues == []
    assert clone.path in asks.read  # read from the clone the queue would push from
