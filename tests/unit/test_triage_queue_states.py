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
from fr.triage.approval import First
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
                           "in train", "landed", "legacy")  # fmt: skip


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


def test_an_old_records_removed_kind_is_legacy() -> None:
    built = _built(1, "s1", "x", head="head-9") | {
        "entry": {"pr": 9, "kind": "legacy", "was": "archive"}}  # fmt: skip
    rec = QueueRecord.model_validate({"repo": REPO, "wave": None, "scope": ME, "base": MAIN,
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
