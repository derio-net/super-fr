"""`drive_pass` with the wave merge queue wired in (spec 2026-11-19-wave-merge-queue §A, R36).

A repo in `Snapshot.wave_queues` is planned by `fr.triage.wave_queue.plan_queue`: the one
merge path (R22). The pass runs only the queue's report actions (held, Needs, warns); the
rest is the queue executor's.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from fr.triage.batch_drive import Snapshot, drive_pass
from fr.triage.model import QueueRecord
from fr.triage.wave_queue import QueueConfig

from tests.unit.test_triage_batch_drive import REPO, SID, _batch, _dispatched, _kinds, _snap

OTHER = "s-22222222"
MAIN = "m" * 40


def _record(wave: int | None = 1) -> QueueRecord:
    return QueueRecord.model_validate(
        {
            "repo": REPO,
            "scope": SID,
            "base": MAIN,
            "events": [{"kind": "queue_open", "at": "2026-10-02T10:00:00Z"}],
        }  # fmt: skip
    )


def _queued(snap: Snapshot, **kw: Any) -> Snapshot:
    return replace(snap, wave_queues={REPO: QueueConfig()}, bases={REPO: MAIN}, **kw)


def test_a_queue_repo_plans_no_merge_action_only_the_queues_own() -> None:
    batches = [_dispatched("a", 1)]
    got = drive_pass(_queued(_snap(batches, {"a": "pr-open"})))
    assert "merge" not in {a.kind for a in got.actions}
    (plan,) = got.queues
    # gates-and-queue R28: no `queue-open` first, the ready entry is built on the first pass
    assert plan.repo == REPO and [a.kind for a in plan.actions] == ["queue-train", "queue-build"]
    # a repo the pass does not drive has no queue plan, and no merge action either
    bare = drive_pass(replace(_snap(batches, {"a": "pr-open"}), wave_queues={}))
    assert bare.queues == () and not any(a.kind == "merge" for a in bare.actions)


def test_an_old_open_record_is_the_queue_and_no_report_reaches_the_actions() -> None:
    batches = [_dispatched("a", 1)]
    got = drive_pass(_queued(_snap(batches, {"a": "pr-open"}), queue_records=(_record(),)))
    (plan,) = got.queues
    assert [a.kind for a in plan.actions] == ["queue-train", "queue-build"] and plan.entries == (
        "a",
    )
    assert not any(a.kind.startswith("queue-") for a in got.actions)


def test_another_scopes_record_holds_nothing_here() -> None:
    """R28: no hold, so another scope's queue of the repo is no `held` action of this pass."""
    other = _record().model_copy(update={"scope": OTHER})
    got = drive_pass(_queued(_snap([_dispatched("a", 1)], {"a": "pr-open"}),
                             queue_records=(other,)))  # fmt: skip
    assert not [a for a in got.actions if a.kind == "held"]
    assert [a.kind for a in got.queues[0].actions] == ["queue-train", "queue-build"]


def test_every_pr_in_flight_holds_its_slot_and_dispatch_goes_lowest_wave_first() -> None:
    """R28: with one continuous queue no delivered PR waits on a later queue, so each takes its
    in-flight slot until it lands; dispatch orders by wave, and a free slot goes to wave 2's
    batch at once while wave 1 still has one in flight (`d-dispatch-ahead`)."""
    batches = [
        _dispatched("w1a", 1, wave=1),
        _dispatched("w2a", 2, wave=2),
        _batch("w3b", 3, wave=3),
        _batch("w2b", 4, wave=2),
    ]
    stages = {"w1a": "dispatched", "w2a": "pr-open", "w3b": "proposed", "w2b": "proposed"}
    capped = drive_pass(_queued(_snap(batches, stages, max_inflight=2, approvals={}),
                                queue_records=(_record(),)))  # fmt: skip
    assert not any(k == "dispatch" for k, _ in _kinds(capped.actions))
    got = drive_pass(_queued(_snap(batches, stages, max_inflight=3, approvals={}),
                             queue_records=(_record(),)))  # fmt: skip
    assert [b for k, b in _kinds(got.actions) if k == "dispatch"] == ["w2b"]
