"""The wave driver reads a landed batch's typed obligations (spec 2026-12-batch-workflow-solo
§D, R13): what its PR's trusted markers still owe at its landing holds an `after` on it (ops
instances only) and its close-out (every post-merge instance), whatever its labels say; an
unread PR is unknown, never met."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fr.triage import wave_driver_reach, wave_driver_snapshot
from fr.triage.batch import Obligations, Unread
from fr.triage.batch_drive import drive_pass, is_gated
from fr.triage.label_trust import TrustReader
from fr.verification.labels import Qualifier, gate_pass_comment
from fr.verification.lifecycle import Owed, owed_marker

from tests.unit.test_triage_batch_drive import _batch, _dispatched, _kinds, _proven, _snap
from tests.unit.test_triage_exit_gates_drive import _landed, _ledger
from tests.unit.triage_board_fixtures import batch as mk_batch
from tests.unit.triage_board_fixtures import dispatch, facts, issue, j, judgements, pr

DIGEST = "a" * 64
LANDING = "c" * 40
OWED = owed_marker(Owed("r1", DIGEST, False, ("ops-post@prod", "tester")))


def _comment(body: str, author: str = "maintainer") -> dict[str, Any]:
    return {"author": author, "association": "MEMBER", "id": 1, "body": body}


def _pass(gate: str, landing: str = LANDING, run: str = "r1") -> dict[str, Any]:
    return _comment(gate_pass_comment(gate, "walked", qualifier=Qualifier(run, landing, DIGEST)))


class Client:
    """The forge as the driver's client: the merged PR's comments and head, and who holds
    write permission (`maintainer` does, anyone else only reads)."""

    def __init__(self, comments: list[dict[str, Any]] | Exception) -> None:
        self.comments = comments
        self.views = 0

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        if isinstance(self.comments, Exception):
            raise self.comments
        return list(self.comments)

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.views += 1
        return {"head_oid": LANDING}

    def repo_permission(self, repo: str, login: str) -> str:
        return "write" if login == "maintainer" else "read"


class Driver:
    """The snapshot section's own reads over a fake client: the ports the driver passes."""

    _lifecycles = wave_driver_snapshot.SnapshotMixin._lifecycles
    _lifecycle_of = wave_driver_snapshot.SnapshotMixin._lifecycle_of
    pr_lifecycle = wave_driver_reach.ReachMixin.pr_lifecycle

    def __init__(self, client: Client) -> None:
        self._client = client
        self.ports = SimpleNamespace(read_comments=lambda c, r, n: c.list_issue_comments(r, n))

    def client(self, facts: Any, repo: str) -> Client:
        return self._client

    def trust(self, facts: Any, repo: str) -> TrustReader:
        return TrustReader(self._client, repo)


def _world(*, closed: bool = False) -> tuple[Any, Any]:
    """Batch m merged (PR #10; collect reads no head for a merged PR, so its landing is the
    forge's), batch w waits on it (`after`)."""
    merged = pr(10, "feat/batch-m", state="MERGED", merged_at="2026-12-12T10:00:00Z", labels=[],
                head_oid="")  # fmt: skip
    events = [dispatch("m")]
    if closed:
        events.append({"kind": "closeout", "at": "2026-12-12T11:00:00Z", "runner": "fake",
                       "handle": "h", "archived": 12})  # fmt: skip
    f = facts([issue(1, prs=[merged]), issue(2)], schema=13)
    jd = judgements(
        {"widgets#1": j(1), "widgets#2": j(1)},
        [mk_batch("m", [1], wave=1, events=events), mk_batch("w", [2], wave=2, after=["m"])],
    )
    return f, jd


def _read(comments: list[dict[str, Any]] | Exception, *, closed: bool = False) -> tuple[Any, Any]:
    f, jd = _world(closed=closed)
    driver = Driver(Client(comments))
    return driver._lifecycles(f, jd.batches, {"m": "merged", "w": "proposed"})  # type: ignore[arg-type]


