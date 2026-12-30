"""The whole `fr triage batch drive --yes` loop with a real proof (spec
2026-12-batch-prerequisite-ancestry R1-R7, R13; Phase 2 review p2b-r4).

The drive command's own fake forge and runner (`test_triage_batch_drive_cmd`), over a REAL clone
for every read the proof makes: the pass holds a dependent whose prerequisite's merge commit is
not on origin yet and starts an independent batch beside it; once it lands, the next pass starts
the dependent from a branch whose record names the landing. A stop after the launch, before the
dispatch event is written, never launches it twice. The installed-candidate scenario
(`prerequisite_landings`) cannot run this command: it would need a fake forge for the lease, the
claims and the members, which is this module's.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd, triage_kanban_cmd
from fr.isolation.requires import Landing, required
from fr.triage.board_reads import read_board
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_drive_cmd import (
    NOW,
    REPO,
    DriveCheckout,
    FakeRunner,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _events,
    _landings_proven,
    _recording_queue,
    _state,
)
from tests.unit.test_triage_batch_drive_cmd import _queue_stub as _queue_stub  # autouse
from tests.unit.test_triage_batch_drive_cmd import _sandbox as _sandbox  # autouse
from tests.unit.test_triage_batch_drive_cmd import checkout_fixture as checkout_fixture
from tests.unit.test_triage_batch_drive_cmd import runner_fixture as runner_fixture
from tests.unit.test_triage_batch_drive_cmd import world_fixture as world_fixture
from tests.unit.test_triage_quota_loop import Meter
from tests.unit.test_triage_quota_passes import Rig


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


class ProvingCheckout(DriveCheckout):
    """DriveCheckout whose reads of origin's default branch and of the batch's branch are a
    REAL clone's: the proof, the record and the branch it makes are git's own."""

    def __init__(self, path: Path, world: World, real: Checkout) -> None:
        super().__init__(path, world)
        self.real = real

    def default_branch(self) -> str:
        return self.real.default_branch()

    def fetch(self) -> None:
        self.fetches += 1
        self.real.fetch()

    def rev_parse(self, ref: str) -> str:
        return self.real.rev_parse(ref)

    def has_branch(self, branch: str) -> bool:
        return self.real.has_branch(branch)

    def make_branch(self, branch: str, at: str) -> None:
        self.real.make_branch(branch, at)


@pytest.fixture
def clones(tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """origin, the driver's clone of it (the checkout), and a developer's clone (returned
    with the driver's) that lands PRs on origin."""
    origin, clone, dev = tmp_path / "origin.git", tmp_path / "gitclone", tmp_path / "dev"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    for path in (clone, dev):
        subprocess.run(["git", "clone", "-q", str(origin), str(path)], check=True,
                       capture_output=True)  # fmt: skip
        for k, v in (("user.name", "t"), ("user.email", "t@t"), ("commit.gpgsign", "false")):
            _git(path, "config", k, v)
    (dev / "f").write_text("x")
    _git(dev, "add", "f")
    _git(dev, "commit", "-qm", "init")
    _git(dev, "push", "-q", "origin", "HEAD:main")
    _git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(clone, "fetch", "-q", "origin")
    _git(clone, "remote", "set-head", "origin", "--auto")
    fake = ProvingCheckout(clone, world, Checkout.at(clone))
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: fake)
    _recording_queue(monkeypatch, world)
    return clone, dev


def _merged(dev: Path) -> str:
    """b1's PR merged into main in the developer's clone, not pushed yet: its landing."""
    _git(dev, "switch", "-q", "-c", "feat/batch-b1")
    (dev / "b1").write_text("b1")
    _git(dev, "add", "b1")
    _git(dev, "commit", "-qm", "b1")
    _git(dev, "switch", "-q", "main")
    _git(dev, "merge", "-q", "--no-ff", "-m", "merge b1", "feat/batch-b1")
    return _git(dev, "rev-parse", "HEAD")


