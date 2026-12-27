"""`fr.triage.operator_entries.operator_reads` over a fake driver and forge (spec
2026-11-24-wave-queue-gaps R12, R13, R15, §C, §F 8, 9).

The read is the command layer's: it decides what the pure planner is handed
(`queue_operator`, `queue_pending`, `queue_removed`) and every forge write R13 makes. The
queue's `approval` events are written for real, through `queue_writer`, into tmp_path.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.commands.triage_batch_cmd import command_ports
from fr.commands.triage_cmd import _scope
from fr.gh import GhError
from fr.ghclient import HeadChange, UnsupportedForgeOperation
from fr.triage import operator_entries
from fr.triage.approval import is_approved, unread_why
from fr.triage.model import (
    ApprovalEvent,
    Facts,
    Issue,
    Judgements,
    PullRequest,
    QueueApprovalEvent,
    TriageConfig,
    load_judgements,
)
from fr.triage.operator_entries import PREAPPROVAL_MARKER, operator_reads
from fr.triage.scope_config import scope_id

from tests.unit.fakes import TrustAnswers

REPO = "derio-net/super-fr"
H1, H2 = "1" * 40, "2" * 40
MAIN = "m" * 40
AT = "2026-11-24T10:00:00Z"


def _pr(number: int, head_ref: str, *, author: str = "operator", cross: bool = False,
        head: str = H1) -> PullRequest:  # fmt: skip
    return PullRequest(
        repo=REPO, number=number, title=f"pr {number}", state="OPEN", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{number}", head_ref=head_ref, head_oid=head,
        author=author, cross_repo=cross, created_at="2026-11-24T09:30:00Z",
    )  # fmt: skip


class Forge(TrustAnswers):
    def __init__(self) -> None:
        self.views: dict[int, dict[str, Any]] = {}
        self.required: dict[int, list[dict[str, Any]]] = {}
        self.checks: dict[int, list[dict[str, Any]]] = {}
        self.writes: list[tuple[str, Any]] = []

    def view(self, n: int, *, head: str = H1, labels: tuple[str, ...] = (), **over: Any) -> None:
        self.views[n] = {"state": "OPEN", "head_oid": head, "head_ref": f"fix/{n}",
                         "base_ref": "main", "labels": list(labels), "draft": False,
                         "mergeable": "MERGEABLE", **over}  # fmt: skip
        self.checks.setdefault(n, [{"name": "ci", "bucket": "pass"}])

    def pr_view(self, repo: str, n: int) -> dict[str, Any]:
        return dict(self.views[n])

    def pr_required_checks(self, repo: str, n: int) -> list[dict[str, Any]]:
        return self.required.get(n, [])

    def pr_checks(self, repo: str, n: int) -> list[dict[str, Any]]:
        return self.checks.get(n, [])

    def edit_issue_labels(self, repo: str, n: int, *, add: frozenset[str],
                          remove: frozenset[str]) -> None:  # fmt: skip
        self.writes.append(("labels", (n, sorted(add), sorted(remove))))
        labels = [x for x in self.views[n]["labels"] if x not in remove] + sorted(add)
        self.views[n]["labels"] = labels

    def comment_pr(self, repo: str, n: int, body: str) -> None:
        self.writes.append(("comment", (n, body)))

    def label_exists(self, repo: str, name: str) -> bool:
        return True

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("Not Found (HTTP 404)")  # no .fr/settings.yaml: labels allowed


class Clone:
    def default_branch(self) -> str:
        return "main"

    def rev_parse(self, ref: str) -> str:
        return MAIN


class Driver:
    def __init__(self, target: Path, forge: Forge, *, yes: bool = True) -> None:
        self.target, self.forge, self.yes = target, forge, yes
        self.ports = command_ports()  # the clock, printer and writers (R6)
        self.scope = _scope(REPO, None)
        self.scope_args = ("--repo", REPO)
        self.patch_ids: dict[tuple[int, str], str | None] = {}
        self.warned: list[str] = []
        self.keys: set[str] = set()
        self._queue_again: set[str] = set()
        self._told: dict[tuple[str, str], Any] = {}
        self._approved_now: set[tuple[str, str]] = set()
        self.fragments: Any = None  # the pass's change-fragment reader: None under `repo`
        self._label_seen: set[str] = set()

    def client(self, facts: Any, repo: str) -> Forge:
        return self.forge

    def trust(self, facts: Any, repo: str) -> Any:
        from fr.triage.label_trust import TrustReader

        return TrustReader(self.forge, repo)

    def _ci_none(self, repo: str) -> bool:
        return False

    def _patch_id_of(self, facts: Any, repo: str) -> Any:
        def of(pr: int, head: str, *, fresh: bool = False) -> str | None:
            return self.patch_ids.get((pr, head), f"pid-{head[:4]}")

        of.fragments = self.fragments  # type: ignore[attr-defined]
        return of

    def _fetched_reader(self, repo: str) -> Clone:
        return Clone()

    def _report_once(self, key: str, message: str) -> bool:
        if key in self.keys:
            return False
        self.keys.add(key)
        self.warned.append(message)
        return True


def _facts(*prs: PullRequest) -> Facts:
    return Facts(
        viewer="operator", schema=3, scope="derio-net--super-fr", kind="repo",
        collected_at="2026-11-24T09:00:00+00:00", repos=[REPO],
        issues=[Issue(repo=REPO, number=1, title="issue 1", state="open",
                      url=f"https://github.com/{REPO}/issues/1", author_association="OWNER")],
        prs=list(prs), config={},
    )  # fmt: skip


def _request(n: int, *, kind: str = "queue_add", by: str = "operator", at: str = AT,
             preapproved: bool = False) -> dict[str, Any]:  # fmt: skip
    doc: dict[str, Any] = {"kind": kind, "at": at, "repo": REPO,
                           "scope": scope_id(_scope(REPO, None)), "pr": n, "by": by}  # fmt: skip
    if kind == "queue_add":
        doc["preapproved"] = preapproved
    return doc


def _state(tmp_path: Path, *requests: dict[str, Any], queues: list[Any] | None = None,
           batch_pr: bool = False) -> Judgements:  # fmt: skip
    events: list[dict[str, Any]] = [{"kind": "dispatch", "at": "2026-11-24T09:00:00Z",
                                     "runner": "fake", "handle": "h",
                                     "branch": "feat/batch-a"}]  # fmt: skip
    doc: dict[str, Any] = {
        "schema": 14, "tiers": [{"n": 1, "title": "Now"}], "issues": {"super-fr#1": {"tier": 1}},
        "batches": [{"id": "a", "title": "A", "ids": ["super-fr#1"], "wave": 1,
                     "events": events}] if batch_pr else [],
        "queue_requests": list(requests),
    }  # fmt: skip
    if queues:
        doc["queues"] = queues
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    return load_judgements(tmp_path / "judgements.yaml")


def _read(driver: Driver, facts: Facts, judgements: Judgements) -> dict[str, Any]:
    return operator_reads(driver, facts, judgements, {"a": REPO}, ())


def _batch_approvals(tmp_path: Path) -> list[ApprovalEvent]:
    return [e for b in load_judgements(tmp_path / "judgements.yaml").batches for e in b.events
            if isinstance(e, ApprovalEvent)]  # fmt: skip


def _approvals(tmp_path: Path) -> list[QueueApprovalEvent]:
    return [e for q in load_judgements(tmp_path / "judgements.yaml").queues for e in q.events
            if isinstance(e, QueueApprovalEvent)]  # fmt: skip


def _facts_under_issue(*prs: PullRequest) -> Facts:
    """Collect filed these only under the in-scope issue's `prs` (a PR that closes it)."""
    base = _facts()
    issue = base.issues[0].model_copy(update={"prs": list(prs)})
    return base.model_copy(update={"issues": [issue]})


