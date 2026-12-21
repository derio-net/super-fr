"""Qualified lifecycle passes and their joins (spec 2026-12-batch-workflow-solo §D, R11-R13):
two runs owing one instance on one PR, a pass bound to another run, landing or declaration,
a removed label, the ops dependency and close-out joins, the pre release bound to the
reviewed obligations, and `scripts/release_forge.py` reaching the same answers as fr."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from fr.verification.labels import GateOrderRefused, Qualifier, gate_pass_comment, pass_gate
from fr.verification.lifecycle import (
    Lifecycle,
    Owed,
    closeout_why,
    instance_owers,
    missing_post,
    ops_dependency_why,
    owed_marker,
    parse_owed,
    read_lifecycle,
    release_marker,
    unbound_pre,
)

pytestmark = pytest.mark.own_artifacts  # loads this checkout's scripts/release_forge.py

A, B = "a" * 64, "b" * 64
LAND = "c" * 40


def _owed(run: str, digest: str = A, pre: bool = False, *post: str) -> dict[str, Any]:
    return {"author": "maintainer", "body": owed_marker(Owed(run, digest, pre, tuple(post)))}


def _pass(gate: str, run: str, digest: str = A, landing: str = LAND) -> dict[str, Any]:
    return {
        "author": "maintainer",
        "body": gate_pass_comment(gate, "walked", qualifier=Qualifier(run, landing, digest)),
    }


def _life(*comments: dict[str, Any], trusted: bool = True) -> Lifecycle:
    return read_lifecycle(list(comments), lambda c: trusted and c.get("author") == "maintainer")


def test_two_runs_owing_one_instance_join_completely() -> None:
    owed = (_owed("r1", A, False, "tester@prod"), _owed("r2", B, False, "tester@prod"))
    assert instance_owers(_life(*owed), "tester@prod", LAND) == ("r1", "r2")
    one = _life(*owed, _pass("tester@prod", "r1"))
    assert instance_owers(one, "tester@prod", LAND) == ("r2",)
    both = _life(*owed, _pass("tester@prod", "r1"), _pass("tester@prod", "r2", B))
    assert instance_owers(both, "tester@prod", LAND) == ()
    assert closeout_why(both, LAND) == ""


@pytest.mark.parametrize(
    "stray",
    [
        _pass("tester@prod", "r1", B),  # another declaration
        _pass("tester@prod", "r1", A, "d" * 40),  # another landing
        _pass("tester@stage", "r1"),  # a sibling instance
        _pass("tester@prod", "other"),  # an unrelated run
        {"author": "maintainer", "body": gate_pass_comment("tester@prod", "old pass")},
        {"author": "drive-by", "body": _pass("tester@prod", "r1")["body"]},
        {"author": "maintainer", "body": "> " + _pass("tester@prod", "r1")["body"]},
    ],
)
def test_no_unqualified_or_foreign_pass_credits_an_obligation(stray: dict[str, Any]) -> None:
    life = _life(_owed("r1", A, False, "tester@prod"), stray)
    assert missing_post(life, LAND) == {"r1": ("tester@prod",)}


def test_a_later_declaration_voids_passes_bound_to_the_old_one() -> None:
    life = _life(
        _owed("r1", A, False, "ops-post"),
        _pass("ops-post", "r1", A),
        _owed("r1", B, False, "ops-post"),
    )
    assert ops_dependency_why(life, LAND).startswith("its post-merge ops are owed: ops-post (r1)")


def test_tester_alone_is_no_ops_dependency_but_holds_closeout() -> None:
    life = _life(_owed("r1", A, False, "tester", "ops-post@stage"), _pass("ops-post@stage", "r1"))
    assert ops_dependency_why(life, LAND) == ""
    assert "tester (r1)" in closeout_why(life, LAND)


def test_marker_grammar_refuses_what_fr_never_writes() -> None:
    assert parse_owed(owed_marker(Owed("r1", A, True, ("ops-post@prod",)))) == Owed(
        "r1", A, True, ("ops-post@prod",)
    )
    for bad in (
        f"<!-- fr:obligations run=r1 digest={A} pre=yes post=ops-pre -->",
        f"<!-- fr:obligations run=r1 digest={A} pre=maybe post=none -->",
        f"<!-- fr:obligations run=r1 digest={A} pre=no post=tester,tester -->",
        "<!-- fr:obligations run=r1 digest=short pre=no post=none -->",
    ):
        assert parse_owed(bad) is None


def test_a_later_or_garbled_marker_cannot_weaken_a_runs_obligations() -> None:
    """l-security-r1, l-errors-r6: a digest names its obligations, so a later same-digest
    marker owing less, or a trusted marker that does not parse, is unknown in both readers
    (never "nothing owed"); a stranger's is ignored; a new declaration still replaces."""
    from fr.verification.lifecycle import ObligationsUnknownError

    owed = _owed("r1", A, True, "ops-post@prod")
    weaker = _owed("r1", A, False)  # the published digest, nothing owed
    garbled = {
        "author": "maintainer",
        "body": f"<!-- fr:obligations run=r1 digest={A} pre=no post=bogus -->",
    }
    checker = _release_forge()
    for comments in ([owed, weaker], [owed, garbled], [garbled]):
        with pytest.raises(ObligationsUnknownError):
            _life(*comments)
        as_api = [{"body": c["body"], "user": {"login": c["author"]}} for c in comments]
        with pytest.raises(ValueError, match="obligations"):
            checker.lifecycle_read(None, "o/r", as_api, {"maintainer": True})
    for stranger in (weaker, garbled):
        life = _life(owed, {**stranger, "author": "drive-by"})
        assert life.owed["r1"] == Owed("r1", A, True, ("ops-post@prod",))
    assert _life(owed, _owed("r1", B, False)).owed["r1"] == Owed("r1", B, False, ())


