"""Whether an `approved-fr` label counts in a repo with an `approvers:` list, checked on every
pass (spec 2026-12/batch-only-operator-approves R2, R3, R5): one test per row of the spec's
table, for a batch PR, for an operator entry and for the verdict the driver's snapshot takes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.labels import APPROVED_FR, PREAPPROVED_FR
from fr.triage.approval import (
    Approved,
    First,
    Held,
    Unlabelled,
    Void,
    Waiting,
    entry_approvals,
    judge_label,
    settle_approvals,
    settle_entry_approval,
    unread_why,
)
from fr.triage.label_trust import TrustReader
from fr.triage.model import ApprovalEvent, Batch, QueueApprovalEvent, QueueEntryRef

REPO = "derio-net/super-fr"
NOW = datetime(2026, 12, 26, 12, tzinfo=UTC)
LABEL, PRE = APPROVED_FR.name, PREAPPROVED_FR.name
A, B, C = "a" * 40, "b" * 40, "c" * 40
ENTRY = QueueEntryRef(pr=7, kind="operator")


@dataclass
class World:
    """PR #7 on a forge: who added each label and when, the pushes of its branch, and every
    write. `op` is the listed approver, `sam` a session's login, `robot` fr's own."""

    adders: dict[str, tuple[str, str]] = field(default_factory=lambda: {LABEL: ("op", "11:00")})
    pushes: list[HeadChange] | None | Exception = field(
        default_factory=lambda: [_push("10:00", "", A)]
    )
    head: str = A
    events_error: Exception | None = None
    perms: dict[str, str] = field(default_factory=dict)
    ids: dict[str, str | None] = field(default_factory=lambda: {A: "p1", B: "p1"})
    clean: bool | None = True
    mergeable: str = "MERGEABLE"
    writes: list[Any] = field(default_factory=list)

    @property
    def view(self) -> dict[str, Any]:
        return {"state": "OPEN", "head_oid": self.head, "labels": list(self.adders),
                "mergeable": self.mergeable}  # fmt: skip

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return self.view

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        if self.events_error is not None:
            raise self.events_error
        return [{"event": "labeled", "label": name, "actor": who,
                 "created_at": f"2026-12-26T{at}:00Z"}
                for name, (who, at) in self.adders.items()]  # fmt: skip

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        if isinstance(self.pushes, Exception):
            raise self.pushes
        return self.pushes

    def repo_permission(self, repo: str, login: str) -> str:
        return self.perms.get(login, "write")

    def viewer_login(self) -> str:
        return "robot"

    def edit_issue_labels(self, repo: str, number: int, *, add: Any, remove: Any) -> None:
        self.writes.append(("labels", sorted(add), sorted(remove)))

    def list_issue_comments(self, repo: str, number: int) -> list[Any]:
        return []

    def comment_pr(self, repo: str, number: int, body: str) -> None:
        self.writes.append(("comment", body))

    def read_file(self, repo: str, path: str) -> str:
        from fr.gh import GhError

        raise GhError("gh: Not Found (HTTP 404)", stderr="gh: Not Found (HTTP 404)")


def _push(at: str, before: str, after: str, forced: bool = False) -> HeadChange:
    return HeadChange(f"2026-12-26T{at}:00Z", before, after, forced)


def _record(head: str, patch_id: str | None = "p1") -> QueueApprovalEvent:
    return QueueApprovalEvent(kind="approval", at=datetime(2026, 12, 26, 11, 5, tzinfo=UTC),
                              entry=ENTRY, head=head, patch_id=patch_id)  # fmt: skip


@dataclass
class Got:
    verdict: Any
    judged: Any  # what the snapshot reads, before anything is settled
    written: list[Any]
    said: list[str]
    world: World

    @property
    def ended(self) -> bool:
        return bool(self.written) and self.written[-1].voided_at is not None


Settle = Callable[..., Got]


def _patch_reader(world: World) -> Any:
    def patch_id_of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return world.ids.get(head)

    patch_id_of.clean_since = lambda pr, approved, head: world.clean  # type: ignore[attr-defined]
    return patch_id_of


def _settle(how: str, world: World, records: Sequence[QueueApprovalEvent] = (), *,
            approvers: list[str] | None = ["op"], said: set[Any] | None = None,  # noqa: B006
            dry_run: bool = False) -> Got:  # fmt: skip
    reader, lines, written = _patch_reader(world), [], []  # type: ignore[var-annotated]
    trust = TrustReader(world, REPO, approvers=approvers)
    judged = judge_label(entry_approvals(ENTRY, records), 7, world.head, world.view["labels"],
                         reader, trust).verdict  # fmt: skip
    seen: set[Any] = set() if said is None else said
    if how == "entry":
        verdict, _ = settle_entry_approval(
            world, written.append, REPO, ENTRY, records, world.view, lines.append, now=NOW,
            patch_id_of=reader, trust=trust, said=seen, dry_run=dry_run,
        )  # fmt: skip
    else:
        batch = Batch.model_validate({"id": "a", "title": "a", "ids": ["super-fr#1"], "events": [
            {"kind": "dispatch", "at": "2026-12-26T09:00:00Z", "runner": "r", "handle": "h",
             "branch": "feat/batch-a"},
            *[e.model_dump() for e in entry_approvals(ENTRY, records)]]})  # fmt: skip
        verdict = settle_approvals(
            world, lambda bid, ev: written.append(ev), REPO, [(batch, 7)], lines.append, now=NOW,
            patch_id_of=reader, trust=trust, said=seen, dry_run=dry_run,
        )["a"]  # fmt: skip
    return Got(verdict, judged, written, lines, world)


@pytest.fixture(params=["batch", "entry"])
def settle(request: pytest.FixtureRequest) -> Settle:
    return lambda *a, **kw: _settle(request.param, *a, **kw)


def _ends(got: Got, *why: str) -> None:
    """The record is ended with no forge write, and the reason said; it counts nowhere."""
    assert got.ended and len(got.written) == 1
    assert got.written[0].voided_at == got.world.head
    assert got.world.writes == []  # the label stays, no comment
    for verdict in (got.verdict, got.judged):
        assert isinstance(verdict, Unlabelled) and all(w in verdict.why for w in why), verdict
    (line,) = got.said
    assert "ended" in line and "label removed" not in line and all(w in line for w in why)


def _stays_uncounted(got: Got, *why: str) -> None:
    """Not approved this pass, nothing written, the reason said."""
    assert got.written == [] and got.world.writes == []
    for verdict in (got.verdict, got.judged):
        assert isinstance(verdict, Unlabelled) and all(w in verdict.why for w in why), verdict
    (line,) = got.said
    assert all(w in line for w in why)


# ------------------------------------------------------------- a listed login


def test_a_listed_logins_label_at_the_live_diff_is_recorded_then_counts(settle: Settle) -> None:
    got = settle(World())
    assert got.verdict == Approved(A) and got.judged == First(A)
    assert [(e.head, e.patch_id) for e in got.written] == [(A, "p1")]
    again = settle(World(), [_record(A)])
    assert again.verdict == again.judged == Approved(A) and again.written == []


def test_a_record_at_a_head_the_approver_never_labelled_is_ended(settle: Settle) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    got = settle(World(head=B, pushes=moved, ids={A: "p1", B: "p2"}), [_record(B, "p2")])
    _ends(got, "the diff changed", "an approver removes", "adds it again")


def test_a_label_added_again_after_a_push_is_a_new_first_approval_not_a_void(
    settle: Settle,
) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    world = World({LABEL: ("op", "11:45")}, moved, B, ids={A: "p1", B: "p2"})
    got = settle(world, [_record(A, "p1")])
    assert got.verdict == Approved(B) and got.judged == First(B)
    ((event),) = got.written
    assert (event.head, event.patch_id, event.voided_at) == (B, "p2", None)
    assert world.writes == []


def test_a_push_that_changes_the_diff_after_a_good_approval_is_a_void(settle: Settle) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    got = settle(World(head=B, pushes=moved, ids={A: "p1", B: "p2"}), [_record(A, "p1")])
    assert got.judged == Void(A) and got.verdict == Unlabelled()
    assert got.written[0].voided_at == B
    (labels, comment) = got.world.writes
    assert labels == ("labels", [], [LABEL]) and "voided" in comment[1]


def test_a_merge_of_main_after_the_approval_still_counts(settle: Settle) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    got = settle(World(head=B, pushes=moved), [_record(A)])
    assert got.verdict == Approved(A) and got.written == []


def test_a_listed_login_that_lost_write_ends_the_record(settle: Settle) -> None:
    got = settle(World(perms={"op": "read"}), [_record(A)])
    _ends(got, "op holds read permission")


# ------------------------------------------------------------- another login


def test_a_planted_record_under_another_logins_label_is_ended(settle: Settle) -> None:
    said: set[Any] = set()
    world = World({LABEL: ("sam", "11:00")})
    got = settle(world, [_record(A)], said=said)
    _ends(got, "sam", "approvers")
    after = [_record(A), QueueApprovalEvent(**{**_record(A).model_dump(), "voided_at": A})]
    quiet = settle(world, after, said=said)
    assert quiet.written == [] and quiet.said == []  # said once per head
    assert isinstance(quiet.verdict, Unlabelled) and "sam" in quiet.verdict.why


def test_another_logins_label_records_nothing_and_says_so_once(settle: Settle) -> None:
    said: set[Any] = set()
    world = World({LABEL: ("sam", "11:00")})
    _stays_uncounted(settle(world, said=said), "sam", "approvers", "adds it again")
    assert settle(world, said=said).said == []


def test_another_logins_label_on_a_changed_diff_ends_the_record_and_voids_nothing(
    settle: Settle,
) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    world = World({LABEL: ("sam", "11:45")}, moved, B, ids={A: "p1", B: "p2"})
    _ends(settle(world, [_record(A)]), "sam")


# ------------------------------------------------------------- what cannot be read


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"events_error": RuntimeError("HTTP 502")}, "HTTP 502"),
        ({"pushes": RuntimeError("HTTP 503")}, "HTTP 503"),
        ({"pushes": None}, "no push record"),  # read: the forge keeps none
    ],
    ids=["events", "pushes", "no-record"],
)
def test_what_cannot_be_read_does_not_count_and_the_record_stays(
    settle: Settle, change: dict[str, Any], said: str
) -> None:
    for records in ([], [_record(A)]):
        got = settle(World(**change), records)
        _stays_uncounted(got, said)
        assert bool(unread_why(got.judged)) is (change != {"pushes": None})


def test_an_unread_push_record_voids_nothing(settle: Settle) -> None:
    """The label may have been added again since the push."""
    world = World(head=B, pushes=RuntimeError("HTTP 503"), ids={A: "p1", B: "p2"})
    _stays_uncounted(settle(world, [_record(A)]), "HTTP 503")


def test_an_unread_patch_id_never_ends_or_voids(settle: Settle) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    got = settle(World(head=B, pushes=moved, ids={A: "p1", B: None}), [_record(A)])
    _stays_uncounted(got, "could not be read")


# ------------------------------------------------------------- a preapproval


@pytest.mark.parametrize("who", ["robot", "sam", "op"])
def test_under_a_preapproval_the_record_decides_whoever_added_the_label(
    settle: Settle, who: str
) -> None:
    pre = {LABEL: (who, "11:00"), PRE: ("op", "10:30")}
    got = settle(World(dict(pre), pushes=RuntimeError("HTTP 503")), [_record(A)])
    assert got.verdict == got.judged == Approved(A) and got.written == []
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    void = settle(World(dict(pre), moved, B, ids={A: "p1", B: "p2"}), [_record(A)])
    assert void.judged == Void(A) and ("labels", [], [LABEL]) in void.world.writes
    # added again at the live diff: an approver's is a first approval, any other proves nothing
    again = {**pre, LABEL: (who, "11:45")}
    got = settle(World(dict(again), moved, B, ids={A: "p1", B: "p2"}), [_record(A)])
    if who == "op":
        assert got.judged == First(B) and got.verdict == Approved(B)
        assert [(e.head, e.voided_at) for e in got.written] == [(B, None)]
        assert got.world.writes == []
    else:
        assert got.judged == Void(A) and ("labels", [], [LABEL]) in got.world.writes
    # an order the forge keeps no record of was read: it keeps the void
    got = settle(World(dict(again), None, B, ids={A: "p1", B: "p2"}), [_record(A)])
    assert got.judged == Void(A) and got.written[-1].voided_at == B


@pytest.mark.parametrize("read", ["pushes", "permission", "patch-id", "succession"])
def test_under_a_preapproval_an_unread_answer_about_an_approvers_own_label_ends_nothing(
    settle: Settle, read: str
) -> None:
    """`ann` may have approved the live diff: her label stays until the read answers."""

    class OnePermission(World):
        def repo_permission(self, repo: str, login: str) -> str:
            if login == "ann":
                raise RuntimeError("HTTP 503")
            return "write"

    pushes: Any = [_push("10:00", "", A), _push("11:30", A, B)]
    at = "11:45"
    ids: dict[str, str | None] = {A: "p1", B: "p2"}
    if read in ("patch-id", "succession"):  # a push that may have kept the diff ann labelled
        pushes, at = [*pushes, _push("11:50", B, C)], "11:45"
        ids = {A: "p1", B: None if read == "patch-id" else "p2", C: "p2"}
    elif read == "pushes":
        pushes = RuntimeError("HTTP 503")
    kind = OnePermission if read == "permission" else World
    world = kind({LABEL: ("ann", at), PRE: ("op", "10:30")}, pushes,
                 C if C in ids else B, ids=ids, clean=None)  # fmt: skip
    got = settle(world, [_record(A)], approvers=["op", "ann"])
    said = {"patch-id": "could not be read", "succession": "git could not tell"}
    _stays_uncounted(got, said.get(read, "HTTP 503"))
    assert unread_why(got.verdict) and unread_why(got.judged)


def test_a_preapproval_without_a_record_or_an_approver_proves_nothing(settle: Settle) -> None:
    pre = {LABEL: ("robot", "11:00"), PRE: ("op", "10:30")}
    _stays_uncounted(settle(World(dict(pre))), "robot", "approvers")
    _ends(settle(World({LABEL: ("robot", "11:00")}), [_record(A)]), "robot", PRE)
    _ends(settle(World({**pre, PRE: ("sam", "10:30")}), [_record(A)]), "sam", PRE)


def test_an_unread_preapproval_ends_no_record(settle: Settle) -> None:
    class Unread(World):
        def repo_permission(self, repo: str, login: str) -> str:
            raise RuntimeError("HTTP 403")

    pre = {LABEL: ("robot", "11:00"), PRE: ("op", "10:30")}
    _stays_uncounted(settle(Unread(pre), [_record(A)]), "robot", "HTTP 403")


# ------------------------------------------------------------- the rest


def test_a_dry_run_ends_nothing_and_says_what_it_would_do(settle: Settle) -> None:
    got = settle(World({LABEL: ("sam", "11:00")}), [_record(A)], dry_run=True)
    assert got.written == [] and isinstance(got.verdict, Unlabelled)
    assert got.said[0].startswith("would end approval of PR #7")


def test_a_removed_label_still_ends_the_record_as_a_removed_label(settle: Settle) -> None:
    got = settle(World({}), [_record(A)])
    assert got.ended and "label removed" in got.said[0] and got.verdict == Unlabelled()


def test_a_label_waiting_for_a_conflict_free_head_must_count_too() -> None:
    def judge(who: str) -> Any:
        world = World({LABEL: (who, "11:00")})
        trust = TrustReader(world, REPO, approvers=["op"])
        return judge_label([], 7, A, [LABEL], _patch_reader(world), trust, waits=True).verdict

    assert isinstance(judge("op"), Waiting)
    assert isinstance(judge("sam"), Unlabelled)


def test_without_a_list_a_recorded_approval_is_never_read_for_its_adder(settle: Settle) -> None:
    world = World({LABEL: ("sam", "11:00")}, events_error=RuntimeError("HTTP 502"))
    got = settle(world, [_record(A)], approvers=None)
    assert got.verdict == got.judged == Approved(A) and got.said == [] and got.written == []
    assert settle(World({LABEL: ("sam", "11:00")}), approvers=None).verdict == Approved(A)


def test_a_held_approval_stays_held_in_both_repos(settle: Settle) -> None:
    for approvers in (None, ["op"]):
        world = World({LABEL: ("op", "11:45")}, [_push("10:00", "", A), _push("11:30", A, B)], B,
                      ids={A: "p1", B: None})  # fmt: skip
        got = settle(world, [_record(A)], approvers=approvers)
        assert isinstance(got.verdict, Held) and got.written == [] and world.writes == []


def test_the_events_of_an_entry_are_its_own() -> None:
    other = QueueApprovalEvent(kind="approval", at=NOW, entry=QueueEntryRef(pr=8, kind="operator"),
                               head=B)  # fmt: skip
    (event,) = entry_approvals(ENTRY, [_record(A), other])
    assert isinstance(event, ApprovalEvent) and (event.pr, event.head) == (7, A)


def test_a_label_added_again_counts_though_git_cannot_relate_it_to_the_old_record(
    settle: Settle,
) -> None:
    moved = [_push("10:00", "", A), _push("11:30", A, B)]
    got = settle(World({LABEL: ("op", "11:45")}, moved, B, clean=None), [_record(A)])
    assert got.judged == First(B) and got.verdict == Approved(B)


def test_a_failed_push_read_is_carried_by_the_verdict() -> None:
    world = World(pushes=RuntimeError("HTTP 503"))
    trust = TrustReader(world, REPO, approvers=["op"])
    judged = judge_label([], 7, A, [LABEL], _patch_reader(world), trust)
    assert judged.cause == "labelled" and "HTTP 503" in unread_why(judged.verdict)
    # a repo with no list says what it said before: a first label it could not read
    plain = judge_label([], 7, A, [LABEL], _patch_reader(world), TrustReader(world, REPO))
    assert isinstance(plain.verdict, Unlabelled) and unread_why(plain.verdict) == ""
