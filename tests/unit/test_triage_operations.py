"""Flow's model (spec 2027-01-batch-wave-operations R5-R13, R19): the stage table and the party
table row by row, each with its source of time and without it, then the waves.

Pure: cards come from `build_board` over in-memory facts and are then given the one value a
row reads; every test passes its own clock.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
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
    copy_hint,
    gate_holds,
    row_of,
    stage_of,
)
from fr.triage.readiness import (
    Delivered,
    Mover,
    Readiness,
    ReadinessFacts,
    VerdictKind,
)
from fr.triage.views import WAVE_COUNTS, Need, needs_by_batch, needs_you
from fr.triage.waits import Wait

from tests.unit.triage_board_fixtures import (
    DELIVERED,
    REPO,
    batch,
    dispatch,
    facts,
    issue,
    j,
    judgements,
)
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
    delivered and in no lane, then *changes*."""
    base = _base(checks=checks if checks is not None else GREEN)
    assert base.pr is not None
    plain = {
        "delivered": True, "lane": None, "wait": None, "readiness": None, "needs_you": False,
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
    running = _pr_card({"pass": 1, "fail": 0, "pending": 2}, queue=ejected)
    earlier = stage_of(running, None)
    assert earlier.name == "PR CI" and earlier.marks[4] == "failed", "whatever the stage (R8)"
    assert stage_of(_pr_card(readiness=_approved(), queue=ejected), None).marks[4] == "failed"
    assert stage_of(_pr_card(readiness=_approved(), queue=own), None).marks[4] != "failed"


def test_a_repo_with_no_ci_passes_pr_ci_once_the_run_delivered() -> None:
    card = _pr_card(None, no_ci=True)
    stage = stage_of(card, None)
    assert stage.name == "Approval" and stage.marks[2] == "passed"
    assert stage_of(replace(card, delivered=False, step="deliver"), None).name == "Build"


# ------------------------------------------------------------- the party table


def _owner(card: Card, entry: act.Entry | None = None, kept: Kept | None = None) -> Owner:
    """The party the row of *card* names, from its activity *entry* and its dwell ledger's
    *kept*."""
    bid = card.batch.id
    record = act.Record(batches={bid: entry}) if entry is not None else None
    ledger = Ledger(batches={bid: kept}) if kept is not None else None
    return row_of(card, record, ledger, NOW).owner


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
    assert owner.since == Since(datetime(2026, 10, 2, 9, 0, tzinfo=UTC), source="merge")
    devops = Gates(LaneVerdict("needs-devops", "merged, held"), ("ops-post@prod",), ())
    assert base.pr is not None
    unmerged = replace(base, stage="merged", gates=devops, pr=replace(base.pr, merged_at=None))
    assert _owner(unmerged) == Owner(
        "you", "devops", since=Since(source="merge"), action="merged, held"
    )


def test_ci_then_the_reviewer_while_checks_run_and_it_does_not_count_as_yours() -> None:
    card = _pr_card({"pass": 1, "fail": 0, "pending": 3}, lane=LaneVerdict("needs-reviewer", "r"))
    owner = _owner(card, _entry(ci_running=True, head="sha-7"))
    assert owner.words == "CI, then you · reviewer" and not owner.yours
    assert owner.since == Since(_at(-25), False, None)
    assert _owner(card).since == Since()
    stopped = _owner(replace(card, merge_stop=True))
    assert stopped.words == "you · reviewer", "a merge stop is the reviewer's at once"


def test_the_reviewer_lane_is_you_since_the_approval_fact() -> None:
    lane = _pr_card(lane=LaneVerdict("needs-reviewer", "r"))
    owner = _owner(lane, _entry(awaiting_approval=True))
    assert owner.words == "you · reviewer" and owner.since == Since(_at(-15), False, None)
    alone = _pr_card(delivered=False, status="absent")
    assert _owner(alone).words == "the driver", "p2-r26: no lane, no reviewer"
    assert _owner(lane).since == Since()


def test_a_gate_before_the_merge_is_devops_even_while_the_pr_awaits_its_approval() -> None:
    """A PR in the DevOps lane waits for DevOps first (its wait names devops), approved or
    not."""
    card = _pr_card(
        lane=LaneVerdict("needs-devops", "awaiting DevOps"), needs_you=True,
        wait=Wait("you", "devops"),
    )  # fmt: skip
    assert _owner(card, kept=_kept()).words == "you · devops"


@pytest.mark.parametrize("lane", ["needs-developer", "needs-devops"])
def test_the_other_lanes_are_you_since_the_column(lane: str) -> None:
    card = _pr_card(lane=LaneVerdict(lane, "r"))  # type: ignore[arg-type]
    owner = _owner(card, kept=_kept(column_first_seen=True))
    assert owner.words == f"you · {lane.removeprefix('needs-')}"
    assert owner.since == Since(_at(-60), True, source="ledger")
    assert _owner(card).since == Since()


def test_the_board_saying_you_for_another_reason_dates_from_blocked_or_stalled() -> None:
    card = _card(wait=Wait("you"), status="blocked")
    owner = _owner(card, _entry(status="blocked"))
    assert owner.words == "you" and owner.since == Since(_at(-40), False, None)
    assert _owner(card).since == Since()
    marked = _card(
        wait=Wait("you"),
        own_need="idle, no PR",
        hint="idle, no PR",
        hint_kind="need",
        status="idle",
    )
    entry = _entry(status="idle")
    item = entry.flight.items[0].model_copy(update={"owes_from": _at(-20)})
    entry = entry.model_copy(update={"flight": entry.flight.model_copy(update={"items": (item,)})})
    stalled = _owner(marked, entry)
    assert (stalled.action, stalled.since) == ("idle, no PR", Since(_at(-40), False, None))


def test_other_batches_names_every_unfinished_dependency_since_the_wait() -> None:
    card = _card(
        wait=Wait("dependency"), dispatched=False,
        after=(Dep("x", "pending"), Dep("y", "satisfied"), Dep("z", "pending")),  # type: ignore[arg-type]
    )  # fmt: skip
    owner = _owner(card, kept=_kept())
    assert owner.words == "other batches: x, z" and owner.names == ("x", "z")
    assert owner.since == Since(_at(-30), True, source="ledger")
    assert _owner(card).since == Since()


@pytest.mark.parametrize(
    ("party", "words", "status"),
    [("agent", "the agent", "working"), ("background", "background work", "idle")],
)
def test_the_agent_and_background_work_date_from_working(
    party: str, words: str, status: str
) -> None:
    card = _card(wait=Wait(party), status=status, background=party == "background")  # type: ignore[arg-type]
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
        card = _pr_card(queue=QueueEntry(state), wait=Wait("queue"), readiness=_approved())
        assert _owner(card).words == "the merge queue", state
    held = _pr_card(queue=QueueEntry("ready"), readiness=_approved())
    owner = _owner(held, _entry(queue="ready"))
    assert owner.since == Since(_at(-5), False, None)
    for state in ("red at abc: lint", "conflicts: a.py", "gated: ops-pre", "unapproved"):
        card = _pr_card(queue=QueueEntry(state), wait=Wait("queue"), status="absent")
        assert _owner(card).words == "the driver", state
    undelivered = _pr_card(queue=QueueEntry("waiting: not delivered"), delivered=False,
                           status="absent")  # fmt: skip
    assert _owner(undelivered).words == "the driver", "p2-r20: not delivered is not the queue's"
    for refused in (  # p2-r27: an unapproved, a red and an unselected PR are not the queue's
        replace(held, readiness=None), replace(held, driven=False),
        _pr_card({"pass": 1, "fail": 1, "pending": 0}, queue=QueueEntry("in train abc slot 1"),
                 readiness=_approved()),
    ):  # fmt: skip
        assert _owner(refused).party != "queue"
    operators = _pr_card(queue=QueueEntry("ready"), readiness=_verdict("operator", "merge it"))
    assert (_owner(operators).words, _owner(operators).action) == ("you", "merge it")


def test_any_blocked_session_of_the_batch_is_answered_first() -> None:
    """The batch's own behind a live close-out, or its conflict session: each is you, since it
    was blocked (R10), never the work another session does."""
    behind = _card(stage="merged", status="blocked", closeout_status="working")
    assert (_owner(behind).words, _owner(behind).action) == ("you", "answer it in its session")
    entry = _entry(status="blocked")
    fixer = entry.flight.items[0].model_copy(update={"role": "conflict"})
    flight = entry.flight.model_copy(update={"items": (fixer,)})
    entry = entry.model_copy(update={"flight": flight})
    owner = _owner(_card(status="working"), entry)
    assert (owner.words, owner.since.at) == ("you", _at(-40))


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
    cases: dict[str, tuple[Card, act.Entry | None, str, str]] = {
        "done": (_card(stage="cancelled"), None, "no one", "none: it was cancelled"),
        "asked": (_card(wait=Wait("agent")), _entry(status="blocked", wait=True), "you",
         "answer it in its session"),
        "gate": (replace(merged, gates=Gates(LaneVerdict("needs-tester", gate), ("tester",), ())),
                 None, "you · tester", gate),
        "ci, then review": (_pr_card({"pass": 1, "fail": 0, "pending": 3}, lane=reviewer), None,
         "CI, then you · reviewer", "nothing for you to do yet: CI runs, then you review it"),
        "review": (_pr_card(lane=reviewer, readiness=_verdict("operator", "review the PR")), None,
         "you · reviewer", "PR #7 is delivered: approve it"),
        "lane": (_pr_card(lane=LaneVerdict("needs-developer", "the plan is refused: fix it")), None,
         "you · developer", "the plan is refused: fix it"),
        "need": (_card(wait=Wait("you"), own_need="idle, no PR as of now"),
         None, "you", "idle, no PR as of now"),
        "your move": (_pr_card(readiness=_verdict("operator", "merge it by hand")), None, "you",
         "merge it by hand"),
        "after": (_card(wait=Wait("dependency"), after=deps, dispatched=False, hint_kind="waits",
               hint="waits for x (its gate is open), z"), None, "other batches: x, z",
         "waits for x (its gate is open), z"),
        "works": (_card(wait=Wait("agent"), status="working"), None, "the agent",
         "nothing for you to do: the agent works on it"),
        "ci": (_pr_card({"pass": 1, "fail": 0, "pending": 1}, wait=Wait("ci")), None, "CI",
         "nothing for you to do: CI runs"),
        "queue": (_pr_card(queue=QueueEntry("ready"), readiness=_approved()), None,
                  "the merge queue", "nothing for you to do: the merge queue merges it"),
        "unread": (_card(status="unknown", wait=Wait("queue")), None, "not known",
         "not known: its session could not be read"),
        "not driven": (_card(status="absent", driven=False), None, "you",
         "not driven: give it a wave, or drive it by name"),
        "driver": (_card(status="absent", wait=Wait("queue")), None, "the driver",
         "nothing for you to do: the driver acts next"),
    }  # fmt: skip
    assert set(cases) == {row.name for row in PARTIES}
    for name, (card, entry, words, action) in cases.items():
        owner = _owner(card, entry)
        assert (owner.words, owner.action) == (words, action), name
    background = _owner(_card(wait=Wait("background"), status="idle", background=True))
    assert background.action == "nothing for you to do: background work runs"
    for hint in (
        "needs you: merge stopped: red at abc",
        "obsolete: every member closed, retire it with batch cancel",
        "idle, dispatched 9 min ago, no PR",
    ):
        marked = _card(wait=Wait("you"), own_need=hint)
        assert _owner(marked).action == hint, "p2-r18: its hint"
    need = Need("red-pr", "b", "PR #7 is red and no session can take it", None)
    status = _pr_card(hint="needs you, it reads, but is a status", needs=(need,))
    assert _owner(status).action == need.text, "a hint asks by its kind, never by its words"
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
        ("working", "the agent", "nothing for you to do: the agent works on it"),
        ("idle", "the agent", "nothing for you to do: the agent works on it"),
        ("unknown", "not known", "not known: its session could not be read"),
        ("absent", "the driver", "nothing for you to do: the driver acts next"),
    ):  # fmt: skip
        card = _pr_card(lane=reviewer, readiness=session, status=status, wait=Wait("you"),
                        delivered=False)  # fmt: skip
        assert (_owner(card).words, _owner(card).action) == (words, action), status
    driver = _approved()
    card = _pr_card(readiness=driver, status="absent", queue=QueueEntry("ready"))
    assert (_owner(card).words, _owner(card).action) == (
        "the merge queue", "nothing for you to do: the merge queue merges it",
    )  # fmt: skip


