"""Approval pinned to content (spec 2026-11-19-wave-merge-queue R12, §E): the verdict reads
the PR's patch-id, never git itself."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.labels import APPROVED_FR
from fr.triage import wave_driver_execute
from fr.triage.approval import (
    Approved,
    First,
    Unlabelled,
    Void,
    approval_verdict,
    settle_approvals,
)
from fr.triage.approval import _comments_off as _real_comments_off
from fr.triage.label_trust import TrustReader
from fr.triage.labelled_head import RELABEL
from fr.triage.model import ApprovalEvent, Batch, BatchEvent, UpdateEvent

from tests.unit.triage_driver_helpers import make_driver

REPO = "derio-net/super-fr"
NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)
LABEL = APPROVED_FR.name


def _approval(head: str, patch_id: str | None = None, *, pr: int = 7) -> ApprovalEvent:
    return ApprovalEvent(
        kind="approval", at=datetime(2026, 11, 19, 11, tzinfo=UTC), pr=pr, head=head,
        patch_id=patch_id,
    )  # fmt: skip


def _batch(*events: BatchEvent) -> Batch:
    return Batch.model_validate(
        {
            "id": "a",
            "title": "a",
            "ids": ["super-fr#1"],
            "events": [
                {"kind": "dispatch", "at": "2026-11-19T10:00:00Z", "runner": "herdr",
                 "handle": "h", "branch": "feat/batch-a"},
                *[e.model_dump() for e in events],
            ],
        }
    )  # fmt: skip


TRUST_LABELS = (LABEL, "preapproved-fr", "fr-queue:release", "gate:ops-pre-passed")


class _Trusting:
    """The two trust reads (release-app-hardening-2 R1-R3): every trust label added by
    *adder*, who holds *perm*; each read recorded. Defaults to an `admin` operator, so a
    test that is not about trust records as it did before the rule."""

    adder = "operator"
    perm = "admin"
    events_error: Exception | None = None

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.__dict__.setdefault("event_reads", []).append(number)
        if self.events_error is not None:
            raise self.events_error
        return [{"event": "labeled", "label": x, "actor": self.adder,
                 "created_at": "2026-11-19T11:00:00Z"} for x in TRUST_LABELS]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        self.__dict__.setdefault("perm_reads", []).append(login)
        return self.perm

    pushes: list[HeadChange] | None | Exception = None
    """What `head_changes` answers; unset, the viewed head pushed once at 10:30, before the
    11:00 label (R33)."""

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        if isinstance(self.pushes, Exception):
            raise self.pushes
        if self.pushes is not None:
            return self.pushes
        head = str(getattr(self, "view", {}).get("head_oid") or "")
        return [HeadChange("2026-11-19T10:30:00Z", "", head, False)]


class _Forge(_Trusting):
    def __init__(self, view: dict[str, Any]) -> None:
        self.view = view
        self.label_edits: list[tuple[int, frozenset[str], frozenset[str]]] = []
        self.comments: list[dict[str, Any]] = []
        self.posted: list[tuple[int, str]] = []

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        return list(self.comments)

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self.posted.append((pr, body))

    def read_file(self, repo: str, path: str) -> str:
        from fr.gh import GhError

        raise GhError("gh: Not Found (HTTP 404)", stderr="gh: Not Found (HTTP 404)")

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return dict(self.view)

    def edit_issue_labels(
        self, repo: str, number: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        self.label_edits.append((number, add, remove))


def _settle(
    forge: _Forge,
    batch: Batch,
    patch_ids: dict[str, str],
    *,
    fresh_ids: dict[str, str] | None = None,
    said: list[str] | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Any], list[tuple[str, BatchEvent]], list[tuple[int, str]]]:
    """Settle *batch*'s PR #7 with a reader that answers *patch_ids*, or *fresh_ids* once
    asked to re-read against a refetched default branch (asked: `(pr, "fresh:" + head)`)."""
    written: list[tuple[str, BatchEvent]] = []
    asked: list[tuple[int, str]] = []

    def patch_id_of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        asked.append((pr, f"fresh:{head}" if fresh else head))
        ids = fresh_ids if fresh and fresh_ids is not None else patch_ids
        return ids.get(head)

    got = settle_approvals(
        forge, lambda bid, ev: written.append((bid, ev)), REPO, [(batch, 7)],
        (said.append if said is not None else lambda _: None),
        now=NOW, patch_id_of=patch_id_of, dry_run=dry_run,
    )  # fmt: skip
    return got, written, asked


# ------------------------------------------------------------------ the verdict


def test_the_same_patch_id_at_another_head_is_approved() -> None:
    verdict = approval_verdict([_approval("h1", "p1")], 7, "h2", [LABEL], patch_id="p1")

    assert verdict == Approved("h1")


def test_the_approved_head_itself_stays_approved_whatever_its_patch_id() -> None:
    """The content at the approved head is what was approved; a patch-id that moved with
    the merge base alone does not void it."""
    verdict = approval_verdict([_approval("h1", "p1")], 7, "h1", [LABEL], patch_id="p2")

    assert verdict == Approved("h1")


def test_an_fr_update_keeps_the_approval_though_the_patch_id_moved() -> None:
    """The legacy train's own update of the PR branch (an `update` event) is fr's push."""
    update = UpdateEvent(
        kind="update", at=datetime(2026, 11, 19, 11, 30, tzinfo=UTC), pr=7, head_before="h1",
        head_after="h2", base="b1",
    )  # fmt: skip
    verdict = approval_verdict([_approval("h1", "p1"), update], 7, "h2", [LABEL], patch_id="p2")

    assert verdict == Approved("h1")


def test_another_patch_id_at_another_head_is_void() -> None:
    verdict = approval_verdict([_approval("h1", "p1")], 7, "h2", [LABEL], patch_id="p2")

    assert verdict == Void("h1")


def test_an_approval_with_no_patch_id_falls_back_to_reaches() -> None:
    events = [_approval("h1")]

    assert approval_verdict(events, 7, "h1", [LABEL], patch_id="p9") == Approved("h1")
    assert approval_verdict(events, 7, "h2", [LABEL], patch_id="p9") == Void("h1")


def test_an_unknown_live_patch_id_falls_back_to_reaches() -> None:
    events = [_approval("h1", "p1")]

    assert approval_verdict(events, 7, "h1", [LABEL]) == Approved("h1")
    assert approval_verdict(events, 7, "h2", [LABEL]) == Void("h1")


def test_no_label_is_unlabelled_whatever_the_patch_id() -> None:
    assert approval_verdict([_approval("h1", "p1")], 7, "h2", [], patch_id="p1") == Unlabelled()


def test_a_first_label_is_first_whatever_the_patch_id() -> None:
    assert approval_verdict([], 7, "h1", [LABEL], patch_id="p1") == First("h1")


# ------------------------------------------------------------------ settling


def test_settle_records_the_patch_id_it_is_given_for_a_first_verdict() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})

    got, written, asked = _settle(forge, _batch(), {"h1": "p1"})

    ((bid, event),) = written
    assert bid == "a" and isinstance(event, ApprovalEvent)
    assert (event.head, event.patch_id, event.voided_at) == ("h1", "p1", None)
    assert got == {"a": Approved("h1")}
    assert asked == [(7, "h1")]


def test_settle_keeps_an_approval_whose_patch_id_holds_at_a_new_head() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p1"})

    assert written == []
    assert forge.label_edits == []
    assert got == {"a": Approved("h1")}


def test_settle_voids_on_a_patch_id_change_removing_the_label() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"})

    assert forge.label_edits == [(7, frozenset(), frozenset({LABEL}))]
    ((_, event),) = written
    assert isinstance(event, ApprovalEvent)
    assert (event.head, event.patch_id, event.voided_at) == ("h1", "p1", "h2")
    assert got == {"a": Unlabelled()}


def test_settle_with_no_patch_id_reader_records_none() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})
    written: list[tuple[str, BatchEvent]] = []

    settle_approvals(
        forge, lambda bid, ev: written.append((bid, ev)), REPO, [(_batch(), 7)], lambda _: None,
        now=NOW,
    )  # fmt: skip

    ((_, event),) = written
    assert isinstance(event, ApprovalEvent) and event.patch_id is None


# ------------------------------------------------------------------ a stale default branch (p1-r3)


def test_a_mismatch_is_read_again_against_a_refetched_default_before_voiding() -> None:
    """The first read ran against `origin/<default>` as last fetched; the PR merged a newer
    `main`, so its merge base is newer than the clone knows. The re-read after a fetch
    sees the same diff, and the approval holds."""
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    got, written, asked = _settle(
        forge, _batch(_approval("h1", "p1")), {"h2": "p-stale"}, fresh_ids={"h2": "p1"}
    )

    assert got == {"a": Approved("h1")}
    assert written == [] and forge.label_edits == []
    assert asked == [(7, "h2"), (7, "fresh:h2")]


def test_a_mismatch_that_survives_the_refetch_voids() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    got, _, asked = _settle(
        forge, _batch(_approval("h1", "p1")), {"h2": "p2"}, fresh_ids={"h2": "p2"}
    )

    assert got == {"a": Unlabelled()}
    assert forge.label_edits == [(7, frozenset(), frozenset({LABEL}))]
    assert asked == [(7, "h2"), (7, "fresh:h2")]


def test_a_matching_read_is_never_read_again() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    _, _, asked = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p1"})

    assert asked == [(7, "h2")]


# ------------------------------------------------------------------ fr's own updates (p1-r7)


def _update(before: str, after: str, patch_id: str | None, *, minute: int = 30) -> UpdateEvent:
    return UpdateEvent(
        kind="update", at=datetime(2026, 11, 19, 11, minute, tzinfo=UTC), pr=7,
        head_before=before, head_after=after, base="b1", patch_id=patch_id,
    )  # fmt: skip


def test_a_clean_merge_of_main_after_an_fr_update_keeps_the_approval() -> None:
    """fr's update moved the patch-id (its version slot, say) and recorded the new one; a
    later merge of `main` with no conflict resolution keeps that id, so it keeps the
    approval though `reaches` no longer leads to the head."""
    events = [_approval("h1", "p1"), _update("h1", "h2", "p2")]

    assert approval_verdict(events, 7, "h3", [LABEL], patch_id="p2") == Approved("h1")


def test_an_update_recorded_before_the_approval_does_not_count() -> None:
    events = [
        _approval("h0", "p0"),
        _update("h0", "h1", "p9", minute=5),
        ApprovalEvent(
            kind="approval", at=datetime(2026, 11, 19, 11, 10, tzinfo=UTC), pr=7, head="h0",
            voided_at="h1", patch_id="p0",
        ),
        ApprovalEvent(
            kind="approval", at=datetime(2026, 11, 19, 11, 20, tzinfo=UTC), pr=7, head="h1",
            patch_id="p1",
        ),
    ]  # fmt: skip

    assert approval_verdict(events, 7, "h3", [LABEL], patch_id="p9") == Void("h1")


def test_another_prs_update_does_not_count() -> None:
    other = UpdateEvent(
        kind="update", at=datetime(2026, 11, 19, 11, 30, tzinfo=UTC), pr=8, head_before="x",
        head_after="y", base="b1", patch_id="p2",
    )  # fmt: skip

    assert approval_verdict([_approval("h1", "p1"), other], 7, "h3", [LABEL], patch_id="p2") == (
        Void("h1")
    )


def test_a_change_after_an_fr_update_voids_saying_the_diff_changed() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h3", "labels": [LABEL]})
    said: list[str] = []

    _settle(forge, _batch(_approval("h1", "p1"), _update("h1", "h2", "p2")), {"h3": "p3"},
            said=said)  # fmt: skip

    assert said == ["approval of PR #7 at h1 voided: its diff changed at h3"]


# ------------------------------------------------------------------ an approval with no id (p1-r8)


def test_an_approval_with_no_patch_id_gains_one_while_it_still_holds() -> None:
    """Recorded with no id (unreadable then, or before schema 13): once its head is still
    the live one and the id is readable, settle records it, so R12 applies from then on."""
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})
    said: list[str] = []

    got, written, _ = _settle(forge, _batch(_approval("h1")), {"h1": "p1"}, said=said)

    ((_, event),) = written
    assert isinstance(event, ApprovalEvent)
    assert (event.pr, event.head, event.patch_id, event.voided_at) == (7, "h1", "p1", None)
    assert got == {"a": Approved("h1")}
    assert forge.label_edits == []
    assert said == ["approval of PR #7 at h1 pinned to its patch-id"]


def test_the_refreshed_approval_then_survives_a_clean_merge_of_main() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})
    _, written, _ = _settle(forge, _batch(_approval("h1")), {"h1": "p1"})
    ((_, refreshed),) = written
    assert isinstance(refreshed, ApprovalEvent)
    events = [_approval("h1"), refreshed]

    assert approval_verdict(events, 7, "h9", [LABEL], patch_id="p1") == Approved("h1")


def test_an_approval_held_by_reaches_gains_the_id_at_the_live_head() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    _, written, _ = _settle(forge, _batch(_approval("h1"), _update("h1", "h2", None)),
                            {"h2": "p2"})  # fmt: skip

    ((_, event),) = written
    assert isinstance(event, ApprovalEvent) and (event.head, event.patch_id) == ("h2", "p2")


def test_an_unreadable_id_records_nothing_and_a_dry_run_only_says_so() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})
    _, written, _ = _settle(forge, _batch(_approval("h1")), {})
    assert written == []

    said: list[str] = []
    _, written, _ = _settle(forge, _batch(_approval("h1")), {"h1": "p1"}, said=said,
                            dry_run=True)  # fmt: skip
    assert written == []
    assert said == ["would pin approval of PR #7 at h1 to its patch-id"]


def test_an_approval_that_has_an_id_is_never_refreshed() -> None:
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})

    _, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p1"})

    assert written == []


# ------------------------------------------------------------------ a landed PR (R12, R35; p3-r4)


def test_a_pr_the_queue_landed_is_never_settled_though_the_forge_reads_it_open() -> None:
    """R12: a landed PR's approval is never read again. A forge that has not marked it
    merged yet (R35) still reads it OPEN, and its patch-id against the new main is "":
    settling it would void the approval and strip the label."""
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})
    written: list[tuple[str, BatchEvent]] = []

    got = settle_approvals(
        forge, lambda bid, ev: written.append((bid, ev)), REPO,
        [(_batch(_approval("h1", "p1")), 7)], lambda _: None, now=NOW,
        patch_id_of=lambda pr, head, fresh=False: "", landed=frozenset({"a"}),
    )  # fmt: skip

    assert written == [] and forge.label_edits == [] and got == {}


# ------------------------------------- a non-batch queue entry's approval (R32, R12)


class _EntryClient(_Trusting):
    def __init__(self) -> None:
        self.removed: list[tuple[int, frozenset[str]]] = []
        self.pushed_head = "h1"

    def head_changes(self, repo: str, number: int) -> list[HeadChange] | None:
        return [HeadChange("2026-11-19T10:30:00Z", "", self.pushed_head, False)]

    def edit_issue_labels(self, repo: str, n: int, *, add: frozenset[str],
                          remove: frozenset[str]) -> None:  # fmt: skip
        self.removed.append((n, remove))


def _entry_view(head: str, labels: tuple[str, ...] = ("approved-fr",)) -> dict[str, object]:
    return {"state": "OPEN", "head_oid": head, "labels": list(labels)}


def test_a_housekeeping_pr_with_the_label_is_recorded_as_a_queue_approval_then_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from fr.triage.approval import Approved, settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    monkeypatch.setattr("fr.triage.approval._labels_off", lambda *a: None)
    ref = QueueEntryRef(pr=41, kind="operator")
    recorded: list[QueueApprovalEvent] = []
    now = datetime(2026, 11, 20, 12, tzinfo=UTC)
    verdict, at = settle_entry_approval(
        _EntryClient(), recorded.append, "o/r", ref, [], _entry_view("h1"), lambda s: None,
        now=now, patch_id_of=lambda pr, head, fresh=False: "pid-1")  # fmt: skip
    assert isinstance(verdict, Approved) and at == now
    (event,) = recorded
    assert (event.head, event.patch_id, event.entry.kind) == ("h1", "pid-1", "operator")
    # a later pass, the head moved by a push that kept the diff: still approved
    again, when = settle_entry_approval(
        _EntryClient(), recorded.append, "o/r", ref, recorded, _entry_view("h2"),
        lambda s: None, now=now, patch_id_of=lambda pr, head, fresh=False: "pid-1")  # fmt: skip
    assert isinstance(again, Approved) and when == now and len(recorded) == 1


def test_a_housekeeping_approval_is_voided_when_the_diff_changes_and_the_label_is_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from fr.triage.approval import Unlabelled, settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    monkeypatch.setattr("fr.triage.approval._labels_off", lambda *a: None)
    ref = QueueEntryRef(pr=41, kind="operator")
    now = datetime(2026, 11, 20, 12, tzinfo=UTC)
    first = QueueApprovalEvent(kind="approval", at=now, entry=ref, head="h1", patch_id="pid-1")
    recorded: list[QueueApprovalEvent] = []
    client = _EntryClient()
    verdict, at = settle_entry_approval(
        client, recorded.append, "o/r", ref, [first], _entry_view("h2"), lambda s: None,
        now=now, patch_id_of=lambda pr, head, fresh=False: "pid-2")  # fmt: skip
    assert isinstance(verdict, Unlabelled) and at is None
    assert client.removed == [(41, frozenset({"approved-fr"}))]
    assert recorded[0].voided_at == "h2" and recorded[0].head == "h1"


def test_a_dry_run_records_and_removes_nothing() -> None:
    from datetime import UTC, datetime

    from fr.triage.approval import First, settle_entry_approval
    from fr.triage.model import QueueEntryRef

    said: list[str] = []
    verdict, at = settle_entry_approval(
        _EntryClient(), lambda e: pytest.fail("wrote"), "o/r",
        QueueEntryRef(pr=41, kind="operator"), [], _entry_view("h1"), said.append,
        now=datetime(2026, 11, 20, tzinfo=UTC), dry_run=True)  # fmt: skip
    assert isinstance(verdict, First) and at is None and "would record" in said[0]


def test_an_unreadable_patch_id_keeps_the_label_and_records_nothing() -> None:
    """l-errors-r4: git that cannot say is no change; the approval is held, not voided."""
    forge = _Forge({"state": "OPEN", "head_oid": "h2", "labels": [LABEL]})
    said: list[str] = []

    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {}, said=said)

    assert forge.label_edits == [] and written == []
    assert got["a"].__class__.__name__ == "Held"
    assert any("held this pass" in s and "patch-id" in s for s in said)


def test_a_clean_since_that_says_no_voids_a_matching_patch_id() -> None:
    from fr.triage.approval import judge_approval

    def reader(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return "p1"

    reader.clean_since = lambda pr, approved, head: False  # type: ignore[attr-defined]
    events = [_approval("h1", "p1")]

    assert judge_approval(events, 7, "h2", [LABEL], reader)[0] == Void("h1")
    reader.clean_since = lambda pr, approved, head: True  # type: ignore[attr-defined]
    assert judge_approval(events, 7, "h2", [LABEL], reader)[0] == Approved("h1")
    reader.clean_since = lambda pr, approved, head: None  # type: ignore[attr-defined]
    assert judge_approval(events, 7, "h2", [LABEL], reader)[0].__class__.__name__ == "Held"


# ------------------------------- the approval lifecycle (2026-11-27-queue-followups R1-R3)


class _Lifecycle(_Forge):
    """A `_Forge` holding *comments* already on the PR, whose post can fail."""

    def __init__(self, view: dict[str, Any], comments: list[dict[str, Any]] | None = None,
                 *, fail_comment: bool = False) -> None:  # fmt: skip
        super().__init__(view)
        self.comments = comments or []
        self.fail_comment = fail_comment

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        if self.fail_comment:
            raise RuntimeError("HTTP 502")
        super().comment_pr(repo, pr, body)


@pytest.fixture(autouse=True)
def _policy_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fr.triage.approval._labels_off", lambda *a: None)
    monkeypatch.setattr("fr.triage.approval._comments_off", lambda *a: None)


def test_a_removed_label_ends_a_live_approval_with_no_forge_write() -> None:
    forge = _Lifecycle({"state": "OPEN", "head_oid": "hB", "labels": []})
    said: list[str] = []
    removed: set[int] = set()
    written: list[BatchEvent] = []

    got = settle_approvals(
        forge, lambda bid, ev: written.append(ev), REPO, [(_batch(_approval("hA", "pA")), 7)],
        said.append, now=NOW, removed=removed,
    )  # fmt: skip

    assert got == {"a": Unlabelled()}
    (event,) = written
    assert isinstance(event, ApprovalEvent)
    assert (event.head, event.voided_at, event.patch_id) == ("hA", "hB", "pA")
    assert forge.label_edits == [] and forge.posted == [] and removed == set()
    assert said == ["approval of PR #7 at hA ended: label removed"]
    # a later label is a first approval at the live head
    forge.view = {"state": "OPEN", "head_oid": "hC", "labels": [LABEL]}
    got, again, _ = _settle(forge, _batch(_approval("hA", "pA"), event), {"hC": "pC"})
    assert got == {"a": Approved("hC")}
    ((_, first),) = again
    assert (first.head, first.patch_id, first.voided_at) == ("hC", "pC", None)


def test_unread_labels_end_nothing_and_a_dry_run_only_says_it_would() -> None:
    forge = _Lifecycle({"state": "OPEN", "head_oid": "hB", "labels": None})
    got, written, _ = _settle(forge, _batch(_approval("hA", "pA")), {})
    assert written == [] and got == {"a": Unlabelled()}
    forge.view = {"state": "OPEN", "head_oid": "hB", "labels": []}
    said: list[str] = []
    _, written, _ = _settle(forge, _batch(_approval("hA", "pA")), {}, said=said, dry_run=True)
    assert written == [] and said == ["would end approval of PR #7 at hA: label removed"]


def test_an_entry_approval_whose_label_is_gone_is_ended() -> None:
    from fr.triage.approval import settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    ref = QueueEntryRef(pr=41, kind="operator")
    first = QueueApprovalEvent(kind="approval", at=NOW, entry=ref, head="h1", patch_id="p1")
    recorded: list[QueueApprovalEvent] = []
    said: list[str] = []
    client = _Lifecycle({})
    verdict, at = settle_entry_approval(
        client, recorded.append, REPO, ref, [first], _entry_view("h2", ()), said.append,
        now=NOW)  # fmt: skip
    assert isinstance(verdict, Unlabelled) and at is None
    (ended,) = recorded
    assert (ended.head, ended.voided_at, ended.patch_id) == ("h1", "h2", "p1")
    assert client.label_edits == [] and client.posted == []
    assert said == ["approval of PR #41 at h1 ended: label removed"]
    # unread labels end nothing
    view = {"state": "OPEN", "head_oid": "h2", "labels": None}
    settle_entry_approval(client, recorded.append, REPO, ref, [first], view, said.append, now=NOW)
    assert len(recorded) == 1
    # a dry run says it would, and writes nothing
    settle_entry_approval(
        client, lambda e: pytest.fail("wrote"), REPO, ref, [first], _entry_view("h2", ()),
        said.append, now=NOW, dry_run=True)  # fmt: skip
    assert said[-1] == "would end approval of PR #41 at h1: label removed"


def _conflict(head: str) -> BatchEvent:
    from fr.triage.model import ConflictEvent

    return ConflictEvent(kind="conflict", at=NOW, head=head, paths=["a.py"], delivered="session")


def test_a_label_on_a_head_with_a_real_conflict_waits() -> None:
    from fr.triage.approval import Waiting, is_approved

    verdict = approval_verdict([], 7, "H", [LABEL], waits=True)
    assert verdict == Waiting("H", "waits for a conflict-free head") and not is_approved(verdict)
    conflicting = {"state": "OPEN", "head_oid": "H", "labels": [LABEL], "mergeable": "CONFLICTING"}
    forge = _Lifecycle(conflicting)
    said: list[str] = []
    seen: set[tuple[str, int, str]] = set()
    batch = _batch(_conflict("H"))
    for _ in range(2):
        written: list[BatchEvent] = []
        got = settle_approvals(forge, lambda b, e: written.append(e), REPO, [(batch, 7)],
                               said.append, now=NOW, said=seen)  # fmt: skip
        assert written == [] and isinstance(got["a"], Waiting)
    assert said == ["approval of PR #7 at H not recorded: waits for a conflict-free head"]


def test_a_wait_is_said_each_call_by_default_and_once_per_set_the_driver_keeps(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r3: the default is a fresh set per call (nothing process-global), and the driver
    passes one set of its own to every pass, so a head's wait is said once per driver."""
    from fr.commands import triage_batch_cmd

    from tests.unit.triage_board_fixtures import DELIVERED, dispatch, facts, issue, j, judgements
    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO
    from tests.unit.triage_board_fixtures import batch as mk_batch
    from tests.unit.triage_board_fixtures import pr as mk_pr

    conflicting = {"state": "OPEN", "head_oid": "H", "labels": [LABEL], "mergeable": "CONFLICTING"}
    batch = _batch(_conflict("H"))
    line = "approval of PR #7 at H not recorded: waits for a conflict-free head"
    said: list[str] = []
    for _ in range(2):
        settle_approvals(_Lifecycle(conflicting), lambda b, e: None, REPO, [(batch, 7)],
                         said.append, now=NOW)  # fmt: skip
    assert said == [line, line]

    driver = make_driver(
        triage_batch_cmd._scope(BOARD_REPO, None), tmp_path, named=None, checkouts={},
        max_inflight=4, yes=True,
    )  # fmt: skip
    sets: list[object] = []

    def fake_settle(*args: Any, said: Any = None, **kw: Any) -> dict[str, Any]:
        sets.append(said)
        return {}

    monkeypatch.setattr(wave_driver_execute, "settle_approvals", fake_settle)
    monkeypatch.setattr(wave_driver_execute, "ensure_approval_label", lambda *a, **k: None)
    monkeypatch.setattr(driver, "client", lambda facts, repo: object())
    monkeypatch.setattr(driver, "_patch_id_of", lambda facts, repo: None)
    f = facts([issue(1, prs=[mk_pr(11, "feat/batch-a", **DELIVERED)])], schema=12)
    jd = judgements({"widgets#1": j(1)}, [mk_batch("a", [1], events=[dispatch("a")])])
    driver._label_seen = set()
    for _ in range(2):
        driver._settle_approvals(f, jd)
    assert len(sets) == 2 and sets[0] is sets[1] is driver._waiting_said


