"""`fr.triage.release_facts`: what the release facts read from git (spec
2026-12-09-gates-and-queue R35a, R56)."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.hostclient import FORGE_ERRORS
from fr.triage import release_facts
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import QueueEntryRef
from fr.triage.ops_pre_pass import OpsPreUnreadError
from fr.triage.queue_exec import EntryInput
from fr.triage.queue_release import ReleaseProgramError
from fr.triage.wave_queue import QueueConfig
from fr.verification.lifecycle import Owed, owed_marker, release_marker


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()  # fmt: skip


def _commit(clone: Path, name: str, subject: str, author: str = "dev") -> str:
    (clone / name).write_text(subject + "\n")
    _git(clone, "add", "-A")
    _git(clone, "-c", f"user.name={author}", "-c", "user.email=a@example.invalid",
         "commit", "-q", "-m", subject)  # fmt: skip
    return _git(clone, "rev-parse", "HEAD")


def _clone(tmp_path: Path) -> Path:
    """A clone whose `main` holds the last final, v1.0.0, on its first commit."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(clone))
    _git(clone, "remote", "add", "origin", str(origin))
    _commit(clone, "seed", "feat: shipped in v1.0.0 (#1)")
    _git(clone, "tag", "v1.0.0")
    return clone


def _landed(clone: Path, client: FakeClient) -> tuple[list[int], str | None]:
    """The PRs `release_inputs` counts as landed since v1.0.0, and why the state is unknown."""
    _git(clone, "push", "-q", "origin", "main", "--tags")
    got = release_facts.release_inputs(
        Checkout(clone), client, "o/r", "main", [], placement="repo", envs=None, envs_missing=None
    )
    return sorted(int(p["number"]) for p in got.merged), got.unknown


def test_a_commit_is_never_dropped_by_its_author_or_subject(tmp_path: Path) -> None:
    """Security review p9 (MEDIUM): a PR's landing named like the release bot, or titled like a
    release, still counts. Dropping it by name or subject hid a gated PR from release gating."""
    clone = _clone(tmp_path)
    _commit(clone, "a", "Merge pull request #7 from fork/topic", author="github-actions[bot]")
    _commit(clone, "b", "release: v1.2.0 (#8)")
    _commit(clone, "c", "feat: plain (#9)")
    _commit(clone, "d", "release: v1.2.1")  # a release commit names no PR: nothing to count
    client = FakeClient({n: _view([]) for n in (7, 8, 9)})
    assert _landed(clone, client) == ([7, 8, 9], None)


# -- #2085: the PRs since the last final are the ones the forge says the commits came from -----


def test_a_landing_whose_commit_names_no_pr_is_the_pr_the_forge_names(tmp_path: Path) -> None:
    """A squash that lost its `(#N)` and a rebase's replayed commits name no PR; a direct push
    has none, and a PR merged into another branch did not land here."""
    clone = _clone(tmp_path)
    squash = _commit(clone, "a", "feat: the number was edited away")
    first, second = _commit(clone, "b", "wip"), _commit(clone, "c", "closes the bug (#5)")
    _commit(clone, "d", "chore: pushed by hand")
    stacked = _commit(clone, "e", "part of a stack")
    client = FakeClient({
        42: _view(["gate:tester"]), 43: _view([]), 44: _view([]),
        5: FORGE_ERRORS[0]("#5 is an issue"),
    })  # fmt: skip
    client.by_commit = {squash: [42], first: [43], second: [43], stacked: [44]}
    client.bases = {44: "feat/base"}
    assert _landed(clone, client) == ([42, 43], None)


def test_a_pr_with_no_base_branch_makes_the_gate_state_unknown(tmp_path: Path) -> None:
    """Never "not landed here": the unnumbered squash would be missed again."""
    clone = _clone(tmp_path)
    client = FakeClient({42: _view(["gate:tester"])})
    client.by_commit = {_commit(clone, "a", "feat: no number"): [42]}
    client.bases = {42: None}
    landed, unknown = _landed(clone, client)
    assert landed == [] and unknown is not None and "no base branch" in unknown


def _by_head(number: int, base: str = "main") -> dict[str, object]:
    return {"number": number, "mergedAt": "2026-12-02T00:00:00Z", "headRefName": "feat/x",
            "isCrossRepository": True, "headRepositoryOwner": {"login": "alice"},
            "baseRefName": base}  # fmt: skip