def test_the_driver_for_anything_else_since_the_gone_fact() -> None:
    card = _card(status="absent", wait=Wait("queue"))
    owner = _owner(card, _entry(status="absent"))
    assert owner.words == "the driver"
    assert owner.since == Since(_at(-8), False, None)
    assert _owner(card).since == Since()


# --------------------------------------------- the whole table, over generated boards

AXES: dict[str, tuple[str, ...]] = {
    "state": ("dispatched", "dispatched, no wave", "proposed", "not driven", "cancelled",
              "obsolete"),
    "pr": ("none", "draft", "open", "merged", "closed"),
    "cursor": ("none", "not read", "unread", "unread with a cause", "no clone", "at a step",
               "at a gate", "delivered"),
    "checks": ("none", "zero", "pending", "red", "red, run again", "green", "no ci"),
    "approval": ("none", "recorded", "voided", "unread"),
    "queue": ("configured", "not configured", "held", "halted", "held and halted"),
    "entry": ("none", "in a train", "ejected red", "ejected conflict"),
    "session": ("unknown", "working", "idle", "stalled", "background", "done", "blocked",
                "question", "question, now unread", "absent", "blocked behind its close-out"),
    "gate": ("none", "ops-pre", "tester", "ops-post", "uncounted", "malformed"),
    "closeout": ("none", "started", "by hand", "archived", "archive stopped", "archive held",
                 "archive open", "held"),
    "dependency": ("none", "pending", "dead", "satisfied", "gated", "no clone", "not landed",
                   "stopped"),
    "stop": ("no", "yes"),
    "handback": ("none", "red taken", "red taken long ago", "red, no taker", "conflict taken",
                 "conflict fresh", "conflict held", "owed long ago"),
    "move": ("no", "yes"),
    "merge": ("clean", "conflicting"),
    "intake": ("admitted", "refused"),
    "foreign": ("no", "yes"),
    "marker": ("none", "stale"),
    "second": ("no", "yes"),
}  # fmt: skip
"""The inputs of one generated batch `b`, by name: the whole product is too large, so it is
sampled with a fixed seed (`_worlds`)."""

