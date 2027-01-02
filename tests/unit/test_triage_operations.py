"""Flow's model (spec 2027-01-batch-wave-operations R5-R13, R19): the stage table and the party
table row by row, each with its source of time and without it, then the waves.

Pure: cards come from `build_board` over in-memory facts and are then given the one value a
row reads; every test passes its own clock.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fr.triage import activity as act
from fr.triage.dwell import Entry as Kept
from fr.triage.dwell import Ledger
from fr.triage.kanban import Board, Card, Dep, Gates, QueueEntry, build_board
from fr.triage.lanes import LaneVerdict
from fr.triage.operations import (
    NO_QUEUE,
    PARTIES,
    STAGES,
    Owner,
    Since,
    build_flow,
    gate_holds,
    owner_of,
    stage_of,
)
from fr.triage.readiness import (
    Delivered,
    DeliveredState,
    Mover,
    Readiness,
    ReadinessFacts,
    VerdictKind,
)
from fr.triage.views import WAVE_COUNTS
from fr.triage.waits import Wait

from tests.unit.triage_board_fixtures import DELIVERED, batch, dispatch, facts, issue, j, judgements
from tests.unit.triage_board_fixtures import pr as pr_

NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)


def _at(minutes: float) -> datetime:
    return NOW + timedelta(minutes=minutes)


def _base(dispatched: bool = True, **pr_kw: Any) -> Card:
    events = [dispatch("b")] if dispatched else []
    prs = [pr_(7, "feat/batch-b", **pr_kw)] if pr_kw else []
    f = facts([issue(1, prs=prs)])
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=events)])
    return build_board(f, jd, {}).card("b")


def _card(**changes: Any) -> Card:
    """A dispatched batch with no PR, then *changes*."""
    return replace(_base(), **changes)


GREEN = {"pass": 3, "fail": 0, "pending": 0}


def _pr_card(checks: dict[str, int] | None = GREEN, **changes: Any) -> Card:
    """A dispatched batch whose PR is open with *checks* at its head (None: not read),
    delivered, in no lane and not awaited, then *changes*."""
    base = _base(checks=checks if checks is not None else GREEN)
    assert base.pr is not None
    plain = {
        "delivered": True, "lane": None, "awaiting": False, "wait": None, "readiness": None,
        "needs_you": False,
    }  # fmt: skip
    return replace(base, pr=replace(base.pr, checks=checks), **{**plain, **changes})


def _approved() -> Readiness:
    return Readiness(
        "merges-next", "Merges next", "", ReadinessFacts(*[""] * 7), True,
        Delivered("delivered"), approved=True, mover="driver",
    )  # fmt: skip


# ----------------------------------------------------------- the entry of a record


def _entry(*, status: str | None = None, wait: bool = False, **forge: Any) -> act.Entry:
    """An activity entry for batch `b`, read at NOW: its session's *status* (read 2 minutes
    ago, holding for 40 minutes since the record first saw it, the runner's change 44 minutes
    ago), an open wait for an answer that started 90 minutes ago (its change 93, confirmed 3),
    and its *forge* (read a minute ago). Every time differs, so a row dated from the wrong one
    fails (p2-r15)."""
    item = act.Item(id="o/r/run/batch-b")
    sessions = {}
    if status is not None:
        seen = act.Seen(status=status, changed_at=_at(-44))  # type: ignore[arg-type]
        sessions[item.id] = act.Session(
            seen=seen, seen_at=_at(-2), since=_at(-40), exact=True, first_read_at=_at(-300)
        )
    waits: tuple[act.Wait, ...] = ()
    if wait:
        waits = (
            act.Wait(
                item=item.id, handle="t1", reason="question", changed_at=_at(-93),
                start=_at(-90), exact=True, confirmed_at=_at(-3),
            ),
        )  # fmt: skip
    flight = act.Flight(
        batch="b", repo="o/r", forge=act.Forge(read_at=_at(-1), **forge), items=(item,)
    )
    first: dict[str, datetime | None] = {
        f"ci:{forge.get('head')}": _at(-25), "approval": _at(-15), "queue:ready": _at(-5),
        f"gone:{item.id}": _at(-8),
    }  # fmt: skip
    return act.Entry(
        flight=flight, sessions=sessions, waits=waits, first_seen=first, forge_at=_at(-300)
    )


def _kept(**kw: Any) -> Kept:
    return Kept(
        column=kw.pop("column", "running"), column_since=kw.pop("column_since", _at(-60)),
        column_first_seen=kw.pop("column_first_seen", False), wait=kw.pop("wait", None),
        wait_since=kw.pop("wait_since", _at(-30)), wait_first_seen=kw.pop("wait_first_seen", True),
    )  # fmt: skip


# ------------------------------------------------------------- the stage table


def test_the_stage_table_is_the_specs_rows_in_its_order() -> None:
    assert [name for name, _ in STAGES] == [
        "not started", "After merge", "not read", "Design", "Build", "Queue", "PR CI", "Queue",
        "Approval",
    ]  # fmt: skip


def test_not_started_holds_first_whatever_else_holds() -> None:
    card = replace(_base(dispatched=False), readiness=_approved(), delivered=True)
    stage = stage_of(card, None)
    assert (stage.name, stage.words) == ("not started", "not started")
    assert set(stage.marks) == {"not reached"}


def test_after_merge_when_the_pr_merged_before_any_step_is_asked() -> None:
    stage = stage_of(_card(stage="merged"), None)
    assert stage.name == "After merge" and stage.words == "After merge"
    assert stage.marks == ("passed",) * 5 + ("current",)


def test_a_step_not_read_marks_neither_design_nor_build_passed() -> None:
    stage = stage_of(_card(), None)
    assert (stage.name, stage.words) == ("not read", "step not read")
    assert set(stage.marks) == {"not reached"}


def test_design_names_the_records_step_before_the_stored_positions() -> None:
    entry = _entry(step="brainstorm")
    stage = stage_of(_card(step="plan"), entry)
    assert (stage.name, stage.words) == ("Design", "Design: brainstorm")
    assert stage.marks[:2] == ("current", "not reached")
    assert stage_of(_card(step="spec-plan-review"), None).words == "Design: spec-plan-review"


@pytest.mark.parametrize("step", ["implement-phase", "a-step-fr-does-not-know"])
def test_build_is_every_other_step_named_as_it_is(step: str) -> None:
    stage = stage_of(_card(step=step), None)
    assert (stage.name, stage.words) == ("Build", f"Build: {step}")
    assert stage.marks[:3] == ("passed", "current", "not reached")


def test_the_record_saying_delivered_is_enough() -> None:
    card = _pr_card(delivered=False, step="implement-phase")
    assert stage_of(card, None).name == "Build"
    assert stage_of(card, _entry(delivered=True)).name == "Approval"


def test_a_train_is_queue_before_checks_that_still_run() -> None:
    card = _pr_card({"pass": 1, "fail": 0, "pending": 2}, queue=QueueEntry("in train abc slot 1"))
    stage = stage_of(card, None)
    assert (stage.name, stage.words) == ("Queue", "Queue: in train abc slot 1")


def test_pr_ci_while_checks_run_fail_or_were_not_read() -> None:
    running = stage_of(_pr_card({"pass": 1, "fail": 0, "pending": 2}), None)
    assert (running.name, running.words) == ("PR CI", "PR CI: 1 passed, 0 failed, 2 running")
    assert running.marks[2] == "current"
    red = stage_of(_pr_card({"pass": 1, "fail": 1, "pending": 0}), None)
    assert red.name == "PR CI" and red.marks[2] == "failed"
    unread = stage_of(_pr_card(None), None)
    assert (unread.name, unread.words) == ("PR CI", "PR CI: checks not read")


def test_queue_once_approved_names_the_queues_state_or_that_there_is_none() -> None:
    queued = stage_of(_pr_card(readiness=_approved(), queue=QueueEntry("gated: ops-pre")), None)
    assert (queued.name, queued.words) == ("Queue", "Queue: gated: ops-pre")
    assert queued.marks == ("passed",) * 4 + ("current", "not reached")
    bare = stage_of(_pr_card(readiness=_approved()), None)
    assert bare.words == f"Queue: {NO_QUEUE}" == "Queue: approved; this repo has no merge queue"


def test_approval_when_nothing_above_holds() -> None:
    stage = stage_of(_pr_card(), None)
    assert (stage.name, stage.words) == ("Approval", "Approval")
    assert stage.marks == ("passed", "passed", "passed", "current", "not reached", "not reached")


def test_failing_checks_mark_pr_ci_failed_whatever_the_stage() -> None:
    card = _pr_card({"pass": 0, "fail": 2, "pending": 0}, delivered=False, step="implement-phase")
    stage = stage_of(card, None)
    assert stage.name == "Build" and stage.marks[2] == "failed"


def test_an_ejected_entry_marks_queue_failed_and_a_prs_own_red_head_does_not() -> None:
    ejected = QueueEntry("red at abc: lint", ejected=True)
    own = QueueEntry("red at abc: lint", ejected=False)
    assert stage_of(_pr_card(readiness=_approved(), queue=ejected), None).marks[4] == "failed"
    assert stage_of(_pr_card(readiness=_approved(), queue=own), None).marks[4] != "failed"


def test_a_repo_with_no_ci_passes_pr_ci_once_the_run_delivered() -> None:
    card = _pr_card(None, no_ci=True)
    stage = stage_of(card, None)
    assert stage.name == "Approval" and stage.marks[2] == "passed"
    assert stage_of(replace(card, delivered=False, step="deliver"), None).name == "Build"


# ------------------------------------------------------------- the party table


def test_the_party_table_has_the_specs_twelve_rows_and_two_the_verdict_adds() -> None:
    """The spec's twelve, then no one for a batch that owes nothing and you for a verdict that
    is the operator's move (p2-r17 to p2-r20)."""
    assert len(PARTIES) == 14


