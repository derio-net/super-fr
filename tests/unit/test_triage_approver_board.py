"""Every page counts the approval the driver counts, in a repo with an `approvers:` list
(spec 2026-12/batch-only-operator-approves R6): a recorded approval, a first label and an
operator entry, read or not read."""

from __future__ import annotations

from typing import Any

import pytest
from fr.gh import GhError
from fr.ghclient import HeadChange
from fr.triage.approval import Approved, First, Unlabelled, is_approved, undecided
from fr.triage.board_reads import BoardReads
from fr.triage.kanban import _default_plan
from fr.triage.lanes import lane_of
from fr.triage.model import Facts, Judgements, TriageConfig
from fr.triage.scope_config import scope_id
from fr.triage.wave_queue import state_kind

from tests.unit.test_triage_board_reads import (
    _APPROVAL,
    REPO,
    Forge,
    _card,
    _needs,
    _pr_notes,
    _read,
    _world,
)
from tests.unit.triage_board_fixtures import pr

LABEL = "approved-fr"
KEY = "operator#7"


PRE = "preapproved-fr"


class PreapprovedForge(Forge):
    """`approved-fr` added by *adder*, `preapproved-fr` by the approver."""

    def label_events(self, repo: str, number: int) -> list[dict[str, str]]:
        (event,) = super().label_events(repo, number)
        return [event, {**event, "label": PRE, "actor": "alice"}]


def _listed(f: Facts, approvers: list[str] | None = ["alice"]) -> Facts:  # noqa: B006
    config = {REPO: TriageConfig.model_validate({"queue": {"ci": "push"}, "approvers": approvers})}
    return f.model_copy(update={"config": config})


def _batch(*events: dict[str, Any], **kw: Any) -> tuple[Facts, Judgements]:
    f, jd = _world(labels=[LABEL], events=list(events), **kw)
    return _listed(f), jd


def _entry(*, recorded: bool = False, approvers: list[str] | None = ["alice"],  # noqa: B006
           **kw: Any) -> tuple[Facts, Judgements]:  # fmt: skip
    """PR #7, which the operator added to the queue, beside a merged batch."""
    f, jd = _world(state="MERGED")
    the_pr = pr(7, "fix/x", **{"labels": [LABEL], "checks": {"pass": 1, "fail": 0, "pending": 0},
                               "author": "operator", "cross_repo": False, **kw})  # fmt: skip
    f = Facts.model_validate({**f.model_dump(mode="json", by_alias=True),
                              "prs": [*f.model_dump(mode="json")["prs"], the_pr]})  # fmt: skip
    raw = jd.model_dump(mode="json", by_alias=True) | {"schema": 17}
    sid = scope_id(f.scope)
    raw["queue_requests"] = [{"kind": "queue_add", "at": "2026-10-01T12:00:00Z", "repo": REPO,
                              "scope": sid, "pr": 7, "by": "operator"}]  # fmt: skip
    if recorded:
        raw["queues"] = [{"repo": REPO, "scope": sid, "base": "m" * 40, "events": [
            {"kind": "queue_open", "at": "2026-10-01T12:00:00Z"},
            {"kind": "approval", "at": "2026-10-01T12:30:00Z", "head": "sha-7",
             "entry": {"pr": 7, "kind": "operator"}}]}]  # fmt: skip
    return _listed(f, approvers), Judgements.model_validate(raw)


def _state(f: Facts, jd: Judgements, reads: BoardReads | None) -> str:
    _, plan = _default_plan(f, jd, reads=reads)
    (queue,) = plan.queues
    assert queue.view is not None
    return dict(queue.view.entries)[KEY]


def _drivers_to_read(f: Facts, jd: Judgements, reads: BoardReads | None) -> str:
    """What PR #20's card says of an approval nobody read: it counts nowhere, the driver reads
    it again, and nothing is asked of the operator."""
    card = _card(f, jd, reads)
    assert card.readiness.kind == "approval-unread" and not card.readiness.approved
    assert card.readiness.facts.whose_move == "the driver"
    assert card.column == "pr-open" and card.wait.party == "queue" and card.hint == ""
    assert "x" not in _default_plan(f, jd, reads=reads)[1].ready
    assert _needs(f, jd, reads) == []
    verdict: str = card.readiness.verdict
    assert "whether its approved-fr label counts was not read" in verdict
    assert "does not count" not in verdict and "not counted" not in verdict
    return verdict


