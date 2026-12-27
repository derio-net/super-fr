"""The queue and the driver merge by readiness (spec 2026-11-24-batch-merge-readiness §B,
R1, R2, R4).

An approved, green draft whose run cursor still reads `deliver: running` is never admitted,
never readied and never merged; once its run delivered it is. The planner, the driver's
member classification and both `Snapshot` builders read one input path.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.triage.batch_drive import drive_pass
from fr.triage.model import CursorPosition, load_judgements
from fr.triage.views import drive_snapshot
from fr.triage.wave_queue import QueueConfig, plan_queue

from tests.unit.test_triage_batch_drive import REPO as DRIVE_REPO
from tests.unit.test_triage_batch_drive import _batch as drive_batch
from tests.unit.test_triage_batch_drive import _snap
from tests.unit.test_triage_batch_drive_cmd import (
    NOW,
    DriveCheckout,
    World,
    _drive,
    _lines,
    _pr_open,
    _sandbox,  # noqa: F401 - the drive tests' autouse sandbox
    checkout_fixture,  # noqa: F401 - registered as `checkout`
    runner_fixture,  # noqa: F401 - registered as `runner`
    triage_batch_cmd,
    world_fixture,  # noqa: F401 - registered as `world`
)
from tests.unit.test_wave_queue_planner import _abc, _batch, _kinds, _live, _qs
from tests.unit.triage_driver_helpers import make_driver

RUNNING = CursorPosition(run="r1", step="deliver", kind="none")
DONE = CursorPosition(run="r1", step="deliver", kind="deliver-done", pre_ops=False)


def _draft(cursor: CursorPosition) -> Any:
    b = _batch("a", 1)
    live = {"a": _live(100, "head-a", draft=True)}
    return _qs([b], {"a": "pr-open"}, live=live, cursors={"a": ("head-a", cursor, "read")})


def test_an_approved_green_draft_still_delivering_is_no_entry() -> None:
    plan = plan_queue(_draft(RUNNING))
    assert _kinds(plan) == [] and plan.entries == () and plan.waiting == ()
    assert plan.readiness["a"].verdict == "Approved, not delivered"
    assert not plan.readiness["a"].admits


def test_the_same_draft_delivered_is_built() -> None:
    plan = plan_queue(_draft(DONE))
    # gates-and-queue R28: no `queue-open` first; R35b: the build opens a train
    assert _kinds(plan) == ["queue-train", "queue-build"]
    assert plan.readiness["a"].admits
    assert plan.entries == ("a",)
    assert (plan.readiness["a"].kind, plan.readiness["a"].verdict) == (
        "merges-next",
        "Approved, merges next",
    )


def test_the_plan_holds_a_verdict_for_every_open_batch_in_its_entry_order() -> None:
    plan = plan_queue(_abc())
    assert set(plan.readiness) == {"a", "b", "c"}
    assert [plan.readiness[k].verdict for k in plan.entries] == [
        "Approved, merges next",
        f"Approved, queued behind {plan.entries[0]}",
        f"Approved, queued behind {plan.entries[1]}",
    ]


def test_the_driver_holds_an_approved_pr_not_delivered_as_awaiting() -> None:
    b = drive_batch("a", 1)
    snap = _snap([b], {"a": "pr-open"})
    pr = snap.live["a"]
    held = drive_pass(replace(snap, cursors={"a": (pr.head, RUNNING, "read")}))
    assert "a" in held.awaiting and "a" not in held.ready
    (action,) = [a for a in held.actions if a.kind == "held" and a.batch == "a"]
    assert action.detail == "approved, not delivered: run r1 is at deliver"
    done = drive_pass(replace(snap, cursors={"a": (pr.head, DONE, "read")}))
    assert "a" in done.ready and "a" not in done.awaiting


# ------------------------------------------------------------ both builders


def test_both_snapshot_builders_fill_the_cursors_from_facts(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    _pr_open(world, tmp_path)
    facts = world.facts()
    jd = load_judgements(tmp_path / "judgements.yaml")
    driver = make_driver(
        triage_batch_cmd._scope(DRIVE_REPO, None), tmp_path, named=None,
        checkouts={DRIVE_REPO.lower(): None},
        max_inflight=4, yes=False,
    )  # fmt: skip
    live = driver.snapshot(facts, jd, NOW).cursors
    board = drive_snapshot(facts, jd).cursors
    assert live == board
    assert board["b1"][0] == "sha-101" and board["b1"][2] == "read"
    assert board["b1"][1] is not None and board["b1"][1].kind == "deliver-done"


# ------------------------------------------------------------------ the drive


@pytest.mark.parametrize("delivered", [False, True])
def test_the_drive_never_readies_or_merges_an_approved_draft_until_it_delivered(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    delivered: bool,
) -> None:  # fmt: skip
    from fr.triage import batch_drive

    real = batch_drive.drive_pass
    monkeypatch.setattr(
        triage_batch_cmd, "drive_pass",
        lambda snap: real(replace(snap, wave_queues={DRIVE_REPO: QueueConfig()})),
    )  # fmt: skip
    _pr_open(world, tmp_path, draft=True, delivered=delivered)
    code, out = _drive(tmp_path, "--once")
    assert code in (0, 3), out
    assert world.merged == []
    assert not any(c.startswith("pr_ready") for c in world.calls)
    assert bool(_lines(out, "queue-build")) is delivered
    assert ("approved, not delivered" in out) is not delivered


def test_the_driver_holds_a_gated_approved_pr_for_devops_whatever_its_ci() -> None:
    """p1-r2: a `gate:ops-pre` PR, approved and delivered, is held for DevOps with CI still
    running, as it is when green: the gate is tested directly, not through the verdict."""
    from fr.labels import awaiting_ops_pre

    from tests.unit.test_triage_batch_drive import _live as drive_live

    b = drive_batch("a", 1)
    snap = _snap([b], {"a": "pr-open"})
    pr = snap.live["a"]
    for checks in ("pending", "green"):
        live = {"a": drive_live(pr.number, pr.head, checks=checks, labels=("gate:ops-pre",))}
        got = drive_pass(replace(snap, live=live))
        assert "a" in got.awaiting and "a" not in got.ready, checks
        (action,) = [a for a in got.actions if a.kind == "held" and a.batch == "a"]
        assert action.detail == awaiting_ops_pre(pr.number)


def test_the_driver_sends_a_moved_planless_fix_to_review_not_to_devops() -> None:
    """gh#2174 (review d-r8): `fr ops gate` refuses that head, so the pass and the merge
    command name the reopening."""
    from fr.triage.model import PLANLESS_MOVED, PLANLESS_UNREAD
    from fr.triage.readiness import merge_refusal

    b = drive_batch("a", 1)
    snap = _snap([b], {"a": "pr-open"})
    pr = snap.live["a"]
    for doubt in (PLANLESS_MOVED, PLANLESS_UNREAD):
        position = CursorPosition(
            run="r", step="deliver", kind="deliver-done", pre_ops=True, pre_ops_unread=doubt
        )
        got = drive_pass(replace(snap, cursors={"a": (pr.head, position, "read")}))
        assert "a" in got.awaiting and "a" not in got.ready
        (action,) = [a for a in got.actions if a.kind == "held" and a.batch == "a"]
        assert action.detail == doubt
        assert doubt in merge_refusal(["a"], got)


def test_the_merge_command_never_calls_an_unread_approval_not_approved() -> None:
    from fr.triage.approval import Unlabelled
    from fr.triage.label_trust import Unread
    from fr.triage.readiness import merge_refusal

    b = drive_batch("a", 1)
    snap = _snap([b], {"a": "pr-open"})
    unread = Unlabelled("not counted: HTTP 500", kept=True, unread=Unread("HTTP 500"))
    said = merge_refusal(["a"], drive_pass(replace(snap, approvals={"a": unread})))
    assert said.startswith("not ready: a: ") and "HTTP 500" in said
    assert "was not read, and the next pass reads it again" in said
    other = drive_pass(replace(snap, approvals={"a": Unlabelled("by sam", kept=True)}))
    assert merge_refusal(["a"], other).startswith("not approved: a: ")


# ------------------------------------- gates-and-queue R29: one entry kind, one admission rule


def _op_qs(**pr_kw: Any) -> Any:
    """REPO's queue snapshot holding one admitted operator entry, PR #7."""
    from fr.triage.batch_drive import LivePr
    from fr.triage.wave_queue import OtherEntry

    pr = LivePr(**{"number": 7, "state": "OPEN", "draft": False, "head": "h7", "checks": "green",
                   "head_ref": "fix/x", "base": "", "labels": (), **pr_kw})  # fmt: skip
    qs = _qs([], {})
    return replace(qs, live={"operator#7": pr}, others=(OtherEntry("operator#7", 7),))