def _owner(card: Card, entry: act.Entry | None = None, kept: Kept | None = None) -> Owner:
    return owner_of(card, entry, kept, NOW)


def test_an_open_wait_is_you_since_its_start_before_any_other_row() -> None:
    card = _card(lane=LaneVerdict("needs-developer", "r"), wait=Wait("agent"))
    owner = _owner(card, _entry(status="blocked", wait=True))
    assert (owner.words, owner.since) == ("you", Since(_at(-90), False, None))
    assert owner.yours


def test_a_post_merge_gate_is_you_with_its_role_since_the_merge() -> None:
    base = _base(state="MERGED", merged_at="2026-10-02T09:00:00Z")
    gates = Gates(LaneVerdict("needs-tester", "merged, held"), ("tester",), ())
    owner = _owner(replace(base, stage="merged", gates=gates))
    assert owner.words == "you · tester"
    assert owner.since == Since(datetime(2026, 10, 2, 9, 0, tzinfo=UTC))
    devops = Gates(LaneVerdict("needs-devops", "merged, held"), ("ops-post@prod",), ())
    assert base.pr is not None
    unmerged = replace(base, stage="merged", gates=devops, pr=replace(base.pr, merged_at=None))
    assert _owner(unmerged) == Owner("you", "devops", since=Since(), action="merged, held")