# ------------------------------------------------------------------ admission (R12)


def test_an_added_pr_with_a_valid_label_is_admitted_as_an_operator_entry(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, labels=("approved-fr",))
    judgements = _state(tmp_path, _request(10))

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    ((live, at),) = out["queue_operator"][REPO]
    assert live.number == 10 and live.head == H1 and live.checks == "green" and live.trusted
    assert at is not None
    (event,) = _approvals(tmp_path)
    assert event.entry.kind == "operator" and event.entry.pr == 10 and event.head == H1
    assert event.patch_id == "pid-1111"
    assert out["queue_pending"] == {REPO: {"operator#10": datetime(2026, 11, 24, 10, tzinfo=UTC)}}


def test_an_added_pr_that_closes_an_issue_is_admitted_on_its_collected_author(
    tmp_path: Path,
) -> None:
    forge = Forge()
    forge.view(10, labels=("approved-fr",))
    judgements = _state(tmp_path, _request(10))

    out = _read(Driver(tmp_path, forge), _facts_under_issue(_pr(10, "fix/10")), judgements)

    ((live, _),) = out["queue_operator"][REPO]
    assert live.number == 10 and live.trusted
    assert out.get("queue_refused", {}).get(REPO) is None


def test_a_closed_pr_filed_under_an_issue_is_not_pending(tmp_path: Path) -> None:
    from fr.triage.operator_entries import skipped_pending

    judgements = _state(tmp_path, _request(10), _request(11))
    closed = _pr(10, "fix/10").model_copy(update={"state": "CLOSED"})
    facts = _facts_under_issue(closed, _pr(11, "fix/11"))

    pending = skipped_pending(facts, judgements, REPO, scope_id(_scope(REPO, None)))

    assert set(pending) == {"operator#11"}


def test_an_unlabelled_added_pr_is_pending_but_not_admitted(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10))

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert REPO not in out["queue_operator"]
    assert "operator#10" in out["queue_pending"][REPO]
    assert forge.writes == []


def test_red_own_checks_admit_it_as_failing(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, labels=("approved-fr",))
    forge.checks[10] = [{"name": "ci", "bucket": "fail"}]
    judgements = _state(tmp_path, _request(10))

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    ((live, _),) = out["queue_operator"][REPO]
    assert live.checks == "failing"


def test_a_push_that_changes_the_diff_voids_the_approval(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, labels=("approved-fr",))
    judgements = _state(tmp_path, _request(10))
    driver = Driver(tmp_path, forge)
    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    forge.view(10, head=H2, labels=("approved-fr",))
    out = _read(driver, _facts(_pr(10, "fix/10")), load_judgements(tmp_path / "judgements.yaml"))

    assert REPO not in out["queue_operator"]
    assert ("labels", (10, [], ["approved-fr"])) in forge.writes
    assert _approvals(tmp_path)[-1].voided_at == H2


