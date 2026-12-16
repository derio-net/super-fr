"""No DevOps barrier in the pure planner (spec 2026-12-09-gates-and-queue R29c, R29g).

A PR that `gate:ops-pre` holds enters the queue only once its pass is settled
(`QueueSnapshot.released`), and then takes any place in its push like any other entry. A PR
with `ops-post` is admitted like one with a tester gate: its post-merge ops are owed work,
no train waits for them, no `barrier` state is shown and no barrier Need is raised. An old
`queue_postmerge_done` event in a judgements file is still read, and holds nothing.
"""

from __future__ import annotations

from typing import Any

from fr.triage.batch_drive import LivePr
from fr.triage.wave_queue import Hold, QueueSnapshot, plan_queue, queue_view

from tests.unit.test_wave_queue_planner import (
    MAIN,
    ME,
    _approved,
    _batch,
    _built,
    _green,
    _kinds,
    _land,
    _live,
    _one,
    _open,
    _qs,
    _record,
)

HELD = ("gate:ops-pre", "gate:ops-pre-passed", "gate:ops-post")
POST = ("gate:ops-post", "gate:ops-post@prod")


def _wave(*events: dict[str, Any], released: bool = True, queue: bool = True,
          labels: tuple[str, ...] = HELD, **kw: Any) -> QueueSnapshot:  # fmt: skip
    """A wave-1 queue of a, d, e at depth 3 (open with *events*, or not yet); `d` carries
    *labels*."""
    batches = [
        _batch("a", 1, events=[_approved(100, 10)]),
        _batch("d", 2, events=[_approved(101, 20)]),
        _batch("e", 3, events=[_approved(102, 30)]),
    ]
    numbers = {"a": 100, "d": 101, "e": 102}
    stages = kw.pop("stages", dict.fromkeys("ade", "pr-open"))
    live: dict[str, LivePr] = {
        "a": _live(100, "head-a"),
        "d": _live(101, "head-d", labels=labels),
        "e": _live(102, "head-e"),
    }
    if queue:
        kw["records"] = (_record(_open(), *events),)
        kw["hold"] = Hold(state="open", scope=ME, wave=1, parent=MAIN)
    kw.setdefault("config", _config())
    return _qs(batches, stages, numbers=numbers, live=live,
               released=frozenset({"d"}) if released else frozenset(), **kw)  # fmt: skip


def _config() -> Any:
    from fr.triage.wave_queue import QueueConfig

    return QueueConfig(depth=3)


def _release(bid: str = "d", at: str = "2026-11-20T10:00:00Z") -> dict[str, Any]:
    return {"kind": "queue_release", "at": at, "entry": {"batch": bid}, "head": f"head-{bid}",
            "patch_id": f"pid-{bid}"}  # fmt: skip


def _postmerge_done(bid: str = "d", at: str = "2026-11-20T11:30:00Z") -> dict[str, Any]:
    return {"kind": "queue_postmerge_done", "at": at, "entry": {"batch": bid}}


def _chain() -> list[dict[str, Any]]:
    return [_built(1, "s1", "a"), _built(2, "s2", "d", parent="s1"),
            _built(3, "s3", "e", parent="s2")]  # fmt: skip


def test_a_gate_ops_pre_entry_is_not_ready_until_its_pass_is_settled() -> None:
    held_only = {"d": "pr-open", "a": "merged", "e": "merged"}
    plan = plan_queue(_wave(released=False, queue=False, stages=held_only))
    assert plan.actions == () and plan.waiting == ()  # nothing is ready: no queue opens
    plan = plan_queue(_wave(released=True, queue=False, stages=held_only))
    assert _one(plan, "queue-open").wave == 1  # the settled pass makes it ready


def test_an_unpassed_gate_ops_pre_entry_is_never_built_into_the_queue() -> None:
    plan = plan_queue(_wave(released=False))
    assert plan.entries == ("a", "e")


def test_a_hand_added_pass_label_admits_nothing_until_it_is_settled() -> None:
    """R29c: `gate:ops-pre-passed` beside the hold counts only once the driver settled it (a
    write-access adder, the stage's marker, the same diff), never by the label alone."""
    plan = plan_queue(_wave(released=False, labels=("gate:ops-pre", "gate:ops-pre-passed")))
    assert "d" not in plan.entries


def test_a_passed_ops_pre_entry_takes_any_place_in_its_push() -> None:
    plan = plan_queue(_wave(*_chain(), _release(), slots=_green("s1", "s2", "s3")))
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha) == (("a", "d", "e"), "s3")


def test_a_landed_ops_post_pr_holds_no_later_landing_and_raises_no_need() -> None:
    events = [*_chain(), _release(), _land("s2", "a", "d")]
    plan = plan_queue(_wave(*events, slots=_green("s3"), base="s2", labels=POST))
    assert _one(plan, "queue-land").entries == ("e",)
    assert "queue-need" not in _kinds(plan)


def test_an_old_postmerge_done_event_is_read_and_holds_nothing() -> None:
    events = [*_chain(), _release(), _land("s2", "a", "d"), _postmerge_done()]
    plan = plan_queue(_wave(*events, slots=_green("s3"), base="s2", labels=POST))
    assert _one(plan, "queue-land").entries == ("e",) and "queue-need" not in _kinds(plan)


def test_the_wave_drains_while_a_landed_prs_post_merge_ops_are_open() -> None:
    events = [_built(1, "s1", "d"), _release(), _land("s1", "d")]
    batches = [_batch("d", 2, events=[_approved(101, 20)])]
    qs = _qs(
        batches,
        {"d": "merged"},
        live={},
        records=(_record(_open(), *events),),
        base="s1",
        hold=Hold(state="open", scope=ME, wave=1, parent=MAIN),
        config=_config(),
    )
    plan = plan_queue(qs)
    assert "queue-drain" in _kinds(plan) and "queue-need" not in _kinds(plan)


def test_no_entry_is_shown_as_a_barrier() -> None:
    qs = _wave(_release())
    view = queue_view(plan_queue(qs), qs=qs)
    assert "d" in dict(view.entries)
    assert "barrier" not in dict(view.entries).values()


def test_the_planner_has_no_barrier_left() -> None:
    from fr.triage import wave_queue

    for gone in ("barrier_keys", "postmerge_done_keys", "barrier_open", "_is_barrier",
                 "_barrier_needs"):  # fmt: skip
        assert not hasattr(wave_queue, gone), gone