def test_ci_then_the_reviewer_while_checks_run_and_it_does_not_count_as_yours() -> None:
    card = _pr_card({"pass": 1, "fail": 0, "pending": 3}, lane=LaneVerdict("needs-reviewer", "r"))
    owner = _owner(card, _entry(ci_running=True, head="sha-7"))
    assert owner.words == "CI, then you · reviewer" and not owner.yours
    assert owner.since == Since(_at(-25), False, None)
    assert _owner(card).since == Since()
    stopped = _owner(replace(card, merge_stop=True))
    assert stopped.words == "you · reviewer", "a merge stop is the reviewer's at once"


def test_the_reviewer_lane_or_the_boards_awaiting_is_you_since_the_approval_fact() -> None:
    lane = _pr_card(lane=LaneVerdict("needs-reviewer", "r"))
    owner = _owner(lane, _entry(awaiting_approval=True))
    assert owner.words == "you · reviewer" and owner.since == Since(_at(-15), False, None)
    assert _owner(_pr_card(awaiting=True), _entry(awaiting_approval=True)).words == (
        "you · reviewer"
    )
    assert _owner(lane).since == Since()


def test_a_gate_before_the_merge_is_devops_even_while_the_pr_awaits_its_approval() -> None:
    """The board's `awaiting` is the reviewer's only when the board itself says so: a PR in the
    DevOps lane waits for DevOps first (its wait names devops), approved or not."""
    card = _pr_card(
        lane=LaneVerdict("needs-devops", "awaiting DevOps"), awaiting=True, needs_you=True,
        wait=Wait("you", "devops"),
    )  # fmt: skip
    assert _owner(card, kept=_kept()).words == "you · devops"


@pytest.mark.parametrize("lane", ["needs-developer", "needs-devops"])
def test_the_other_lanes_are_you_since_the_column(lane: str) -> None:
    card = _pr_card(lane=LaneVerdict(lane, "r"))  # type: ignore[arg-type]
    owner = _owner(card, kept=_kept(column_first_seen=True))
    assert owner.words == f"you · {lane.removeprefix('needs-')}"
    assert owner.since == Since(_at(-60), True)
    assert _owner(card).since == Since()


def test_the_board_saying_you_for_another_reason_dates_from_blocked_or_stalled() -> None:
    card = _card(wait=Wait("you"))
    owner = _owner(card, _entry(status="blocked"))
    assert owner.words == "you" and owner.since == Since(_at(-40), False, None)
    assert _owner(card).since == Since()


def test_other_batches_names_every_unfinished_dependency_since_the_wait() -> None:
    card = _card(
        wait=Wait("dependency"),
        after=(Dep("x", "pending"), Dep("y", "satisfied"), Dep("z", "pending")),  # type: ignore[arg-type]
    )
    owner = _owner(card, kept=_kept())
    assert owner.words == "other batches: x, z" and owner.names == ("x", "z")
    assert owner.since == Since(_at(-30), True)
    assert _owner(card).since == Since()


@pytest.mark.parametrize(
    ("party", "words"), [("agent", "the agent"), ("background", "background work")]
)
def test_the_agent_and_background_work_date_from_working(party: str, words: str) -> None:
    card = _card(wait=Wait(party))  # type: ignore[arg-type]
    owner = _owner(card, _entry(status="working"))
    assert owner.words == words and owner.since == Since(_at(-40), False, None)
    assert _owner(card).since == Since()


def test_ci_dates_from_the_ci_fact() -> None:
    card = _pr_card({"pass": 1, "fail": 0, "pending": 1}, wait=Wait("ci"))
    owner = _owner(card, _entry(ci_running=True, head="sha-7"))
    assert owner.words == "CI" and owner.since == Since(_at(-25), False, None)
    assert _owner(card).since == Since()


def test_the_merge_queue_only_while_it_holds_the_entry_as_ready_in_a_train_or_waiting() -> None:
    for state in ("ready", "in train abc slot 1", "waiting: behind a"):
        card = _pr_card(queue=QueueEntry(state), wait=Wait("queue"))
        assert _owner(card).words == "the merge queue", state
    owner = _owner(_pr_card(queue=QueueEntry("ready")), _entry(queue="ready"))
    assert owner.since == Since(_at(-5), False, None)
    for state in ("red at abc: lint", "conflicts: a.py", "gated: ops-pre", "unapproved"):
        card = _pr_card(queue=QueueEntry(state), wait=Wait("queue"), status="absent")
        assert _owner(card).words == "the driver", state
    undelivered = _pr_card(queue=QueueEntry("waiting: not delivered"), delivered=False,
                           status="absent")  # fmt: skip
    assert _owner(undelivered).words == "the driver", "p2-r20: not delivered is not the queue's"
    operators = _pr_card(queue=QueueEntry("ready"), readiness=_verdict("operator", "merge it"))
    assert (_owner(operators).words, _owner(operators).action) == ("you", "merge it")


