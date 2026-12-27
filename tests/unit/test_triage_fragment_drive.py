"""An approval's change fragment through the real `WaveDriver` over a quiet clone (spec
2026-12-batch-release-fragment-pin R6 to R8, R11): `fr` is a sandbox branch with a recorded push
log, the forge and the rest of the clone are the drive tests' fakes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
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
CHANGE = f"{ROOT}/change.yaml"
MINOR = {CHANGE: fragment("minor", "edited")}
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
    assert (recorded.head, recorded.fragment) == ("sha-101", _digest(fragment(), CHANGE))
    assert rig.entry("b1").fragment == _digest(fragment(), CHANGE)  # what a slot is held to (R11)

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
    assert event.fragment == _digest(fragment("minor", "x"), "features/2026-12/x/change.yaml")
    assert rig.entry("operator#102").fragment == event.fragment

    # l-tests-r8: the same number in another repository, and in another scope's queue
    doc = yaml.safe_load(path.read_text())
    (mine,) = doc["queues"]
    planted = {**next(e for e in mine["events"] if e["kind"] == "approval"), "fragment": "d" * 64}
    doc["queues"] += [{**mine, "repo": "derio-net/other", "events": [planted]},
                      {**mine, "scope": "another", "events": [planted]}]  # fmt: skip
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert rig.driver._entry_fragment(REPO, event.entry) == event.fragment


def test_under_stealth_no_fragment_is_read(
    rig: Rig, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r8: only quiet binds one."""
    from fr.triage import wave_driver_reads

    view = SimpleNamespace(placement="stealth")
    monkeypatch.setattr(wave_driver_reads, "view_of", lambda c: view)
    assert rig.driver._fragments(rig.world.facts(), REPO, checkout) is None  # type: ignore[arg-type]
    view.placement = "quiet"
    assert rig.driver._fragments(rig.world.facts(), REPO, checkout) is not None  # type: ignore[arg-type]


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
    assert [e.fragment for e in rig.approvals()] == [_digest(edited, CHANGE)], out.out
    assert "not recorded" not in out.out + out.err
    assert rig.logs == 2 and rig.entry("b1").fragment == _digest(edited, CHANGE)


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


def _page(rig: Rig, driver: WaveDriver | None = None) -> dict[str, Any]:
    """The verdicts the page of *driver*'s last pass shows, which ask `fr` nothing."""
    from fr.triage.board_reads import read_board
    from fr.triage.views import drive_snapshot

    logs, facts = rig.logs, rig.world.facts()
    judgements = load_judgements(rig.target / "judgements.yaml")
    reads = read_board(facts, judgements, lambda repo: rig.world, lambda repo: None,
                       told=(driver or rig.driver)._told)  # fmt: skip
    assert rig.logs == logs
    snap = drive_snapshot(facts, judgements, max_inflight=4, reads=reads)
    return {**snap.approvals, **snap.operator_approvals.get(REPO, {})}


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


def _seen(verdict: Any) -> tuple[bool, tuple[str, Any] | None]:
    """What a verdict means to the queue and to a page: approved, or undecided why and since."""
    from fr.triage.approval import is_approved, undecided

    cause = undecided(verdict)
    return verdict is not None and is_approved(verdict), cause and (cause.key, cause.since)


CASES = {  # what happens after both approvals are recorded -> approved, undecided (with a list)
    "approved": (True, False),
    "moved cleanly": (True, False),
    "diff unread": (False, True),
    "fragment unread": (False, True),
    "adder unread": (True, False),
    "refused": (False, False),
    "voided": (False, False),
}