def test_a_gate_pass_holds_on_comments_it_could_not_read() -> None:
    """Only a forge that declares it has no comments reads as nothing typed; a failed read,
    or obligations that cannot be read, refuses the pass (exit 2) before any write."""
    import typer
    from fr.commands import gate_cmd
    from fr.gh import GhError
    from fr.ghclient import UnsupportedForgeOperation

    class Broken:
        def __init__(self, exc: Exception | None, comments: list[Any] | None = None) -> None:
            self.exc, self.comments = exc, comments or []

        def list_issue_comments(self, repo: str, pr: int) -> list[Any]:
            if self.exc is not None:
                raise self.exc
            return self.comments

        def repo_permission(self, repo: str, login: str) -> str:
            return "write"

    def typed_pass(client: Any) -> Any:
        return gate_cmd._typed_pass(client, "o/r", 1, "tester@prod", None, {}, walks="ran")

    unsupported = UnsupportedForgeOperation("list_issue_comments", "tea")
    assert typed_pass(Broken(unsupported)) == (None, None)
    garbled = {"author": "maintainer", "association": "MEMBER",
               "body": f"<!-- fr:obligations run=r1 digest={A} pre=no post=bogus -->"}  # fmt: skip
    for client in (Broken(GhError("HTTP 502")), Broken(None, [garbled])):
        with pytest.raises(typer.Exit) as stopped:
            typed_pass(client)
        assert stopped.value.exit_code == 2


def test_pre_release_is_bound_to_run_and_reviewed_digest() -> None:
    owed = _owed("r1", A, True)
    stale = {"author": "maintainer", "body": release_marker("1" * 40, "2" * 40, "r1", B)}
    plain = {"author": "maintainer", "body": release_marker("1" * 40, "2" * 40)}
    bound = {"author": "maintainer", "body": release_marker("1" * 40, "2" * 40, "r1", A)}
    assert unbound_pre(_life(owed, plain), "1" * 40, None) == ("r1",)
    assert unbound_pre(_life(owed, stale), "1" * 40, None) == ("r1",)
    assert unbound_pre(_life(owed, bound), "1" * 40, None) == ()
    # the same head, a new declaration published: the earlier release is void
    redelivered = _life(owed, bound, _owed("r1", B, True))
    assert unbound_pre(redelivered, "1" * 40, None) == ("r1",)
    # only the head the unit verified, or the same diff, counts
    assert unbound_pre(_life(owed, bound), "9" * 40, "2" * 40) == ()
    assert unbound_pre(_life(owed, bound), "9" * 40, "8" * 40) == ("r1",)