def test_a_fork_or_a_stranger_is_never_admitted_nor_labelled(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(11, labels=("approved-fr",))
    forge.view(12)
    judgements = _state(tmp_path, _request(11), _request(12, preapproved=True))
    facts = _facts(_pr(11, "fix/11", cross=True), _pr(12, "fix/12", author="mallory"))

    out = _read(Driver(tmp_path, forge), facts, judgements)

    assert REPO not in out["queue_operator"] and forge.writes == []
    assert set(out["queue_pending"][REPO]) == {"operator#11", "operator#12"}


def test_a_batch_pr_is_never_an_operator_entry_nor_pending(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(17, labels=("approved-fr",))
    judgements = _state(tmp_path, _request(17), batch_pr=True)

    out = _read(Driver(tmp_path, forge), _facts(_pr(17, "feat/batch-a")), judgements)

    assert REPO not in out["queue_operator"] and REPO not in out["queue_pending"]


def test_a_closed_or_landed_pr_is_not_pending(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, state="MERGED")
    forge.view(13)
    land = {"kind": "queue_land", "at": AT, "entries": [{"pr": 13, "kind": "operator"}],
            "main": MAIN}  # fmt: skip
    queues = [{"repo": REPO, "wave": None, "scope": scope_id(_scope(REPO, None)), "base": MAIN,
               "events": [{"kind": "queue_open", "at": AT}, land]}]  # fmt: skip
    judgements = _state(tmp_path, _request(10), _request(13), queues=queues)

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10"), _pr(13, "fix/13")), judgements)

    assert out["queue_pending"] == {}


def test_a_removed_pr_is_named_for_the_eject_and_no_longer_read(tmp_path: Path) -> None:
    forge = Forge()
    judgements = _state(tmp_path, _request(10),
                        _request(10, kind="queue_remove", at="2026-11-24T11:00:00Z"))  # fmt: skip

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert out["queue_removed"] == {REPO: frozenset({"operator#10"})}
    assert out["queue_operator"] == {} and out["queue_pending"] == {}


# ------------------------------------------------------------------ preapproval (R13)


def test_preapproval_labels_and_comments_with_head_and_patch_id(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))

    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert ("labels", (10, ["approved-fr"], [])) in forge.writes
    ((_, (n, body)),) = [w for w in forge.writes if w[0] == "comment"]
    assert n == 10 and body.startswith(PREAPPROVAL_MARKER)
    assert H1 in body and "pid-1111" in body and "fr triage queue remove --pr 10" in body
    (event,) = _approvals(tmp_path)  # settled in the same pass, at that head and patch-id
    assert event.head == H1 and event.patch_id == "pid-1111"
    assert out["queue_operator"][REPO][0][0].number == 10


def test_preapproval_needs_the_drivers_own_login_to_hold_write(tmp_path: Path) -> None:
    """Spec 2026-11-29-release-app-hardening-2 R1: the label fr adds is its own login's, and
    passes the same check as anyone's: admin records it, read refuses with the line."""
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)
    assert ("labels", (10, ["approved-fr"], [])) in forge.writes
    assert out["queue_operator"][REPO][0][0].number == 10

    forge = Forge()
    forge.view(10)
    forge.trust_perms = {"operator": "read"}
    (tmp_path / "read").mkdir()
    driver = Driver(tmp_path / "read", forge)
    judgements = _state(tmp_path / "read", _request(10, preapproved=True))
    out = _read(driver, _facts(_pr(10, "fix/10")), judgements)
    assert forge.writes == [] and REPO not in out["queue_operator"]
    assert any("not preapproved" in w and "operator holds read permission" in w
               and "removes the label and adds it again" in w for w in driver.warned)  # fmt: skip


def test_preapproval_needs_an_allowed_adder_at_use_time(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, by="mallory", preapproved=True))
    driver = Driver(tmp_path, forge)

    out = _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and REPO not in out["queue_operator"]
    assert any("mallory" in w and "not an allowed author" in w for w in driver.warned)