PLAIN = {k: v[0] for k, v in AXES.items()} | {
    "pr": "open", "cursor": "delivered", "checks": "green", "session": "absent",
}  # fmt: skip
"""A delivered, green, unapproved PR whose session is gone."""

_RED_GONE = {"checks": "red", "handback": "red, no taker"}
FINDINGS: dict[str, dict[str, str]] = {
    "p2-r24": {"approval": "recorded", "queue": "held", "entry": "ejected red",
               "session": "working"},
    "p2-r25": {"checks": "pending", "queue": "not configured"},
    "p2-r25 not read": {"checks": "none"},
    "p2-r25 approved": {"checks": "pending", "queue": "not configured", "approval": "recorded",
                        "session": "idle"},
    "p2-r26 not read": {"cursor": "not read"},
    "p2-r26 unread": {"cursor": "unread"},
    "p2-r27 red": {"approval": "recorded", "entry": "ejected red"},
    "p2-r27 conflict": {"approval": "recorded", "entry": "ejected conflict"},
    "p2-r27 cursor": {"cursor": "not read", "pr": "draft", "queue": "configured"},
    "p2-r27 red, nobody takes it": _RED_GONE,
    "p2-r27 the same, idle": {**_RED_GONE, "session": "idle"},
    "p2-r27 spent conflict": {"merge": "conflicting", "handback": "conflict held",
                              "approval": "recorded"},
    "p2-r27 spent conflict, CI runs": {"merge": "conflicting", "handback": "conflict held",
                                       "checks": "pending"},
    "p2-r27 held close-out": {"pr": "merged", "closeout": "held"},
    "p2-r27 intake": {"state": "proposed", "pr": "none", "intake": "refused"},
    "p2-r27 foreign PR": {"pr": "none", "foreign": "yes"},
    "p2-r27 no clone": {"state": "proposed", "pr": "none", "dependency": "no clone"},
    "p2-r27 not landed": {"state": "proposed", "pr": "none", "dependency": "not landed"},
    "p2-r27 no wave": {"state": "dispatched, no wave", "approval": "recorded",
                       "session": "idle"},
    "p2-r27 no wave, merged": {"state": "dispatched, no wave", "pr": "merged"},
    "p2-r27 dependency died": {"pr": "none", "dependency": "dead", "session": "working"},
    "p2-r27 dependency died, merged": {"pr": "merged", "dependency": "dead"},
    "p2-r27 dependency's gate": {"state": "proposed", "pr": "none", "dependency": "gated"},
    "p2-r27 unconfigured": {"approval": "recorded", "queue": "not configured"},
    "p2-r27 red in a train": {"approval": "recorded", "entry": "in a train", "checks": "red",
                              "handback": "red taken"},
    "p2-r27 run again in a train": {"approval": "recorded", "entry": "in a train",
                                    "checks": "red, run again"},
    "p2-r27 label unread": {"approval": "unread"},
    "p2-r27 red, taken": {"checks": "red", "handback": "red taken", "session": "idle"},
    "p2-r27 behind its close-out": {"pr": "merged", "closeout": "started",
                                    "session": "blocked behind its close-out"},
    "p2-r28 merged": {"pr": "merged", "session": "unknown"},
    "p2-r28 ejected": {"approval": "recorded", "entry": "ejected red", "session": "unknown"},
    "p2-r28 run again": {"checks": "red, run again", "session": "unknown"},
    "p2-r28 at a step": {"cursor": "at a step", "queue": "not configured", "session": "unknown"},
    "p2-r28 at a step, idle": {"cursor": "at a step", "queue": "halted", "session": "idle"},
    "p2-r28 handed back": {"approval": "recorded", "entry": "ejected red", "session": "idle",
                           "handback": "red taken"},
    "l-simplicity-r1": {"approval": "recorded", "entry": "ejected red", "session": "idle",
                        "handback": "red taken", "move": "yes"},
    "p2-r28 close-out idle": {"pr": "merged", "closeout": "started", "session": "idle"},
    "p2-r28 close-out unread": {"pr": "merged", "closeout": "started", "session": "unknown"},
    "p2-r29 cursor": {"cursor": "none", "session": "blocked"},
    "p2-r29 clone": {"cursor": "no clone", "session": "blocked"},
    "p2-r29 halted": {"cursor": "at a step", "queue": "halted", "session": "blocked"},
    "p2-r30 handed back": {"approval": "recorded", "queue": "held",
                           "handback": "conflict taken"},
    "p2-r30 dependency stopped": {"approval": "recorded", "queue": "held",
                                  "dependency": "stopped"},
    "p2-r31": {"approval": "recorded", "queue": "held and halted"},
}  # fmt: skip
"""The inputs the reviews found, always among the boards."""

QUIET = {"handback": "none", "merge": "clean", "intake": "admitted", "foreign": "no",
         "marker": "none", "dependency": "none"}  # fmt: skip


TOGETHER = {
    "queue": AXES["queue"], "dependency": ("none", "stopped"),
    "handback": ("none", "conflict taken", "conflict fresh"), "approval": ("none", "recorded"),
    "session": ("absent", "idle", "working"),
}  # fmt: skip
"""The values every sample holds in every combination, on a delivered green PR: a held or halted
queue, a dependency whose merge is stopped, and a handed-back conflict that now merges (p2-r30
and p2-r31 took three of them at once)."""


