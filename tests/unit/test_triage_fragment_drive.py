"""An approval's change fragment through the real `WaveDriver` over a quiet clone (spec
2026-12-batch-release-fragment-pin R6 to R8, R11): `fr` is a sandbox branch with a recorded push
log, the forge and the rest of the clone are the drive tests' fakes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from fr.commands import triage_batch_cmd
from fr.ghclient import HeadChange
from fr.triage.approval import Approved, Held, Void
from fr.triage.gitseam import Checkout
from fr.triage.model import ApprovalEvent, QueueApprovalEvent, load_judgements
from fr.triage.wave_driver import WaveDriver

from tests.unit.placement_product import Product, _home, quiet
from tests.unit.release_fragments_support import feature, fragment
from tests.unit.settings_repo import git
from tests.unit.test_triage_approved_fragment import BYPASSES, Fr, _digest
from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (
    NOW,
    REPO,
    DriveCheckout,
    RecordingQueue,
    World,
    _batch,
    _dispatch_event,
    _sandbox,
    _state,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import make_driver

__all__ = ["_home", "_sandbox", "checkout_fixture", "quiet", "runner_fixture", "world_fixture"]

ROOT, HEAD = "features/2026-12/b1", "feat/batch-b1"
FILES = {f"{ROOT}/feature.yaml": feature(HEAD), f"{ROOT}/change.yaml": fragment()}
MINOR = {f"{ROOT}/change.yaml": fragment("minor", "edited")}
PLANTED = {
    p: t and t.replace("branch: feat/a", f"branch: {HEAD}")
    for p, t in BYPASSES["a directory named a--b"].items()
}
"""Files the release would read for the PR's head, and fr refuses."""