def test_preapproval_waits_for_green_own_checks(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    forge.checks[10] = [{"name": "ci", "bucket": "pending"}]
    judgements = _state(tmp_path, _request(10, preapproved=True))

    _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == []


def test_preapproval_skips_a_pr_the_forge_reads_as_conflicting(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, mergeable="CONFLICTING")
    judgements = _state(tmp_path, _request(10, preapproved=True))

    _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == []


def test_preapproval_skips_a_head_with_a_recorded_queue_conflict(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    eject = {"kind": "queue_eject", "at": AT, "entry": {"pr": 10, "kind": "operator"},
             "reason": "conflict", "head": H1}  # fmt: skip
    queues = [{"repo": REPO, "wave": None, "scope": scope_id(_scope(REPO, None)), "base": MAIN,
               "events": [{"kind": "queue_open", "at": AT}, eject]}]  # fmt: skip
    judgements = _state(tmp_path, _request(10, preapproved=True), queues=queues)

    _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == []


def test_an_unreadable_patch_id_holds_the_preapproval_for_the_pass(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)
    driver.patch_ids[(10, H1)] = None

    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []
    assert any("held for this pass" in w for w in driver.warned)


def test_preapproval_renews_at_the_next_green_head_after_a_void(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)
    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    forge.views[10]["head_oid"] = H2  # a push that changes the diff: the label stays on
    out = _read(driver, _facts(_pr(10, "fix/10")), load_judgements(tmp_path / "judgements.yaml"))
    assert REPO not in out["queue_operator"]  # voided this pass, label off
    out = _read(driver, _facts(_pr(10, "fix/10")), load_judgements(tmp_path / "judgements.yaml"))

    comments = [w[1][1] for w in forge.writes if w[0] == "comment"]
    assert len(comments) == 2 and H1 in comments[0] and H2 in comments[1]
    assert "pid-2222" in comments[1]
    assert _approvals(tmp_path)[-1].head == H2 and _approvals(tmp_path)[-1].voided_at is None
    assert out["queue_operator"][REPO][0][0].head == H2


class _CommentsOffForge(Forge):
    def read_file(self, repo: str, path: str) -> str:
        return "forge:\n  comments: off\n"


def test_preapproval_does_nothing_while_forge_comments_are_off(tmp_path: Path) -> None:
    forge = _CommentsOffForge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)

    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []  # no comment, label or record
    (said,) = driver.warned
    assert "not preapproved" in said and "comments" in said
    assert driver._queue_again == {REPO}  # the policy may have failed to be read


def test_each_cause_and_each_pr_of_a_preapproval_refusal_is_said_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#2254: a failed policy read silenced the real one, and one PR another."""
    from fr.triage import approval

    forge = Forge()
    forge.view(10)
    forge.view(11)
    judgements = _state(tmp_path, _request(10, preapproved=True), _request(11, preapproved=True))
    driver = Driver(tmp_path, forge)
    facts = _facts(_pr(10, "fix/10"), _pr(11, "fix/11"))
    for why in ("the forge timed out", "forge.labels: off", "forge.labels: off"):
        monkeypatch.setattr(approval, "_labels_off", lambda *a, why=why: why)
        _read(driver, facts, judgements)
    monkeypatch.setattr(approval, "_labels_off", lambda *a: None)
    for held in ("read", "triage", "triage"):
        forge.trust_perms = {"operator": held}
        _read(driver, facts, judgements)

    assert forge.writes == []
    for n in (10, 11):
        mine = [w for w in driver.warned if w.startswith(f"{REPO}#{n} ")]
        assert len(mine) == 4, driver.warned
        for cause, said in zip(("timed out", "labels: off", "holds read", "holds triage"), mine,
                               strict=True):  # fmt: skip
            assert cause in said


def test_preapproval_writes_nothing_in_a_dry_run(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10)
    judgements = _state(tmp_path, _request(10, preapproved=True))

    _read(Driver(tmp_path, forge, yes=False), _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []


def test_a_preapproved_batch_pr_records_the_batch_approval_at_the_vetted_head(
    tmp_path: Path,
) -> None:
    forge = Forge()
    forge.view(17)
    judgements = _state(tmp_path, _request(17, preapproved=True), batch_pr=True)

    out = _read(Driver(tmp_path, forge), _facts(_pr(17, "feat/batch-a")), judgements)

    assert ("labels", (17, ["approved-fr"], [])) in forge.writes
    assert _approvals(tmp_path) == []  # no queue event: the batch holds its approval
    (event,) = _batch_approvals(tmp_path)  # p2-r1: in the same pass, at the vetted head
    assert event.pr == 17 and event.head == H1 and event.patch_id == "pid-1111"
    assert REPO not in out["queue_operator"]


def test_a_push_between_the_preapproval_and_the_next_settle_voids_a_batch_approval(
    tmp_path: Path,
) -> None:
    """p2-r1: the batch's settle runs at the start of the NEXT pass. A session push to H2
    between the label and that settle must void, never be recorded approved at H2."""
    from fr.commands.triage_batch_cmd import event_writer
    from fr.triage.approval import Unlabelled, settle_approvals

    forge = Forge()
    forge.view(17)
    facts = _facts(_pr(17, "feat/batch-a"))
    _read(Driver(tmp_path, forge), facts, _state(tmp_path, _request(17, preapproved=True),
                                                 batch_pr=True))  # fmt: skip
    comment = next(w[1][1] for w in forge.writes if w[0] == "comment")
    assert H1 in comment

    forge.views[17]["head_oid"] = H2  # the session pushes; the label stays on
    batch = load_judgements(tmp_path / "judgements.yaml").batches[0]
    verdicts = settle_approvals(
        forge, event_writer(tmp_path, facts), REPO, [(batch, 17)], lambda _: None,
        now=datetime(2026, 11, 24, 12, tzinfo=UTC),
        patch_id_of=Driver(tmp_path, forge)._patch_id_of(facts, REPO),
    )  # fmt: skip

    assert verdicts == {"a": Unlabelled()}
    assert ("labels", (17, [], ["approved-fr"])) in forge.writes
    approvals = _batch_approvals(tmp_path)
    assert approvals[-1].head == H1 and approvals[-1].voided_at == H2
    assert all(e.head != H2 or e.voided_at for e in approvals)


def test_a_failed_audit_comment_leaves_no_label_and_no_approval(tmp_path: Path) -> None:
    """p2-r1: the audit comment goes first. A comment the forge refuses leaves no label, so
    the next pass cannot read the label as a first approval at an unvetted head."""
    import pytest
    from fr.gh import GhError

    forge = Forge()
    forge.view(10)

    def refuse(repo: str, n: int, body: str) -> None:
        raise GhError("HTTP 502")

    forge.comment_pr = refuse  # type: ignore[method-assign]
    judgements = _state(tmp_path, _request(10, preapproved=True))

    with pytest.raises(GhError):
        _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and forge.views[10]["labels"] == []
    assert _approvals(tmp_path) == []
    forge.views[10]["head_oid"] = H2  # a push before the next pass
    del forge.comment_pr
    out = _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10", head=H2)),
                load_judgements(tmp_path / "judgements.yaml"))  # fmt: skip
    ((_, (_, body)),) = [w for w in forge.writes if w[0] == "comment"]
    assert H2 in body  # the head it approves is the head the audit comment names
    assert _approvals(tmp_path)[-1].head == H2
    assert out["queue_operator"][REPO][0][0].head == H2


def test_a_preapproved_operator_pr_is_recorded_before_it_is_labelled(tmp_path: Path) -> None:
    """p2-r1: the approval event is written in the preapproval itself, before the label: a
    label fr adds never stands without the approval naming the head the comment names."""
    forge = Forge()
    forge.view(10)
    seen: list[int] = []
    edit = forge.edit_issue_labels

    def edit_after_record(repo: str, n: int, *, add: frozenset[str],
                          remove: frozenset[str]) -> None:  # fmt: skip
        seen.append(len(_approvals(tmp_path)))
        edit(repo, n, add=add, remove=remove)

    forge.edit_issue_labels = edit_after_record  # type: ignore[method-assign]
    judgements = _state(tmp_path, _request(10, preapproved=True))

    _read(Driver(tmp_path, forge), _facts(_pr(10, "fix/10")), judgements)

    assert seen == [1]
    assert [w[0] for w in forge.writes] == ["comment", "labels"]
    (event,) = _approvals(tmp_path)
    assert event.head == H1 and event.patch_id == "pid-1111"


def test_a_batch_pr_with_a_conflict_event_at_its_head_is_not_preapproved(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(17)
    judgements = _state(tmp_path, _request(17, preapproved=True), batch_pr=True)
    batch = judgements.batches[0]
    conflict = {"kind": "conflict", "at": "2026-11-24T09:10:00Z", "head": H1, "paths": ["a.py"],
                "delivered": "session"}  # fmt: skip
    doc = yaml.safe_load((tmp_path / "judgements.yaml").read_text())
    doc["batches"][0]["events"].append(conflict)
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    assert batch.id == "a"

    _read(Driver(tmp_path, forge), _facts(_pr(17, "feat/batch-a")),
          load_judgements(tmp_path / "judgements.yaml"))  # fmt: skip

    assert forge.writes == []


# ------------------------------------------------------------------ lens review


def test_preapproval_skips_a_pr_whose_merge_state_is_dirty(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, merge_state="DIRTY")
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)

    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []
    assert any("conflicting" in w for w in driver.warned)


def test_preapproval_refuses_a_pr_whose_base_moved_off_the_default_branch(tmp_path: Path) -> None:
    """Hardening (lens security): the base is re-checked at use time, not only at `add`."""
    forge = Forge()
    forge.view(10, base_ref="release")
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)

    _read(driver, _facts(_pr(10, "fix/10")), judgements)
    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []
    (said,) = {w for w in driver.warned if "base" in w}
    assert "'release'" in said and "'main'" in said