@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("approvers", [None, ["operator"]], ids=["no-list", "listed"])
def test_the_page_shows_what_the_driver_decided(
    rig: Rig, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    approvers: list[str] | None, case: str,
) -> None:  # fmt: skip
    """Reviews p1-r13, r14, r18 and r21: one source decides. For a batch and for an operator's
    entry, on the pass that judged them and on later passes that carry their repo."""
    from fr.gh import GhError
    from fr.triage import wave_driver_snapshot
    from fr.triage.approval import Unlabelled
    from fr.triage.operator_entries import operator_reads
    from fr.triage.scope_config import scope_id

    other, sid = "features/2026-12/x", scope_id(rig.driver.scope)
    rig.world.config = {"queue": {"ci": "push"}, "approvers": approvers}
    rig.world.pr(102, "fix/x", [])
    _state(rig.target, rig.world, _batch("b1", 1, events=_dispatch_event("b1")))
    path = rig.target / "judgements.yaml"
    doc = yaml.safe_load(path.read_text("utf-8"))
    doc |= {"schema": 14, "queue_requests": [
        {"kind": "queue_add", "at": NOW, "repo": REPO, "pr": 102, "by": "operator", "scope": sid,
         "preapproved": False}]}  # fmt: skip
    path.write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    # what the driver itself decided, before any of it is handed to a page
    batches: dict[str, Any] = {}
    operators: dict[str, Any] = {}

    def reads(*args: Any) -> Any:
        got = operator_reads(*args)
        operators.update({k: v for k, (_, v) in got["operator_approvals"].get(REPO, {}).items()})
        return got

    snapshot = WaveDriver.snapshot

    def taken(self: WaveDriver, *args: Any, **kw: Any) -> Any:
        snap = snapshot(self, *args, **kw)
        batches.update(snap.approvals)
        return snap

    monkeypatch.setattr(wave_driver_snapshot, "operator_reads", reads)
    monkeypatch.setattr(WaveDriver, "snapshot", taken)
    rig.fr.push("2026-12-20T10:00:00Z", {
        **FILES, f"{other}/feature.yaml": feature("fix/x"), f"{other}/change.yaml": fragment()
    })  # fmt: skip
    changed = {**MINOR, f"{other}/change.yaml": fragment("minor", "edited")}
    if case == "refused":  # the fragment changed after the labels, before any record
        rig.fr.push("2026-12-20T11:00:00Z", changed)
    rig.driver.run_pass()
    if case in ("moved cleanly", "diff unread"):
        for pr in (101, 102):
            rig.world.prs[pr]["head_oid"] = f"sha-new-{pr}"
        checkout.patch_ids |= {"sha-new-101": "p1", "sha-new-102": "p2"}
        monkeypatch.setattr(rig.world, "head_changes", lambda repo, pr: [
            HeadChange("2026-12-20T09:00:00Z", "", f"sha-{pr}", False),
            HeadChange("2026-12-20T10:40:00Z", f"sha-{pr}", f"sha-new-{pr}", False),
        ], raising=False)  # fmt: skip
        rig.driver.run_pass()  # the approvals stand, and their fragments were read
    if case == "diff unread":
        checkout.patch_ids = {}
    elif case == "fragment unread":
        planted = {p.replace("a--b", "c--d"): t and t.replace(HEAD, "fix/x")
                   for p, t in PLANTED.items()}  # fmt: skip
        rig.fr.push("2026-12-20T11:00:00Z", {**PLANTED, **planted})
    elif case == "voided":
        rig.fr.push("2026-12-20T11:00:00Z", changed)
    elif case == "adder unread":

        def fails(repo: str, number: int) -> Any:
            raise GhError("HTTP 502")

        monkeypatch.setattr(rig.world, "label_events", fails)
    rig.driver.run_pass()

    approved, undecided = (
        (False, True) if case == "adder unread" and approvers else CASES[case]
    )  # fmt: skip
    for carried in range(3):
        if carried:
            monkeypatch.setattr(triage_batch_cmd, "_now", lambda: NOW + timedelta(hours=9))
            _carry(rig, monkeypatch)
        page = _page(rig)
        for key, verdict in (("b1", batches["b1"]), ("operator#102", operators["operator#102"])):
            ok, cause = _seen(verdict)
            assert (ok, cause is not None) == (approved, undecided), key
            shown = page.get(key, Unlabelled())
            assert _seen(shown) == (ok, cause and (cause[0], NOW)), (key, carried)
            if case == "refused":
                assert "its change fragment changed after the label was added" in shown.why