def test_owed_instances_hold_the_dependency_and_the_closeout_whatever_the_labels() -> None:
    dep, close = _read([_comment(OWED)])
    assert dep == {"m": "its post-merge ops are owed: ops-post@prod (r1) not passed"}
    assert close == {"m": "post-merge passes are owed: ops-post@prod (r1), tester (r1)"}


def test_an_ops_pass_meets_the_dependency_and_the_closeout_waits_for_tester() -> None:
    dep, close = _read([_comment(OWED), _pass("ops-post@prod")])
    assert dep == {"m": ""}
    assert close == {"m": "post-merge passes are owed: tester (r1)"}
    dep, close = _read([_comment(OWED), _pass("ops-post@prod"), _pass("tester")])
    assert dep == {"m": ""} and close == {"m": ""}


def test_a_pass_for_another_landing_or_run_or_from_a_reader_credits_nothing() -> None:
    for stray in (
        _pass("ops-post@prod", landing="d" * 40),
        _pass("ops-post@prod", run="r2"),
        {**_pass("ops-post@prod"), "author": "drive-by", "association": "NONE"},
    ):
        dep, _ = _read([_comment(OWED), stray])
        assert dep["m"].startswith("its post-merge ops are owed"), stray


def test_obligations_from_an_untrusted_author_are_no_obligations() -> None:
    dep, close = _read([_comment(OWED, author="drive-by") | {"association": "NONE"}])
    assert dep == {"m": ""} and close == {"m": ""}


def test_an_unread_pr_is_unknown_and_a_closed_out_batch_is_not_read() -> None:
    dep, close = _read(RuntimeError("HTTP 502"))
    assert dep == {"m": Unread("HTTP 502")} and close == {"m": None}  # with its cause
    dep, close = _read(RuntimeError("never read"), closed=True)
    assert dep == {"m": Unread("never read")} and close == {}  # the close-out is done


# ------------------------------------------- delivery publishes them, labels or not


class Delivering(Client):
    """The PR delivery syncs: labels, and comments fr posts as `maintainer`. *labels*:
    `None` while the forge can label a PR, else what it raises."""

    def __init__(self, labels: Exception | None = None) -> None:
        super().__init__([])
        self.labels_fail = labels

    def viewer_login(self) -> str:
        return "maintainer"

    def comment_pr(self, repo: str, number: int, body: str) -> None:
        assert isinstance(self.comments, list)
        self.comments.append(_comment(body))

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        if self.labels_fail is not None:
            raise self.labels_fail
        return {"head_oid": LANDING, "labels": []}

    def ensure_labels(self, repo: str, labels: Any) -> None:
        pass

    def edit_pr_labels(self, repo: str, number: int, add: Any, remove: Any) -> None:
        pass


def _deliver(
    monkeypatch: Any,
    client: Delivering,
    off: set[str],
    origin: str | None,
    *,
    stealth: bool = False,
) -> Any:
    """`deliver`'s label sync of an owing schema-2 run, with the settings in *off* turned off
    and *origin* the checkout's forge repo (None: no `origin` remote), under *stealth* or not."""
    from pathlib import Path

    from fr.run.deliver import deliver_label_sync

    gates = frozenset({"ops-post@prod", "tester"})
    exit_ = SimpleNamespace(gates=gates, kinds=frozenset(), remap_problem=None)
    monkeypatch.setattr("fr.verification.exit.run_exit", lambda *a, **k: exit_)
    monkeypatch.setattr(
        "fr.verification.lifecycle.run_owed",
        lambda *a: Owed("r1", DIGEST, False, ("ops-post@prod", "tester")),
    )
    monkeypatch.setattr(
        "fr.settings.ledger_block",
        lambda root, kind: f"forge.{kind} is off" if kind in off else None,
    )
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: origin)
    monkeypatch.setattr("fr.verification.labels.client_for", lambda root: client)
    monkeypatch.setattr("fr.placement.forge_guard.in_stealth", lambda root=None: stealth)
    state = SimpleNamespace(run="r1", workflow="fr-debugging@2", branch="fix/x")
    warned: list[Any] = []
    deliver_label_sync(Path("."), state, "10", "r1", "fr run resolve r1", warned.append)  # type: ignore[arg-type]
    return warned