def test_a_skipped_repos_added_prs_stay_pending_from_the_state_alone(tmp_path: Path) -> None:
    """l-errors-r1: a repo the pass skipped (unread, carried) still holds its added PRs as
    pending, read from the judgements with no forge read: a drive cannot read done over one."""
    forge = Forge()  # no views: a pr_view would raise
    land = {"kind": "queue_land", "at": AT, "entries": [{"pr": 13, "kind": "operator"}],
            "main": MAIN}  # fmt: skip
    queues = [{"repo": REPO, "wave": None, "scope": scope_id(_scope(REPO, None)), "base": MAIN,
               "events": [{"kind": "queue_open", "at": AT}, land]}]  # fmt: skip
    judgements = _state(tmp_path, _request(10), _request(13), _request(17), _request(18),
                        _request(18, kind="queue_remove", at="2026-11-24T11:00:00Z"),
                        queues=queues, batch_pr=True)  # fmt: skip
    facts = _facts(_pr(10, "fix/10"), _pr(13, "fix/13"), _pr(17, "feat/batch-a"))

    out = operator_reads(Driver(tmp_path, forge), facts, judgements, {"a": REPO}, (REPO,))

    assert out["queue_pending"] == {REPO: {"operator#10": datetime(2026, 11, 24, 10, tzinfo=UTC)}}
    assert out["queue_operator"] == {} and forge.writes == []


def test_a_trust_refused_added_pr_is_named_as_refused(tmp_path: Path) -> None:
    """l-errors-r2: the planner gives a refused entry its Need at once."""
    forge = Forge()
    forge.view(11)
    forge.view(12)
    judgements = _state(tmp_path, _request(11), _request(12))
    facts = _facts(_pr(11, "fix/11", cross=True), _pr(12, "fix/12", author="mallory"))

    out = _read(Driver(tmp_path, forge), facts, judgements)

    refused = out["queue_refused"][REPO]
    assert set(refused) == {"operator#11", "operator#12"}
    assert all(refused.values())


# ------------------------------------------------- queue-overlap-authority §B: the PR's files


def test_an_operator_entry_carries_its_collected_prs_files(tmp_path: Path) -> None:
    """Spec 2026-11-29-queue-overlap-authority R3, §B: the planner orders by the files an
    entry's PR changes, so an operator entry's `LivePr` carries the collected PR's."""
    forge = Forge()
    forge.view(10, labels=("approved-fr",))
    judgements = _state(tmp_path, _request(10))
    pr = _pr(10, "fix/10").model_copy(update={"files": ["a.py", "pkg/b.py"]})

    out = _read(Driver(tmp_path, forge), _facts(pr), judgements)

    ((live, _),) = out["queue_operator"][REPO]
    assert live.files == ("a.py", "pkg/b.py")


# ----------------- the change fragment (spec 2026-12-batch-release-fragment-pin R6, R9)


class _Fragments:
    def __init__(self, now: object) -> None:
        self._now = now

    def now(self, pr: int, head: object) -> object:
        return self._now

    def at(self, pr: int, head: object, when: object) -> object:
        return self._now


def test_a_preapproval_records_the_fragments_digest(tmp_path: Path) -> None:
    forge = Forge()
    forge.view(10, head_repo=REPO)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)
    driver.fragments = _Fragments("d" * 64)
    driver._told = {(REPO, "operator#10"): "old", (REPO, "operator#11"): "kept"}

    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert driver._told == {(REPO, "operator#11"): "kept"}  # what it wrote is told again

    (event,) = _approvals(tmp_path)
    assert (event.head, event.patch_id, event.fragment) == (H1, "pid-1111", "d" * 64)