def _world(tmp_path: Path, world: World, landing: str) -> None:
    world.issues.update({1: "closed", 2: "open", 3: "open"})
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at=NOW.isoformat(),
             merge_commit=landing)  # fmt: skip
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")),
           _batch("b2", 2, after="[b1]"), _batch("b3", 3))  # fmt: skip


def _dispatched(runner: FakeRunner) -> list[str]:
    return [i.id for i in runner.dispatched]


def test_the_loop_holds_then_starts_the_dependent_from_its_landing(
    tmp_path: Path, world: World, runner: FakeRunner, clones: tuple[Path, Path]
) -> None:
    clone, dev = clones
    landing = _merged(dev)
    _world(tmp_path, world, landing)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code != 2, out
    flat = " ".join(out.split())
    assert "prerequisite b1 is not proven (not-landed)" in flat, out
    assert _dispatched(runner) == [f"{REPO}/run/batch-b3"]
    assert _events(tmp_path, "b2") == []
    _git(dev, "push", "-q", "origin", "main")  # b1 lands
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code != 2, out
    assert _dispatched(runner)[-1] == f"{REPO}/run/batch-b2"
    assert _events(tmp_path, "b2") == ["dispatch"]
    assert required(clone, "feat/batch-b2") == (Landing(landing, "b1"),)
    tip = _git(clone, "rev-parse", "feat/batch-b2")
    assert _git(clone, "merge-base", "--is-ancestor", landing, tip) == ""


def test_a_stop_after_the_launch_before_the_event_never_launches_twice(
    tmp_path: Path,
    world: World,
    runner: FakeRunner,
    clones: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clone, dev = clones
    landing = _merged(dev)
    _git(dev, "push", "-q", "origin", "main")
    _world(tmp_path, world, landing)
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")),
           _batch("b2", 2, after="[b1]"))  # fmt: skip
    real = triage_batch_cmd._save

    def lost(*args: Any, **kwargs: Any) -> Any:  # the dispatch event's write, once
        if kwargs.get("dry_run"):
            return real(*args, **kwargs)
        monkeypatch.setattr(triage_batch_cmd, "_save", real)
        raise TriageError("judgements.yaml changed since it was read")

    monkeypatch.setattr(triage_batch_cmd, "_save", lost)
    launch = runner.dispatch

    def holding(item: Any) -> Any:  # a real runner holds what it launched
        runner.live.add(item.id)
        return launch(item)

    monkeypatch.setattr(runner, "dispatch", holding)
    _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert _dispatched(runner) == [f"{REPO}/run/batch-b2"]
    assert _events(tmp_path, "b2") == []
    assert required(clone, "feat/batch-b2") == (Landing(landing, "b1"),)
    _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert _dispatched(runner) == [f"{REPO}/run/batch-b2"]  # never a second launch


# ------------------------------------------- the driver's wiring (reissued review p2-r13)


def _schema_21(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 3\n", "schema: 21\n", 1))


def test_a_waived_partial_prerequisites_typed_obligations_still_hold_the_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A partial prerequisite, waived, whose PR's typed obligations cannot be read: the pass
    asks them as it does a merged one's, and a waiver does not lift them."""
    _landings_proven(monkeypatch)
    monkeypatch.setattr(WaveDriver, "_lifecycle_of", lambda self, facts, b: None)
    world.issues.update({1: "closed", 4: "open", 2: "open"})
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at=NOW.isoformat())
    waiver = "[{prerequisite: b1, stage: partial, reason: r, at: '2026-10-02T00:00:00Z'}]"
    b1 = _batch("b1", 1, events=_dispatch_event("b1"))
    b1 = b1.replace('ids: ["super-fr#1"]', 'ids: ["super-fr#1", "super-fr#4"]')
    _state(tmp_path, world, b1, _batch("b2", 2, after="[b1]", waivers=waiver))
    _schema_21(tmp_path)
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code != 2, out
    assert runner.dispatched == [] and _events(tmp_path, "b2") == []