def _worlds(extra: int = 1500) -> list[dict[str, str]]:
    """The findings' inputs and every combination of `TOGETHER`, then rows until every
    pair of values of two axes met, then *extra* more, mostly of a batch with an open PR, and
    half of those with nothing that makes it a need. The same rows on every run."""
    from itertools import combinations, product
    from random import Random

    rng = Random(2312)

    def row(**fixed: str) -> dict[str, str]:
        return {k: rng.choice(v) for k, v in AXES.items()} | fixed

    rows = [PLAIN | changes for changes in FINDINGS.values()]
    every = product(*TOGETHER.values())
    rows += [PLAIN | dict(zip(TOGETHER, values, strict=True)) for values in every]
    met: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    for a, b in combinations(AXES, 2):
        for x in AXES[a]:
            for y in AXES[b]:
                if ((a, x), (b, y)) not in met:
                    rows.append(made := row(**{a: x, b: y}))
                    met.update(combinations(made.items(), 2))
    for n in range(extra):
        live = {"state": "dispatched", "pr": "open", "dependency": "none"} if n % 3 else {}
        delivered = {"cursor": "delivered"} if n % 2 else {}
        ready = {"approval": "recorded", "gate": "none", "stop": "no"} if n % 5 == 1 else {}
        rows.append(row(**(QUIET if n % 4 < 2 else {}), **delivered) | live | ready)
    return rows


HEAD = "sha-7"
ITEM, CLOSING = f"{REPO}/run/batch-b", f"{REPO}/run/closeout-b"


@dataclass(frozen=True)
class _Made:
    """What the real builders make of one world: the page's card, its sessions' statuses, the
    activity record's entry, Overview's needs for the batch as Overview itself asks for them,
    and the card of the copy, made without any session."""

    world: dict[str, str]
    card: Card
    batch_status: str
    closeout_status: str
    entry: act.Entry | None
    needs: tuple[Need, ...]
    copied: Card
    flow: Any
    copy_flow: Any


def _cursor(kind: str) -> dict[str, Any]:
    at = {"run": "r7", "step": "implement-phase", "kind": "none", "unit": None, "pre_ops": False,
          "queue_evidence": False}  # fmt: skip
    return {
        "none": {"cursor_read": "read"},
        "not read": {},
        "unread": {"cursor_read": "unread"},
        "unread with a cause": {"cursor_read": "unread", "cursor_detail": "no access"},
        "no clone": {"cursor_read": "no-clone"},
        "at a step": {"cursor": at, "cursor_read": "read"},
        "at a gate": {"cursor": {**at, "kind": "gate"}, "cursor_read": "read"},
        "delivered": DELIVERED,
    }[kind]


CHECKS: dict[str, dict[str, int] | None] = {
    "none": None, "zero": {"pass": 0, "fail": 0, "pending": 0},
    "pending": {"pass": 1, "fail": 0, "pending": 2}, "red": {"pass": 1, "fail": 1, "pending": 0},
    "red, run again": {"pass": 1, "fail": 1, "pending": 0},
    "green": GREEN, "no ci": {"pass": 0, "fail": 0, "pending": 0},
}  # fmt: skip
GATE_LABELS: dict[str, list[str]] = {
    "none": [], "ops-pre": ["gate:ops-pre"], "tester": ["gate:tester"],
    "ops-post": ["gate:ops-post@prod"], "uncounted": ["gate:tester", "gate:tester-passed"],
    "malformed": ["gate:tester@"],
}  # fmt: skip
HANDBACKS: dict[str, dict[str, Any]] = {
    "red taken": {"kind": "red_handback", "at": -4, "delivered": "session"},
    "red taken long ago": {"kind": "red_handback", "at": -45, "delivered": "session"},
    "red, no taker": {"kind": "red_handback", "at": -4, "delivered": "none"},
    "conflict taken": {"kind": "conflict", "at": -4, "delivered": "session"},
    "conflict fresh": {"kind": "conflict", "at": -4, "delivered": "fresh"},
    "conflict held": {"kind": "conflict", "at": -4, "delivered": "held"},
    "owed long ago": {"kind": "handback_owed", "at": -45, "pr": 7, "reason": "red"},
}  # fmt: skip


def _iso(minutes: float) -> str:
    return _at(minutes).isoformat()


def _events(w: dict[str, str], closing: str) -> list[dict[str, Any]]:
    """The recorded events of `b`, in the order of their times."""
    if w["state"] not in STARTED:
        return []
    old = w["session"] == "stalled"
    events = [{**dispatch("b"), "at": _iso(-600 if old else -58)}]
    if w["pr"] != "none" and w["approval"] in ("recorded", "voided"):
        void = {"voided_at": HEAD} if w["approval"] == "voided" else {}
        at = _iso(-590 if old else -50)
        events.append({"kind": "approval", "at": at, "pr": 7, "head": HEAD, **void})
    if w["pr"] != "none" and (back := HANDBACKS.get(w["handback"])) is not None:
        named = {"paths": ["x.py"]} if back["kind"] == "conflict" else {"pr": 7, "checks": ["t"]}
        events.append({**back, **named, "head": HEAD, "at": _iso(back["at"])})
    if closing == "held":
        events.append({"kind": "closeout_hold", "at": _iso(-9), "item": "feat/batch-b",
                       "reason": "Test Plan step 1 has no outcome"})  # fmt: skip
    elif closing != "none":
        events.append({
            "kind": "closeout", "at": _iso(-500 if old else -15), "handle": "c",
            "runner": "hand" if closing in ("by hand", "archived") else "fake",
            **({"archived": 8} if closing == "archived" else {}),
        })  # fmt: skip
        if closing == "archive held":
            events.append({"kind": "archive_conflict", "at": _iso(-10), "pr": 8, "head": "sha-8",
                           "delivered": "held"})  # fmt: skip
    if w["move"] == "yes":  # onto another runner: the dispatch goes on (`continues_move`)
        named = {"handle": "h", "branch": "feat/batch-b", "at": _iso(-3.5)}
        events.append({
            **named, "kind": "replacement", "attempt": "a1", "result": "success",
            "reason": "the runner is retired", "old": {"runner": "fake"},
            "new": {"runner": "fake-2"}, "pane": "h", "name": "b", "target_pane": "h2",
        })  # fmt: skip
        events.append({**named, "kind": "dispatch", "runner": "fake-2", "handle": "h2"})
    if w["state"] == "cancelled":
        events.append({"kind": "cancel", "at": _iso(-3), "reason": "superseded"})
    return sorted(events, key=lambda e: datetime.fromisoformat(e["at"]))