@pytest.mark.parametrize(
    ("view", "events"),
    [
        ({"mergeable": "CONFLICTING"}, ()),  # a conflict the queue resolves
        ({"mergeable": "UNKNOWN"}, ("H",)),  # mergeability not computed yet
        ({"mergeable": "MERGEABLE"}, ("H0",)),  # a conflict at another head
    ],
)
def test_a_label_without_both_conflict_conditions_is_recorded(
    view: dict[str, str], events: tuple[str, ...]
) -> None:
    forge = _Lifecycle({"state": "OPEN", "head_oid": "H", "labels": [LABEL], **view})
    batch = _batch(*[_conflict(h) for h in events])
    got, written, _ = _settle(forge, batch, {"H": "pH"})
    assert got == {"a": Approved("H")} and len(written) == 1


def test_a_waiting_pr_is_recorded_once_its_head_is_conflict_free() -> None:
    forge = _Lifecycle({"state": "OPEN", "head_oid": "H2", "labels": [LABEL],
                        "mergeable": "MERGEABLE"})  # fmt: skip
    got, written, _ = _settle(forge, _batch(_conflict("H")), {"H2": "p2"})
    assert got == {"a": Approved("H2")}
    ((_, event),) = written
    assert event.head == "H2"


def test_an_entry_approval_never_waits() -> None:
    from fr.triage.approval import settle_entry_approval
    from fr.triage.model import QueueEntryRef

    view = {**_entry_view("H"), "mergeable": "CONFLICTING", "merge_state": "DIRTY"}
    verdict, _ = settle_entry_approval(
        _Lifecycle(view), lambda e: None, REPO, QueueEntryRef(pr=41, kind="operator"), [],
        view, lambda s: None, now=NOW)  # fmt: skip
    assert isinstance(verdict, Approved)