def test_an_unread_session_of_a_dispatched_batch_is_not_known() -> None:
    card = _card(status="unknown", wait=Wait("queue"))
    assert _owner(card) == Owner("not-known", action="not known: its session could not be read")
    assert _owner(card).words == "not known"


def _verdict(mover: Mover, action: str, kind: VerdictKind = "ready-for-approval") -> Readiness:
    facts_ = ReadinessFacts("yes", "green", "clean", "none", f"the {mover}", action, "")
    return Readiness(kind, "Ready", "", facts_, True, Delivered("delivered"), mover=mover)


def test_each_row_of_the_party_table_gives_the_next_action_with_its_party() -> None:
    """p2-r8: the record's next action comes from the row that names the party, so it never
    contradicts whom the batch waits for: one batch per row of `PARTIES`."""
    merged = replace(_base(state="MERGED", merged_at="2026-10-02T09:00:00Z"), stage="merged")
    gate = "merged, held by gate:tester: `fr gate pass --pr 7 --gate tester`"
    reviewer = LaneVerdict("needs-reviewer", "PR #7 is delivered: approve it")
    deps = (Dep("x", "pending"), Dep("y", "satisfied"), Dep("z", "pending"))  # type: ignore[arg-type]
    cases: list[tuple[Card, act.Entry | None, str, str]] = [
        (_card(stage="cancelled"), None, "no one", "none: it was cancelled"),
        (_card(wait=Wait("agent")), _entry(status="blocked", wait=True), "you",
         "answer it in its session"),
        (replace(merged, gates=Gates(LaneVerdict("needs-tester", gate), ("tester",), ())), None,
         "you · tester", gate),
        (_pr_card({"pass": 1, "fail": 0, "pending": 3}, lane=reviewer), None,
         "CI, then you · reviewer", "nothing for you to do yet: CI runs, then you review it"),
        (_pr_card(lane=reviewer, readiness=_verdict("operator", "review the PR")), None,
         "you · reviewer", "review the PR"),
        (_pr_card(lane=LaneVerdict("needs-developer", "the plan is refused: fix it")), None,
         "you · developer", "the plan is refused: fix it"),
        (_card(wait=Wait("you")), _entry(status="blocked"), "you", "answer it in its session"),
        (_pr_card(readiness=_verdict("operator", "merge it by hand")), None, "you",
         "merge it by hand"),
        (_card(wait=Wait("dependency"), after=deps), None, "other batches: x, z",
         "nothing for you to do: x, z land first"),
        (_card(wait=Wait("agent")), _entry(status="working"), "the agent",
         "nothing for you to do: the agent works on it"),
        (_pr_card({"pass": 1, "fail": 0, "pending": 1}, wait=Wait("ci")), None, "CI",
         "nothing for you to do: CI runs"),
        (_pr_card(queue=QueueEntry("ready"), wait=Wait("queue")), None, "the merge queue",
         "nothing for you to do: the merge queue merges it"),
        (_card(status="unknown", wait=Wait("queue")), None, "not known",
         "not known: its session could not be read"),
        (_card(status="absent", wait=Wait("queue")), None, "the driver",
         "nothing for you to do: the driver acts next"),
    ]  # fmt: skip
    assert len(cases) == len(PARTIES)
    for card, entry, words, action in cases:
        owner = _owner(card, entry)
        assert (owner.words, owner.action) == (words, action), words
    background = _owner(_card(wait=Wait("background")), _entry(status="working"))
    assert background.action == "nothing for you to do: background work runs"
    for hint in (
        "needs you: merge stopped: red at abc",
        "not driven",
        "obsolete: every member closed, retire it with batch cancel",
        "idle, dispatched 9 min ago, no PR",
    ):
        assert _owner(_card(wait=Wait("you"), hint=hint)).action == hint, "p2-r18: its hint"
    finished = _owner(_archived())
    assert (finished.words, finished.action) == ("no one", "none: it is finished"), "p2-r19"


def _archived() -> Card:
    """A batch whose PR merged and whose close-out archived: it owes nothing."""
    merged = pr_(7, "feat/batch-b", state="MERGED", merged_at="2026-10-02T09:00:00Z")
    closeout = {"kind": "closeout", "at": "2026-10-01T13:00:00Z", "runner": "hand",
                "handle": "c", "archived": 77}  # fmt: skip
    jd = judgements({"widgets#1": j()}, [batch("b", [1], events=[dispatch("b"), closeout])])
    return build_board(facts([issue(1, prs=[merged])]), jd, {}).card("b")