@pytest.mark.parametrize("change", ["head", "labels"])
def test_what_the_driver_decided_of_another_head_or_label_is_not_shown(
    rig: Rig, change: str
) -> None:
    from fr.triage.approval import First, Unlabelled

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.fr.push("2026-12-20T11:00:00Z", MINOR)  # after the label of 10:30
    rig.driver.run_pass()
    assert "its change fragment changed" in _page(rig)["b1"].why
    if change == "head":
        rig.world.prs[101]["head_oid"] = "sha-new"
    else:
        rig.world.prs[101]["labels"] = ["approved-fr", "other"]
    assert isinstance(_page(rig)["b1"], First)
    rig.world.prs[101]["labels"] = []
    assert _page(rig)["b1"] == Unlabelled()


@pytest.mark.parametrize("approvers", [None, ["operator"]], ids=["no-list", "listed"])
@pytest.mark.parametrize("held", [False, True], ids=["refused", "held"])
def test_a_pass_that_fails_after_its_settle_keeps_what_the_settle_did_not_change(
    rig: Rig, monkeypatch: pytest.MonkeyPatch, approvers: list[str] | None, held: bool
) -> None:
    """Review p1-r24: a label the driver refused, or an approval it holds, stays so on the page
    a stopping driver writes, with the time its cause was first seen."""
    from fr.triage.approval import is_approved
    from fr.triage.wave_driver_reach import ForgeReadError

    rig.world.config = {"queue": {"ci": "push"}, "approvers": approvers}
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    if held:
        rig.driver.run_pass()
    rig.fr.push("2026-12-20T11:00:00Z", PLANTED if held else MINOR)
    rig.driver.run_pass()
    before = _page(rig)["b1"]
    assert not is_approved(before)

    def fails(*args: Any, **kw: Any) -> Any:
        raise ForgeReadError("HTTP 500", code=1)

    monkeypatch.setattr(WaveDriver, "snapshot", fails)
    with pytest.raises(ForgeReadError):
        rig.driver.run_pass()
    assert _page(rig)["b1"] == before