def test_ended_by_label_tells_an_ended_approval_from_a_push_void() -> None:
    from fr.triage.approval import ended_by_label

    ended = ApprovalEvent(kind="approval", at=NOW, pr=7, head="hA", voided_at="hA")
    pushed = ApprovalEvent(kind="approval", at=NOW, pr=7, head="hA", voided_at="hB")
    assert ended_by_label([_approval("hA"), ended], 7)
    assert not ended_by_label([_approval("hA"), pushed], 7)
    assert not ended_by_label([_approval("hA")], 7) and not ended_by_label([], 7)


def _voided_view() -> dict[str, Any]:
    return {"state": "OPEN", "head_oid": "h2", "labels": [LABEL]}


def _marker(head: str, association: str = "MEMBER") -> dict[str, Any]:
    return {"body": f"<!-- fr-queue:approval-voided head={head} -->\nsaid", "author": "bot",
            "association": association}  # fmt: skip


def test_a_void_removes_the_label_records_it_and_says_why_on_the_pr() -> None:
    forge = _Lifecycle(_voided_view())
    removed: set[int] = set()
    written: list[BatchEvent] = []
    settle_approvals(
        forge, lambda b, e: written.append(e), REPO, [(_batch(_approval("h1", "p1")), 7)],
        lambda s: None, now=NOW, removed=removed,
        patch_id_of=lambda pr, head, fresh=False: "p2",
    )  # fmt: skip
    assert forge.label_edits and len(written) == 1 and removed == {7}
    ((pr, body),) = forge.posted
    assert pr == 7 and body.startswith("<!-- fr-queue:approval-voided head=h2 -->")
    assert "its diff changed at h2" in body and "label it approved-fr again" in body