def test_the_verdict_decides_the_reviewer_and_the_queue() -> None:
    """p2-r17, p2-r20: a red PR in the reviewer's lane is not one to approve, a session's
    move goes on to the agent, `not known` or the driver by what its session does, and a move
    that is the driver's is not the reviewer's."""
    reviewer = LaneVerdict("needs-reviewer", "PR #7 is delivered: approve it")
    red = {"pass": 1, "fail": 1, "pending": 0}
    fix = _verdict("operator", "merge it by hand after review", "ci-red")
    owner = _owner(_pr_card(red, lane=reviewer, readiness=fix))
    assert (owner.words, owner.action) == ("you", "merge it by hand after review")
    session = _verdict("session", "let the session finish, or focus it", "not-delivered")
    for status, words, action in (
        ("working", "the agent", session.facts.next_action),
        ("idle", "the agent", session.facts.next_action),
        ("unknown", "not known", "not known: its session could not be read"),
        ("absent", "the driver", "nothing for you to do: the driver acts next"),
    ):  # fmt: skip
        card = _pr_card(lane=reviewer, readiness=session, status=status, wait=Wait("you"))
        assert (_owner(card).words, _owner(card).action) == (words, action), status
    driver = _verdict("driver", "none: the queue merges it", "merges-next")
    card = _pr_card(lane=reviewer, readiness=driver, status="absent", queue=QueueEntry("ready"))
    assert (_owner(card).words, _owner(card).action) == (
        "the merge queue",
        driver.facts.next_action,
    )


MOVERS: dict[Mover, set[str]] = {
    "operator": {"you"}, "session": {"agent", "background"}, "driver": {"queue", "driver", "ci"},
}  # fmt: skip


def test_every_combination_the_builders_make_has_one_party_and_its_movers_action() -> None:
    """p2-r17 to p2-r20: every stage, lane, verdict kind with each run position's mover, session
    status, CI, board wait and queue entry: one party; a verdict's action only beside the party
    whose move it is; no approval asked of a red PR; nothing said to be left undone when the
    move is the operator's; no session said unread that was read."""
    from itertools import product
    from typing import get_args

    from fr.triage.kanban import BoardStatus
    from fr.triage.operations import Party
    from fr.triage.readiness import _mover

    parties = get_args(Party)

    lanes = (None, LaneVerdict("needs-reviewer", "PR #7 is delivered: approve it"),
             LaneVerdict("needs-developer", "a step gate holds it"),
             LaneVerdict("needs-devops", "awaiting DevOps"))  # fmt: skip
    checks = {"ci-red": {"pass": 1, "fail": 1, "pending": 0},
              "ci-running": {"pass": 1, "fail": 0, "pending": 1}}  # fmt: skip
    seen = 0
    kinds = [k for k in get_args(VerdictKind) if k != "not-open"]
    for kind, state, lane, status, wait, queue in product(
        kinds, get_args(DeliveredState), lanes, get_args(BoardStatus),
        (None, Wait("you"), Wait("agent"), Wait("queue")), (None, QueueEntry("ready")),
    ):  # fmt: skip
        mover = _mover(kind, Delivered(state))
        r = _verdict(mover, f"the {mover}'s move", kind)
        card = _pr_card(
            checks.get(kind, GREEN), lane=lane, readiness=r, status=status, wait=wait,
            queue=queue, delivered=state == "delivered", hint="awaiting review",
        )  # fmt: skip
        owner = _owner(card)
        at = (kind, state, lane and lane.lane, status, wait and wait.party, queue is not None)
        seen += 1
        assert owner.party in parties and owner.action, at
        if owner.action == r.facts.next_action:
            assert owner.party in MOVERS[mover], at
        if kind == "ci-red":
            assert "approve" not in owner.action.lower(), at
        if mover == "operator":
            assert owner.yours and "nothing for you to do" not in owner.action, at
        if status != "unknown":
            assert owner.party != "not-known" and "could not be read" not in owner.action, at
    for stage in ("proposed", "dispatched", "cancelled", "abandoned", "obsolete"):
        owner = _owner(_card(stage=stage, status="working"))
        assert owner.party in parties and owner.action, stage
    assert seen > 10_000


def test_the_driver_for_anything_else_since_the_gone_fact() -> None:
    card = _card(status="absent", wait=Wait("queue"))
    owner = _owner(card, _entry(status="absent"))
    assert owner.words == "the driver"
    assert owner.since == Since(_at(-8), False, None)
    assert _owner(card).since == Since()


# ------------------------------------------------------------------- gates (R13)


def test_each_gate_is_named_with_who_passes_it_each_environment_apart() -> None:
    pre = _pr_card(
        lane=LaneVerdict("needs-devops", "awaiting DevOps"), ops_pre=True, stage="pr-open"
    )
    assert [(g.gate, g.who) for g in gate_holds(pre)] == [("ops-pre", "you · devops")]
    gates = Gates(
        LaneVerdict("needs-devops", "merged"), ("ops-post@prod", "tester@prod"), ("ops-post@qa",)
    )
    landed = replace(_card(stage="merged"), gates=gates)
    holds = gate_holds(landed)
    assert [(g.gate, g.who, g.counted) for g in holds] == [
        ("ops-post@prod", "you · devops", True),
        ("tester@prod", "you · tester", True),
        ("ops-post@qa", "you · devops", False),
    ]


# -------------------------------------------------------------------- the waves


