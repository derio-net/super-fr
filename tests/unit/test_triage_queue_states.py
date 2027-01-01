"""Every PR the queue knows has exactly one state from a closed set (spec
2026-12-09-gates-and-queue R31), and a PR whose own head is red or conflicting is handed back,
or is a Need when no session takes it (R32).

`wave_queue.states(qs)` is the one function the queue line, the board, `fr triage queue list`
and the PR comment read."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from fr.triage.approval import First, Unlabelled
from fr.triage.batch_drive import LivePr
from fr.triage.model import QueueRecord
from fr.triage.wave_queue import (
    STATE_KINDS,
    OtherEntry,
    QueueSnapshot,
    plan_queue,
    queue_line,
    state_kind,
    states,
)

from tests.unit.test_wave_queue_planner import (
    MAIN,
    ME,
    NOW,
    REPO,
    _abc,
    _batch,
    _built,
    _land,
    _live,
    _qs,
    _record,
)


def _one_state(qs: QueueSnapshot, key: str) -> str:
    return states(qs)[key]


def test_the_closed_set_is_exactly_these_kinds() -> None:
    assert STATE_KINDS == ("unapproved", "ready", "red", "conflicts", "gated", "waiting",
                           "in train", "landed", "legacy", "infrastructure hold")  # fmt: skip


def test_an_approved_green_batch_is_ready_and_an_unapproved_one_unapproved() -> None:
    qs = _abc()
    assert states(qs) == {"a": "ready", "b": "ready", "c": "ready"}
    assert _one_state(replace(qs, approvals={}), "a") == "unapproved"


def test_a_red_head_names_its_sha_and_checks() -> None:
    qs = _abc()
    live = {**qs.live, "a": _live(100, "head-a", checks="failing", failing=("lint", "test"))}
    assert _one_state(replace(qs, live=live), "a") == "red at head-a: lint, test"


def test_a_conflicting_head_names_its_paths() -> None:
    from fr.triage.wave_queue import BuildConflict

    qs = _abc()
    live = {**qs.live, "a": _live(100, "head-a", mergeable="CONFLICTING")}
    got = replace(qs, live=live, conflicts={"a": BuildConflict("head-a", ("x.py", "y.py"))})
    assert _one_state(got, "a") == "conflicts: x.py, y.py"
    assert _one_state(replace(qs, live=live), "a") == "conflicts: paths unknown"


def test_a_pending_ops_pre_gate_is_gated() -> None:
    qs = _abc()
    live = {**qs.live, "a": _live(100, "head-a", labels=("gate:ops-pre",))}
    assert _one_state(replace(qs, live=live), "a") == "gated: ops-pre"
    settled = replace(qs, live=live, released=frozenset({"a"}))
    assert _one_state(settled, "a") == "ready"


def test_a_built_entry_is_in_its_train_and_a_landed_one_landed() -> None:
    qs = _abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    got = states(qs)
    assert got["a"] == f"in train {MAIN[:12]} slot 1" and got["b"] == f"in train {MAIN[:12]} slot 2"
    landed = _abc(_built(1, "s1", "a"), _land("s1", "a"), base="s1",
                  stages={"a": "merged", "b": "pr-open", "c": "pr-open"})  # fmt: skip
    assert states(landed)["a"] == "landed s1"


def test_a_train_member_whose_label_does_not_count_is_unapproved() -> None:
    qs = _abc(_built(1, "s1", "a"))
    kept = {**qs.approvals, "a": Unlabelled("added by sam", kept=True)}
    assert _one_state(qs, "a").startswith("in train")
    assert _one_state(replace(qs, approvals=kept), "a") == "unapproved"


def test_an_old_records_removed_kind_is_legacy() -> None:
    built = _built(1, "s1", "x", head="head-9") | {
        "entry": {"pr": 9, "kind": "legacy", "was": "archive"}}  # fmt: skip
    rec = QueueRecord.model_validate({"repo": REPO, "scope": ME, "base": MAIN,
                                      "events": [built]})  # fmt: skip
    assert states(_qs([], {}, live={}, records=(rec,))) == {"legacy#9": "legacy"}


def test_an_operator_entry_added_and_not_approved_is_unapproved() -> None:
    qs = _qs([], {}, live={}, pending_operator={"operator#7": NOW - timedelta(hours=1)})
    assert states(qs) == {"operator#7": "unapproved"}
    approved = replace(qs, live={"operator#7": _live(7, "h7")},
                       others=(OtherEntry("operator#7", 7, NOW),))  # fmt: skip
    assert states(approved) == {"operator#7": "ready"}


def _random_snapshot(rng: random.Random) -> QueueSnapshot:
    ids = ["a", "b", "c", "d"]
    batches = [_batch(bid, i + 1) for i, bid in enumerate(ids)]
    stages = {b: rng.choice(["pr-open", "pr-open", "merged", "dispatched"]) for b in ids}
    live: dict[str, LivePr] = {}
    for i, bid in enumerate(ids):
        if stages[bid] == "dispatched":
            continue
        live[bid] = _live(
            100 + i, f"head-{bid}",
            state="OPEN" if stages[bid] == "pr-open" else "MERGED",
            checks=rng.choice(["green", "green", "pending", "failing"]),
            failing=("t",), mergeable=rng.choice(["MERGEABLE", "CONFLICTING", ""]),
            labels=rng.choice([(), ("gate:ops-pre",)]),
        )  # fmt: skip
    events: list[dict[str, Any]] = []
    if rng.random() < 0.5:
        events.append(_built(1, "s1", "a"))
        if rng.random() < 0.5:
            events.append(_land("s1", "a"))
    approvals = {b: First(p.head) for b, p in live.items() if rng.random() < 0.7}
    others = ()
    if rng.random() < 0.5:
        live["operator#7"] = _live(7, "h7", checks=rng.choice(["green", "failing"]))
        others = (OtherEntry("operator#7", 7, NOW),)
    return _qs(batches, stages, live=live, approvals=approvals, others=others,
               records=(_record(*events),) if events else (),
               pending_operator={"operator#8": NOW})  # fmt: skip


@pytest.mark.parametrize("seed", range(60))
def test_every_known_pr_has_exactly_one_state_from_the_set(seed: int) -> None:
    qs = _random_snapshot(random.Random(seed))
    got = states(qs)
    known = {k for k, p in qs.live.items() if p.state == "OPEN"} | {"operator#8"}
    assert known <= set(got), (seed, known - set(got))
    for key, state in got.items():
        matching = [k for k in STATE_KINDS if state == k or state.startswith(f"{k} ")
                    or state.startswith(f"{k}:")]  # fmt: skip
        assert len(matching) == 1, (seed, key, state)
        assert state_kind(state) == matching[0]


def test_the_queue_line_prints_the_same_states() -> None:
    qs = _abc(_built(1, "s1", "a"))
    live = {**qs.live, "c": _live(102, "head-c", checks="failing", failing=("lint",))}
    qs = replace(qs, live=live)
    line = queue_line(plan_queue(qs))
    for key, state in states(qs).items():
        assert f"{key} {state}" in line


def test_states_reads_no_clock_and_is_the_same_for_the_same_snapshot() -> None:
    qs = _abc()
    assert states(qs) == states(replace(qs, now=NOW + timedelta(days=3)))


# ------------------------------------------------------------------------------------ R32


def test_an_operator_entry_whose_own_head_is_red_or_conflicting_is_a_need() -> None:
    for kw, said in (({"checks": "failing", "failing": ("lint",)}, "red at h7: lint"),
                     ({"mergeable": "CONFLICTING"}, "conflicts")):  # fmt: skip
        qs = _qs([], {}, live={"operator#7": _live(7, "h7", **kw)},
                 others=(OtherEntry("operator#7", 7, NOW),))  # fmt: skip
        needs = [a for a in plan_queue(qs).actions if a.kind == "queue-need"]
        assert len(needs) == 1 and said in needs[0].detail and "operator#7" in needs[0].entries


def test_a_batch_whose_own_head_is_red_is_handed_back_by_the_pass() -> None:
    from fr.triage.batch_drive import drive_pass
    from fr.triage.wave_queue import QueueConfig

    from tests.unit.test_triage_batch_drive import REPO as DRIVE_REPO
    from tests.unit.test_triage_batch_drive import _batch as drive_batch
    from tests.unit.test_triage_batch_drive import _live as drive_live
    from tests.unit.test_triage_batch_drive import _pr, _snap

    b = drive_batch("x", 1)
    head = _pr("x", 1000).head_oid
    red = replace(drive_live(1000, head), checks="failing", failing=("lint",))
    got = drive_pass(_snap([b], {"x": "pr-open"}, live={"x": red},
                           wave_queues={DRIVE_REPO: QueueConfig()}))  # fmt: skip
    assert any(a.kind == "warn" and a.red for a in got.actions)
    (plan,) = got.queues
    assert plan.view is not None and dict(plan.view.entries)["x"].startswith("red at ")


# ------------------------------------------------ review p5-r1, r3, r10, r11


def test_p5_r1_an_ejected_pr_that_closed_leaves_the_queue_line() -> None:
    """R28's record is never drained, so a key it once named must not stay `unapproved`
    forever once its PR closed: a PR that is no longer open is no PR the queue knows."""
    from tests.unit.test_wave_queue_planner import _eject

    qs = _abc(_built(1, "s1", "a"), _eject("a", head="head-a"), _built(1, "s2", "b"),
              _land("s2", "b"), base="s2",
              stages={"a": "cancelled", "b": "merged", "c": "pr-open"})  # fmt: skip
    live = {**qs.live, "a": _live(100, "head-a", state="CLOSED")}
    qs = replace(qs, live=live)
    got = states(qs)
    assert "a" not in got
    assert got["b"] == "landed s2"
    assert "a unapproved" not in queue_line(plan_queue(qs))


def test_p5_r3_a_pr_admission_refuses_is_waiting_with_the_reason_never_ready() -> None:
    """States come from the admission rule: another base, outside the selection, a held
    queue and CI still running are `waiting: <why>`, which posts no queue position."""
    qs = _abc()
    other = {**qs.live, "a": _live(100, "head-a", base="release-1")}
    got = _one_state(replace(qs, live=other, default="main"), "a")
    assert got.startswith("waiting: ") and "release-1" in got, got
    assert _one_state(replace(qs, eligible=frozenset({"b", "c"})), "a").startswith("waiting: ")
    running = {**qs.live, "a": _live(100, "head-a", checks="pending")}
    assert _one_state(replace(qs, live=running), "a") == "waiting: CI running"


def test_p5_r3_a_waiting_pr_gets_no_queue_position_comment() -> None:
    from fr.triage.queue_comment import entry_comments

    qs = _abc()
    other = {**qs.live, "a": _live(100, "head-a", base="release-1")}
    plan = plan_queue(replace(qs, live=other, default="main"))
    body = {c.key: c.body for c in entry_comments(plan, None, {"a": 100, "b": 101})}
    assert "queued at position" not in body.get("a", "")  # waiting: no comment at all
    assert "queued at position 1" in body["b"]


def test_p5_r10_states_read_the_record_once_however_many_entries() -> None:
    """One indexing pass over the record: the per-key work never rescans its events."""
    import fr.triage.wave_queue as wq

    events = [_built(1, f"s{i}", "a", head=f"h{i}") for i in range(400)]
    qs = _abc(*events)
    calls = {"n": 0}
    real = wq._index

    def counting(*args: Any, **kw: Any) -> Any:
        calls["n"] += 1
        return real(*args, **kw)

    wq._index = counting  # type: ignore[assignment]
    try:
        states(qs)
    finally:
        wq._index = real  # type: ignore[assignment]
    assert calls["n"] == 1


def test_p5_r11_an_eject_names_its_checks_structurally_and_an_old_one_by_its_detail() -> None:
    from tests.unit.test_wave_queue_planner import _eject

    new = _eject("a", head="head-a") | {"checks": ["lint", "unit"], "detail": "whatever"}
    assert _one_state(_abc(_built(1, "s1", "a"), new), "a") == "red at head-a: lint, unit"
    old = _eject("a", head="head-a") | {"detail": "eject a: combination s1 failed twice (e2e)"}
    assert _one_state(_abc(_built(1, "s1", "a"), old), "a") == "red at head-a: e2e"


def test_a_held_repos_entry_waits_on_the_hold_even_in_a_train() -> None:
    """triage-board-fixes review p1-r5: a hold says `waiting: <hold>` before the train;
    `landed` stays."""
    from dataclasses import replace

    qs = _abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    held = replace(qs, config=replace(qs.config, hold="git.push: ask"))
    got = states(held)
    assert got["a"] == "waiting: git.push: ask" and got["b"] == "waiting: git.push: ask"
    landed = _abc(_built(1, "s1", "a"), _land("s1", "a"), base="s1",
                  stages={"a": "merged", "b": "pr-open", "c": "pr-open"})  # fmt: skip
    landed = replace(landed, config=replace(landed.config, hold="git.push: ask"))
    assert states(landed)["a"] == "landed s1"


def test_a_hold_speaks_only_for_a_pr_nothing_else_stops() -> None:
    """triage-board-fixes review p1d-r1, p1d-r2: in a held repo a red, ejected or unapproved
    PR keeps the state and the mover it has in a free one; none is admitted."""
    from tests.unit.test_wave_queue_planner import _eject

    ejected = _eject("a", head="head-a") | {"checks": ["lint"]}
    qs = _abc(_built(1, "s1", "a"), ejected)
    red = _live(101, "head-b", checks="failing", failing=("unit",))
    qs = replace(qs, live={**qs.live, "b": red}, sessions={"a": "working", "b": "working"})
    held = replace(qs, config=replace(qs.config, hold="git.push: ask"))
    assert states(held) == {**states(qs), "c": "waiting: git.push: ask"}
    free, plan = plan_queue(qs), plan_queue(held)
    assert [a.kind for a in plan.actions] == ["queue-held"] and plan.entries == ()
    assert not any(r.admits for r in plan.readiness.values())
    assert plan.readiness["b"] == free.readiness["b"]  # its own red, its session's move
    assert plan.readiness["c"].kind == "queue-held"
    a = plan.readiness["a"]
    assert a.kind == "queue-held" and a.facts.whose_move == "the session, working"
    assert "red at head-a: lint" in a.facts.next_action


def test_a_held_train_member_shows_what_else_stops_it() -> None:
    """triage-board-fixes review p1e-r1: a train open when the settings turned to ask does not
    hide its member's own red, conflict or running CI behind the hold."""
    qs = _abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(3, "s3", "c", parent="s2"))  # fmt: skip
    live = {"a": _live(100, "head-a", checks="failing", failing=("unit",)),
            "b": _live(101, "head-b", mergeable="CONFLICTING"),
            "c": _live(102, "head-c", checks="pending")}  # fmt: skip
    held = replace(qs, live=live, config=replace(qs.config, hold="git.push: ask"))
    assert states(held) == {"a": "red at head-a: unit", "b": "conflicts: paths unknown",
                            "c": "waiting: CI running"}  # fmt: skip


def test_a_held_pr_that_waits_on_more_than_the_hold_keeps_its_mover() -> None:
    """triage-board-fixes review p1e-r2."""
    from fr.triage.readiness import batch_readiness, held_readiness

    qs = _abc()
    held = replace(qs, config=replace(qs.config, hold="git.push: ask"))
    free = batch_readiness(qs.batches[0], qs)
    only = held_readiness("a", held, "waiting: git.push: ask")
    more = held_readiness("a", held, "waiting: gates of wave 1")
    assert only.facts.whose_move != free.facts.whose_move
    assert more.kind == "queue-held" and more.facts.whose_move == free.facts.whose_move
    assert more.facts.next_action == "none: waiting: gates of wave 1"