def test_a_trusted_marker_for_the_head_suppresses_the_comment() -> None:
    forge = _Lifecycle(_voided_view(), [_marker("h2")])
    _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"})
    assert forge.label_edits and forge.posted == []
    # an untrusted marker, or one for another head, does not
    for comments in ([_marker("h2", "NONE")], [_marker("h0")]):
        forge = _Lifecycle(_voided_view(), comments)
        _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"})
        assert len(forge.posted) == 1


@pytest.mark.parametrize("unreadable", [False, True], ids=["comments-off", "policy-unreadable"])
def test_no_comment_when_comments_are_off_or_the_policy_is_unreadable_and_it_says_why(
    monkeypatch: pytest.MonkeyPatch, unreadable: bool
) -> None:
    from fr.settings import SettingsError
    from fr.triage import approval

    if unreadable:
        monkeypatch.setattr(approval, "_comments_off", _real_comments_off)

        def policy(client: Any, repo: str) -> Any:
            raise SettingsError("settings unreadable")

        monkeypatch.setattr("fr.settings.remote.client_policy", policy)
        why = "settings unreadable"
    else:
        monkeypatch.setattr(approval, "_comments_off", lambda *a: "forge.comments is off")
        why = "forge.comments is off"
    forge = _Lifecycle(_voided_view())
    said: list[str] = []
    _, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"}, said=said)
    assert forge.label_edits and written and forge.posted == []
    assert f"approval of PR #7 voided without a comment: {why}" in said


def test_comments_off_reads_the_policy_and_an_unreadable_one_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.settings import SettingsError
    from fr.triage import approval, operator_entries

    monkeypatch.undo()
    assert operator_entries._comments_off is approval._comments_off

    def unreadable(client: Any, repo: str) -> Any:
        raise SettingsError("settings unreadable")

    monkeypatch.setattr("fr.settings.remote.client_policy", unreadable)
    assert approval._comments_off(object(), REPO) == "settings unreadable"


def test_a_comment_that_fails_to_post_is_a_warning_and_the_void_stands() -> None:
    forge = _Lifecycle(_voided_view(), fail_comment=True)
    said: list[str] = []
    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"}, said=said)
    assert got == {"a": Unlabelled()} and len(written) == 1 and forge.label_edits
    assert any(s.startswith("warning:") and "HTTP 502" in s for s in said)


