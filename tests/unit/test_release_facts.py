"""`fr.triage.release_facts`: what the release facts read from git (spec
2026-12-09-gates-and-queue R35a, R56)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.hostclient import FORGE_ERRORS
from fr.triage import release_facts
from fr.triage.gitseam import Checkout, GitError
from fr.triage.ops_pre_pass import OpsPreUnreadError
from fr.triage.queue_release import ReleaseProgramError
from fr.triage.release_facts import logged_prs
from fr.triage.wave_queue import QueueConfig


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()  # fmt: skip


def _commit(clone: Path, name: str, subject: str, author: str = "dev") -> None:
    (clone / name).write_text(subject + "\n")
    _git(clone, "add", "-A")
    _git(clone, "-c", f"user.name={author}", "-c", "user.email=a@example.invalid",
         "commit", "-q", "-m", subject)  # fmt: skip


def test_a_commit_is_never_dropped_by_its_author_or_subject(tmp_path: Path) -> None:
    """Security review p9 (MEDIUM): a PR's landing named like the release bot, or titled like a
    release, still counts. Dropping it by name or subject hid a gated PR from release gating."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(clone))
    _git(clone, "remote", "add", "origin", str(origin))
    _commit(clone, "seed", "seed")
    _commit(clone, "a", "Merge pull request #7 from fork/topic", author="github-actions[bot]")
    _commit(clone, "b", "release: v1.2.0 (#8)")
    _commit(clone, "c", "feat: plain (#9)")
    _commit(clone, "d", "release: v1.2.1")  # a release commit names no PR: nothing to count
    _git(clone, "push", "-q", "origin", "main")
    _git(clone, "fetch", "-q", "origin")
    assert set(logged_prs(Checkout(clone), None, "main")) == {7, 8, 9}


# -- release_inputs and release_run (lens l-tests-r1, l-security-r2, l-errors-r1) --------------

A, B = "a" * 40, "b" * 40
PASSED = ["gate:ops-pre", "gate:ops-pre-passed"]


class FakeCheckout:
    path = Path(".")

    def __init__(self, follows: bool = False) -> None:
        self.follows = follows

    def committed_at(self, sha: str) -> str:
        return "2026-12-01T00:00:00Z"

    def refresh_remote_branch(self, branch: str) -> None:
        pass

    def rev_parse(self, ref: str) -> str:
        return "f" * 40

    def landed_succession(self, a: str, b: str) -> bool:
        return self.follows


class FakeClient:
    def __init__(self, views: dict[int, dict[str, object] | Exception]) -> None:
        self.views = views
        self.by_head: list[dict[str, object]] = []

    def pr_view(self, repo: str, number: int) -> dict[str, object]:
        got = self.views[number]
        if isinstance(got, Exception):
            raise got
        return got

    def list_prs_by_head(self, repo: str, head: str) -> list[dict[str, object]]:
        return self.by_head


def _view(labels: list[str] | None, head: str = B) -> dict[str, object]:
    return {"labels": labels, "head_ref": "feat/x", "head_repo": "o/r", "head_oid": head}


def _inputs(
    monkeypatch: pytest.MonkeyPatch,
    client: FakeClient,
    *,
    placement: str = "repo",
    checkout: FakeCheckout | None = None,
) -> release_facts.ReleaseInputs:
    monkeypatch.setattr(release_facts, "read_tags", lambda c: {"v1.0.0": "c" * 40})
    dates = dict.fromkeys(client.views, "2026-12-02T00:00:00Z")
    monkeypatch.setattr(release_facts, "logged_prs", lambda c, since, default: dates)
    return release_facts.release_inputs(
        checkout or FakeCheckout(), client, "o/r", "main", [],  # type: ignore[arg-type]
        placement=placement, envs=None, envs_missing=None,
    )  # fmt: skip


def test_a_pr_that_cannot_be_read_makes_the_gate_state_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got = _inputs(monkeypatch, FakeClient({7: FORGE_ERRORS[0]("HTTP 502")}))
    assert got.unknown is not None and "#7" in got.unknown and "502" in got.unknown
    assert got.merged == []


def test_labels_that_were_not_read_are_unknown_never_no_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got = _inputs(monkeypatch, FakeClient({7: _view(None)}))
    assert got.unknown is not None and "labels of PR #7" in got.unknown


def test_a_verified_ops_pre_pass_is_carried_bound_to_the_merged_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-security-r2: the reader is asked at the merged head, with the checkout's succession."""
    asked: list[tuple[str, bool]] = []

    def verify(client: object, repo: str, number: int, labels: object, *, merged_head: str,
               follows: object) -> bool:  # fmt: skip
        asked.append((merged_head, follows(A, merged_head)))  # type: ignore[operator]
        return merged_head == A

    monkeypatch.setattr(release_facts, "ops_pre_verified", verify)
    got = _inputs(monkeypatch, FakeClient({7: _view(PASSED, A), 8: _view(PASSED, B)}))
    assert {int(p["number"]): p.get("opsPrePass") for p in got.merged} == {7: "verified", 8: None}
    assert asked == [(A, False), (B, False)] and got.unknown is None