def _queue(w: dict[str, str], scope: str) -> dict[str, Any]:
    """The queue's record: what it built, ejected and halted on."""
    main, ref = "m" * 40, {"batch": "b"}
    events: list[dict[str, Any]] = [{"kind": "queue_open", "at": _iso(-900)}]
    if w["entry"] != "none" and w["state"] in STARTED and w["pr"] != "none":
        events.append({"kind": "queue_built", "at": _iso(-12), "slot": 1, "sha": "c" * 40,
                       "entry": ref, "head": HEAD, "patch_id": "p", "base": main,
                       "parent": main})  # fmt: skip
        if w["entry"] != "in a train":
            reason = w["entry"].removeprefix("ejected ")
            events.append({"kind": "queue_eject", "at": _iso(-11), "entry": ref,
                           "reason": reason, "head": HEAD})  # fmt: skip
    if w["queue"].endswith("halted"):
        events.append({"kind": "queue_halt", "at": _iso(-9), "state": "held",
                       "detail": "the remote refused the push", "land": "push"})  # fmt: skip
    return {"repo": REPO, "scope": scope, "base": main, "events": events}


STARTED = ("dispatched", "dispatched, no wave", "cancelled")
STATUS = {"stalled": "idle", "background": "idle", "question": "blocked",
          "question, now unread": "unknown", "blocked behind its close-out": "working"}  # fmt: skip


def _reads_of(w: dict[str, str]) -> Any:
    """The driver's live answers: a held repo, a cancelled-only red PR, a landing's proof."""
    from fr.triage.batch_drive_types import RerunVerdict
    from fr.triage.board_reads import BoardReads
    from fr.triage.prerequisites import AGAIN, Hold, StartProof

    hold = {
        "no clone": Hold("fetch-failed", "dep", "its landing", "no clone",
                         "start the driver with `--checkout o/r=<path>`", yours=True),
        "not landed": Hold("not-landed", "dep", "its landing", "main lacks it", AGAIN),
    }.get(w["dependency"])  # fmt: skip
    return BoardReads(
        holds={REPO: "git.push: ask"} if w["queue"].startswith("held") else {},
        reruns={"b": RerunVerdict("rerun", (1,))} if w["checks"] == "red, run again" else {},
        proofs={"b": StartProof("b", "feat/batch-b", True, hold=hold)},
    )


def _make(w: dict[str, str]) -> _Made:
    """Facts, judgements, sessions, the queue's record and the driver's reads of *w*, through
    `needs_you`, `build_board`, `offline_flights`, `activity.observe` and `build_flow`."""
    from fr.triage.merge_stops import MergeStop, archive_stop_key
    from fr.triage.scope_config import scope_id
    from fr.triage.session_watch import offline_flights

    landed = w["pr"] == "merged" and w["state"] in STARTED
    labelled = w["approval"] in ("recorded", "unread")
    mine = pr_(
        7, "feat/batch-b", head_oid=HEAD, checks=CHECKS[w["checks"]],
        labels=[*GATE_LABELS[w["gate"]], *(["approved-fr"] * labelled)],
        state={"merged": "MERGED", "closed": "CLOSED"}.get(w["pr"], "OPEN"),
        created_at=_iso(-55), is_draft=w["pr"] == "draft", **_cursor(w["cursor"]),
        **({"merged_at": _iso(-52)} if landed else {}),
        **({} if w["gate"] == "uncounted" else {"passes_counted": []}),
        **({"mergeable": "CONFLICTING", "merge_state": "DIRTY"} if w["merge"] != "clean" else {}),
    )  # fmt: skip
    archive = pr_(8, "chore/closeout-feat-batch-b", head_oid="sha-8")
    foreign = pr_(10, "feat/batch-b", author="mallory", cross_repo=True, created_at=_iso(-55))
    ahead = pr_(11, "feat/batch-other", labels=["approved-fr"], created_at=_iso(-55), **DELIVERED)
    gated = ["gate:ops-post"] if w["dependency"] == "gated" else []
    met = w["dependency"] in ("satisfied", "gated", "no clone", "not landed")
    dep_pr = pr_(9, "feat/batch-dep", state="MERGED", merged_at=_iso(-900), labels=gated,
                 passes_counted=[])  # fmt: skip
    dep_open = pr_(9, "feat/batch-dep", created_at=_iso(-55), **DELIVERED)
    dep_prs = [dep_pr] if met else [dep_open] if w["dependency"] == "stopped" else []
    dep = [] if w["dependency"] == "none" else [dispatch("dep")]
    if w["dependency"] == "dead":
        dep.append({"kind": "cancel", "at": _iso(-400), "reason": "x"})
    config: dict[str, Any] = {}
    if w["queue"] != "not configured":
        config["queue"] = {"ci": "push"}
    if w["approval"] == "unread":
        config["approvers"] = ["operator"]
    closing = w["closeout"] if landed else "none"
    mark = {"labels": ["fr:in-progress"], "dispatch_marker_at": _iso(-60 * 24 * 30)}
    prs = [*([] if w["pr"] == "none" else [mine]), *([foreign] if w["foreign"] == "yes" else [])]
    f = facts(
        [
            issue(1, state="closed" if landed or w["state"] == "obsolete" else "open", prs=prs,
                  **(mark if w["marker"] == "stale" else {}),
                  **({"author_association": "NONE", "author": "sam"} if w["intake"] == "refused"
                     else {})),
            issue(2, state="closed" if met else "open", prs=dep_prs),
            issue(3, prs=[ahead] if w["second"] == "yes" else []),
        ],
        schema=29, prs=[archive] if closing.startswith("archive ") else [],
        config={REPO: config}, collected_at=NOW.isoformat(),
    )  # fmt: skip
    other = [dispatch("other")] if w["second"] == "yes" else []
    if other:
        other.append({"kind": "approval", "at": _iso(-30), "pr": 11, "head": "sha-11"})
    unwaved = w["state"] in ("not driven", "dispatched, no wave")
    batches = [
        batch("b", [1], wave=None if unwaved else 3, events=_events(w, closing),
              after=[] if w["dependency"] == "none" else ["dep"]),
        batch("dep", [2], wave=3, events=dep),
        batch("other", [3], wave=3, events=other),
    ]  # fmt: skip
    jd = judgements({f"widgets#{n}": j() for n in (1, 2, 3)}, batches, schema=21,
                    queues=[_queue(w, scope_id(f.scope))])  # fmt: skip
    behind = w["session"] == "blocked behind its close-out"
    closes = closing not in ("none", "by hand", "archived", "held")
    item = CLOSING if closes else ITEM
    seen = {ITEM: act.Seen(status="blocked" if behind else "done", changed_at=_at(-15))}
    status = STATUS.get(w["session"], w["session"])
    if status == "unknown":
        seen.pop(item, None)
    elif closes or not behind:
        asked = w["session"].startswith("question")
        seen[item] = act.Seen(
            status=status,  # type: ignore[arg-type]
            reason="question" if asked else None, changed_at=_at(-8), handle="t1",
            background=w["session"] == "background",
        )  # fmt: skip
    statuses = {k: s.status for k, s in seen.items()}
    shared: dict[str, Any] = {
        "ci_none": (REPO,) if w["checks"] == "no ci" else (), "reads": _reads_of(w),
    }  # fmt: skip
    published, _ = offline_flights(f, jd, prefix="p", now=NOW, as_of=NOW, **shared)
    record = act.Record()
    if w["session"] == "question, now unread":
        before = act.Seen(status="blocked", reason="question", changed_at=_at(-50), handle="t1")
        record, _ = act.observe(record, published, {**seen, item: before}, _at(-40))
    record, _ = act.observe(record, published, seen, NOW)
    stops: dict[str, MergeStop] = {}
    if w["stop"] == "yes":
        stops["b"] = MergeStop(HEAD, "the merge was refused", _iso(-3))
    if w["dependency"] == "stopped":
        stops["dep"] = MergeStop("sha-9", "the merge was refused", _iso(-3))
    if closing == "archive stopped":
        stops[archive_stop_key("b")] = MergeStop("sha-8", "the merge was refused", _iso(-3))
    shared |= {"stops": stops, "now": NOW}
    asked_here = {"b": str(statuses[ITEM])} if ITEM in statuses else {}
    listed = needs_you(f, jd, waits=act.wait_rows(record, NOW), sessions=asked_here, **shared)
    page_needs = needs_you(f, jd, sessions=asked_here, **shared)
    copy_needs = needs_you(f, jd, **shared)
    background = {k for k, s in seen.items() if s.background}
    board = build_board(f, jd, statuses, background=background, needs=page_needs, **shared)
    copied = build_board(f, jd, needs=copy_needs, **shared)
    return _Made(
        w, board.card("b"), str(statuses.get(ITEM, "unknown")),
        str(statuses.get(CLOSING, "unknown")) if closes else "none",
        record.batches.get("b"), needs_by_batch(listed, jd.batches, f).get("b", ()),
        copied.card("b"), build_flow(board, record, None, NOW),
        build_flow(copied, None, None, NOW, published=True),
    )  # fmt: skip