@pytest.mark.parametrize("events", [(), (_APPROVAL,)], ids=["first", "recorded"])
def test_a_label_by_an_unlisted_login_counts_on_no_surface(events: tuple[Any, ...]) -> None:
    f, jd = _batch(*events)
    reads, _, _ = _read(f, jd, Forge(adder="sam"))
    verdict = reads.approvals["x"]
    assert isinstance(verdict, Unlabelled) and "sam" in verdict.why and "approvers" in verdict.why
    assert _pr_notes(reads) == []  # it was read: the card says it
    card = _card(f, jd, reads)
    assert card.readiness.kind == "ready-for-approval" and not card.readiness.approved
    assert card.column == "needs-reviewer" and "sam" in card.hint
    (need,) = _needs(f, jd, reads)
    assert need.kind == "approve-pr" and "sam" in need.text
    assert "x" not in _default_plan(f, jd, reads=reads)[1].ready


@pytest.mark.parametrize("events", [(), (_APPROVAL,)], ids=["first", "recorded"])
def test_a_listed_logins_label_counts_on_the_board(events: tuple[Any, ...]) -> None:
    f, jd = _batch(*events)
    reads, _, _ = _read(f, jd, Forge(adder="Alice"))
    assert reads.approvals == {"x": Approved("sha-20") if events else First("sha-20")}
    assert _card(f, jd, reads).readiness.kind == "merges-next"


@pytest.mark.parametrize("events", [(), (_APPROVAL,)], ids=["first", "recorded"])
@pytest.mark.parametrize("reads", [None, BoardReads()], ids=["no-read", "no-answer"])
def test_a_page_that_read_no_adder_counts_no_label_and_says_so(
    reads: BoardReads | None, events: tuple[Any, ...]
) -> None:
    f, jd = _batch(*events)
    assert "who added it was not read here" in _drivers_to_read(f, jd, reads)
    assert lane_of(jd.batches[0], f) is None  # judged from the facts alone


@pytest.mark.parametrize("events", [(), (_APPROVAL,)], ids=["first", "recorded"])
@pytest.mark.parametrize(
    "broken",
    [{"events_error": GhError("HTTP 500: x")}, {"perm_error": GhError("HTTP 500: x")},
     {"changes": GhError("HTTP 500: x")}],
    ids=["events", "permission", "pushes"],
)  # fmt: skip
def test_a_label_whose_read_failed_is_the_drivers_to_read_again(
    broken: dict[str, Any], events: tuple[Any, ...]
) -> None:
    f, jd = _batch(*events)
    reads, _, _ = _read(f, jd, Forge(**broken))
    assert "HTTP 500: x" in _drivers_to_read(f, jd, reads)
    f, jd = _entry(recorded=bool(events))
    reads, _, _ = _read(f, jd, Forge(**broken))
    state = _state(f, jd, reads)
    assert state_kind(state) == "waiting" and "HTTP 500: x" in state and "not read" in state


def test_an_unread_adder_of_a_recorded_approval_is_a_note() -> None:
    f, jd = _batch(_APPROVAL)
    reads, _, _ = _read(f, jd, Forge(events_error=GhError("HTTP 500: events")))
    assert isinstance(reads.approvals["x"], Unlabelled)
    (note,) = _pr_notes(reads)
    assert "HTTP 500: events" in note
    pushes = Forge(adder="alice", changes=GhError("HTTP 503: pushes"))
    (note,) = _pr_notes(_read(f, jd, pushes)[0])
    assert "HTTP 503: pushes" in note


def test_a_record_the_label_contradicts_is_no_push_that_voided_it() -> None:
    """The driver ended it at a head that had moved: the label is still on."""
    ended = {**_APPROVAL, "head": "sha-old", "voided_at": "sha-20"}
    f, jd = _batch(ended)
    reads, _, _ = _read(f, jd, Forge(adder="sam"))
    card = _card(f, jd, reads)
    assert card.readiness.kind == "ready-for-approval"
    for word in ("label removed", "voided"):
        assert word not in card.readiness.facts.approval
        assert all(word not in n.text for n in _needs(f, jd, reads))


def test_a_label_on_a_head_that_moved_says_what_the_page_did_not_compare() -> None:
    changes = [HeadChange("2026-10-01T11:00:00Z", "", "sha-old", False),
               HeadChange("2026-10-01T11:45:00Z", "sha-old", "sha-20", False)]  # fmt: skip
    f, jd = _batch({**_APPROVAL, "head": "sha-old"})
    verdict = _read(f, jd, Forge(adder="alice", changes=changes))[0].approvals["x"]
    assert isinstance(verdict, Unlabelled) and "This page compares no diff" in verdict.why
    # the driver ends or keeps that record itself: nothing is the operator's until it did
    assert "This page compares no diff" in _drivers_to_read(
        f, jd, _read(f, jd, Forge(adder="alice", changes=changes))[0]
    )
    f, jd = _batch()  # with no record, only the approver can move a label the driver refused
    reads = _read(f, jd, Forge(adder="alice", changes=changes))[0]
    assert [n.kind for n in _needs(f, jd, reads)] == ["approve-pr"]