def test_an_entry_void_says_why_on_the_pr_once() -> None:
    from fr.triage.approval import settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    ref = QueueEntryRef(pr=41, kind="operator")
    first = QueueApprovalEvent(kind="approval", at=NOW, entry=ref, head="h1", patch_id="p1")
    for comments, posts in (([], 1), ([_marker("h2")], 0)):
        client = _Lifecycle({}, comments)
        settle_entry_approval(
            client, lambda e: None, REPO, ref, [first], _entry_view("h2"), lambda s: None,
            now=NOW, patch_id_of=lambda pr, head, fresh=False: "p2")  # fmt: skip
        assert client.label_edits and len(client.posted) == posts


# ----------------------- who added the label (2026-11-29-release-app-hardening-2 R1-R3)


def _first_label_forge(perm: str = "read", adder: str = "tri") -> _Forge:
    forge = _Forge({"state": "OPEN", "head_oid": "h1", "labels": [LABEL]})
    forge.perm, forge.adder = perm, adder
    return forge


def test_a_read_permission_adder_records_no_approval_and_says_why() -> None:
    forge = _first_label_forge()
    said: list[str] = []
    got, written, _ = _settle(forge, _batch(), {"h1": "p1"}, said=said)
    assert written == [] and got == {"a": Unlabelled()}
    line = next(s for s in said if "not recorded" in s)
    assert "PR #7" in line and "tri" in line and "read" in line
    assert "removes the label and adds it again" in line


def test_a_bot_adder_or_an_unreadable_events_read_records_no_approval() -> None:
    bot = _first_label_forge(perm="admin", adder="renovate[bot]")
    said: list[str] = []
    got, written, _ = _settle(bot, _batch(), {"h1": "p1"}, said=said)
    assert written == [] and got == {"a": Unlabelled()}
    assert any("renovate[bot]" in s and "bot account" in s for s in said)
    assert getattr(bot, "perm_reads", []) == []

    broken = _first_label_forge(perm="admin", adder="operator")
    broken.events_error = RuntimeError("HTTP 502")
    said = []
    got, written, _ = _settle(broken, _batch(), {"h1": "p1"}, said=said)
    assert written == [] and got == {"a": Unlabelled()}
    assert any("label events of PR #7" in s and "HTTP 502" in s for s in said)


def test_a_write_adder_records_the_approval() -> None:
    forge = _first_label_forge(perm="write", adder="alice")
    got, written, _ = _settle(forge, _batch(), {"h1": "p1"})
    assert got == {"a": Approved("h1")} and len(written) == 1


def test_a_live_approval_is_kept_with_no_trust_read_and_a_push_still_voids() -> None:
    forge = _first_label_forge()  # a read adder now: the approval was recorded before
    forge.view["head_oid"] = "h2"
    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p1"})
    assert got == {"a": Approved("h1")} and written == []
    assert getattr(forge, "event_reads", []) == [] and getattr(forge, "perm_reads", []) == []
    got, written, _ = _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"})
    assert got == {"a": Unlabelled()} and forge.label_edits
    assert getattr(forge, "event_reads", []) == []


def test_an_entry_approval_by_a_read_adder_records_nothing() -> None:
    from fr.triage.approval import settle_entry_approval
    from fr.triage.model import QueueEntryRef

    client = _EntryClient()
    client.perm, client.adder = "read", "tri"
    said: list[str] = []
    verdict, at = settle_entry_approval(
        client, lambda e: pytest.fail("recorded"), REPO, QueueEntryRef(pr=41, kind="operator"),
        [], _entry_view("h1"), said.append, now=NOW,
        patch_id_of=lambda pr, head, fresh=False: "p1")  # fmt: skip
    assert verdict == Unlabelled() and at is None
    assert any("PR #41" in s and "tri" in s and "read" in s for s in said)


def _release_marker_comment(author: str, association: str = "COLLABORATOR") -> dict[str, Any]:
    from fr.triage.approval import release_marker

    return {"body": release_marker("abc1", "def2"), "author": author, "association": association}


def test_a_release_by_a_read_adder_is_not_recorded_even_with_a_valid_marker() -> None:
    from fr.triage.approval import settle_release
    from fr.triage.model import QueueEntryRef

    forge = _first_label_forge()
    view = {"labels": ["fr-queue:release"], "head_oid": "h1"}
    said: list[str] = []
    got: list[Any] = []
    ok = settle_release(
        forge, got.append, REPO, QueueEntryRef(batch="a"), 7, [], view, said.append, now=NOW,
        patch_id_of=lambda pr, head, fresh=False: "p1", marker=("h1", "p1"),
        trust=TrustReader(forge, REPO),
    )  # fmt: skip
    assert not ok and got == []
    assert any("tri" in s and "read" in s and "fr-queue:release" in s for s in said)
    forge.perm = "admin"
    assert settle_release(
        forge, got.append, REPO, QueueEntryRef(batch="a"), 7, [], view, said.append, now=NOW,
        patch_id_of=lambda pr, head, fresh=False: "p1", marker=("h1", "p1"),
    ) and len(got) == 1  # fmt: skip


def test_the_new_pass_label_by_a_read_adder_is_not_recorded() -> None:
    """R29c: `gate:ops-pre-passed` counts only from a write-access adder, as the old label."""
    from fr.triage.approval import settle_release
    from fr.triage.model import QueueEntryRef

    forge = _first_label_forge()
    view = {"labels": ["gate:ops-pre", "gate:ops-pre-passed"], "head_oid": "h1"}
    said: list[str] = []
    got: list[Any] = []
    ok = settle_release(
        forge, got.append, REPO, QueueEntryRef(batch="a"), 7, [], view, said.append, now=NOW,
        patch_id_of=lambda pr, head, fresh=False: "p1", marker=("h1", "p1"),
        trust=TrustReader(forge, REPO),
    )  # fmt: skip
    assert not ok and got == []
    assert any("read" in s and "gate:ops-pre" in s for s in said), said


def test_a_marker_by_a_read_collaborator_is_ignored_and_a_write_one_honoured() -> None:
    from fr.triage.approval import read_release_marker
    from fr.triage.label_trust import TrustReader, author_trusted

    class _Perms(_Trusting):
        def repo_permission(self, repo: str, login: str) -> str:
            return {"tri": "read", "alice": "write"}.get(login, "none")

    reader = TrustReader(_Perms(), REPO)

    def writer(login: str) -> Any:
        return author_trusted(reader, login)

    assert read_release_marker([_release_marker_comment("tri")], writer) is None
    assert read_release_marker([_release_marker_comment("alice")], writer) == ("abc1", "def2")


def test_the_void_comment_dedup_reads_no_permission() -> None:
    forge = _Lifecycle(_voided_view(), [_marker("h2", "COLLABORATOR")])
    forge.perm = "read"
    _settle(forge, _batch(_approval("h1", "p1")), {"h2": "p2"})
    assert forge.label_edits and forge.posted == []
    assert getattr(forge, "perm_reads", []) == []


# ------------------------------------------ the head the approver labelled (R33, #1815)


def _push(
    minute: int, before: str, after: str, *, forced: bool = False, hour: int = 10
) -> HeadChange:
    return HeadChange(f"2026-11-19T{hour:02d}:{minute:02d}:00Z", before, after, forced)


class _Labelled(_Forge):
    """A forge whose `approved-fr` label was added at 10:05 (`label_at`)."""

    label_at = "2026-11-19T10:05:00Z"

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        return [{"event": "labeled", "label": LABEL, "actor": self.adder,
                 "created_at": self.label_at}]  # fmt: skip


def _labelled_forge(pushes: Any, live: str = "B") -> _Labelled:
    forge = _Labelled({"state": "OPEN", "head_oid": live, "labels": [LABEL]})
    forge.pushes = pushes
    return forge


def _settle_clean(
    forge: _Forge, patch_ids: dict[str, str], clean: bool | None = True
) -> tuple[dict[str, Any], list[tuple[str, BatchEvent]], list[str]]:
    written: list[tuple[str, BatchEvent]] = []
    said: list[str] = []

    def patch_id_of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return patch_ids.get(head)

    patch_id_of.clean_since = lambda pr, approved, head: clean  # type: ignore[attr-defined]
    got = settle_approvals(
        forge, lambda bid, ev: written.append((bid, ev)), REPO, [(_batch(), 7)], said.append,
        now=NOW, patch_id_of=patch_id_of,
    )  # fmt: skip
    return got, written, said