class Forge:
    """A PR's comments and labels; records the writes."""

    def __init__(self, comments: list[dict[str, Any]], labels: set[str]) -> None:
        self.comments, self.labels, self.posted = comments, labels, []

    def viewer_login(self) -> str:
        return "maintainer"

    def list_issue_comments(self, repo: str, pr: int) -> list[dict[str, Any]]:
        return self.comments

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self.posted.append(body)
        self.comments.append({"author": "maintainer", "body": body})

    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        pass

    def edit_pr_labels(self, repo: str, pr: int, add: Any, remove: Any) -> None:
        self.labels = (self.labels - set(remove)) | set(add)

    def pr_view(self, repo: str, pr: int) -> dict[str, Any]:
        return {"labels": sorted(self.labels)}


def _gate(forge: Forge, run: str | None, digest: str = A) -> tuple[str, ...]:
    life = _life(*forge.comments)
    q = Qualifier(run, LAND, digest) if run else None
    return pass_gate(
        forge, "o/r", 1, "tester@prod", why="walked", labels=sorted(forge.labels),
        envs=("prod",), qualifier=q, life=life,
    )  # fmt: skip


def test_the_shared_label_moves_only_on_the_complete_join() -> None:
    forge = Forge(
        [_owed("r1", A, False, "tester@prod"), _owed("r2", B, False, "tester@prod")],
        {"gate:tester@prod"},
    )
    with pytest.raises(GateOrderRefused, match="typed"):
        _gate(forge, None)
    with pytest.raises(GateOrderRefused, match="changed"):
        _gate(forge, "r1", B)
    with pytest.raises(GateOrderRefused, match="no obligation"):
        _gate(forge, "stranger")
    assert not forge.posted
    assert _gate(forge, "r1") == ("r2",)
    assert forge.labels == {"gate:tester@prod"}  # one pass of two: still held
    assert _gate(forge, "r2", B) == ()
    assert forge.labels == {"gate:tester@prod-passed"}


def test_a_removed_label_erases_no_obligation() -> None:
    life = _life(_owed("r1", A, False, "tester@prod"), _owed("r2", B, False, "tester@prod"),
                 _pass("tester@prod", "r1"))  # fmt: skip
    # the PR carries no gate label at all: the obligations still say what is owed
    assert missing_post(life, LAND) == {"r2": ("tester@prod",)}


def _release_forge() -> Any:
    path = Path(__file__).resolve().parents[2] / "scripts" / "release_forge.py"
    sys.path.insert(0, str(path.parent))
    name = "release_forge_lifecycle"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "comments",
    [
        [_owed("r1", A, False, "tester@prod"), _owed("r2", B, False, "tester@prod")],
        [
            _owed("r1", A, False, "tester@prod"),
            _owed("r2", B, False, "tester@prod"),
            _pass("tester@prod", "r1"),
        ],  # fmt: skip
        [
            _owed("r1", A, False, "tester@prod", "ops-post@stage"),
            _pass("tester@prod", "r1"),
            _pass("ops-post@stage", "r1"),
        ],  # fmt: skip
        [
            _owed("r1", A, False, "ops-post"),
            _pass("ops-post", "r1"),
            _owed("r1", B, False, "ops-post"),
        ],
        [
            _owed("r1", A, False, "tester"),
            {"author": "drive-by", "body": _pass("tester", "r1")["body"]},
        ],
    ],
)
def test_release_checker_and_fr_agree_on_partial_and_complete_sets(comments) -> None:
    forge = _release_forge()
    as_api = [{"body": c["body"], "user": {"login": c["author"]}} for c in comments]
    seen = {"maintainer": True, "drive-by": False}
    owed, passes, _ = forge.lifecycle_read(None, "o/r", as_api, seen)
    theirs = forge.lifecycle_waits_of(owed, passes, LAND)
    life = _life(*comments)
    ours = sorted({i for left in missing_post(life, LAND).values() for i in left})
    assert theirs == ours