def _world() -> tuple[Board, act.Record]:
    """Wave 5: a batch in flight and a finished one; wave 4: only a closed-out batch whose gate
    is open; wave 3: finished; wave 2: nothing dispatched; no wave: one proposed batch."""
    gated_pr = pr_(
        20, "feat/batch-gated", state="MERGED", merged_at="2026-10-01T09:00:00Z",
        labels=["gate:tester"], passes_counted=[],
    )  # fmt: skip
    closeout = {"kind": "closeout", "at": "2026-10-01T10:00:00Z", "runner": "hand", "handle": "h"}
    f = facts(
        [
            issue(1, prs=[pr_(10, "feat/batch-live", **DELIVERED)]),
            issue(2, state="closed", prs=[pr_(11, "feat/batch-done", state="MERGED")]),
            issue(3, state="closed", prs=[gated_pr]),
            issue(4, state="closed", prs=[pr_(12, "feat/batch-old", state="MERGED")]),
            issue(5),
            issue(6),
        ],
        gated_prs=[gated_pr, pr_(30, "feat/other", state="MERGED", labels=["gate:tester"],
                                 passes_counted=[])],
    )  # fmt: skip
    archived = {**closeout, "at": "2026-10-01T11:00:00Z", "archived": 22}
    jd = judgements(
        {f"widgets#{n}": j() for n in range(1, 7)},
        [
            batch("live", [1], wave=5, events=[dispatch("live")]),
            batch("done", [2], wave=5, events=[dispatch("done"), archived]),
            batch("gated", [3], wave=4, events=[dispatch("gated"), closeout]),
            batch("old", [4], wave=3, events=[dispatch("old"), archived]),
            batch("next", [5], wave=2),
            batch("loose", [6]),
        ],
    )
    return build_board(f, jd, {}), act.Record()


def test_waves_with_a_row_in_flight_first_then_the_others_then_no_wave() -> None:
    board, record = _world()
    flow = build_flow(board, record, None, NOW)
    assert [w.wave for w in flow.waves] == [5, 4, 2, None]
    assert [w.open for w in flow.waves] == [True, False, False, False]
    assert flow.rowless == 1  # wave 3


def test_a_closed_out_batch_whose_gate_is_open_stays_a_row_and_its_pr_is_not_loose() -> None:
    board, record = _world()
    flow = build_flow(board, record, None, NOW)
    wave4 = next(w for w in flow.waves if w.wave == 4)
    assert [r.card.batch.id for r in wave4.rows] == ["gated"]
    row = wave4.rows[0]
    assert row.owner.words == "you · tester" and row.stage.name == "After merge"
    assert [g.gate for g in row.gates] == ["tester"]
    assert [(g.number, g.batch) for g in flow.loose] == [(30, None)]
    gated = [g for col in board.columns for g in col.gated]
    assert {(g.number, g.batch) for g in gated} == {(20, "gated"), (30, None)}


def test_a_landed_batchs_gates_come_from_its_own_pr_also_outside_the_gated_list() -> None:
    """R13: `gated_pr_lane` over the batch's own PR, with its counted labels, whatever the
    close-out; a pass label whose count was not read is named, never passed."""
    held = pr_(20, "feat/batch-g", state="MERGED", merged_at="2026-10-01T09:00:00Z",
               labels=["gate:tester"], passes_counted=[])  # fmt: skip
    doubt = pr_(21, "feat/batch-u", state="MERGED", merged_at="2026-10-01T09:00:00Z",
                labels=["gate:tester", "gate:tester-passed"])  # fmt: skip
    closeout = {"kind": "closeout", "at": "2026-10-01T10:00:00Z", "runner": "hand", "handle": "h"}
    f = facts([issue(1, state="closed", prs=[held]), issue(2, state="closed", prs=[doubt])])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [batch("g", [1], wave=1, events=[dispatch("g"), {**closeout, "archived": 9}]),
         batch("u", [2], wave=1, events=[dispatch("u")])],
    )  # fmt: skip
    board = build_board(f, jd, {})
    g, u = board.card("g").gates, board.card("u").gates
    assert g is not None and g.held == ("tester",) and g.uncounted == ()
    assert u is not None and u.held == () and u.uncounted == ("tester",)
    rows = {r.card.batch.id: r for w in build_flow(board, None, None, NOW).waves for r in w.rows}
    assert rows["g"].owner.words == "you · tester"
    assert [(h.gate, h.counted) for h in rows["u"].gates] == [("tester", False)]


def test_the_finished_batches_of_a_wave_are_behind_its_rows() -> None:
    board, record = _world()
    wave5 = build_flow(board, record, None, NOW).waves[0]
    assert [r.card.batch.id for r in wave5.rows] == ["live"]
    assert [c.batch.id for c in wave5.others] == ["done"]
    assert dict(wave5.counts) == {"merged": 1, "in flight": 1}


def test_the_counts_add_up_to_the_waves_batches_for_every_stage() -> None:
    every = [s for _, group in WAVE_COUNTS for s in group]
    assert sorted(every) == sorted(
        ["merged", "partial", "dispatched", "pr-open", "proposed", "cancelled", "abandoned",
         "obsolete", "left-scope"]
    )  # fmt: skip
    board, record = _world()
    for w in build_flow(board, record, None, NOW).waves:
        assert sum(n for _, n in w.counts) == len(w.rows) + len(w.others)


def _row_card(bid: str, **changes: Any) -> Card:
    base = _card()
    return replace(base, batch=base.batch.model_copy(update={"id": bid}), **changes)


