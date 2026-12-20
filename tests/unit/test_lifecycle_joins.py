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