def test_a_preapproval_whose_fragment_cannot_be_read_waits(tmp_path: Path) -> None:
    from fr.triage.approved_fragment import Unread

    forge = Forge()
    forge.view(10, head_repo=REPO)
    judgements = _state(tmp_path, _request(10, preapproved=True))
    driver = Driver(tmp_path, forge)
    driver.fragments = _Fragments(Unread("HTTP 502"))

    _read(driver, _facts(_pr(10, "fix/10")), judgements)

    assert forge.writes == [] and _approvals(tmp_path) == []
    assert any("change fragment cannot be read: HTTP 502" in w for w in driver.warned)


# ------------------------------------------- a repo with an approvers list (R4)

PRE, LABEL = "preapproved-fr", "approved-fr"


class ListedForge(Forge):
    """Who last added each label: `op` approves, `sam` is a session, fr acts as `robot`. A
    label fr adds is `robot`'s from the next read of the events."""

    trust_adder = "robot"

    def __init__(self, **adders: str) -> None:
        super().__init__()
        self.adders = {k.replace("_", "-"): v for k, v in adders.items()}
        self.events_error: Exception | None = None
        self.pushes: Any = None  # `head_changes`' answer or error; None: the fake's own
        self.me = "robot"
        self.comments: list[dict[str, Any]] = []
        self.created: list[str] = []
        self.repo_labels = {LABEL, "ready-fr", PRE}

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        if self.events_error is not None:
            raise self.events_error
        at = "2026-11-29T00:00:00Z"
        return [
            {"event": "labeled", "label": x, "actor": who, "created_at": at}
            for x, who in self.adders.items()
        ]

    def edit_issue_labels(self, repo: str, n: int, *, add: frozenset[str],
                          remove: frozenset[str]) -> None:  # fmt: skip
        super().edit_issue_labels(repo, n, add=add, remove=remove)
        self.adders.update(dict.fromkeys(add, self.me))

    def viewer_login(self) -> str:
        return self.me

    def head_changes(self, repo: str, number: int) -> Any:
        if isinstance(self.pushes, Exception):
            raise self.pushes
        return super().head_changes(repo, number) if self.pushes is None else self.pushes

    def comment_pr(self, repo: str, n: int, body: str) -> None:
        super().comment_pr(repo, n, body)
        self.comments.append({"author": self.me, "body": body})

    def label_exists(self, repo: str, name: str) -> bool:
        return name in self.repo_labels

    def ensure_labels(self, repo: str, labels: Any) -> None:
        self.created += [x.name for x in labels]
        self.repo_labels |= {x.name for x in labels}


class ListedDriver(Driver):
    """The reader is the pass's own (`WaveDriver.trust`): `new_pass` starts the next one."""

    reader: Any = None
    approvers: tuple[str, ...] = ("op",)

    def trust(self, facts: Any, repo: str) -> Any:
        from fr.triage.label_trust import TrustReader

        if self.reader is None:
            approvers = facts.config_for(repo).approvers
            self.reader = TrustReader(self.forge, repo, approvers=approvers)
        return self.reader


def _listed_facts(*prs: PullRequest, approvers: tuple[str, ...] = ("op",)) -> Facts:
    config = {REPO: TriageConfig(approvers=list(approvers))}
    return _facts(*prs).model_copy(update={"config": config})


def _pass(driver: ListedDriver, tmp_path: Path, *prs: PullRequest) -> dict[str, Any]:
    driver.reader, driver._label_seen = None, set()
    facts = _listed_facts(*(prs or (_pr(10, "fix/10"),)), approvers=driver.approvers)
    return _read(driver, facts, load_judgements(tmp_path / "judgements.yaml"))


@pytest.mark.parametrize(
    ("adders", "labels", "error", "said"),
    [
        ({}, (), None, "carries no preapproved-fr label"),
        ({"preapproved_fr": "sam"}, (PRE,), None, "sam"),
        ({"preapproved_fr": "robot"}, (PRE,), None, "robot"),
        ({"preapproved_fr": "op"}, (PRE,), RuntimeError("HTTP 502"), "HTTP 502"),
    ],
    ids=["none", "session", "fr", "unread"],
)
def test_with_a_list_preapproval_without_the_approvers_label_does_nothing(
    tmp_path: Path, adders: dict[str, str], labels: tuple[str, ...], error: Any, said: str
) -> None:
    forge = ListedForge(**adders)
    forge.events_error = error
    forge.view(10, labels=labels)
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)

    for _ in range(2):
        out = _pass(driver, tmp_path)
        assert REPO not in out["queue_operator"]
    assert forge.writes == [] and _approvals(tmp_path) == []
    (line,) = driver.warned  # once per head
    assert said in line and "not approved" in line


def test_with_a_list_a_preapproval_with_the_approvers_label_approves_and_renews(
    tmp_path: Path,
) -> None:
    forge = ListedForge(preapproved_fr="op")
    forge.view(10, labels=(PRE,))
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)

    out = _pass(driver, tmp_path)
    ((live, _),) = out["queue_operator"][REPO]
    assert live.head == H1 and [e.head for e in _approvals(tmp_path)] == [H1]
    assert [w[0] for w in forge.writes] == ["comment", "labels"]
    assert "preapproved-fr" in forge.writes[0][1][1]
    # fr's own label counts with that record on the next pass too, with nothing written
    assert REPO in _pass(driver, tmp_path)["queue_operator"] and len(forge.writes) == 2

    # a push that changes the diff voids it, and the next green head is approved again
    forge.view(10, head=H2, labels=(PRE, LABEL))
    assert REPO not in _pass(driver, tmp_path, _pr(10, "fix/10", head=H2))["queue_operator"]
    assert _approvals(tmp_path)[-1].voided_at == H2
    out = _pass(driver, tmp_path, _pr(10, "fix/10", head=H2))
    ((live, _),) = out["queue_operator"][REPO]
    assert live.head == H2 and _approvals(tmp_path)[-1].head == H2


