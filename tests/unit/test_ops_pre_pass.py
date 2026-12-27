"""The one reader of a merged PR's `ops-pre` pass for a release (spec 2026-12-09-gates-and-queue
R29c; lens l-security-r2: the pass is bound to the merged head; l-errors-r1: a read that fails is
unknown, never "not verified")."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.real_ghrestclient import _is_404
from fr.triage.ops_pre_pass import (
    OpsPreUnreadError,
    counted_labels,
    ops_pre_verified,
    vouched_passes,
)

from tests.unit.gate_pass_table import COMMENTS_OFF, ROWS, Row

REPO = "o/r"
A = "a" * 40
B = "b" * 40
LABELS = ["gate:ops-pre", "gate:ops-pre-passed"]


class Client:
    def __init__(self, marker_head: str = A) -> None:
        self.events: list[dict[str, Any]] | Exception = [
            {"event": "labeled", "label": "gate:ops-pre-passed", "actor": "op",
             "created_at": "2026-12-01T00:00:00Z"}
        ]  # fmt: skip
        self.perms: dict[str, str | Exception] = {"op": "write"}
        self.comments: list[dict[str, Any]] | Exception = [
            {"body": f"<!-- fr:gate-pass ops-pre head={marker_head} patch-id=c -->",
             "author": "op", "association": "MEMBER"}
        ]  # fmt: skip

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        if isinstance(self.events, Exception):
            raise self.events
        return self.events

    def repo_permission(self, repo: str, login: str) -> str:
        got = self.perms.get(login, "read")
        if isinstance(got, Exception):
            raise got
        return got

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        if isinstance(self.comments, Exception):
            raise self.comments
        return self.comments


def _never(a: str, b: str) -> bool:
    return False


def test_a_marker_at_the_merged_head_verifies_the_pass() -> None:
    assert ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=A, follows=_never)


def test_a_marker_at_an_earlier_head_with_a_diff_changing_push_is_not_verified() -> None:
    """l-security-r2: marker at A, a push B that changes the diff, merged at B."""
    seen: list[tuple[str, str]] = []

    def follows(a: str, b: str) -> bool:
        seen.append((a, b))
        return False

    assert not ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=follows)
    assert seen == [(A, B)]


def test_a_clean_succession_from_the_marker_head_verifies_the_pass() -> None:
    assert ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=lambda a, b: True)


def test_no_pass_label_and_no_trusted_marker_are_not_verified() -> None:
    assert not ops_pre_verified(Client(), REPO, 9, ["gate:ops-pre"], merged_head=A, follows=_never)
    client = Client()
    client.comments = []
    assert not ops_pre_verified(client, REPO, 9, LABELS, merged_head=A, follows=_never)
    client = Client()
    client.perms = {"op": "read"}
    assert not ops_pre_verified(client, REPO, 9, LABELS, merged_head=A, follows=_never)


@pytest.mark.parametrize("broken", ["events", "permission", "comments", "head"])
def test_a_read_that_fails_is_unknown_with_its_reason(broken: str) -> None:
    """l-errors-r1: a failed read raises, carrying the error, never reads as no pass."""
    client = Client()
    head = A
    if broken == "events":
        client.events = RuntimeError("events: HTTP 502")
    elif broken == "permission":
        client.perms = {"op": RuntimeError("permission: HTTP 502")}
    elif broken == "comments":
        client.comments = RuntimeError("comments: HTTP 502")
    else:
        head = ""
    with pytest.raises(OpsPreUnreadError, match="502|merged head"):
        ops_pre_verified(client, REPO, 9, LABELS, merged_head=head, follows=_never)


def test_git_failing_on_the_succession_is_unknown() -> None:
    from fr.triage.gitseam import GitError

    def broken(a: str, b: str) -> bool:
        raise GitError("fatal: bad object")

    with pytest.raises(OpsPreUnreadError, match="bad object"):
        ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=broken)


def _repo(tmp_path: Path) -> tuple[Path, str]:
    """`main`, and `feat` with one change at head A (the pass's head)."""
    root = tmp_path / "r"
    root.mkdir()

    def git(*args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        return subprocess.run(["git", *who, *args], cwd=root, check=True, capture_output=True,
                              text=True).stdout.strip()  # fmt: skip

    git("init", "-q", "-b", "main")
    (root / "f").write_text("1\n")
    git("add", "f")
    git("commit", "-q", "-m", "seed")
    git("checkout", "-q", "-b", "feat")
    (root / "g").write_text("feat\n")
    git("add", "g")
    git("commit", "-q", "-m", "feat")
    return root, git("rev-parse", "HEAD")


def _git(root: Path, *args: str) -> str:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    return subprocess.run(["git", *who, *args], cwd=root, check=True, capture_output=True,
                          text=True).stdout.strip()  # fmt: skip


def _publish_main(root: Path) -> None:
    _git(root, "update-ref", "refs/remotes/origin/main", "main")
    _git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")


def _land(root: Path) -> str:
    """Merge `feat` into `main` (the PR lands) and publish it; the merged head is returned."""
    merged = _git(root, "rev-parse", "feat")
    _git(root, "checkout", "-q", "main")
    _git(root, "merge", "-q", "--no-ff", "--no-edit", "feat")
    _publish_main(root)
    return merged


def test_a_clean_merge_of_another_branch_after_the_pass_is_not_verified(tmp_path: Path) -> None:
    """l-security-r2: pass at A, merge the author's own side branch cleanly, merged there: no
    pass, though the side branch is reachable from main through the PR's own landing."""
    from fr.triage.gitseam import Checkout

    root, a = _repo(tmp_path)
    _git(root, "checkout", "-q", "-b", "side", "main")
    (root / "evil").write_text("unreviewed\n")
    _git(root, "add", "evil")
    _git(root, "commit", "-q", "-m", "side")
    _git(root, "checkout", "-q", "feat")
    _git(root, "merge", "-q", "--no-edit", "side")
    merged = _land(root)
    follows = Checkout(root).landed_succession
    assert not ops_pre_verified(Client(a), REPO, 9, LABELS, merged_head=merged, follows=follows)


def test_a_clean_merge_of_origin_main_after_the_pass_is_verified(tmp_path: Path) -> None:
    from fr.triage.gitseam import Checkout

    root, a = _repo(tmp_path)
    _git(root, "checkout", "-q", "main")
    (root / "f").write_text("2\n")
    _git(root, "commit", "-q", "-am", "main moves")
    _publish_main(root)
    _git(root, "checkout", "-q", "feat")
    _git(root, "merge", "-q", "--no-edit", "origin/main")
    merged = _land(root)
    follows = Checkout(root).landed_succession
    assert ops_pre_verified(Client(a), REPO, 9, LABELS, merged_head=merged, follows=follows)
    _git(root, "update-ref", "-d", "refs/remotes/origin/HEAD")  # no default ref: unknown
    _git(root, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(OpsPreUnreadError):
        ops_pre_verified(Client(a), REPO, 9, LABELS, merged_head=merged, follows=follows)


# -- post-merge passes (spec 2026-12-batch-only-operator-approves R7) ------------------------


class PassClient:
    """A forge for one merged PR of the shared table (`gate_pass_table.ROWS`)."""

    def __init__(self, row: Row) -> None:
        self.events: list[dict[str, Any]] | Exception = [
            {"event": event, "label": label, "actor": actor, "created_at": at}
            for event, label, actor, at in row.events
            or [("labeled", n, a, "2026-12-01T00:00:00Z") for n, a in row.adders.items()]
        ]  # fmt: skip
        self.perms: dict[str, str | Exception] = dict(row.perms)
        self.comments: list[dict[str, Any]] | Exception = [
            {"body": body, "author": author, "is_bot": author in row.apps,
             "association": row.associations.get(author, "MEMBER")}
            for author, body in row.comments
        ]  # fmt: skip
        self.settings: str | Exception | None = COMMENTS_OFF if row.comments_off else None
        self.reads: list[str] = []

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.reads.append("events")
        if isinstance(self.events, Exception):
            raise self.events
        return self.events

    def repo_permission(self, repo: str, login: str) -> str:
        got = self.perms.get(login, "read")
        if isinstance(got, Exception):
            raise got
        if got.startswith("gh: "):  # the failed read's text, judged as the clients do
            if _is_404(failed := GhError(got, stderr=got)):
                return "none"
            raise failed
        return got

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.reads.append("comments")
        if isinstance(self.comments, Exception):
            raise self.comments
        return self.comments

    def read_file(self, repo: str, path: str) -> str:
        self.reads.append("settings")
        if isinstance(self.settings, Exception):
            raise self.settings
        if self.settings is None:
            raise RuntimeError("HTTP 404: Not Found")
        return self.settings


@pytest.mark.parametrize("name", sorted(ROWS))
def test_a_pass_counts_by_the_shared_table(name: str) -> None:
    row = ROWS[name]
    if row.counted is None:
        with pytest.raises(OpsPreUnreadError):
            vouched_passes(PassClient(row), REPO, 9, list(row.labels))
        return
    assert vouched_passes(PassClient(row), REPO, 9, list(row.labels)) == row.counted


def test_a_pr_with_no_pass_label_costs_no_read() -> None:
    client = PassClient(ROWS["label and comment"])
    assert vouched_passes(client, REPO, 9, ["gate:tester", "approved-fr"]) == ()
    assert counted_labels(client, REPO, 9, ["gate:tester"]) == ["gate:tester"]
    assert client.reads == []


@pytest.mark.parametrize("broken", ["events", "permission", "comments", "settings"])
def test_a_pass_read_that_fails_is_unknown(broken: str) -> None:
    client = PassClient(ROWS["label and comment"])
    if broken == "events":
        client.events = RuntimeError("events: HTTP 502")
    elif broken == "permission":
        client.perms = {"op": RuntimeError("permission: HTTP 502")}
    elif broken == "comments":
        client.comments = RuntimeError("comments: HTTP 502")
    else:
        client.settings = RuntimeError("settings: HTTP 502")
    with pytest.raises(OpsPreUnreadError, match="gate passes could not be verified.*502"):
        vouched_passes(client, REPO, 9, ["gate:tester-passed"])


@pytest.mark.parametrize(
    ("labels", "counted"),
    [
        (["gate:tester", "gate:tester-passed"], ["gate:tester"]),
        (["gate:tester-passed"], ["gate:tester"]),
        (["gate:ops-post-passed", "approved-fr"], ["gate:ops-post", "approved-fr"]),
        (["gate:ops-post@prod-passed"], ["gate:ops-post@prod"]),
        (["gate:devops", "gate:devops-passed"], ["gate:devops"]),
        (["gate:devops-passed"], ["gate:devops"]),
        (["gate:tester", "gate:ops-post@Prod-passed"], ["gate:tester"]),  # malformed: dropped
    ],
)
def test_an_uncounted_pass_becomes_its_hold_again(labels: list[str], counted: list[str]) -> None:
    from fr.labels import held_gates, without_unvouched_passes

    assert without_unvouched_passes(labels, ()) == counted
    assert held_gates(counted) or not counted
    assert without_unvouched_passes(labels, labels) == labels


def test_counted_labels_hold_a_hand_swapped_pass_and_keep_a_counted_one() -> None:
    swapped = PassClient(ROWS["a hand-swapped label"])
    assert counted_labels(swapped, REPO, 9, ["gate:tester-passed"]) == ["gate:tester"]
    ok = PassClient(ROWS["label and comment"])
    assert counted_labels(ok, REPO, 9, ["gate:tester-passed"]) == ["gate:tester-passed"]