def test_the_first_approval_is_recorded_at_the_head_pushed_before_the_label() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B")])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p1"})

    ((_, event),) = written
    assert isinstance(event, ApprovalEvent)
    assert (event.head, event.patch_id) == ("A", "p1")
    assert got == {"a": Approved("A")}


def test_a_head_that_changed_the_diff_after_the_label_is_unapproved() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B")])

    got, written, said = _settle_clean(forge, {"A": "p1", "B": "p2"})

    assert written == [] and forge.label_edits == []
    assert got == {
        "a": Unlabelled(
            "head moved after the approval: the diff changed; "
            "an approver removes the approval label and adds it again at the current head"
        )
    }
    assert any("head moved after the approval" in line for line in said)


def test_a_head_that_is_not_a_clean_succession_is_unapproved() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B")])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p1"}, clean=False)

    assert written == []
    assert isinstance(got["a"], Unlabelled) and "clean succession" in got["a"].why
    assert RELABEL in got["a"].why


def test_a_succession_git_cannot_read_is_unapproved_never_guessed() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B")])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p1"}, clean=None)

    assert written == [] and isinstance(got["a"], Unlabelled)


def test_a_force_push_after_the_label_that_changed_the_diff_is_unapproved() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B", forced=True)])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p2"})

    assert written == [] and isinstance(got["a"], Unlabelled)


def test_a_force_push_after_the_label_is_unapproved_even_with_the_same_patch_id() -> None:
    """l-security-r1 / R12: no ancestry, so a patch-id alone does not say what else changed."""
    forge = _labelled_forge([_push(0, "", "A"), _push(10, "A", "B", forced=True)])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p1"}, clean=True)

    assert written == [] and forge.label_edits == []
    assert isinstance(got["a"], Unlabelled) and "force-push" in got["a"].why
    assert RELABEL in got["a"].why


def test_a_push_and_the_label_at_the_same_time_cannot_be_ordered() -> None:
    forge = _labelled_forge([_push(0, "", "A"), _push(5, "A", "B")])

    got, written, _ = _settle_clean(forge, {"A": "p1", "B": "p1"})

    assert written == []
    assert isinstance(got["a"], Unlabelled) and "share the time" in got["a"].why


@pytest.mark.parametrize(
    "pushes",
    [None, RuntimeError("boom"), [_push(20, "", "B")], [_push(0, "", "A")]],
    ids=["no-record", "read-failed", "all-after-the-label", "record-ends-elsewhere"],
)
def test_an_order_the_push_record_cannot_tell_records_nothing_and_keeps_the_label(
    pushes: Any,
) -> None:
    forge = _labelled_forge(pushes)

    got, written, said = _settle_clean(forge, {"A": "p1", "B": "p1"})

    assert written == [] and forge.label_edits == []
    assert isinstance(got["a"], Unlabelled) and got["a"].why
    assert any("not recorded" in line for line in said)


def test_an_unsupported_forge_reads_as_no_push_record() -> None:
    from fr.ghclient import UnsupportedForgeOperation

    forge = _labelled_forge(UnsupportedForgeOperation("head_changes", "glab"))

    got, written, _ = _settle_clean(forge, {"B": "p1"})

    assert written == [] and isinstance(got["a"], Unlabelled)


def test_an_approval_recorded_before_this_change_keeps_its_head() -> None:
    forge = _labelled_forge(None)  # would refuse a first approval
    forge.pushes = [_push(0, "", "A"), _push(10, "A", "B")]

    got, written, _ = _settle_clean(forge, {"B": "p1"})
    assert written == []  # (no recorded approval: refused above)

    batch = _batch(_approval("A", "p1"))
    out = settle_approvals(
        forge, lambda bid, ev: written.append((bid, ev)), REPO, [(batch, 7)], lambda _: None,
        now=NOW, patch_id_of=lambda pr, head, fresh=False: "p1",
    )  # fmt: skip
    assert out == {"a": Approved("A")} and written == []


def test_a_queue_entry_is_recorded_at_the_labelled_head_too() -> None:
    from fr.triage.approval import settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    forge = _Labelled({})
    forge.pushes = [_push(0, "", "A"), _push(10, "A", "B")]
    ref = QueueEntryRef(pr=41, kind="operator")
    recorded: list[QueueApprovalEvent] = []

    def patch_id_of(pr: int, head: str, fresh: bool = False) -> str | None:
        return {"A": "p1", "B": "p1"}.get(head)

    patch_id_of.clean_since = lambda pr, approved, head: True  # type: ignore[attr-defined]
    verdict, at = settle_entry_approval(
        forge, recorded.append, REPO, ref, [], _entry_view("B"), lambda s: None,
        now=NOW, patch_id_of=patch_id_of,
    )  # fmt: skip
    (event,) = recorded
    assert (event.head, event.patch_id) == ("A", "p1")
    assert isinstance(verdict, Approved) and at == NOW

    # the diff changed after the label: refused, and nothing is recorded
    recorded.clear()
    patch_id_of2 = lambda pr, head, fresh=False: {"A": "p1", "B": "p2"}.get(head)  # noqa: E731
    verdict, at = settle_entry_approval(
        forge, recorded.append, REPO, ref, [], _entry_view("B"), lambda s: None,
        now=NOW, patch_id_of=patch_id_of2,
    )  # fmt: skip
    assert recorded == [] and isinstance(verdict, Unlabelled) and at is None


@pytest.mark.parametrize("refused_by", ["approval_adder", "labelled_first"])
def test_a_refusals_second_cause_at_one_head_is_said_too(
    monkeypatch: pytest.MonkeyPatch, refused_by: str
) -> None:
    """super-fr#2254: a failed read, then the real refusal, at the same head: each once."""
    from fr.triage import approval
    from fr.triage.approval import Refused
    from fr.triage.label_trust import Trusted, Uncounted

    causes = iter(["the forge timed out", "the forge timed out", "x holds read", "x holds read"])

    def refuse(*_a: Any, **_k: Any) -> Any:
        why = next(causes)
        return Uncounted(why) if refused_by == "approval_adder" else Refused(why)

    monkeypatch.setattr(approval, "approval_adder", lambda *a, **k: Trusted("operator"))
    monkeypatch.setattr(approval, refused_by, refuse)
    forge = _Lifecycle({"state": "OPEN", "head_oid": "H", "labels": [LABEL]})
    said: list[str] = []
    seen: set[tuple[str, int, str]] = set()
    for _ in range(4):
        settle_approvals(
            forge, lambda b, e: pytest.fail("recorded"), REPO, [(_batch(), 7)], said.append,
            now=NOW, said=seen, patch_id_of=lambda *a, **k: "p",
        )  # fmt: skip
    assert said == [f"approval of PR #7 at H not recorded: {w}"
                    for w in ("the forge timed out", "x holds read")]  # fmt: skip


# ----------------- the change fragment (spec 2026-12-batch-release-fragment-pin R6 to R12)

D1, D2 = "1" * 64, "2" * 64


class _Fragments:
    """A pass's fragment reader: *now* at the tip, *then* just before any time; an `Unread`
    for a read that cannot be made."""

    def __init__(self, now: object, then: object = None) -> None:
        self._now, self._then = now, now if then is None else then
        self.asked: list[object] = []

    def now(self, pr: int, head: object) -> object:
        return self._now

    def at(self, pr: int, head: object, when: object) -> object:
        self.asked.append(when)
        return self._then


def _unread(why: str = "HTTP 502") -> object:
    from fr.triage.approved_fragment import Unread

    return Unread(why)


def _reader(patch_id: str | None, fragments: _Fragments | None) -> Any:
    def of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return patch_id

    of.fragments = fragments  # type: ignore[attr-defined]
    return of


def _fview(head: str = "h1", labels: tuple[str, ...] = (LABEL,)) -> dict[str, Any]:
    return {"state": "OPEN", "head_oid": head, "labels": list(labels),
            "head_ref": "feat/batch-a", "head_repo": REPO}  # fmt: skip


def _fapproval(fragment: str | None, head: str = "h1") -> ApprovalEvent:
    return ApprovalEvent(kind="approval", at=datetime(2026, 11, 19, 11, tzinfo=UTC), pr=7,
                         head=head, patch_id="p1", fragment=fragment)  # fmt: skip