def test_release_checker_binds_pre_like_fr() -> None:
    forge = _release_forge()
    head, patch = "1" * 40, "2" * 40
    for comments in (
        [_owed("r1", A, True), {"author": "maintainer", "body": release_marker(head, patch)}],
        [
            _owed("r1", A, True),
            {"author": "maintainer", "body": release_marker(head, patch, "r1", A)},
        ],
        [
            _owed("r1", A, True),
            {"author": "maintainer", "body": release_marker(head, patch, "r1", A)},
            _owed("r1", B, True),
        ],  # fmt: skip
    ):
        as_api = [{"body": c["body"], "user": {"login": c["author"]}} for c in comments]
        owed, _, releases = forge.lifecycle_read(None, "o/r", as_api, {"maintainer": True})
        assert forge._pre_bound(owed, releases, head, patch) == (
            unbound_pre(_life(*comments), head, patch) == ()
        )


# -- publishing the obligations (review p5-r4, p5-r5) --------------------------------------


class Comments:
    """A PR's comments as the forge lists them, written by `maintainer`, a member with write
    permission; records what is posted."""

    def __init__(self, viewer: str = "maintainer") -> None:
        self.comments: list[dict[str, Any]] = []
        self.posted: list[str] = []
        self.viewer = viewer

    def viewer_login(self) -> str:
        return self.viewer

    def list_issue_comments(self, repo: str, pr: int) -> list[dict[str, Any]]:
        return list(self.comments)

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self.posted.append(body)
        self.comments.append({"author": "maintainer", "association": "MEMBER", "body": body})

    def repo_permission(self, repo: str, login: str) -> str:
        return "write" if login == "maintainer" else "read"


def _publish(
    monkeypatch: pytest.MonkeyPatch, forge: Comments, owed: Owed, off: str | None = None
) -> None:
    from types import SimpleNamespace

    from fr.verification.labels import publish_obligations

    monkeypatch.setattr("fr.verification.lifecycle.run_owed", lambda *a: owed)
    monkeypatch.setattr("fr.settings.ledger_block", lambda root, kind: off)
    publish_obligations(Path("."), SimpleNamespace(run=owed.run), (), forge, "o/r", 1)  # type: ignore[arg-type]


def _latest(forge: Comments) -> Owed | None:
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader

    life = read_lifecycle_markers(forge.comments, marker_writer(TrustReader(forge, "o/r")))
    return life.owed.get("r1")


def test_a_declaration_changed_back_is_published_again(monkeypatch: pytest.MonkeyPatch) -> None:
    forge = Comments()
    first, second = Owed("r1", A, False, ("tester@prod",)), Owed("r1", B, True, ())
    for owed in (first, second, first):  # A -> B -> A: every reader takes the last marker
        _publish(monkeypatch, forge, owed)
        assert _latest(forge) == owed
    assert len(forge.posted) == 3
    _publish(monkeypatch, forge, first)  # the latest already says it: nothing posted
    assert len(forge.posted) == 3


def test_a_redelivery_that_owes_nothing_replaces_the_earlier_obligations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forge = Comments()
    _publish(monkeypatch, forge, Owed("r1", B, False, ()))  # nothing owed, nothing published
    assert forge.posted == []
    _publish(monkeypatch, forge, Owed("r1", A, True, ("tester@prod",)))
    nothing = Owed("r1", B, False, ())
    _publish(monkeypatch, forge, nothing)
    assert forge.posted[-1].startswith(owed_marker(nothing)) and "post=none" in forge.posted[-1]
    life = _life(*({"author": "maintainer", "body": b} for b in forge.posted))
    assert missing_post(life, LAND) == {} and unbound_pre(life, LAND, None) == ()
    _publish(monkeypatch, forge, nothing)
    assert len(forge.posted) == 2