def test_a_pass_that_fails_after_its_settle_tells_the_page_nothing_it_ended(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r22: a login that is not listed adds the label again, the settle ends the
    approval and leaves the label on, and the snapshot after it fails. The page a stopping
    driver writes does not show what the pass before decided."""
    from fr.triage.approval import is_approved
    from fr.triage.wave_driver_reach import ForgeReadError

    rig.world.config = {"queue": {"ci": "push"}, "approvers": ["operator"]}
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    assert is_approved(_page(rig)["b1"])
    events = rig.world.label_events
    monkeypatch.setattr(rig.world, "label_events", lambda repo, number: [
        {**e, "actor": "mallory"} for e in events(repo, number)])  # fmt: skip

    def fails(*args: Any, **kw: Any) -> Any:
        raise ForgeReadError("HTTP 500", code=1)

    monkeypatch.setattr(WaveDriver, "snapshot", fails)
    with pytest.raises(ForgeReadError):
        rig.driver.run_pass()
    assert rig.approvals()[-1].voided_at == "sha-101"
    verdict = _page(rig)["b1"]
    assert not is_approved(verdict) and "mallory" in verdict.why


@pytest.mark.parametrize("why", ["another login", "changed fragment"])
def test_a_batch_the_pass_preapproved_is_not_shown_as_refused(
    rig: Rig, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    """Review p1-r26: the snapshot judges the label of a login that is not listed, or one whose
    fragment changed after it (l-tests-r8), then the driver records its own approval, which
    counts whoever added the label."""
    from fr.triage.approval import is_approved
    from fr.triage.scope_config import scope_id

    rig.world.config = {"queue": {"ci": "push"}, "approvers": ["operator"]}
    rig.world.prs[101]["labels"] = ["approved-fr", "preapproved-fr"]
    labeller = "mallory" if why == "another login" else "operator"
    monkeypatch.setattr(rig.world, "label_events", lambda repo, number: [
        {"event": "labeled", "label": label, "actor": who, "created_at": rig.label_at}
        for label, who in (("approved-fr", labeller), ("preapproved-fr", "operator"))
    ])  # fmt: skip
    path = rig.target / "judgements.yaml"
    doc = yaml.safe_load(path.read_text("utf-8"))
    doc |= {"schema": 14, "queue_requests": [
        {"kind": "queue_add", "at": NOW, "repo": REPO, "pr": 101, "by": "operator",
         "scope": scope_id(rig.driver.scope), "preapproved": True}]}  # fmt: skip
    path.write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    if why == "changed fragment":
        rig.fr.push("2026-12-20T11:00:00Z", MINOR)
    rig.driver.run_pass()
    assert [e.head for e in rig.approvals()] == ["sha-101"]
    assert is_approved(_page(rig)["b1"])
    _carry(rig, monkeypatch)
    assert is_approved(_page(rig)["b1"])
    rig.driver.run_pass()
    assert is_approved(_page(rig)["b1"]) and (REPO, "b1") in rig.driver._told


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
    alone = make_driver(
        triage_batch_cmd._scope(REPO, None), rig.target, named=["b1"],
        checkouts=rig.driver.checkout_paths, max_inflight=4, yes=True,
        scope_args=["--repo", REPO, "--dir", str(rig.target)],
    )  # fmt: skip
    alone.run_pass()
    page = _page(rig, alone)
    assert isinstance(page["b1"], Approved) and isinstance(page["b2"], Approved)


@pytest.mark.parametrize("read", ["fetch", "push log", "label events"])
def test_a_failed_read_becomes_a_need_only_once_it_lasted_for_stall_hours(
    rig: Rig, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch, read: str
) -> None:
    """Review p1-r19, p1-r20: the train is old, and a read fails, each time in other words (a
    request id, a time). One failure is no word to take a valid
    label off, and its warning does not stop a `batch merge` that has b2 to land; the same one
    for `stall_hours` is. (A failed fetch holds the whole queue for the pass besides, which stops
    `batch merge` itself.)"""
    from fr.config import protection
    from fr.gh import GhError
    from fr.triage import wave_driver_reach
    from fr.triage.approval import undecided
    from fr.triage.gitseam import GitError
    from fr.triage.scope_config import scope_id

    # the rig's configuration is the fake forge's, not the clone's: neither is held for that
    monkeypatch.setattr(protection, "refusal_at", lambda *a: None)
    monkeypatch.setattr(wave_driver_reach, "_config_fresh", lambda *a, **kw: None)
    rig.world.config = {"queue": {"ci": "push"}}
    if read == "label events":
        rig.world.config |= {"approvers": ["operator"]}
    rig.world.issues[2] = "open"
    rig.world.pr(102, "feat/batch-b2", [2])
    batches = [_batch(f"b{n}", n, events=_dispatch_event(f"b{n}")) for n in (1, 2)]
    _state(rig.target, rig.world, *batches)
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    path, base, entry = rig.target / "judgements.yaml", "origin/main@sha", {"batch": "b1"}
    doc = yaml.safe_load(path.read_text("utf-8"))
    at = (NOW - timedelta(days=2)).isoformat()
    (b1,) = [b for b in doc["batches"] if b["id"] == "b1"]
    (record,) = [e for e in b1["events"] if e["kind"] == "approval"]
    if read == "push log":  # recorded before the digest: judged by the log
        del record["fragment"]
        record["at"] = "2026-12-20T10:30:00Z"
    doc["queues"] = [{"repo": REPO, "scope": scope_id(rig.driver.scope), "base": base, "events": [
        {"kind": "train_open", "at": at, "base": base, "members": [entry]},
        {"kind": "queue_built", "at": at, "slot": 1, "sha": "s1", "base": base, "parent": base,
         "entry": entry, "head": "sha-101", "patch_id": "p1"}]}]  # fmt: skip
    path.write_text(yaml.safe_dump(doc), "utf-8")
    at_: Any = checkout if read == "fetch" else rig.world
    name = {"fetch": "fetch", "push log": "branch_moves", "label events": "label_events"}[read]
    works = getattr(at_, name)

    def after(hours: int, failure: str) -> tuple[list[tuple[str, str]], bool]:
        """What a pass *hours* later says of the train while *read* fails with *failure*, and
        whether `batch merge` stops on it."""

        def fails(*args: Any, **kw: Any) -> Any:
            if read == "label events" and args[1] != 101:
                return works(*args, **kw)
            said = f"{failure} (request ID {hours}, after {hours * 7} ms)"
            raise GitError(said) if read == "fetch" else GhError(said)

        monkeypatch.setattr(triage_batch_cmd, "_now", lambda: NOW + timedelta(hours=hours))
        monkeypatch.setattr(at_, name, fails if failure else works)
        rig.driver.run_pass()
        done = rig.driver.last_pass
        assert done is not None
        said = [(a.kind, a.detail) for a in done.actions if "the train b1" in a.detail]
        names = ["b1", "b2"]
        return said, triage_batch_cmd._merge_progress(rig.driver, REPO, names, done)[0]

    held = read == "fetch"
    ((kind, warn),), stops = after(0, "HTTP 502")
    assert kind == "warn" and "HTTP 502" in warn and "The next pass reads it again" in warn
    assert stops is held
    assert after(3, "HTTP 502") == ([], held)
    if held:
        assert after(4, "") == ([], False)  # read: the next failure is a new one
        assert after(5, "HTTP 502") == ([], held)
    else:
        assert after(5, "HTTP 403: forbidden")[0][0][0] == "warn"  # another cause
    assert after(8, "HTTP 502" if held else "HTTP 403: forbidden") == ([], held)
    ((kind, need),), stops = after(9, "HTTP 502" if held else "HTTP 403: forbidden")
    assert (kind, stops) == ("blocked", True)
    assert "has not moved for 4 h" in need and "take the approved-fr label off b1" in need
    cause = undecided(_page(rig)["b1"])  # the page's own plan says the same Need
    assert cause is not None and cause.since == NOW + timedelta(hours=5)


@pytest.mark.parametrize("listed_login", [None, ["operator"]], ids=["no-list", "listed"])
@pytest.mark.parametrize("name", ["x\udce9", "x\x1b]0;evil\x07y"], ids=["bytes", "escape"])
def test_a_file_name_on_fr_reaches_the_terminal_as_text(
    rig: Rig, monkeypatch: pytest.MonkeyPatch, listed_login: list[str] | None, name: str
) -> None:
    """Lens l-security-r1: any writer names a directory of `fr`. On a stdout that is strict UTF-8,
    as a real one is, the pass goes on, and no control character of the name is printed."""
    import io
    import sys

    from fr.triage.approval import is_approved

    if listed_login:
        rig.world.config = {"approvers": listed_login}
        _state(rig.target, rig.world, _batch("b1", 1, events=_dispatch_event("b1")))
    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    rig.fr.push_raw("2026-12-20T11:00:00Z", {
        f"features/2026-12/{name}/feature.yaml": feature(HEAD),
        f"features/2026-12/{name}/change.yaml": fragment("major", "evil"),
    })  # fmt: skip
    raw = {n: io.BytesIO() for n in ("stdout", "stderr")}
    for n, held in raw.items():
        monkeypatch.setattr(sys, n, io.TextIOWrapper(held, "utf-8", errors="strict"))
    rig.driver.run_pass()
    said = ""
    for n, held in raw.items():
        getattr(sys, n).flush()
        said += held.getvalue().decode("utf-8")
    flat = " ".join(said.split())
    assert "\x1b" not in said and "\x07" not in said
    assert "remove it from the fr branch" in flat  # the remedy is whole
    if name == "x\udce9":
        assert "x\\udce9/change.yaml" in flat.replace(" ", "")
    assert not is_approved(rig.driver._told[REPO, "b1"].verdict)
    assert len(rig.approvals()) == 1  # held, not voided


def test_a_placement_that_cannot_be_read_holds_the_approval(
    rig: Rig, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R9 (review p1-r29): whether the fragment is on `fr` is then unknown, so the approval is
    judged by it, never without it."""
    from fr.settings import SettingsError
    from fr.triage.approval import undecided

    rig.fr.push("2026-12-20T10:00:00Z", FILES)
    rig.driver.run_pass()
    assert len(rig.approvals()) == 1

    def broken() -> Any:
        raise SettingsError("fr-config:.fr/settings.yaml is not valid YAML")

    monkeypatch.setattr(checkout, "view", broken, raising=False)
    rig.driver.run_pass()
    verdict = rig.driver._told[REPO, "b1"].verdict
    cause = undecided(verdict)
    assert isinstance(verdict, Held) and cause is not None
    assert "the placement of" in cause.why and "is not valid YAML" in cause.why
    assert len(rig.approvals()) == 1  # held, not voided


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