@pytest.mark.parametrize("head_repo", ["alice/r", ""])  # "": the fork was deleted since
def test_a_forks_fragment_is_counted_under_its_owner(
    monkeypatch: pytest.MonkeyPatch, head_repo: str
) -> None:
    """The release check reads the owner; without it the driver finds no fragment for the PR
    and makes a lower number than the check expects."""
    from fr.triage.queue_release import slot_facts

    client = FakeClient({7: {**_view([]), "head_repo": head_repo}})
    client.by_head = [_by_head(3), _by_head(7)]
    facts = slot_facts(_inputs(monkeypatch, client, placement="quiet"), [], datetime.now(UTC))
    (pr,) = facts["prs"]
    assert pr["isCrossRepository"] and pr["headRepositoryOwner"] == {"login": "alice"}
    assert [p["headRepositoryOwner"]["login"] for p in facts["earlier"]["feat/x"]] == ["alice"] * 2


def test_a_fork_whose_prs_the_backend_cannot_list_names_no_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Under REST the by-head read lists no fork: an owner without the earlier PRs would count
    the fragment an earlier PR of the same head left."""
    client = FakeClient({7: {**_view([]), "head_repo": "alice/r"}})
    (pr,) = _inputs(monkeypatch, client, placement="quiet").merged
    assert pr["isCrossRepository"] and "headRepositoryOwner" not in pr


def test_an_earlier_merge_into_another_branch_stales_no_fragment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeClient({7: _view([])})
    client.by_head = [_by_head(3), _by_head(5, base="feat/base"), _by_head(7)]
    got = _inputs(monkeypatch, client, placement="quiet")
    assert [p["number"] for p in got.earlier["feat/x"]] == [3, 7]


def test_the_forges_pr_wins_over_another_number_in_the_subject(tmp_path: Path) -> None:
    clone = _clone(tmp_path)
    sha = _commit(clone, "a", "fix: follow-up to (#7)")
    client = FakeClient({7: _view([]), 42: _view([])})
    client.by_commit = {sha: [42]}
    assert _landed(clone, client) == ([42], None)


def test_a_commit_whose_pr_cannot_be_read_makes_the_gate_state_unknown(tmp_path: Path) -> None:
    clone = _clone(tmp_path)
    sha = _commit(clone, "a", "feat: no number")
    client = FakeClient({})
    client.commit_error = FORGE_ERRORS[0]("HTTP 502")
    landed, unknown = _landed(clone, client)
    assert landed == [] and unknown is not None
    assert sha[:12] in unknown and "HTTP 502" in unknown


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
        self.by_commit: dict[str, list[int]] = {}
        self.bases: dict[int, str | None] = {}
        self.commit_error: Exception | None = None
        self.comments: list[dict[str, object]] | Exception = []

    def pr_view(self, repo: str, number: int) -> dict[str, object]:
        got = self.views[number]
        if isinstance(got, Exception):
            raise got
        return got

    def list_prs_by_head(self, repo: str, head: str) -> list[dict[str, object]]:
        return self.by_head

    def prs_for_commit(self, repo: str, sha: str) -> list[dict[str, object]]:
        if self.commit_error is not None:
            raise self.commit_error
        return [{"number": n, "state": "MERGED", "url": "", "merged": True,
                 "base": self.bases.get(n, "main")}
                for n in self.by_commit.get(sha, [])]  # fmt: skip

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, object]]:
        if isinstance(self.comments, Exception):
            raise self.comments
        return self.comments

    def repo_permission(self, repo: str, login: str) -> str:
        return "write"

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("HTTP 404: Not Found")  # no settings: forge.comments is on


def _view(labels: list[str] | None, head: str = B) -> dict[str, object]:
    return {"labels": labels, "head_ref": "feat/x", "head_repo": "o/r", "head_oid": head}


def _inputs(
    monkeypatch: pytest.MonkeyPatch,
    client: FakeClient,
    *,
    placement: str = "repo",
    checkout: FakeCheckout | None = None,
    entries: Sequence[EntryInput] = (),
) -> release_facts.ReleaseInputs:
    monkeypatch.setattr(release_facts, "read_tags", lambda c: {"v1.0.0": "c" * 40})
    commits = [release_facts.Landing(f"{n:040x}", "2026-12-02T00:00:00Z", n)
               for n in client.views if n not in {e.pr for e in entries}]  # fmt: skip
    monkeypatch.setattr(release_facts, "landings", lambda c, since, default: commits)
    return release_facts.release_inputs(
        checkout or FakeCheckout(), client, "o/r", "main", entries,  # type: ignore[arg-type]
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


def _waiting(
    monkeypatch: pytest.MonkeyPatch, client: FakeClient, entries: Sequence[EntryInput] = ()
) -> object:
    from fr.triage.queue_release import slot_facts

    got = _inputs(monkeypatch, client, entries=entries)
    return got, slot_facts(got, [e.pr for e in entries], datetime(2026, 12, 3, tzinfo=UTC))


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
    client.comments = [{"body": "<!-- fr:gate-pass ops-post@prod -->", "author": "operator",
                        "association": "MEMBER"}]  # fmt: skip
    got, facts = _waiting(monkeypatch, client)
    assert got.unknown is None and facts["waiting"] == []  # type: ignore[attr-defined,index]


@pytest.mark.parametrize("hold", [True, False])
def test_a_hand_swapped_pass_holds_the_trains_release(
    monkeypatch: pytest.MonkeyPatch, hold: bool
) -> None:
    """R8: a writer's pass label with no `fr:gate-pass` comment counts for nothing, also when
    the hold label it replaced is gone: the train cuts no final."""
    labels = ["gate:tester", "gate:tester-passed"] if hold else ["gate:tester-passed"]
    client = TrustClient({42: _view(labels)}, "operator", {"operator": "write"})
    got, facts = _waiting(monkeypatch, client)
    assert got.unknown is None  # type: ignore[attr-defined]
    assert got.merged[0]["passesVouched"] == []  # type: ignore[attr-defined]
    assert facts["waiting"] != [], facts  # type: ignore[index]


def test_a_post_merge_pass_whose_adder_cannot_be_read_is_unknown_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    labels = ["gate:tester", "gate:tester-passed"]
    client = TrustClient({42: _view(labels)}, "operator", RuntimeError("HTTP 502 token=abc"))
    got, _ = _waiting(monkeypatch, client)
    unknown = got.unknown  # type: ignore[attr-defined]
    assert unknown is not None and "#42" in unknown and "HTTP 502" in unknown, unknown
    assert "token=abc" not in unknown


# -- a run's published obligations hold the train's release as they hold the release check -----

DIGEST = "a" * 64


def _comment(body: str) -> dict[str, object]:
    return {"body": body, "author": "op", "association": "MEMBER"}


@pytest.mark.parametrize("landed", [True, False])
def test_typed_obligations_hold_the_release_whatever_the_labels(
    monkeypatch: pytest.MonkeyPatch, landed: bool
) -> None:
    """The release check reads them (`lifecycleWaits`), so a final cut without them would land
    and stay untagged: for a PR merged since the last final, and for one of the slot."""
    client = FakeClient({42: _view([])})
    client.comments = [_comment(owed_marker(Owed("r1", DIGEST, True, ("tester",))))]
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=42, title="t",
                       head=B, head_ref="feat/x")  # fmt: skip
    entries = () if landed else (entry,)
    _, facts = _waiting(monkeypatch, client, entries)
    assert [w["final"] for w in facts["waiting"]] == [["ops-pre", "tester"]]  # type: ignore[index]
    client.comments.append(_comment(release_marker(B, "2" * 40, "r1", DIGEST)))
    _, facts = _waiting(monkeypatch, client, entries)
    assert [w["final"] for w in facts["waiting"]] == [["tester"]]  # type: ignore[index]


@pytest.mark.parametrize("landed", [True, False])
def test_typed_obligations_that_cannot_be_read_make_the_gate_state_unknown(
    monkeypatch: pytest.MonkeyPatch, landed: bool
) -> None:
    client = FakeClient({42: _view([])})
    client.comments = RuntimeError("HTTP 502")
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=42, title="t",
                       head=B, head_ref="feat/x")  # fmt: skip
    got, facts = _waiting(monkeypatch, client, () if landed else (entry,))
    assert facts["waiting"] is None  # type: ignore[index]
    assert "#42" in got.unknown and "HTTP 502" in got.unknown  # type: ignore[attr-defined]