def _batch_settle(
    events: list[BatchEvent], fragments: _Fragments | None, view: dict[str, Any] | None = None,
    comments: list[dict[str, Any]] | None = None, patch_id: str = "p1",
    approvers: list[str] | None = None, adder: str = "operator", dry_run: bool = False,
) -> tuple[Any, list[BatchEvent], _Lifecycle, list[str]]:  # fmt: skip
    forge = _Lifecycle(view or _fview(), comments or [])
    forge.adder = adder
    trust = TrustReader(forge, REPO, approvers=approvers)
    written: list[BatchEvent] = []
    said: list[str] = []
    got = settle_approvals(
        forge, lambda b, e: written.append(e), REPO, [(_batch(*events), 7)], said.append,
        now=NOW, patch_id_of=_reader(patch_id, fragments), trust=trust, dry_run=dry_run,
    )  # fmt: skip
    return got["a"], written, forge, said


def _entry_settle(
    events: list[ApprovalEvent], fragments: _Fragments | None, view: dict[str, Any] | None = None,
    comments: list[dict[str, Any]] | None = None, patch_id: str = "p1",
    approvers: list[str] | None = None, adder: str = "operator", dry_run: bool = False,
) -> tuple[Any, list[BatchEvent], _Lifecycle, list[str]]:  # fmt: skip
    """`settle_entry_approval` over the same events as an operator entry's, its writes read
    back as a batch's."""
    from fr.triage.approval import entry_approvals, settle_entry_approval
    from fr.triage.model import QueueApprovalEvent, QueueEntryRef

    ref = QueueEntryRef(pr=7, kind="operator")
    queued = [QueueApprovalEvent(kind="approval", at=e.at, entry=ref, head=e.head,
                                 patch_id=e.patch_id, voided_at=e.voided_at,
                                 fragment=e.fragment, voided_by=e.voided_by)
              for e in events]  # fmt: skip
    forge = _Lifecycle(view or _fview(), comments or [])
    forge.adder = adder
    trust = TrustReader(forge, REPO, approvers=approvers)
    written: list[QueueApprovalEvent] = []
    said: list[str] = []
    verdict, _ = settle_entry_approval(
        forge, written.append, REPO, ref, queued, view or _fview(), said.append, now=NOW,
        patch_id_of=_reader(patch_id, fragments), trust=trust, dry_run=dry_run,
    )  # fmt: skip
    return verdict, entry_approvals(ref, written), forge, said


SETTLES = pytest.mark.parametrize("settle", [_batch_settle, _entry_settle], ids=["batch", "entry"])


@SETTLES
def test_a_first_approval_records_the_fragments_digest(settle: Any) -> None:
    fragments = _Fragments(D1)
    verdict, written, _, _ = settle([], fragments)
    assert isinstance(verdict, Approved)
    (event,) = written
    assert (event.head, event.patch_id, event.fragment) == ("h1", "p1", D1)
    assert fragments.asked == ["2026-11-19T11:00:00Z"]  # as it stood when the label was added


@SETTLES
def test_a_changed_fragment_voids_though_the_diff_did_not_change(settle: Any) -> None:
    verdict, written, forge, said = settle([_fapproval(D1)], _Fragments(D2))
    assert isinstance(verdict, Unlabelled)
    assert forge.label_edits == [(7, frozenset(), frozenset({LABEL}))]
    (void,) = written
    assert (void.voided_at, void.fragment, void.voided_by) == ("h1", D1, "fragment")
    assert any("voided: its change fragment changed" in s for s in said), said
    ((_, body),) = forge.posted
    assert body.startswith(f"<!-- fr-queue:approval-voided head=h1 fragment={D2} "
                           "approval=2026-11-19T11:00:00+00:00 -->")  # fmt: skip
    assert "change fragment" in body and "Review the change fragment" in body


@SETTLES
def test_an_unread_fragment_holds_and_keeps_the_label(settle: Any) -> None:
    verdict, written, forge, said = settle([_fapproval(D1)], _Fragments(_unread()))
    assert verdict.__class__.__name__ == "Held" and "HTTP 502" in verdict.why
    assert written == [] and forge.label_edits == []
    assert any("held this pass" in s for s in said)


@SETTLES
@pytest.mark.parametrize("lasting", [True, False])
@pytest.mark.parametrize("what", ["now", "since-the-record", "since-the-label"])
def test_a_verdict_says_whether_a_later_read_can_tell_the_fragment(
    settle: Any, what: str, lasting: bool
) -> None:
    """Review p1-r15: the queue promises no other read where none can help."""
    from fr.triage.approval import undecided
    from fr.triage.approved_fragment import Unread

    gone = Unread("the push log is cut", lasting=lasting)
    fragments = _Fragments(gone) if what == "now" else _Fragments(D1, then=gone)
    events = [_fapproval(D1 if what == "now" else None)] if what != "since-the-label" else []
    verdict, _, _, _ = settle(events, fragments, approvers=["operator"])
    cause = undecided(verdict)
    assert cause is not None and "the push log is cut" in cause.why
    assert cause.lasting is lasting


@SETTLES
def test_an_approval_with_no_digest_is_pinned_once_and_stays_approved(settle: Any) -> None:
    verdict, written, forge, said = settle([_fapproval(None)], _Fragments(D1))
    assert isinstance(verdict, Approved) and forge.label_edits == []
    (pin,) = written
    assert (pin.head, pin.patch_id, pin.fragment, pin.voided_at) == ("h1", "p1", D1, None)
    assert any("pinned to its change fragment" in s for s in said), said
    again, more, _, _ = settle([_fapproval(None), pin], _Fragments(D1))
    assert isinstance(again, Approved) and more == []


@SETTLES
def test_a_digest_pin_keeps_the_approved_head(settle: Any) -> None:
    """l-tests-r8: the diff's own rule carries the approval to the live head, not the pin."""
    view = _fview("h2")
    verdict, (pin,), _, _ = settle([_fapproval(None)], _Fragments(D1), view)
    assert isinstance(verdict, Approved) and (pin.head, pin.fragment) == ("h1", D1)


@SETTLES
@pytest.mark.parametrize(("recorded", "said"), [(None, "would pin"), (D2, "would void")])
def test_a_preview_of_a_fragment_pin_or_void_writes_nothing(
    settle: Any, recorded: str | None, said: str
) -> None:
    """l-tests-r3: a run without --yes."""
    _, written, forge, lines = settle([_fapproval(recorded)], _Fragments(D1), dry_run=True)
    assert written == [] and forge.label_edits == [] and forge.posted == []
    assert [line for line in lines if said in line], lines


@SETTLES
def test_an_old_approval_whose_fragment_changed_since_is_voided(settle: Any) -> None:
    verdict, written, _, _ = settle([_fapproval(None)], _Fragments(D2, then=D1))
    assert isinstance(verdict, Unlabelled) and written[-1].voided_by == "fragment"


@SETTLES
def test_an_old_approval_whose_fragment_cannot_be_told_is_held_with_the_way_out(
    settle: Any,
) -> None:
    verdict, written, _, _ = settle([_fapproval(None)], _Fragments(D1, then=_unread()))
    assert verdict.__class__.__name__ == "Held" and written == []
    assert "remove the approved-fr label and add it again" in verdict.why


@SETTLES
@pytest.mark.parametrize("then", [D2, "unread"])
def test_a_first_label_whose_fragment_changed_after_it_records_nothing(
    settle: Any, then: str
) -> None:
    verdict, written, _, said = settle(
        [], _Fragments(D1, then=_unread() if then == "unread" else then)
    )
    assert isinstance(verdict, Unlabelled) and written == []
    assert "remove the approved-fr label and add it again" in verdict.why
    assert any("not recorded" in s and "change fragment" in s for s in said), said


# ----------------- the fragment in a repo with an `approvers:` list (spec
# 2026-12/batch-only-operator-approves R2-R5): both rules hold, neither stands in for the other

LISTED = ["operator"]


@SETTLES
def test_a_listed_logins_first_label_records_the_digest_and_another_logins_does_not(
    settle: Any,
) -> None:
    verdict, written, _, _ = settle([], _Fragments(D1), approvers=LISTED)
    assert isinstance(verdict, Approved) and written[0].fragment == D1
    verdict, written, _, _ = settle([], _Fragments(D1), approvers=LISTED, adder="sam")
    assert isinstance(verdict, Unlabelled) and written == []