OP_CASES = [
    ("open, green, unconflicted", {}, True, "merges-next"),
    ("checks running", {"checks": "pending"}, False, "ci-running"),
    ("checks red", {"checks": "failing", "failing": ("lint",)}, False, "ci-red"),
    ("conflicting", {"mergeable": "CONFLICTING"}, False, "conflicting"),
    ("held by ops-pre", {"labels": ("gate:ops-pre",)}, False, "gate-held"),
    ("a bare ops-pre pass label", {"labels": ("gate:ops-pre", "gate:ops-pre-passed")}, False,
     "gate-held"),
    ("closed", {"state": "CLOSED"}, False, "not-open"),
]  # fmt: skip


@pytest.mark.parametrize(("case", "kw", "admits", "kind"), OP_CASES, ids=[c[0] for c in OP_CASES])
def test_an_operator_entry_is_admitted_by_the_one_rule(
    case: str, kw: dict[str, Any], admits: bool, kind: str
) -> None:
    from fr.triage.readiness import operator_readiness

    r = operator_readiness("operator#7", _op_qs(**kw))
    assert (r.admits, r.kind) == (admits, kind), case
    planned = "queue-build" in _kinds(plan_queue(_op_qs(**kw)))
    assert planned == admits, case


def test_a_settled_ops_pre_pass_admits_the_operator_entry() -> None:
    from fr.triage.readiness import operator_readiness

    qs = replace(_op_qs(labels=("gate:ops-pre",)), released=frozenset({"operator#7"}))
    assert operator_readiness("operator#7", qs).admits