def _move_of(w: dict[str, str], card: Card) -> Mover:
    """Whose move the open PR of *w* is, by the readiness spec's verdicts (2026-11-24 R5, R6,
    R12; triage-board-fixes R3), from the inputs."""
    state = card.queue.state if card.queue is not None else ""
    ejected = state.startswith(("red", "conflicts"))
    if w["queue"] == "held and halted" and w["cursor"] == "delivered":
        ready = w["checks"] in ("green", "no ci") and w["approval"] == "recorded"
        ready = ready and w["gate"] != "ops-pre" and w["merge"] == "clean"
        driven = w["state"] != "dispatched, no wave"
        return "session" if ready and driven and ejected else "operator"
    if w["cursor"] == "none" or w["queue"] in ("not configured", "halted", "held and halted"):
        return "operator"
    if w["cursor"] in ("at a step", "at a gate"):
        return "session"
    if w["cursor"] != "delivered":
        return "operator" if w["cursor"] in ("unread with a cause", "no clone") else "driver"
    if w["checks"] == "red":
        return "session"
    if w["checks"] not in ("green", "no ci"):
        return "driver"  # checks that run, or that the driver runs again
    if w["gate"] == "ops-pre":
        return "operator"
    if w["merge"] == "conflicting":
        return "session"
    if w["approval"] in ("none", "voided"):
        return "operator"
    if w["queue"] == "held" and w["approval"] == "recorded":
        if ejected:
            return "session"
        return "operator" if state == "waiting: git.push: ask" else "driver"
    return "driver"


Said = tuple[str, str, str]
NOTHING = "nothing for you to do"


def _review_of_red(w: dict[str, str], need: Need) -> bool:
    """Overview asks to approve a red PR whose session took its hand-back: a defect there, and
    no need of a batch."""
    return need.kind == "needs-reviewer" and w["checks"].startswith("red") and w["stop"] == "no"


def _own_reason(m: _Made, front: str) -> str:
    """What the board needs you for that Overview does not list, from the inputs: the words its
    next action starts with, "" for none."""
    w = m.world
    started, landed = w["state"] in STARTED, w["pr"] == "merged"
    if not started:
        if w["state"] == "obsolete":
            return "obsolete: every member closed, retire it with batch cancel"
        unheld = w["dependency"] == "no clone" and w["state"] == "proposed"
        return "held: prerequisite dep is not proven (fetch-failed)" if unheld else ""
    if landed and w["closeout"] in ("archive stopped", "archive held"):
        return "needs you: "
    owes = w["pr"] == "none" or (landed and w["closeout"] == "started")
    if w["session"] == "stalled" and front == "idle" and owes:
        return "idle, "
    queue = m.card.queue
    held = queue is not None and queue.state == "waiting: git.push: ask"
    return "needs you: queue held: git.push: ask" if held else ""