def test_with_a_list_removing_preapproved_fr_ends_the_approval(tmp_path: Path) -> None:
    forge = ListedForge(preapproved_fr="op")
    forge.view(10, labels=(PRE,))
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)
    _pass(driver, tmp_path)
    forge.views[10]["labels"].remove(PRE)
    writes = len(forge.writes)

    out = _pass(driver, tmp_path)

    assert REPO not in out["queue_operator"] and len(forge.writes) == writes
    assert _approvals(tmp_path)[-1].voided_at == H1
    assert LABEL in forge.views[10]["labels"]


def test_with_a_list_a_label_that_counts_needs_no_preapproval(tmp_path: Path) -> None:
    forge = ListedForge(approved_fr="op")
    forge.view(10, labels=(LABEL,))
    _state(tmp_path, _request(10))
    assert REPO in _pass(ListedDriver(tmp_path, forge), tmp_path)["queue_operator"]
    assert forge.writes == []


def test_with_a_list_a_preapproved_batch_pr_is_recorded_in_its_batch(tmp_path: Path) -> None:
    forge = ListedForge(preapproved_fr="op", approved_fr="sam")
    forge.view(17, labels=(LABEL, PRE))
    _state(tmp_path, _request(17, preapproved=True), batch_pr=True)
    driver = ListedDriver(tmp_path, forge)
    (batch,) = load_judgements(tmp_path / "judgements.yaml").batches
    driver._told = {(REPO, batch.id): "old"}
    _pass(driver, tmp_path, _pr(17, "feat/batch-a"))
    assert driver._told == {}
    assert [e.head for e in _batch_approvals(tmp_path)] == [H1]
    assert forge.adders[LABEL] == "sam" and [w[0] for w in forge.writes] == ["comment"]


def test_the_label_the_approver_needs_is_created_in_the_repo_only(tmp_path: Path) -> None:
    forge = ListedForge()
    forge.repo_labels = {LABEL, "ready-fr"}
    forge.view(10)
    _state(tmp_path, _request(10, preapproved=True))
    _pass(ListedDriver(tmp_path, forge, yes=False), tmp_path)
    assert forge.created == []  # a preview writes nothing
    _pass(ListedDriver(tmp_path, forge), tmp_path)
    assert forge.created == [PRE] and forge.writes == []


@pytest.mark.parametrize("own_listed", [True, False])
def test_the_audit_comment_says_how_the_approval_really_ends(
    tmp_path: Path, own_listed: bool
) -> None:
    forge = ListedForge(preapproved_fr="op")
    forge.view(10, labels=(PRE,))
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)
    driver.approvers = ("op", "Robot") if own_listed else ("op",)
    _pass(driver, tmp_path)
    (comment,) = forge.comments
    assert ("remove `approved-fr`" in comment["body"]) is own_listed
    forge.views[10]["labels"].remove(PRE)
    assert (REPO in _pass(driver, tmp_path)["queue_operator"]) is own_listed


@pytest.mark.parametrize("adder", ["sam", "robot"])
@pytest.mark.parametrize("planted", [False, True], ids=["label", "label-and-record"])
def test_with_a_list_a_label_that_is_on_is_left_as_it_is(
    tmp_path: Path, planted: bool, adder: str
) -> None:
    """The preapproval counts by the driver's own record, whoever added `approved-fr`."""
    forge = ListedForge(preapproved_fr="op", approved_fr=adder)
    forge.view(10, labels=(LABEL, PRE))
    queues = [{"repo": REPO, "wave": None, "scope": scope_id(_scope(REPO, None)), "base": MAIN,
               "events": [{"kind": "queue_open", "at": AT},
                          {"kind": "approval", "at": AT, "entry": {"pr": 10, "kind": "operator"},
                           "head": H1, "patch_id": "pid-1111"}]}]  # fmt: skip
    _state(tmp_path, _request(10, preapproved=True), queues=queues if planted else None)
    driver = ListedDriver(tmp_path, forge)
    if not planted:  # its own checks come first
        forge.checks[10] = [{"name": "ci", "bucket": "pending"}]
        assert REPO not in _pass(driver, tmp_path)["queue_operator"] and forge.writes == []
        forge.checks[10] = [{"name": "ci", "bucket": "pass"}]

    for _ in range(2):
        assert REPO in _pass(driver, tmp_path)["queue_operator"]
    assert [w[0] for w in forge.writes] == ([] if planted else ["comment"])
    assert [e.head for e in _approvals(tmp_path)] == [H1] and forge.adders[LABEL] == adder
    assert all("fr added `approved-fr`" not in c["body"] for c in forge.comments)


@pytest.mark.parametrize("order", ["same-time", "none-before", "unread", "no-record"])
def test_an_approvers_label_whose_order_cannot_be_told_does_not_stop_the_preapproval(
    tmp_path: Path, order: str
) -> None:
    forge = ListedForge(preapproved_fr="op", approved_fr="op")
    forge.view(10, labels=(LABEL, PRE))
    if order == "unread":
        forge.pushes = RuntimeError("HTTP 503")
    elif order == "no-record":
        forge.pushes = UnsupportedForgeOperation("head_changes", "glab")
    else:
        at = "2026-11-29T00:00:00Z" if order == "same-time" else "2026-11-30T00:00:00Z"
        forge.pushes = [HeadChange(at, "", H1, False)]
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)
    for _ in range(2):
        assert REPO in _pass(driver, tmp_path)["queue_operator"]
    assert [w[0] for w in forge.writes] == ["comment"] and forge.adders[LABEL] == "op"