@SETTLES
def test_another_logins_label_never_approves_a_changed_fragment(settle: Any) -> None:
    """The live record is ended for its label, and nothing is recorded for the new fragment."""
    verdict, written, forge, _ = settle(
        [_fapproval(D1)], _Fragments(D2), approvers=LISTED, adder="sam"
    )
    assert isinstance(verdict, Unlabelled) and forge.label_edits == []
    (end,) = written
    assert (end.voided_at, end.fragment, end.voided_by) == ("h1", D1, None)


@SETTLES
def test_a_listed_logins_label_from_before_the_change_is_voided(settle: Any) -> None:
    verdict, written, forge, _ = settle([_fapproval(D1)], _Fragments(D2, then=D1), approvers=LISTED)
    assert isinstance(verdict, Unlabelled)
    assert forge.label_edits == [(7, frozenset(), frozenset({LABEL}))]
    assert written[-1].voided_by == "fragment" and "change fragment" in forge.posted[0][1]


@SETTLES
def test_a_listed_login_who_labels_again_approves_the_new_fragment(settle: Any) -> None:
    verdict, written, forge, _ = settle([_fapproval(D1)], _Fragments(D2), approvers=LISTED)
    assert isinstance(verdict, Approved) and forge.label_edits == []
    (event,) = written
    assert (event.fragment, event.voided_at) == (D2, None)


@SETTLES
def test_a_record_that_holds_asks_the_push_log_nothing(settle: Any) -> None:
    fragments = _Fragments(D1, then=_unread())
    verdict, written, _, _ = settle([_fapproval(D1)], fragments, approvers=LISTED)
    assert isinstance(verdict, Approved) and written == [] and fragments.asked == []


@SETTLES
def test_with_a_list_an_unread_fragment_ends_and_voids_nothing(settle: Any) -> None:
    from fr.triage.approval import unread_why

    verdict, written, forge, _ = settle([_fapproval(D1)], _Fragments(_unread()), approvers=LISTED)
    assert "HTTP 502" in unread_why(verdict)
    assert written == [] and forge.label_edits == []


@SETTLES
def test_under_a_preapproval_a_changed_fragment_voids_the_record(settle: Any) -> None:
    """`preapproved-fr` keeps the driver's record whoever added the label; not a new fragment."""
    view = _fview(labels=(LABEL, "preapproved-fr"))
    verdict, written, _, _ = settle(
        [_fapproval(D1)], _Fragments(D2, then=D1), view, approvers=LISTED
    )
    assert isinstance(verdict, Unlabelled) and written[-1].voided_by == "fragment"


@SETTLES
def test_under_repo_no_fragment_is_read_or_recorded(settle: Any) -> None:
    verdict, written, _, _ = settle([], None)
    assert isinstance(verdict, Approved) and written[0].fragment is None
    verdict, written, _, _ = settle([_fapproval(None)], None)
    assert isinstance(verdict, Approved) and written == []


def test_a_second_fragment_void_at_one_head_is_said_again() -> None:
    from fr.triage.approval import ended_by_label, voided_by_fragment

    _, written, forge, _ = _batch_settle([_fapproval(D1)], _Fragments(D2))
    marker = forge.posted[0][1].split("\n", 1)[0]
    relabelled = _fapproval(D2).model_copy(
        update={"at": datetime(2026, 11, 19, 12, 30, tzinfo=UTC)}
    )
    forge = _Lifecycle(_fview(), [{"body": f"{marker}\nsaid", "author": "bot",
                                   "association": "MEMBER"}])  # fmt: skip
    events = [_fapproval(D1), *written, relabelled]
    reader = _reader("p1", _Fragments("3" * 64))
    settle_approvals(forge, lambda b, e: events.append(e), REPO, [(_batch(*events), 7)],
                     lambda s: None, now=NOW, patch_id_of=reader)  # fmt: skip
    assert len(forge.posted) == 1 and "fragment=" + "3" * 64 in forge.posted[0][1]
    # the void is no label removed, and the board says what changed
    assert not ended_by_label(events, 7) and voided_by_fragment(events, 7)


def _said(forge: _Lifecycle) -> list[dict[str, Any]]:
    """What *forge* was told, as the comments a later read gives."""
    return [{"body": body, "author": "bot", "association": "MEMBER"} for _, body in forge.posted]


@SETTLES
@pytest.mark.parametrize("digest", [D2, "none"], ids=["edited", "removed"])
def test_each_voided_approval_is_said_once_whatever_the_fragment_is_now(
    settle: Any, digest: str
) -> None:
    """Review p1-r7: approved, voided at a digest, changed back, approved again and voided at the
    same digest and head: both voids are said, and the same void run again is not."""
    first = _fapproval(D1)
    _, voided, forge, _ = settle([first], _Fragments(digest))
    comments = _said(forge)
    assert len(comments) == 1
    again = first.model_copy(update={"at": datetime(2026, 11, 19, 12, 30, tzinfo=UTC)})
    events = [first, *voided, again]
    _, _, forge, _ = settle(events, _Fragments(digest), comments=comments)
    assert len(forge.posted) == 1
    # the label went and the void was not recorded: the next pass voids the same approval
    _, written, retried, _ = settle(events, _Fragments(digest), comments=[*comments, *_said(forge)])
    assert retried.posted == [] and written[-1].voided_by == "fragment"
    # and so when the fragment changed again in between
    _, _, retried, _ = settle(events, _Fragments("3" * 64), comments=[*comments, *_said(forge)])
    assert retried.posted == []


@SETTLES
def test_a_fragments_void_and_a_diffs_do_not_silence_each_other(settle: Any) -> None:
    old = [_marker("h1")]  # as every marker was before: a diff's, one comment a head
    _, _, forge, _ = settle([_fapproval(D1)], _Fragments(D2), comments=old)
    assert len(forge.posted) == 1
    view = _fview("h2")
    fragment_said = [{**_said(forge)[0], "body": forge.posted[0][1].replace("head=h1", "head=h2")}]
    for comments, posts in ((fragment_said, 1), ([_marker("h2")], 0)):
        _, _, forge, _ = settle([_fapproval(D1)], _Fragments(D1), view, comments, "p2")
        assert len(forge.posted) == posts
        assert all("the new head" in body for _, body in forge.posted)


def test_the_board_and_readiness_say_the_fragment_changed() -> None:
    from fr.triage.readiness import _approval_fact, _voided_by

    void = ApprovalEvent(kind="approval", at=NOW, pr=7, head="h1", voided_at="h1",
                         patch_id="p1", fragment=D1, voided_by="fragment")  # fmt: skip
    batch = _batch(_fapproval(D1), void)
    from fr.triage.batch_drive_types import LivePr

    pr = LivePr(number=7, state="OPEN", draft=False, head="h1", checks="green", failing=(),
                head_ref="feat/batch-a", trusted=True)  # fmt: skip
    by = _voided_by(batch, pr, Unlabelled())
    assert by == "a change of its change fragment"
    assert _approval_fact(Unlabelled(), "h1", False, by) == (
        "voided by a change of its change fragment at h1"
    )
    assert _voided_by(batch, pr, Void("h1", "fragment")) == by
    assert _voided_by(_batch(_fapproval(D1)), pr, Void("h1")) == "a push"


def test_an_unread_clone_holds_through_the_drivers_wrapped_reader() -> None:
    from fr.triage.approval import judge_approval, pr_fragment
    from fr.triage.approved_fragment import NoFragments, PassFragments
    from fr.triage.wave_driver_reads import _NotedPatchIds

    noted: list[object] = []
    wrapped = _NotedPatchIds(_reader("p1", None), lambda *a: noted.append(a),
                             PassFragments(NoFragments("the clone cannot be read"),
                                           lambda *a: None))  # fmt: skip
    got, _ = judge_approval([_fapproval(D1)], 7, "h1", [LABEL], wrapped,
                            fragment=pr_fragment(wrapped, 7, _fview(), REPO))  # fmt: skip
    assert got.__class__.__name__ == "Held" and "the clone cannot be read" in got.why