def _expected(m: _Made, *, copy: bool = False) -> Said:
    """The row, the party and the next action of `m` by the table, read from the inputs,
    Overview's needs, the PR's verdict, the board's lane, gates and queue state, and the
    record's waits; never from the card's hint. The *copy* knows no session and no record. A
    next action that ends in `…` is its start."""
    w, card = m.world, m.copied if copy else m.card
    dispatched = w["state"] in STARTED
    batch_status = "unknown" if copy else m.batch_status
    closeout_status = "none" if copy else m.closeout_status
    closes = closeout_status not in ("none", "unknown", "absent")
    front = (closeout_status if closes else batch_status) if dispatched else "none"
    is_open = dispatched and w["pr"] in ("open", "draft")
    merged = dispatched and w["pr"] == "merged"
    done = is_open and w["cursor"] == "delivered"
    pending = is_open and w["checks"] in ("pending", "zero")
    green = w["checks"] in ("green", "no ci")
    red = is_open and w["checks"].startswith("red")
    ended = w["state"] == "cancelled" or (dispatched and w["pr"] == "closed")
    gated = merged and w["gate"] in ("tester", "ops-post", "uncounted", "malformed")
    if (ended or (merged and w["closeout"] == "archived")) and not gated:
        return "done", "no one", "none: it was cancelled" if ended else "none: it is finished"
    waits = m.entry is not None and not copy and bool(act.open_waits(m.entry))
    if waits or (dispatched and "blocked" in (batch_status, closeout_status)):
        return "asked", "you", "answer it in its session"
    if gated:
        assert card.gates is not None
        who = "devops" if w["gate"] == "ops-post" else "tester"
        return "gate", f"you · {who}", card.gates.lane.reason
    needs = [n for n in m.needs if n.kind not in ("needs-reviewer", "operator-wait")]
    lane = card.lane
    if lane is not None and lane.lane == "needs-reviewer":
        if done and w["stop"] == "no" and not needs and (pending or w["checks"] == "none"):
            return ("ci, then review", "CI, then you · reviewer",
                    f"{NOTHING} yet: CI runs, then you review it")  # fmt: skip
        if w["stop"] == "yes" or (done and green):
            return "review", "you · reviewer", lane.reason
    elif lane is not None:
        return "lane", f"you · {lane.lane.removeprefix('needs-')}", lane.reason
    own = _own_reason(m, "unknown" if copy else front)
    if own or needs:
        return "need", "you", f"{own}…" if own else needs[0].text
    if not dispatched and w["dependency"] in ("pending", "gated", "stopped"):
        stopped = w["dependency"] == "stopped"
        waits_for = "waits on dep (merge stopped)" if stopped else "waits for dep …"
        return "after", "other batches: dep", waits_for
    closing = merged and w["closeout"] == "started"
    move = _move_of(w, card) if is_open else None
    ejected = card.queue is not None and card.queue.ejected
    taken = w["handback"] in ("red taken", "red taken long ago", "conflict taken",
                              "conflict fresh")  # fmt: skip
    turn = dispatched and not merged and (
        w["pr"] == "none" or w["cursor"] in ("at a step", "at a gate") or move == "session"
        or (ejected and taken)
    )  # fmt: skip
    theirs = ("unknown" if copy else closeout_status) if closing else batch_status
    if front == "working":
        return "works", "the agent", f"{NOTHING}: the agent works on it"
    if front in ("idle", "done") and w["session"] == "background" and not copy and (
        closes or m.closeout_status == "none"
    ):  # fmt: skip
        return "works", "background work", f"{NOTHING}: background work runs"
    if (turn or closing) and theirs in ("idle", "done"):
        return "works", "the agent", f"{NOTHING}: the agent works on it"
    if move == "operator" and not (done and pending):
        assert card.readiness is not None
        approved = card.readiness.approved and w["merge"] == "clean"
        status = w["handback"].startswith("conflict") or w["dependency"] == "stopped"
        approved = approved and not status  # its hint says that instead
        if done and green and approved and w["queue"] == "not configured":
            return "your move", "you", "queue held: add `queue: {ci: push}` to .fr/triage.yaml"
        return "your move", "you", card.readiness.facts.next_action
    if pending:
        return "ci", "CI", f"{NOTHING}: CI runs"
    unwaved = w["state"] in ("not driven", "dispatched, no wave")
    state = card.queue.state if card.queue is not None else ""
    held = state.startswith(("ready", "in train", "waiting")) and not ejected
    if done and held and not red and w["approval"] == "recorded" and not unwaved:
        return "queue", "the merge queue", f"{NOTHING}: the merge queue merges it"
    if (turn or closing) and theirs == "unknown":
        return "unread", "not known", "not known: its session could not be read"
    if unwaved:
        return "not driven", "you", "not driven: give it a wave, or drive it by name"
    return "driver", "the driver", f"{NOTHING}: the driver acts next"


COPIED = ("done", "gate", "ci, then review", "review", "lane", "after", "ci", "queue")
"""The rows whose party the copy names."""


def _copy_expected(m: _Made) -> str:
    """The party the copy names: that of the rows it holds, else `not shown` (R20)."""
    row, words, _ = _expected(m, copy=True)
    delivered_only = row in ("review", "ci") and m.world["cursor"] != "delivered"
    return "not shown" if row not in COPIED or delivered_only else words


def _same(said: str, want: str) -> bool:
    """*said* is *want*, or starts with it up to its `…`."""
    return said.startswith(want.rstrip("…")) if want.endswith("…") else said == want


def _broken(m: _Made) -> list[str]:
    """What is wrong with the page's and the copy's answers for *m*: the table, then what
    must hold whatever the table says."""
    w, out = m.world, []
    owner = _owner(m.card, m.entry)
    copied = row_of(m.copied, None, None, NOW, published=True).owner
    row, words, action = _expected(m)
    listed = [n for n in m.needs if not _review_of_red(w, n)]
    given = ("needs you: ", "blocked: ", "queue held: ")
    worded = owner.action.startswith(given) or owner.action in [n.text for n in listed]
    right = _same(owner.action, action) or (row == "need" and bool(listed) and worded)
    if owner.words != words or not right:
        out.append(f"row {row!r}: {(owner.words, owner.action)} is not {(words, action)}")
    if copied.words != _copy_expected(m):
        out.append(f"copy: {copied.words} is not {_copy_expected(m)}")
    if not owner.action:
        out.append("an empty next action")
    live = w["cursor"] == "delivered" and not w["checks"].startswith("red")
    asks = "approve it" in owner.action or "label it" in owner.action
    if asks and w["pr"] in ("open", "draft") and not live:
        out.append("asks to approve a red or undelivered PR")
    undone = owner.action.startswith(NOTHING)
    told = owner.party in ("no-one", "not-known", "batches")
    if not told and undone == owner.yours:
        out.append("nothing to do beside you, or an ask beside another party")
    if owner.yours and owner.action.startswith("none"):
        out.append("none beside you")
    if row != "done" and listed and not owner.yours and owner.party != "ci-then-you":
        out.append(f"Overview lists {listed[0].kind}, the row says {owner.words}")
    if "unknown" not in (m.batch_status, m.closeout_status) and owner.party == "not-known":
        out.append("a session that was read is called unread")
    unmergeable = w["entry"].startswith("ejected") and w["approval"] == "recorded"
    unmergeable |= w["cursor"] != "delivered" or w["checks"].startswith("red")
    unmergeable |= w["approval"] != "recorded" or w["state"] == "dispatched, no wave"
    if "queue" in (owner.party, copied.party) and unmergeable:
        out.append("the merge queue for a PR it does not merge")
    for card in (m.card, m.copied):
        r = card.readiness
        if r is not None and w["pr"] in ("open", "draft"):
            if r.mover != _move_of(w, card):
                out.append(f"{r.kind}: the mover is {r.mover}, not {_move_of(w, card)}")
            if not r.facts.whose_move.startswith(f"the {r.mover}"):
                out.append(f"{r.kind}: {r.mover} moves, worded {r.facts.whose_move}")
            if r.mover == "operator" and r.facts.next_action.startswith("none"):
                out.append(f"{r.kind}: the operator moves, and the next action is none")
            if r.kind == "not-queued" and "merges it" in r.facts.next_action:
                out.append("not-queued: the next action says the queue merges it")
    overruled = row in ("asked", "works") or (row == "need" and w["session"] == "stalled")
    if copied.words not in ("not shown", owner.words) and not overruled:
        out.append(f"the copy names {copied.words} beside the page's {owner.words}")
    for flow in (m.flow, m.copy_flow):
        rows = {r.card.batch.id: r.owner for wave in flow.waves for r in wave.rows}
        want = copied if flow is m.copy_flow else owner
        if "b" in rows and rows["b"].words != want.words:
            out.append("the row says another party than the record")
    return out