def test_a_proposed_batch_whose_branch_is_on_origin_is_held_and_the_pass_goes_on(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """p2a-r4 at the driver's dispatch: a hold, never the refusal that ends the driver."""
    _landings_proven(monkeypatch)
    monkeypatch.setattr(checkout, "remote_branch_exists", lambda b: b == "feat/batch-b2")
    world.issues.update({1: "closed", 2: "open", 3: "open"})
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at=NOW.isoformat())
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")),
           _batch("b2", 2, after="[b1]"), _batch("b3", 3))  # fmt: skip
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass")
    assert code != 2, out
    assert "its start is not proven (branch-taken)" in " ".join(out.split()), out
    assert _dispatched(runner) == [f"{REPO}/run/batch-b3"]


def test_the_driver_pages_view_and_read_nothing_the_pass_read(
    tmp_path: Path, world: World, runner: FakeRunner, clones: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """p2-r5, p2b-r5: the pass's merged-PR view and typed obligations are what its own pages
    show; a page render reads neither again."""
    clone, dev = clones
    landing = _merged(dev)
    _world(tmp_path, world, landing)
    comments: list[int] = []
    listed = world.list_issue_comments

    def counted(repo: str, number: int) -> Any:
        comments.append(number)
        return listed(repo, number)

    monkeypatch.setattr(world, "list_issue_comments", counted)
    rendered: list[tuple[list[str], list[int], dict[str, Any]]] = []

    def render(*args: Any, **kwargs: Any) -> Any:  # the live reads (conftest installs none)
        calls, read = len(world.calls), len(comments)
        reads = read_board(*args, **kwargs)
        rendered.append((world.calls[calls:], comments[read:], dict(reads.proofs)))
        return reads

    monkeypatch.setattr(triage_kanban_cmd, "read_board", render)
    monkeypatch.setattr(triage_kanban_cmd, "make_client", lambda url: world)  # the pages' forge
    given = f"{REPO}={clone}"  # the pages prove in this clone, as the pass does
    code, out = _drive(tmp_path, "--once", "--yes", "--single-pass", "--checkout", given)
    assert "prerequisite b1 is not proven (not-landed)" in " ".join(out.split()), out
    assert rendered, "the pass wrote its pages"
    for calls, read, proofs in rendered:
        assert "b2" in proofs, "the page proves b2 (held) from the pass's answers"
        assert "pr_view 101" not in calls and 101 not in read


class _Etags(dict[str, str]):
    """Every probe answers one unchanging ETag: the forge says nothing moved."""

    def get(self, key: str, default: Any = None) -> str:  # type: ignore[override]
        return "E-1"


def test_a_landing_hold_is_checked_again_on_the_next_pass_with_nothing_changed(
    tmp_path: Path, world: World, runner: FakeRunner, clones: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """p2-r10: the first pass holds b2 (b1's landing is not on origin yet). The landing then
    reaches origin, which the forge's probes do not see; the next pass is a planned one all
    the same, reads the repo and launches b2."""
    clone, dev = clones
    landing = _merged(dev)
    _world(tmp_path, world, landing)
    _state(
        tmp_path,
        world,
        _batch("b1", 1, events=_dispatch_event("b1")),
        _batch("b2", 2, after="[b1]"),
    )  # fmt: skip: the first pass changes nothing
    rig = Rig(monkeypatch, world, Meter())
    rig.forge.probe_etags = _Etags()
    rig.stop_after = 2
    nap = rig.nap

    def land_then_nap(seconds: float) -> None:
        if not rig.naps:
            _git(dev, "push", "-q", "origin", "main")  # b1 lands; the forge is unchanged
        nap(seconds)

    monkeypatch.setattr(rig, "nap", land_then_nap)
    monkeypatch.setattr(triage_batch_cmd, "_sleep", land_then_nap)
    rig.drive(tmp_path)
    assert len(rig.collects) == 2, rig.collects
    assert _events(tmp_path, "b2") == ["dispatch"]
    assert required(clone, "feat/batch-b2") == (Landing(landing, "b1"),)