def test_drive_pass_admits_no_closeout_archive_or_housekeeping_pr() -> None:
    """R29: an attributed, green archive PR is no queue entry, and the snapshot has no
    housekeeping read: only a batch's PR or one the operator added is planned."""
    from fr.triage.batch_drive import Snapshot

    from tests.unit.test_triage_batch_drive import RUNS, _archive, _closed

    assert "queue_housekeeping" not in Snapshot.__dataclass_fields__
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",))
    got = drive_pass(_snap([b], {"x": "merged"}, archives={DRIVE_REPO: (pr,)},
                           wave_queues={DRIVE_REPO: QueueConfig()}))  # fmt: skip
    assert got.admitted == {}
    assert all("archive#7" not in q.entries and "archive#7" not in q.readiness
               for q in got.queues)  # fmt: skip


# -------------------------- review t8-a1 (R29a): the plan's pre-merge op holds, label or not


def _plan_held(position: CursorPosition, *, read: str = "read", head: str = "head-d") -> Any:
    from fr.triage.readiness import gated, gated_why

    d = _batch("d", 2)
    live = {"d": _live(101, "head-d", labels=("approved-fr",))}
    qs = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101},
             cursors={"d": (head, position, read)})  # fmt: skip
    return gated("d", live["d"], qs), gated_why("d", live["d"], qs), plan_queue(qs)


def test_a_plan_with_a_pre_merge_op_holds_its_pr_with_no_ops_pre_label() -> None:
    """t8's probe, flipped: the `gate:ops-pre` label was removed (anyone who can triage can),
    or never added; the run's plan, read at the live head, has a pre-merge op. The PR waits
    for ops-pre and is never built."""
    position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=True)
    held, why, plan = _plan_held(position)
    assert held and "pre-merge op" in why, why
    assert not any(a.kind == "queue-build" and "d" in a.entries for a in plan.actions)


def test_a_plan_that_could_not_be_read_holds_with_its_cause_class() -> None:
    position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=True,
                              pre_ops_unread="a read failed (OSError)")  # fmt: skip
    held, why, _ = _plan_held(position)
    assert held and "could not be read: a read failed (OSError)" in why, why


def test_a_cursor_unread_at_the_live_head_holds_fail_closed() -> None:
    position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    held, why, _ = _plan_held(position, head="head-older")
    assert held and "not read at the PR's head" in why, why


def test_a_plan_read_with_no_pre_merge_op_does_not_hold() -> None:
    position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    held, _, plan = _plan_held(position)
    assert not held
    assert any(a.kind == "queue-build" and "d" in a.entries for a in plan.actions)