def test_an_approvers_own_approval_is_not_approved_again(tmp_path: Path) -> None:
    forge = ListedForge(preapproved_fr="op", approved_fr="op")
    forge.view(10, labels=(LABEL, PRE))
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)
    assert REPO in _pass(driver, tmp_path)["queue_operator"]
    forge.pushes = RuntimeError("HTTP 503")  # the record decides while preapproved-fr counts
    assert REPO in _pass(driver, tmp_path)["queue_operator"]
    assert forge.writes == [] and len(_approvals(tmp_path)) == 1


def test_an_entry_held_on_an_unread_fragment_is_told_to_the_planner(tmp_path: Path) -> None:
    """Review p1-r11: its record stands and is not judged, so its train must stay as it is."""
    from fr.triage.approval import Held
    from fr.triage.approved_fragment import Unread as FragmentUnread

    forge = Forge()
    forge.view(10, labels=("approved-fr",), head_repo=REPO)
    judgements = _state(tmp_path, _request(10))
    driver = Driver(tmp_path, forge)
    driver.fragments = _Fragments("d" * 64)
    _read(driver, _facts(_pr(10, "fix/10")), judgements)
    driver.fragments = _Fragments(FragmentUnread("HTTP 502"))

    out = _read(driver, _facts(_pr(10, "fix/10")), load_judgements(tmp_path / "judgements.yaml"))

    _, held = out["operator_approvals"][REPO]["operator#10"]
    assert isinstance(held, Held) and "HTTP 502" in held.why
    assert REPO not in out["queue_operator"] and len(_approvals(tmp_path)) == 1


def test_an_unread_answer_leaves_an_operator_entry_and_tells_the_planner(tmp_path: Path) -> None:
    """The queue keeps the entry's train on it, and a preapproval writes no new approval."""
    forge = ListedForge(preapproved_fr="op", approved_fr="op")
    forge.view(10, labels=(LABEL, PRE))
    _state(tmp_path, _request(10, preapproved=True))
    driver = ListedDriver(tmp_path, forge)
    _, first = _pass(driver, tmp_path)["operator_approvals"][REPO]["operator#10"]
    assert is_approved(first)
    forge.view(10, head=H2, labels=(LABEL, PRE))
    forge.pushes = RuntimeError("HTTP 503")

    out = _pass(driver, tmp_path, _pr(10, "fix/10", head=H2))

    assert "HTTP 503" in unread_why(out["operator_approvals"][REPO]["operator#10"][1])
    assert REPO not in out["queue_operator"] and forge.writes == []
    assert [(e.head, e.voided_at) for e in _approvals(tmp_path)] == [(H1, None)]


@pytest.mark.parametrize("batch", [False, True], ids=["entry", "batch"])
@pytest.mark.parametrize(
    ("fails", "on"),
    [("comment", False), ("record", False), ("label", False), ("comment", True), ("record", True)],
)
def test_a_failed_write_of_a_preapproval_recovers_on_the_next_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str, on: bool, batch: bool
) -> None:
    n, branch = (17, "feat/batch-a") if batch else (10, "fix/10")
    recorded = _batch_approvals if batch else _approvals
    forge = ListedForge(preapproved_fr="op")
    forge.view(n, labels=(PRE, LABEL) if on else (PRE,))
    if on:
        forge.adders[LABEL] = "sam"
    _state(tmp_path, _request(n, preapproved=True), batch_pr=batch)
    driver = ListedDriver(tmp_path, forge)

    def fail(*a: Any, **kw: Any) -> Any:
        raise GhError("HTTP 502")

    with monkeypatch.context() as m:
        if fails == "comment":
            m.setattr(forge, "comment_pr", fail)
        elif fails == "label":
            m.setattr(forge, "edit_issue_labels", fail)
        else:
            m.setattr(operator_entries, "_approver", lambda *a: fail)
        with pytest.raises(GhError):
            _pass(driver, tmp_path, _pr(n, branch))
    restarted = ListedDriver(tmp_path, forge)
    out = _pass(restarted, tmp_path, _pr(n, branch))
    assert batch or REPO in out["queue_operator"]
    assert LABEL in forge.views[n]["labels"]
    assert recorded(tmp_path)[-1].head == H1 and recorded(tmp_path)[-1].voided_at is None


def test_two_drivers_with_a_login_each_write_nothing_in_turn(tmp_path: Path) -> None:
    forge = ListedForge(preapproved_fr="op")
    forge.view(10, labels=(PRE,))
    homes = {"robot": tmp_path / "a", "other": tmp_path / "b"}
    drivers = {}
    for me, home in homes.items():
        home.mkdir()
        _state(home, _request(10, preapproved=True))
        drivers[me] = ListedDriver(home, forge)
    for turn in range(3):
        for me, home in homes.items():
            forge.me = me
            assert REPO in _pass(drivers[me], home)["queue_operator"]
        if turn == 0:
            settled = len(forge.writes)
    assert len(forge.writes) == settled == 3  # a comment each, one label
    assert forge.adders[LABEL] == "robot"
    forge.views[10]["labels"].remove(PRE)
    for me, home in homes.items():
        forge.me = me
        assert REPO not in _pass(drivers[me], home)["queue_operator"]
        assert _approvals(home)[-1].voided_at == H1
    assert len(forge.writes) == settled