def test_an_owing_run_publishes_its_obligations_with_labels_off_and_the_driver_holds(
    monkeypatch: Any,
) -> None:
    """l-errors-r2, l-tests-r1: labels off, or a forge that cannot label a PR, still publish
    the obligations marker, and the driver's dependency and close-out joins hold on it."""
    from fr.ghclient import UnsupportedForgeOperation

    for client, off in (
        (Delivering(), {"labels"}),
        (Delivering(UnsupportedForgeOperation("pr_view", "tea")), set()),
    ):
        _deliver(monkeypatch, client, off, "o/r")
        assert isinstance(client.comments, list) and len(client.comments) == 1
        f, jd = _world()
        stages = {"m": "merged", "w": "proposed"}
        dep, close = Driver(Client(client.comments))._lifecycles(f, jd.batches, stages)  # type: ignore[arg-type]
        assert dep == {"m": "its post-merge ops are owed: ops-post@prod (r1) not passed"}
        assert close == {"m": "post-merge passes are owed: ops-post@prod (r1), tester (r1)"}


def test_an_owing_run_whose_obligations_cannot_be_published_holds_delivery(
    monkeypatch: Any,
) -> None:
    """Comments off as well, or no forge to ask: delivery refuses (exit 2) naming why, and
    nothing is posted, rather than delivering a run nothing could ever pass."""
    import pytest
    from fr.run.verdict import RunRefusal

    for off, origin in (({"labels", "comments"}, "o/r"), (set(), None)):
        client = Delivering()
        with pytest.raises(RunRefusal) as held:
            _deliver(monkeypatch, client, off, origin)
        said = " ".join(line.text for line in held.value.lines)
        assert "owes ops-post@prod, tester" in said and "cannot be published" in said, said
        assert client.comments == []
    # stealth: the target takes no comment (R7), so delivery neither posts nor holds on it
    client = Delivering()
    _deliver(monkeypatch, client, {"labels", "comments"}, "o/r", stealth=True)
    assert client.comments == []


# ------------------------------------------------------------- the pure pass reads them


def test_typed_obligations_hold_the_closeout_whatever_the_labels() -> None:
    passed = _ledger("gate:tester", "gate:tester-passed")  # the label says passed
    owed = _landed(ledgers=passed, closeout_lifecycle={"b1": "post-merge passes are owed: x"})
    assert is_gated(owed.batches[0], owed)
    plan = drive_pass(owed)
    assert ("closeout-fr", "b1") not in _kinds(plan.actions) and plan.summary.gated == 1
    unread = _landed(ledgers=passed, closeout_lifecycle={"b1": None})
    assert is_gated(unread.batches[0], unread)
    done = _landed(ledgers=passed, closeout_lifecycle={"b1": ""})
    assert ("closeout-fr", "b1") in _kinds(drive_pass(done).actions)


def test_typed_ops_obligations_hold_an_after_and_an_unread_one_too() -> None:
    batches = [_dispatched("base", 1), _batch("child", 2, after=["base"])]
    stages = {"base": "merged", "child": "proposed"}

    def plan(lifecycle: Obligations) -> Any:
        snap = _snap(batches, stages, released=frozenset({"base"}), existing=frozenset(),
                     dep_lifecycle={"base": lifecycle}, **_proven("child"))  # fmt: skip
        return drive_pass(snap)

    assert ("dispatch", "child") not in _kinds(plan("its post-merge ops are owed: x").actions)
    assert ("dispatch", "child") not in _kinds(plan(Unread("HTTP 502")).actions)
    assert ("dispatch", "child") in _kinds(plan("").actions)