def test_obligations_are_never_posted_as_an_account_the_readers_ignore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-security-r2: a marker from a bot or read-only account is read by no reader, which
    would fall back to labels: delivery holds instead, nothing posted."""
    from fr.verification.labels import LabelSyncError

    for viewer in ("fr-app[bot]", "reader"):
        forge = Comments(viewer)
        with pytest.raises(LabelSyncError, match="not one the readers trust"):
            _publish(monkeypatch, forge, Owed("r1", A, True, ()))
        assert forge.posted == []


def test_stale_obligations_that_cannot_be_replaced_hold_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.verification.labels import LabelSyncError

    forge = Comments()
    _publish(monkeypatch, forge, Owed("r1", A, False, ("tester",)))
    with pytest.raises(LabelSyncError, match="cannot be replaced"):
        _publish(monkeypatch, forge, Owed("r1", B, False, ()), off="forge.comments is off")


# -- an unpassed typed ops-pre holds a release (review p5-r6) ------------------------------

MERGED, PATCH = "9" * 40, "2" * 40


class ReleaseClient(Comments):
    """One merged PR, #9, at `MERGED`, no label at all: what holds it is its comments."""

    def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        return [{"number": 9, "title": "t", "url": "u", "mergedAt": "2026-12-20T00:00:00Z",
                 "headRefName": "fix/x"}]  # fmt: skip

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"state": "MERGED", "labels": [], "head_oid": MERGED}


def _member(body: str) -> dict[str, Any]:
    return {"author": "maintainer", "association": "MEMBER", "body": body}


@pytest.mark.parametrize(
    ("releases", "follows", "held"),
    [
        ([], False, True),  # never passed, its label removed
        ([release_marker(MERGED, PATCH, "r1", B)], False, True),  # for another declaration
        ([release_marker("1" * 40, PATCH, "r1", A)], False, True),  # another head, a diff change
        ([release_marker("1" * 40, PATCH, "r1", A)], True, False),  # a clean succession
        ([release_marker(MERGED, PATCH, "r1", A)], False, False),  # passed at the merged head
    ],
)
def test_an_unpassed_typed_ops_pre_holds_the_release_whatever_the_labels(
    releases: list[str], follows: bool, held: bool
) -> None:
    from fr.commands.release_cmd import ClientReleaseForge
    from fr.release_status import release_status

    client = ReleaseClient()
    client.comments = [_member(owed_marker(Owed("r1", A, True, ()))), *map(_member, releases)]
    reader = ClientReleaseForge(client, "o/r", 100, follows=lambda v, m: follows)  # type: ignore[arg-type]
    status = release_status(repo="o/r", last_final=None, since=None, forge=reader,
                            owed_rows=lambda branch: {})  # fmt: skip
    assert [w.gates for w in status.waiting] == ([("ops-pre",)] if held else [])
    # the release checker reads the same comments to the same answer
    checker = _release_forge()
    as_api = [{"body": c["body"], "user": {"login": "maintainer"}} for c in client.comments]
    owed, _, read = checker.lifecycle_read(None, "o/r", as_api, {"maintainer": True})
    assert checker.pre_unreleased(owed, read, MERGED, lambda v, m: follows) is held


def test_obligations_that_cannot_be_read_make_the_release_state_unknown() -> None:
    """A later same-digest marker that owes less is unknown to `fr release status` (and the
    queue, through the same reader), never "nothing owed"."""
    from fr.commands.release_cmd import ClientReleaseForge
    from fr.release_status import GateStateUnknownError, release_status

    client = ReleaseClient()
    client.comments = [_member(owed_marker(Owed("r1", A, True, ()))),
                       _member(owed_marker(Owed("r1", A, False, ())))]  # fmt: skip
    reader = ClientReleaseForge(client, "o/r", 100, follows=lambda v, m: True)  # type: ignore[arg-type]
    with pytest.raises(GateStateUnknownError, match="obligations markers .* disagree"):
        release_status(repo="o/r", last_final=None, since=None, forge=reader,
                       owed_rows=lambda branch: {})  # fmt: skip