@pytest.mark.parametrize("recorded", [False, True], ids=["first", "recorded"])
def test_an_operator_entry_shows_what_the_driver_would_decide(recorded: bool) -> None:
    f, jd = _entry(recorded=recorded)
    reads, _, _ = _read(f, jd, Forge(adder="alice"))
    assert _state(f, jd, reads) == "ready"
    reads, _, _ = _read(f, jd, Forge(adder="sam"))
    state = _state(f, jd, reads)
    assert state_kind(state) == "unapproved" and "sam" in state
    for unread in (None, BoardReads()):
        state = _state(f, jd, unread)
        assert state_kind(state) == "waiting" and "who added it was not read here" in state


@pytest.mark.parametrize("asked", [False, True], ids=["no-diff", "driver-could-not-compare"])
@pytest.mark.parametrize(
    ("relabelled", "adder"),
    [(False, "alice"), (False, "sam"), (True, "alice")],
    ids=["preapproved", "preapproved-other-adder", "labelled-again"],
)
def test_a_recorded_approval_a_push_moved_is_the_drivers_to_judge(
    relabelled: bool, asked: bool, adder: str
) -> None:
    """l-docs-accuracy-r8: `approved-fr` is on already, so nothing asks for it: under a counting
    `preapproved-fr` whoever added it, and when the approver added it again at the new head."""

    def moved(approved: str, now: str) -> Forge:
        at = "11:15" if relabelled else "11:45"  # the label is of 11:30
        changes = [HeadChange("2026-10-01T11:00:00Z", "", approved, False),
                   HeadChange(f"2026-10-01T{at}:00Z", approved, now, False)]  # fmt: skip
        return (Forge if relabelled else PreapprovedForge)(adder=adder, changes=changes)

    def unread(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return None

    labels = [LABEL] if relabelled else [LABEL, PRE]
    kw: dict[str, Any] = {"driver_ids": {REPO: unread}} if asked else {}
    said = "could not read the patch-id" if asked else "This page compares no diff"
    f, jd = _world(labels=labels, events=[{**_APPROVAL, "head": "sha-old"}])
    f = _listed(f)
    reads = _read(f, jd, moved("sha-old", "sha-20"), **kw)[0]
    assert said in _drivers_to_read(f, jd, reads)
    cause = undecided(reads.approvals["x"])  # a Need of the queue only when the driver's own
    assert cause is not None and cause.page_only is not asked
    f, jd = _entry(recorded=True, head_oid="sha-new", labels=labels)
    state = _state(f, jd, _read(f, jd, moved("sha-7", "sha-new"), **kw)[0])
    assert state_kind(state) == "waiting" and said in state and "was not read" in state


def test_an_operator_entry_the_driver_never_admits_counts_nowhere() -> None:
    f, jd = _entry(author="mallory")
    state = _state(f, jd, _read(f, jd, Forge(adder="alice"))[0])
    assert state_kind(state) == "unapproved" and "mallory" in state


def test_without_a_list_nothing_new_is_read_or_shown() -> None:
    f, jd = _entry(recorded=True, approvers=None)
    reads, forge, _ = _read(f, jd, Forge(adder="sam"))
    assert reads.operators == {} and "label_events" not in forge.calls
    assert _state(f, jd, reads) == _state(f, jd, None) == "unapproved"
    f, jd = _batch(_APPROVAL)
    f = _listed(f, None)
    reads, forge, _ = _read(f, jd, Forge(adder="sam"))
    assert reads.approvals == {} and "label_events" not in forge.calls
    assert _card(f, jd, reads).readiness.kind == "merges-next"


def test_every_page_counts_a_recorded_preapproval() -> None:
    f, jd = _world(labels=[LABEL, PRE], events=[_APPROVAL])
    page = _read(_listed(f), jd, PreapprovedForge(adder="robot"))[0].approvals["x"]
    assert page == Approved("sha-20")


def test_a_page_of_a_repo_the_pass_did_not_read_names_the_unread_fragment() -> None:
    """The head did not move, so it is not the diff the page could not compare."""
    from fr.triage.approved_fragment import PageFragments
    from fr.triage.approved_fragment import Unread as FragmentUnread
    from fr.triage.wave_driver_reads import _only_fragments

    f, jd = _world(labels=[LABEL, PRE], events=[_APPROVAL])
    f = _listed(f)
    number = f.prs[0].number
    kept = _only_fragments(PageFragments({number: {None: FragmentUnread("cut", lasting=True)}}))
    page = _read(f, jd, PreapprovedForge(adder="robot"), driver_ids={REPO: kept})[0].approvals["x"]
    cause = undecided(page)
    assert cause is not None and (cause.lasting, cause.page_only) == (True, False)
    assert cause.why == "its change fragment cannot be read: cut"


@pytest.mark.parametrize("approvers", [None, ["alice"]], ids=["no-list", "listed"])
@pytest.mark.parametrize("answer", ["none", "same", "unread", "failed", "changed"])
def test_the_drivers_page_shows_a_recorded_approval_as_the_driver_judged_it(
    approvers: list[str] | None, answer: str
) -> None:
    """Review p1-r18: the card and Needs You say what the driver does, which holds the train. A
    read that failed just now is a warning of the queue: nothing for the operator to do yet."""
    from fr.triage.approved_fragment import PageFragments
    from fr.triage.approved_fragment import Unread as FragmentUnread
    from fr.triage.wave_driver_reads import _only_fragments

    f, jd = _world(labels=[LABEL], events=[_APPROVAL])
    f = _listed(f, approvers)
    raw = jd.model_dump(mode="json", by_alias=True) | {"schema": 20}
    (event,) = [e for e in raw["batches"][0]["events"] if e["kind"] == "approval"]
    event["fragment"] = "1" * 64
    raw["queues"] = [{"repo": REPO, "scope": scope_id(f.scope), "base": "m" * 40, "events": [
        {"kind": "train_open", "at": "2026-01-01T12:00:00Z", "base": "m" * 40,
         "members": [{"batch": "x"}]}]}]  # fmt: skip
    jd = Judgements.model_validate(raw)
    now = {"same": "1" * 64, "changed": "2" * 64, "unread": FragmentUnread("cut", lasting=True),
           "failed": FragmentUnread("HTTP 502")}  # fmt: skip
    kept = {f.prs[0].number: {None: now[answer]}} if answer != "none" else {}
    ids = _only_fragments(PageFragments(kept))
    reads = _read(f, jd, Forge(adder="alice"), driver_ids={REPO: ids})[0]
    card, needs = _card(f, jd, reads), _needs(f, jd, reads)
    stands = answer in ("none", "same")
    assert card.readiness.approved is stands
    assert is_approved(reads.approvals.get("x", Approved("sha-20"))) is stands
    if answer == "unread":
        (need,) = needs
        assert need.kind == "queue-need" and "cannot be read: cut" in need.text
    if answer == "failed":
        assert needs == []
    if approvers is None and answer == "none":
        assert reads.approvals == {}  # as every other page: nothing is judged


@pytest.mark.parametrize("kept", [True, False], ids=["clean-merge", "another-diff"])
def test_the_drivers_page_uses_the_diffs_its_pass_compared(kept: bool) -> None:
    changes = [HeadChange("2026-10-01T11:00:00Z", "", "sha-old", False),
               HeadChange("2026-10-01T11:45:00Z", "sha-old", "sha-20", False)]  # fmt: skip
    f, jd = _batch()
    raw = jd.model_dump(mode="json", by_alias=True) | {"schema": 17}
    raw["batches"][0]["events"].append({**_APPROVAL, "head": "sha-old", "patch_id": "p"})
    jd = Judgements.model_validate(raw)

    def ids(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return "p" if kept or head == "sha-old" else "q"

    ids.clean_since = lambda pr, approved, head: True  # type: ignore[attr-defined]
    forge = Forge(adder="alice", changes=changes)
    verdict = _read(f, jd, forge, driver_ids={REPO: ids})[0].approvals["x"]
    assert (verdict == Approved("sha-old")) is kept


def test_a_page_asks_git_nothing_the_pass_did_not_ask() -> None:
    from fr.triage.wave_driver_reads import _NotedPatchIds

    asked: list[Any] = []

    def read(pr: int, head: str, *, fresh: bool = False) -> str | None:
        asked.append(head)
        return f"id-{head}"

    def since(pr: int, approved: str, head: str) -> bool | None:
        asked.append((approved, head))
        return True

    read.clean_since = since  # type: ignore[attr-defined]
    noted = _NotedPatchIds(read, lambda *a: None, None)
    noted(7, "a")
    assert noted.clean_since is not None and noted.clean_since(7, "a", "b")
    before = list(asked)
    page: Any = noted.answered()
    assert (page(7, "a", fresh=True), page(7, "b")) == ("id-a", None)
    assert (page.clean_since(7, "a", "b"), page.clean_since(7, "a", "c")) == (True, None)
    assert asked == before