def test_an_ops_pre_pass_read_that_fails_is_unknown_with_its_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r1: never "not verified", which would read the PR as held while known."""

    def verify(*_: object, **__: object) -> bool:
        raise OpsPreUnreadError("could not read the comments of PR #7: HTTP 502")

    monkeypatch.setattr(release_facts, "ops_pre_verified", verify)
    got = _inputs(monkeypatch, FakeClient({7: _view(PASSED)}))
    assert got.unknown is not None and "HTTP 502" in got.unknown
    assert "opsPrePass" not in got.merged[0]


def test_a_stealth_placement_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ReleaseProgramError, match="stealth"):
        _inputs(monkeypatch, FakeClient({}), placement="stealth")


def test_a_head_branch_read_at_its_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient({7: _view([])})
    client.by_head = [{"number": n, "mergedAt": "x"} for n in range(release_facts.HEAD_LIMIT)]
    with pytest.raises(ReleaseProgramError, match="limit"):
        _inputs(monkeypatch, client, placement="quiet")


def test_release_run_serves_only_a_train_and_turns_git_errors_into_refusals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(config: QueueConfig) -> object:
        return release_facts.release_run(
            config, FakeCheckout(), FakeClient({}), "o/r", "main",  # type: ignore[arg-type]
            placement=lambda: "repo", envs=lambda: (None, None),
        )  # fmt: skip

    assert run(QueueConfig()) is None
    assert run(QueueConfig(release="train")) is None  # no program named
    got = run(QueueConfig(release="train", release_program=("./rel",)))

    def broken(*_: object, **__: object) -> object:
        raise GitError("fatal: no tags")

    monkeypatch.setattr(release_facts, "release_inputs", broken)
    with pytest.raises(ReleaseProgramError, match="no tags"):
        got.inputs([])  # type: ignore[attr-defined]


# ----------------- review t8-a2 (R29a, R36b): a post-merge pass counts only from a writer


class TrustClient(FakeClient):
    """A forge that also answers who added each label and what each login may do."""

    def __init__(self, views: dict[int, dict[str, object] | Exception], adder: str,
                 perms: dict[str, str] | Exception) -> None:  # fmt: skip
        super().__init__(views)
        self.adder, self.perms = adder, perms

    def label_events(self, repo: str, number: int) -> list[dict[str, object]]:
        view = self.views[number]
        assert isinstance(view, dict)
        return [{"event": "labeled", "label": n, "actor": self.adder,
                 "created_at": "2026-12-02T00:00:00Z"} for n in view["labels"] or []]  # type: ignore[attr-defined]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        if isinstance(self.perms, Exception):
            raise self.perms
        return self.perms.get(login, "read")

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, object]]:
        return []


def _waiting(monkeypatch: pytest.MonkeyPatch, client: FakeClient) -> object:
    from datetime import UTC, datetime

    from fr.triage.queue_release import slot_facts

    got = _inputs(monkeypatch, client)
    return got, slot_facts(got, [], datetime(2026, 12, 3, tzinfo=UTC))


@pytest.mark.parametrize("adder, perms", [("triager", {"triager": "triage"}),
                                          ("app[bot]", {"app[bot]": "admin"})])  # fmt: skip
def test_a_post_merge_pass_from_no_writer_leaves_the_gate_waiting(
    monkeypatch: pytest.MonkeyPatch, adder: str, perms: dict[str, str]
) -> None:
    """t8's probe, flipped: an account that can only edit labels, or a bot, adds
    `gate:tester-passed`; the gate still waits, so no final is cut."""
    labels = ["gate:tester", "gate:tester-passed"]
    got, facts = _waiting(monkeypatch, TrustClient({42: _view(labels)}, adder, perms))
    assert got.unknown is None  # type: ignore[attr-defined]
    assert facts["waiting"] != [], facts  # type: ignore[index]


def test_a_post_merge_pass_from_a_writer_releases_the_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    labels = ["gate:ops-post@prod", "gate:ops-post@prod-passed"]
    client = TrustClient({42: _view(labels)}, "operator", {"operator": "write"})
    got, facts = _waiting(monkeypatch, client)
    assert got.unknown is None and facts["waiting"] == []  # type: ignore[attr-defined,index]


def test_a_post_merge_pass_whose_adder_cannot_be_read_is_unknown_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    labels = ["gate:tester", "gate:tester-passed"]
    client = TrustClient({42: _view(labels)}, "operator", RuntimeError("HTTP 502 token=abc"))
    got, _ = _waiting(monkeypatch, client)
    unknown = got.unknown  # type: ignore[attr-defined]
    assert unknown is not None and "#42" in unknown and "HTTP 502" in unknown, unknown
    assert "token=abc" not in unknown