def test_the_party_table_holds_over_every_pair_of_inputs_the_real_builders_take() -> None:
    """p2-r24 to p2-r31: boards of the real builders over `AXES`, every pair of values met,
    each against the table as `_expected` reads it from the inputs, and against what must hold
    whatever the table says: a next action always; every batch Overview lists under Needs you
    now waits for you, or for CI and then you; no approval asked of a red or undelivered PR; no
    ask beside another party, and no `none` beside you or a verdict that is the operator's
    move; no session called unread that was read; the merge queue never
    for a PR it does not merge; the verdict's mover and its words one answer; and the copy
    naming another party than the page only where a session overrules it."""
    met: set[str] = set()
    wrong: dict[str, dict[str, str]] = {}
    for w in _worlds():
        made = _make(w)
        met.add(_expected(made)[0])
        for said in _broken(made):
            wrong.setdefault(said, {k: v for k, v in w.items() if PLAIN[k] != v})
    assert not wrong, "\n".join(f"{said}: {w}" for said, w in wrong.items())
    assert met == {row.name for row in PARTIES}, "every row of the table is met"


def test_a_stopped_archive_merge_is_told_by_the_copy_without_its_reason() -> None:
    """l-simplicity-r3: the board gives a merge stop its own kind, and the copy's allow-list reads
    that kind; the page asks for it in the hint's own words."""
    made = _make(PLAIN | {"pr": "merged", "closeout": "archive stopped"})
    assert made.copied.hint_kind == "stop" and "refused" in made.copied.hint
    assert copy_hint(made.copied) == "needs you: merge stopped"
    assert _owner(made.card).action == made.card.hint


def test_a_held_repos_next_action_names_every_hold_and_what_lifts_it() -> None:
    """p2-r30, p2-r31: the hold words the next action whatever hint the card has, and with the
    queue halted too the halt and the retry that lifts it are named beside it."""
    held = PLAIN | {"approval": "recorded", "queue": "held"}
    for also in ({"handback": "conflict taken"}, {"dependency": "stopped"}):
        card = _make(held | also).card
        assert "queue held" not in card.hint, also
        assert _owner(card).action == "needs you: queue held: git.push: ask", also
    both = _owner(_make(held | {"queue": "held and halted"}).card)
    assert (both.words, both.action) == (
        "you",
        "queue held: git.push: ask; held: the remote refused the push; once you fix the cause, "
        "run `fr triage queue retry example-org/widgets --repo example-org/widgets --yes`",
    )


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


def test_a_wave_in_flight_comes_before_a_higher_one_with_only_gates_left() -> None:
    """R5: in flight first, whatever the numbers."""
    board, _ = _world()
    numbers = {"live": 3, "done": 3, "gated": 7, "old": 7, "next": 5}
    columns = tuple(
        replace(c, cards=tuple(replace(k, wave=numbers.get(k.batch.id)) for k in c.cards))
        for c in board.columns
    )
    flow = build_flow(replace(board, columns=columns), None, None, NOW)
    assert [(w.wave, w.open) for w in flow.waves] == [
        (3, True), (7, False), (5, False), (None, False),
    ]  # fmt: skip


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
                        queue=None, no_ci=False, merge_stop=False, needs=(),
                        driven=True, background=False, closing=False, handed_back=False,
                        own_need="", hint_kind="status")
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
    assert entry.base == main, "the base it was built on, never the combination (R9)"
    assert entry.built_at == datetime(2026, 10, 2, 10, 0, tzinfo=UTC)
    # Ejected red at an older head, then pushed again: the queue holds the new head (R8, R10).
    record["events"] = [
        record["events"][0], built,  # type: ignore[index]
        {"kind": "queue_eject", "at": "2026-10-02T10:30:00Z", "entry": {"batch": "b"},
         "reason": "red", "head": "an-older-head"},
    ]  # fmt: skip
    approval = {"kind": "approval", "at": "2026-10-02T11:00:00Z", "pr": 7, "head": "sha-7"}
    jd = judgements({"widgets#1": j()},
                    [batch("b", [1], wave=3, events=[dispatch("b"), approval])],
                    queues=[record], schema=21)  # fmt: skip
    card = build_board(f, jd, {}).card("b")
    assert card.queue is not None and not card.queue.ejected
    assert stage_of(card, None).marks[4] == "current" and _owner(card).words == "the merge queue"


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
    assert _owner(_card(wait=Wait("agent"), status="working"), entry).since.at == _at(-40)


NONE_REPORTED = {"pass": 0, "fail": 0, "pending": 0}


@pytest.mark.parametrize("queue", [True, False], ids=["a queue", "no queue"])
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
    no_ci: bool, checks: dict[str, int], stage: str, words: str, yours: int, queue: bool
) -> None:
    """p1-r15: a delivered PR in a repo with no CI owes none, whatever its counts, so it is at
    Approval and waits for you; elsewhere checks not reported yet are pending, with or without
    a merge queue in the repo (p2-r25). A red PR is its session's to fix, and that session was
    not read (p2-r17); with no queue its verdict asks the operator first."""
    if not queue and words == "not known":
        words, yours = "you", 1
    config = {"example-org/widgets": {"queue": {"ci": "push"}}} if queue else {}
    f = facts([issue(1, prs=[pr_(7, "feat/batch-b", checks=checks, **DELIVERED)])], config=config)
    jd = judgements({"widgets#1": j()}, [batch("b", [1], wave=3, events=[dispatch("b")])])
    board = build_board(f, jd, {}, ci_none=("example-org/widgets",) if no_ci else ())
    (wave,) = build_flow(board, None, None, NOW).waves
    (row,) = wave.rows
    assert (row.stage.name, row.owner.words, wave.yours) == (stage, words, yours)