def test_rows_yours_first_longest_on_top_then_by_stage_then_by_name() -> None:
    from fr.triage.operations import Row, row_order

    def row(bid: str, owner: Owner, stage: str) -> Row:
        card = _row_card(bid)
        return Row(card, replace(stage_of(card, None), name=stage), owner, (), ())  # type: ignore[arg-type]

    rows = [
        row("z-unknown", Owner("you"), "Design"),
        row("y-short", Owner("you", since=Since(_at(-5))), "Build"),
        row("x-long", Owner("you", since=Since(_at(-500))), "Build"),
        row("c-design", Owner("agent", since=Since(_at(-1))), "Design"),
        row("b-after", Owner("driver"), "After merge"),
        row("a-build", Owner("agent"), "Build"),
        row("d-build", Owner("agent", since=Since(_at(-1))), "Build"),
        row("e-unread", Owner("not-known"), "not read"),
        row("f-unstarted", Owner("driver"), "not started"),
    ]
    ordered = [r.card.batch.id for r in sorted(rows, key=row_order)]
    assert ordered == [
        "x-long", "y-short", "z-unknown", "b-after", "d-build", "a-build", "c-design",
        "e-unread", "f-unstarted",
    ]  # fmt: skip
    assert ordered == [r.card.batch.id for r in sorted(reversed(rows), key=row_order)]


def test_the_kanban_and_the_stored_ledger_read_nothing_flow_adds() -> None:
    """p1-r14: the Kanban's columns, pills and cards, and the ledger observed from the board,
    are the same bytes with every field Flow reads reset: none of them depends on it."""
    from fr.triage.dwell import observe
    from fr.triage.kanban_render import kanban_view

    board, _ = _world()
    bare = replace(
        board,
        columns=tuple(
            replace(col, cards=tuple(
                replace(c, lane=None, gates=None, dispatched=False, delivered=False, step=None,
                        queue=None, no_ci=False, merge_stop=False, awaiting=False)
                for c in col.cards
            ))
            for col in board.columns
        ),
    )  # fmt: skip
    changed = [c.batch.id for col in board.columns for c in col.cards if c.dispatched or c.gates]
    assert changed, "the world sets what Flow reads"
    view = {"scope_args": ["--repo", "o/r"], "rendered_at": NOW}
    assert kanban_view(board, **view) == kanban_view(bare, **view)  # type: ignore[arg-type]
    assert observe(Ledger(), board, NOW) == observe(Ledger(), bare, NOW)


# ------------------------------------------------------------- review findings


def test_checks_not_reported_yet_are_pending_never_passed() -> None:
    """p1-r5: the driver's `checks_verdict`: no check reported at all is pending."""
    card = _pr_card({"pass": 0, "fail": 0, "pending": 0})
    stage = stage_of(card, None)
    assert stage.name == "PR CI" and stage.marks[2] == "current"
    review = replace(card, lane=LaneVerdict("needs-reviewer", "r"))
    assert _owner(review).words == "CI, then you · reviewer"
    assert stage_of(replace(card, no_ci=True), None).name == "Approval"
    assert stage_of(_pr_card({}), None).name == "PR CI"


def test_a_queue_build_of_another_head_is_not_the_prs_combination() -> None:
    """p1-r6: a combination counts only when it was built from the PR's current head."""
    from fr.triage.scope_config import scope_id

    delivered = pr_(7, "feat/batch-b", labels=["approved-fr"], **DELIVERED)
    f = facts([issue(1, prs=[delivered])], schema=12,
              config={"example-org/widgets": {"queue": {"ci": "push"}}})  # fmt: skip
    main = "m" * 40
    built = {"kind": "queue_built", "at": "2026-10-02T10:00:00Z", "slot": 1, "sha": "c" * 40,
             "entry": {"batch": "b"}, "head": "an-older-head", "patch_id": "p", "base": main,
             "parent": main}  # fmt: skip
    record = {"repo": "example-org/widgets", "scope": scope_id(f.scope), "base": main,
              "events": [{"kind": "queue_open", "at": "2026-10-02T09:00:00Z"}, built]}  # fmt: skip
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=[dispatch("b")])],
                    queues=[record], schema=21)  # fmt: skip
    entry = build_board(f, jd, {}).card("b").queue
    assert entry is not None and entry.slot is None and entry.tip == ""
    at_head = {**built, "head": "sha-7"}
    record["events"] = [record["events"][0], at_head]  # type: ignore[index]
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=[dispatch("b")])],
                    queues=[record], schema=21)  # fmt: skip
    entry = build_board(f, jd, {}).card("b").queue
    assert entry is not None and entry.slot == 1 and entry.tip == "c" * 40


def test_a_malformed_hold_is_named_as_the_label_to_fix() -> None:
    """p1-r7: `gate:tester@` holds the merged PR; the row names that label."""
    archived = {"kind": "closeout", "at": "2026-10-02T10:00:00Z", "runner": "hand", "handle": "h",
                "archived": 9}  # fmt: skip
    merged = pr_(7, "feat/batch-b", state="MERGED", merged_at="2026-10-02T09:00:00Z",
                 labels=["gate:tester@"])  # fmt: skip
    f = facts([issue(1, state="closed", prs=[merged])])
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=[dispatch("b"), archived])])
    board = build_board(f, jd, {})
    (row,) = [r for w in build_flow(board, None, None, NOW).waves for r in w.rows]
    assert [(g.gate, g.who, g.malformed) for g in row.gates] == [
        ("gate:tester@", "you · tester", True)
    ]