class Rig:
    """One open batch PR, #101, on a quiet clone, and a driver that keeps running."""

    def __init__(self, target: Path, world: World, checkout: DriveCheckout, product: Product,
                 monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
        self.target, self.world, self.fr = target, world, Fr(product)
        self.logs = 0
        self.label_at = "2026-12-20T10:30:00Z"
        target.mkdir()
        checkout.path = product.root
        checkout.patch_ids = {"sha-101": "p1", "sha-102": "p2"}
        monkeypatch.setattr(checkout, "view", lambda: Checkout(product.root).view(), raising=False)
        monkeypatch.setattr(
            checkout, "fetch", lambda: git(product.root, "fetch", "-q", "origin"), raising=False
        )
        real = world.pr_view

        def pr_view(repo: str, number: int) -> dict[str, Any]:
            return {**real(repo, number), "head_repo": REPO}

        def moves(repo: str, branch: str, pages: int = 30) -> Iterator[HeadChange]:
            assert (repo, branch) == (REPO, "fr")
            self.logs += 1
            yield from list(self.fr.moves)

        def events(repo: str, number: int) -> list[dict[str, Any]]:
            return [{"event": "labeled", "label": "approved-fr", "actor": "operator",
                     "created_at": self.label_at}]  # fmt: skip

        for name, fake in (("pr_view", pr_view), ("branch_moves", moves), ("label_events", events)):
            monkeypatch.setattr(world, name, fake, raising=False)
        world.issues[1] = "open"
        world.pr(101, HEAD, [1])
        _state(target, world, _batch("b1", 1, events=_dispatch_event("b1")))
        self.driver = make_driver(
            triage_batch_cmd._scope(REPO, None), target, named=None,
            checkouts={REPO.lower(): checkout.path}, max_inflight=4, yes=True,
            scope_args=["--repo", REPO, "--dir", str(target)],
        )  # fmt: skip

    def approvals(self) -> list[ApprovalEvent]:
        (batch,) = load_judgements(self.target / "judgements.yaml").batches
        return [e for e in batch.events if isinstance(e, ApprovalEvent)]

    def entry(self, key: str) -> Any:
        """Entry *key* as the executor of the last pass is given it."""
        assert RecordingQueue.ports is not None, "no queue ran"
        return RecordingQueue.ports.entry_of(key)


@pytest.fixture
def rig(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner, quiet: Product,
    monkeypatch: pytest.MonkeyPatch,
) -> Rig:  # fmt: skip
    return Rig(tmp_path / "triage", world, checkout, quiet, monkeypatch)


def test_a_quiet_drive_records_the_fragment_and_voids_when_it_changes(rig: Rig) -> None:
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    (recorded,) = rig.approvals()
    assert (recorded.head, recorded.fragment) == ("sha-101", _digest(fragment()))
    assert rig.entry("b1").fragment == _digest(fragment())  # what a slot is held to (R11)

    rig.fr.push("2026-12-20T11:00:00Z", MINOR)
    rig.driver.run_pass()
    _, void = rig.approvals()
    assert (void.voided_at, void.voided_by) == ("sha-101", "fragment")
    assert "approved-fr" not in rig.world.prs[101]["labels"]
    (comment,) = [c["body"] for c in rig.world.comments[101]
                  if "approval-voided" in c["body"]]  # fmt: skip
    assert "Review the change fragment" in comment


def test_an_operators_entry_carries_its_approvals_digest(rig: Rig) -> None:
    from fr.triage.scope_config import scope_id

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.fr.push("2026-12-20T10:10:00Z", {
        "features/2026-12/x/feature.yaml": feature("fix/x"),
        "features/2026-12/x/change.yaml": fragment("minor", "x"),
    })  # fmt: skip
    rig.world.pr(102, "fix/x", [])
    path = rig.target / "judgements.yaml"
    doc = yaml.safe_load(path.read_text())
    doc |= {"schema": 14, "queue_requests": [
        {"kind": "queue_add", "at": NOW, "repo": REPO, "pr": 102, "by": "operator",
         "scope": scope_id(triage_batch_cmd._scope(REPO, None)), "preapproved": False},
    ]}  # fmt: skip
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    rig.driver.run_pass()
    (event,) = [e for q in load_judgements(path).queues for e in q.events
                if isinstance(e, QueueApprovalEvent)]  # fmt: skip
    assert event.fragment == _digest(fragment("minor", "x"))
    assert rig.entry("operator#102").fragment == event.fragment


@pytest.mark.parametrize(
    ("files", "verdict"),
    [({}, Approved), (MINOR, Void), (BYPASSES["a directory named a--b"], Held)],
    ids=["unchanged", "edited", "planted"],
)  # fmt: skip
def test_the_snapshot_alone_judges_the_fragment(
    rig: Rig, files: dict[str, str | None], verdict: type
) -> None:
    """A pass without `--yes` settles nothing, so only the snapshot keeps the queue from it."""
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    files = {p: t and t.replace("branch: feat/a", f"branch: {HEAD}") for p, t in files.items()}
    rig.fr.push("2026-12-20T11:00:00Z", files)
    again = make_driver(
        triage_batch_cmd._scope(REPO, None), rig.target, named=None,
        checkouts={REPO.lower(): rig.fr.product.root}, max_inflight=4, yes=False,
    )  # fmt: skip
    judgements = load_judgements(rig.target / "judgements.yaml")
    snap = again.snapshot(rig.world.facts(), judgements, NOW)
    assert isinstance(snap.approvals["b1"], verdict)


# -- one push log a pass, read in that pass (review p1-r3) --------------------------------------


def test_each_pass_settles_by_a_push_log_of_its_own(
    rig: Rig, capsys: pytest.CaptureFixture[str]
) -> None:
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.fr.push("2026-12-20T11:00:00Z", MINOR)  # after the label of 10:30
    rig.driver.run_pass()
    assert rig.approvals() == [] and rig.logs == 1  # refused twice over, read once
    capsys.readouterr()

    edited = fragment("major", "again")
    rig.fr.push("2026-12-20T12:00:00Z", {f"{ROOT}/change.yaml": edited})
    rig.label_at = "2026-12-20T12:30:00Z"  # taken off and put on again
    rig.driver.run_pass()
    out = capsys.readouterr()
    assert [e.fragment for e in rig.approvals()] == [_digest(edited)], out.out
    assert "not recorded" not in out.out + out.err
    assert rig.logs == 2 and rig.entry("b1").fragment == _digest(edited)


@pytest.fixture(params=[False, True], ids=["no-list", "listed"])
def listed(request: pytest.FixtureRequest, rig: Rig) -> bool:
    """The rig in a repo with no `approvers:` list, and with one that names the labeller."""
    if request.param:
        rig.world.config = {"approvers": ["operator"]}
        _state(rig.target, rig.world, _batch("b1", 1, events=_dispatch_event("b1")))
    return bool(request.param)


@pytest.mark.parametrize("cause", ["lag", "planted", "cut"])
def test_a_repo_whose_fragment_was_not_read_is_read_again(
    rig: Rig, listed: bool, cause: str, capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p1-r12: said once per PR and cause, and tried again only while a later read may
    tell it."""
    from fr.placement.pushlog import PushLogCutError

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    if cause == "planted":
        rig.fr.push("2026-12-20T10:10:00Z", PLANTED)
    elif cause == "lag":
        rig.fr.push("2026-12-20T10:10:00Z", {"other": "x"})
        del rig.fr.moves[0]
    else:

        def cut(repo: str, branch: str, pages: int = 30) -> Iterator[HeadChange]:
            yield HeadChange("2026-12-20T11:00:00Z", "a" * 40, rig.fr.moves[0].after, False)
            raise PushLogCutError("30 pages")

        monkeypatch.setattr(rig.world, "branch_moves", cut, raising=False)
    for _ in range(2):
        rig.driver.run_pass()
        assert (REPO in rig.driver._queue_again) is (cause != "cut")
    assert rig.approvals() == []
    out = capsys.readouterr()
    said = "its change fragment could not be read, and an approval that needs it waits"
    assert " ".join((out.out + out.err).split()).count(f"{REPO}#101: {said}") == 1


@pytest.mark.parametrize("answered", [True, False], ids=["drivers-page", "no-answers"])
def test_the_drivers_page_refuses_a_label_the_driver_refused_for_its_fragment(
    rig: Rig, listed: bool, answered: bool
) -> None:
    """Review p1-r13."""
    from fr.triage.approval import First, Unlabelled
    from fr.triage.board_reads import read_board

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.fr.push("2026-12-20T11:00:00Z", MINOR)  # after the label of 10:30
    rig.driver.run_pass()
    logs = rig.logs
    judgements = load_judgements(rig.target / "judgements.yaml")
    ids = rig.driver._page_ids() if answered else None
    page = read_board(rig.world.facts(), judgements, lambda repo: rig.world, lambda repo: None,
                      driver_ids=ids).approvals["b1"]  # fmt: skip
    assert rig.logs == logs  # the page read no log of its own
    if answered:
        assert isinstance(page, Unlabelled) and page.unread is None
        assert "its change fragment changed after the label was added" in page.why
    else:
        assert isinstance(page, First)


def _page(rig: Rig, driver: WaveDriver | None = None) -> dict[str, Any]:
    """The verdicts the page of *driver*'s last pass shows, which ask `fr` nothing."""
    from fr.triage.board_reads import read_board

    logs = rig.logs
    judgements = load_judgements(rig.target / "judgements.yaml")
    ids = (driver or rig.driver)._page_ids()
    page = read_board(rig.world.facts(), judgements, lambda repo: rig.world, lambda repo: None,
                      driver_ids=ids)  # fmt: skip
    assert rig.logs == logs
    return dict(page.approvals)


def _carry(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    """One paced pass that reads no repo: the driver's is carried."""
    from fr.triage.pacing_state import PacingState
    from fr.triage.probe import PassPlan

    def recollect(scope: Any, target: Path, *, after_write: Any, **kw: Any) -> dict[str, Any]:
        facts = rig.world.facts()
        (target / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")
        after_write(facts, frozenset({REPO}))
        return {}

    pacer = SimpleNamespace(state=PacingState(), after_collect=lambda *a: None,
                            record_summary=lambda *a, **k: None)  # fmt: skip
    plan = PassPlan("partial", only=frozenset(), carried=frozenset({REPO}))
    with monkeypatch.context() as m:
        m.setattr(triage_batch_cmd, "recollect", recollect)
        m.setattr(rig.driver, "_pass_plan", lambda: plan)
        m.setattr(rig.driver, "pacer", pacer)
        rig.driver.run_pass()


@pytest.mark.parametrize("change", ["", "head", "labels"])
def test_a_refused_label_stays_refused_on_the_page_of_a_pass_that_carries_its_repo(
    rig: Rig, listed: bool, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r14: the last answers for a PR stand until it is judged again, or until its
    head or its labels change."""
    from fr.triage.approval import First, Unlabelled

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.fr.push("2026-12-20T11:00:00Z", MINOR)  # after the label of 10:30
    rig.driver.run_pass()
    for _ in range(2):
        _carry(rig, monkeypatch)
        page = _page(rig)["b1"]
        assert isinstance(page, Unlabelled) and page.unread is None
        assert "its change fragment changed after the label was added" in page.why
    if change == "head":
        rig.world.prs[101]["head_oid"] = "sha-new"
    elif change == "labels":
        rig.world.prs[101]["labels"] = ["approved-fr", "other"]
    if change:
        _carry(rig, monkeypatch)
        assert rig.driver._fragment_answers.get(REPO, {}) == {}
        if change == "labels":
            assert isinstance(_page(rig)["b1"], First)
        return
    rig.label_at = "2026-12-20T11:30:00Z"  # labelled again, and read again
    rig.driver.run_pass()
    assert len(rig.approvals()) == 1
    assert isinstance(_page(rig)["b1"], Approved)


def test_a_page_of_a_carried_repo_says_why_its_approval_is_held(
    rig: Rig, listed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The head did not move: the fragment is what could not be read. Review p1-r18: so says the
    page of the pass that judged it, in a repo with no `approvers:` list too."""
    from fr.triage.approval import undecided

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    rig.fr.push("2026-12-20T11:00:00Z", PLANTED)
    rig.driver.run_pass()
    for carried in (False, True):
        if carried:
            _carry(rig, monkeypatch)
        cause = undecided(_page(rig).get("b1"))
        assert cause is not None and not cause.page_only
        assert "its change fragment cannot be read" in cause.why


def test_a_recorded_approval_the_pass_did_not_judge_counts_on_its_page(
    rig: Rig, listed: bool
) -> None:
    """Review p1-r14: a drive of b1 alone says nothing of b2's fragment, so its page judges b2 as
    a page without a driver does."""
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.world.issues[2] = "open"
    rig.world.pr(102, "feat/batch-b2", [2])
    batches = [_batch(f"b{n}", n, events=_dispatch_event(f"b{n}")) for n in (1, 2)]
    _state(rig.target, rig.world, *batches)
    rig.driver.run_pass()
    assert {k: type(v) for k, v in _page(rig).items()}.get("b2", Approved) is Approved
    alone = make_driver(
        triage_batch_cmd._scope(REPO, None), rig.target, named=["b1"],
        checkouts=rig.driver.checkout_paths, max_inflight=4, yes=True,
        scope_args=["--repo", REPO, "--dir", str(rig.target)],
    )  # fmt: skip
    alone.run_pass()
    page = _page(rig, alone)
    assert ("b2" in page) is listed  # with no list a recorded approval needs no read
    if listed:
        assert isinstance(page["b1"], Approved) and isinstance(page["b2"], Approved)


def test_a_page_judges_a_pr_the_pass_did_not_ask_about_by_its_label(rig: Rig, listed: bool) -> None:
    """A label added while the page is drawn: nothing was asked, so nothing is said of it; one
    added again since the pass judged the PR is unread, never changed."""
    from fr.triage.approval import First, Unlabelled

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.world.prs[101]["labels"] = []
    rig.driver.run_pass()
    rig.driver._patch_id_of(rig.world.facts(), REPO)  # the pass has a reader, and asked nothing
    rig.world.prs[101]["labels"] = ["approved-fr"]
    assert isinstance(_page(rig)["b1"], First)

    rig.fr.push("2026-12-20T11:00:00Z", MINOR)
    rig.driver.run_pass()
    rig.label_at = "2026-12-20T11:30:00Z"
    page = _page(rig)["b1"]
    assert isinstance(page, Unlabelled) and page.unread is not None
    assert "changed after the label was added;" not in page.why and "did not read" in page.why


def test_a_snapshot_outside_a_pass_reads_its_own_log(rig: Rig) -> None:
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    facts = rig.world.facts()
    judgements = load_judgements(rig.target / "judgements.yaml")
    driver: WaveDriver = rig.driver
    for logs in (1, 2):
        driver._forget_fetches()
        snap = driver.snapshot(facts, judgements, NOW)
        assert rig.logs == logs
        assert type(snap.approvals["b1"]).__name__ == "First"