def test_a_gate_on_a_cancelled_batchs_merged_pr_is_a_row_of_its_wave() -> None:
    """p1-r8: whatever the batch's stage, a gate that holds its merged PR keeps it a row."""
    gated = pr_(7, "feat/batch-b", state="MERGED", merged_at="2026-10-02T09:00:00Z",
                labels=["gate:tester"], passes_counted=[])  # fmt: skip
    cancel = {"kind": "cancel", "at": "2026-10-02T10:00:00Z", "reason": "done by hand"}
    f = facts([issue(1, state="closed", prs=[gated]), issue(2)], gated_prs=[gated])
    jd = judgements(
        {"widgets#1": j(), "widgets#2": j()},
        [batch("b", [1], wave=3, events=[dispatch("b"), cancel]), batch("c", [2], wave=3)],
    )
    board = build_board(f, jd, {})
    assert board.card("b").stage == "cancelled"
    flow = build_flow(board, None, None, NOW)
    (wave,) = flow.waves
    rows = {r.card.batch.id: r for r in wave.rows}
    assert rows["b"].owner.words == "you · tester" and [g.gate for g in rows["b"].gates] == [
        "tester"
    ]
    assert sum(n for _, n in wave.counts) == len(wave.rows) + len(wave.others) == 2
    assert flow.loose == ()


def test_gate_ops_pre_is_named_whatever_lane_comes_first() -> None:
    """p1-r11: a run blocked on a step gate puts the PR in the Developer lane; its
    `gate:ops-pre` still holds the merge and is named, with no queue in the repo."""
    cursor = {"run": "r", "step": "implement-phase", "kind": "gate", "unit": None,
              "pre_ops": False}  # fmt: skip
    card = _base(labels=["gate:ops-pre"], cursor=cursor, cursor_read="read")
    assert card.lane is not None and card.lane.lane == "needs-developer" and card.queue is None
    assert [(g.gate, g.who) for g in gate_holds(card)] == [("ops-pre", "you · devops")]


def test_the_oldest_of_several_waits_dates_the_row() -> None:
    """p1-r13: waits of 5 minutes and 10 hours wait 10 hours."""
    entry = _entry(status="blocked", wait=True)
    young = entry.waits[0].model_copy(update={"start": _at(-5), "changed_at": _at(-5)})
    old = entry.waits[0].model_copy(update={"start": _at(-600), "changed_at": _at(-600)})
    entry = entry.model_copy(update={"waits": (young, old)})
    assert _owner(_card(), entry).since.at == _at(-600)


def test_the_oldest_of_several_facts_of_a_kind_dates_the_row() -> None:
    """The same for the other facts (p1-r13's neighbours): two sessions at work since 10 and
    40 minutes have kept the agent busy 40."""
    entry = _entry(status="working")
    first = act.Item(id="o/r/run/closeout-b", role="closeout")
    seen = act.Seen(status="working", changed_at=_at(-10))
    flight = entry.flight.model_copy(update={"items": (first, *entry.flight.items)})
    session = act.Session(
        seen=seen, seen_at=_at(-2), since=_at(-10), exact=True, first_read_at=_at(-300)
    )
    sessions = {**entry.sessions, first.id: session}
    entry = entry.model_copy(update={"flight": flight, "sessions": sessions})
    assert _owner(_card(wait=Wait("agent")), entry).since.at == _at(-40)


NONE_REPORTED = {"pass": 0, "fail": 0, "pending": 0}


@pytest.mark.parametrize(
    ("no_ci", "checks", "stage", "words", "yours"),
    [
        (True, NONE_REPORTED, "Approval", "you · reviewer", 1),
        (False, NONE_REPORTED, "PR CI", "CI, then you · reviewer", 0),
        (False, {"pass": 1, "fail": 0, "pending": 2}, "PR CI", "CI, then you · reviewer", 0),
        (False, {"pass": 1, "fail": 1, "pending": 0}, "PR CI", "not known", 0),
        (False, GREEN, "Approval", "you · reviewer", 1),
    ],
)
def test_one_answer_to_whether_ci_is_owed_sets_stage_party_and_count(
    no_ci: bool, checks: dict[str, int], stage: str, words: str, yours: int
) -> None:
    """p1-r15: a delivered PR in a repo with no CI owes none, whatever its counts, so it is at
    Approval and waits for you; elsewhere checks not reported yet are pending. In a repo with a
    merge queue, whose verdict speaks of the PR and not of the queue's settings, a red PR is
    its session's to fix, and that session was not read (p2-r17)."""
    config = {"example-org/widgets": {"queue": {"ci": "push"}}}
    f = facts([issue(1, prs=[pr_(7, "feat/batch-b", checks=checks, **DELIVERED)])], config=config)
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=[dispatch("b")])])
    board = build_board(f, jd, {}, ci_none=("example-org/widgets",) if no_ci else ())
    (wave,) = build_flow(board, None, None, NOW).waves
    (row,) = wave.rows
    assert (row.stage.name, row.owner.words, wave.yours) == (stage, words, yours)
