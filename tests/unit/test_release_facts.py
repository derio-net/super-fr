"""`fr.triage.release_facts`: what the release facts read from git (spec
2026-12-09-gates-and-queue R35a, R56)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.ghclient import RELEASE_PAGE_CAP, HeadChange
from fr.hostclient import FORGE_ERRORS
from fr.triage import release_facts
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import QueueEntryRef
from fr.triage.ops_pre_pass import OpsPreUnreadError
from fr.triage.queue_exec import EntryInput
from fr.triage.queue_release import ReleaseMovedError, ReleaseProgramError
from fr.triage.wave_queue import QueueConfig
from fr.verification.lifecycle import Owed, owed_marker, release_marker

pytestmark = pytest.mark.own_artifacts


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
    return {"number": number, "mergedAt": f"2026-12-0{number}T00:00:00Z", "headRefName": "feat/x",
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
    assert pr["frCommit"] == F and pr["frPrevious"] == E  # the fork's own earlier merge, #3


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
    client = FakeClient({7: {**_view([]), "head_repo": "alice/r"}})
    client.by_head = [_by_head(3), _by_head(5, base="feat/base"), _by_head(7)]
    (pr,) = _inputs(monkeypatch, client, placement="quiet").merged
    assert pr["frPrevious"] == E  # where fr stood at #3's merge, not at #5's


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
E, F = "e" * 40, "f" * 40  # fr was created at E on Dec 1st and pushed to F, its tip, on the 4th
PASSED = ["gate:ops-pre", "gate:ops-pre-passed"]


class FakeCheckout:
    path = Path(".")

    def __init__(self, follows: bool = False) -> None:
        self.follows = follows
        self.refreshed: list[str] = []

    def committed_at(self, sha: str) -> str:
        return "2026-12-01T00:00:00Z"

    def refresh_remote_branch(self, branch: str) -> None:
        self.refreshed.append(branch)

    def rev_parse(self, ref: str) -> str:
        return "f" * 40

    def landed_succession(self, a: str, b: str) -> bool:
        return self.follows


class FakeGit:
    """`fr.release_fragments.ReleaseGit` over a line of commits no release commit holds."""

    def __init__(self, root: Path, tip: str) -> None:
        pass

    def is_ancestor(self, older: str, newer: str) -> bool:
        return older == newer or (older, newer) == (E, F)

    def first_release(self, landing: str) -> None:
        return None


class FakeFragments:
    """The change fragments at fr: each head's is "d", "x" for `feat/moved`, unread for
    `feat/unread`."""

    def at_commit(self, head: tuple[str, str | None], commit: str | None) -> object:
        from fr.triage.approved_fragment import Unread

        return {"feat/moved": "x", "feat/unread": Unread("HTTP 502")}.get(head[0], "d")


class FakeClient:
    def __init__(self, views: dict[int, dict[str, object] | Exception]) -> None:
        self.views = views
        self.moves: list[HeadChange] | Exception = [
            HeadChange("2026-12-04T00:00:00Z", E, F, False),
            HeadChange("2026-12-01T00:00:00Z", "0" * 40, E, False),
        ]
        self.move_reads: list[int] = []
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

    def branch_moves(self, repo: str, branch: str, pages: int = 30) -> Iterator[HeadChange]:
        assert branch == "fr"
        self.move_reads.append(pages)
        if isinstance(self.moves, Exception):
            raise self.moves
        yield from self.moves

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
    monkeypatch.setattr(release_facts, "RepoGit", FakeGit)
    monkeypatch.setattr(release_facts, "fragment_reader", lambda c: FakeFragments())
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


def _entry(pr: int) -> EntryInput:
    return EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=pr, title="t", head=B,
                      head_ref="feat/x", fragment="d")  # fmt: skip


@pytest.mark.parametrize("slot", [False, True], ids=["merged", "slot"])
def test_under_quiet_a_pr_that_cannot_be_read_builds_no_slot(
    monkeypatch: pytest.MonkeyPatch, slot: bool
) -> None:
    """Lens l-errors-r3: its head is unread, so a release would go on without its fragment."""
    client = FakeClient({7: _view([]), 42: FORGE_ERRORS[0]("HTTP 502")})
    entries = [_entry(42)] if slot else []
    with pytest.raises(ReleaseProgramError, match=r"PR #42 .*HTTP 502"):
        _inputs(monkeypatch, client, placement="quiet", entries=entries)
    got = _inputs(monkeypatch, client, entries=entries)  # under `repo` only its gates are unread
    assert got.unknown is not None and "#42" in got.unknown


def test_under_quiet_a_commit_whose_pr_is_unknown_builds_no_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lens l-errors-r6: whatever its subject names, which may be another PR; labels stay a
    gate's matter."""
    client = FakeClient({7: _view(None)})
    assert "labels of PR #7" in str(_inputs(monkeypatch, client, placement="quiet").unknown)
    client.commit_error = FORGE_ERRORS[0]("HTTP 502")
    assert _inputs(monkeypatch, client).merged  # under `repo` its subject's #7 counts
    for named in (7, None):
        landing = release_facts.Landing("d" * 40, "2026-12-02T00:00:00Z", named)
        monkeypatch.setattr(release_facts, "landings", lambda c, since, default, x=landing: [x])
        with pytest.raises(ReleaseProgramError, match=f"commit {'d' * 12} .*HTTP 502"):
            release_facts.release_inputs(
                FakeCheckout(), client, "o/r", "main", (),  # type: ignore[arg-type]
                placement="quiet", envs=None, envs_missing=None,
            )  # fmt: skip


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
            placement=lambda: "repo", envs=lambda: (None, None), say=lambda note: None,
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


# -- where fr stood for each PR (spec 2026-12-batch-release-fragment-pin R1, R2, R5) ------------


def test_fr_is_refreshed_after_the_default_branch_and_read_in_one_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkout = FakeCheckout()
    client = FakeClient({7: _view([]), 8: _view([])})
    got = _inputs(monkeypatch, client, placement="quiet", checkout=checkout)
    assert checkout.refreshed == ["main", "fr"]
    assert client.move_reads == [RELEASE_PAGE_CAP]  # one log, read as deep as a release may
    assert [(p["number"], p["frCommit"], p["landing"]) for p in got.merged] == [
        (7, E, f"{7:040x}"), (8, E, f"{8:040x}")
    ]  # fmt: skip


def test_under_repo_no_push_log_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    checkout = FakeCheckout()
    client = FakeClient({7: _view([])})
    client.moves = AssertionError("read")
    got = _inputs(monkeypatch, client, checkout=checkout)
    assert checkout.refreshed == ["main"] and "frCommit" not in got.merged[0]


def test_a_pr_that_cannot_be_placed_builds_no_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient({7: _view([])})
    client.moves = FORGE_ERRORS[0]("HTTP 502")
    with pytest.raises(ReleaseProgramError, match=r"PR #7: .*HTTP 502"):
        _inputs(monkeypatch, client, placement="quiet")


def test_a_git_failure_while_placing_builds_no_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    """l-tests-r2: an error the build handles, as one that places no PR."""
    from fr.release_fragments import PlaceGitError

    def fails(self: FakeGit, landing: str) -> None:
        raise PlaceGitError("bad object")

    monkeypatch.setattr(FakeGit, "first_release", fails)
    with pytest.raises(ReleaseProgramError, match="no slot is built: bad object"):
        _inputs(monkeypatch, FakeClient({7: _view([])}), placement="quiet")


def test_a_slots_pr_is_read_at_the_fr_tip(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.triage.queue_release import slot_facts

    client = FakeClient({42: {**_view([]), "head_repo": "o/r"}})
    client.by_head = [{**_by_head(3), "isCrossRepository": False, "headRepositoryOwner": None}]
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=42, title="t",
                       head=B, head_ref="feat/x", fragment="d")  # fmt: skip
    got = _inputs(monkeypatch, client, placement="quiet", entries=[entry])
    facts = slot_facts(got, [42], datetime(2026, 12, 9, tzinfo=UTC))
    (pr,) = facts["prs"]
    assert (pr["number"], pr["frCommit"], pr["frPrevious"]) == (42, F, E)
    assert "earlier" not in facts


# -- one table of histories through the driver's path and the check's ------------------------


@dataclass
class History:
    """A clone with a bare origin, its `fr` push log, the PRs merged since v1.0.0, the PRs the
    forge says merged from each head (`list_prs_by_head`), and what lands next, if anything."""

    box: Any
    landings: dict[int, str]
    earlier: dict[str, list[dict[str, object]]]
    heads: dict[int, str] = field(default_factory=dict)
    """The head of each PR that is not `feat/x`'s."""
    slot: list[int] = field(default_factory=list)
    """The PRs of the slot the driver builds before the check reads its release."""
    land: Callable[[], None] = lambda: None
    """Land the slot, or the release alone: what `main` holds when the check runs."""


A_DIR = "features/2026-12/a"


def _history(tmp_path: Path, case: str) -> History:
    from tests.unit.release_fragments_support import Sandbox, feature, fragment, run_git

    box = Sandbox(tmp_path / "clone")
    run_git(box.root, "tag", "v1.0.0")
    files = {f"{A_DIR}/feature.yaml": feature("feat/x"), f"{A_DIR}/change.yaml": fragment()}
    edited = {f"{A_DIR}/change.yaml": fragment("major", "edited")}
    first = box.fr("2026-12-20T09:00:00Z", files)
    earlier: list[dict[str, object]] = []
    got = History(box, {}, {"feat/x": earlier})
    push = ("push", "-q", "origin", "main", "fr", "--tags")

    def merged(number: int, at: str) -> None:
        earlier.append({"number": number, "headRefName": "feat/x", "isCrossRepository": False,
                        "mergedAt": at, "baseRefName": "main"})  # fmt: skip

    def slot_lands(at: str) -> None:
        got.landings[2] = box.main("feat: x (#2)", when=at)
        box.release("1.0.1", box.moves[0].after, [2], when=at)
        run_git(box.root, *push)

    if case == "reused far back":
        merged(1, "2026-12-20T09:30:00Z")
        for hour in range(10, 16):
            box.fr(f"2026-12-20T{hour}:00:00Z")
        merged(2, "2026-12-20T16:30:00Z")
    elif case in ("edited after", "train"):
        box.fr("2026-12-20T12:00:00Z", edited, dated="2026-12-20T08:00:00Z")
        merged(2, "2026-12-20T13:00:00Z" if case == "train" else "2026-12-20T11:00:00Z")
    elif case == "the previous PR closed unmerged":  # #2 reuses its head and its fragment
        got.landings[1] = box.main("feat: x (#1)", when="2026-12-20T09:30:00Z")
        box.release("1.0.1-rc.1", first, [1], when="2026-12-20T09:30:01Z")
        box.fr("2026-12-20T10:00:00Z")
        got.slot = [2]
        got.land = lambda: slot_lands("2026-12-20T11:00:00Z")
    elif case == "a clock two seconds slow":  # built after the edit, stamped before it
        box.fr("2026-12-20T11:00:00Z", edited)
        box.fr("2026-12-20T11:30:00Z")
        got.slot = [2]
        got.land = lambda: slot_lands("2026-12-20T10:59:58Z")
    elif case == "a slow clock dates a later landing first":  # #1 by the forge, #2 by the driver
        merged(1, "2026-12-20T11:00:05Z")
        got.landings[1] = box.main("feat: x (#1)", when="2026-12-20T10:54:00Z")
        box.release("1.0.1-rc.1", first, [1], when="2026-12-20T10:54:01Z")
        box.fr("2026-12-20T11:20:00Z", edited)
        got.slot = [2]
        got.land = lambda: slot_lands("2026-12-20T10:55:00Z")
    elif case == "closed unmerged, then another PR's release":  # #1 landed with no release
        got.landings[1] = box.main("feat: x (#1)", when="2026-12-20T10:00:00Z")
        box.fr("2026-12-20T11:00:00Z", edited)  # what nobody reviewed
        got.heads, got.earlier["feat/y"], got.slot = {2: "feat/y"}, [], [2]
        got.land = lambda: slot_lands("2026-12-20T12:00:00Z")
    else:
        assert case == "closed unmerged, then released alone"
        got.landings[2] = box.main("feat: x (#2)", when="2026-12-20T10:00:00Z")
        tip = box.fr("2026-12-20T12:00:00Z", edited)

        def alone() -> None:
            box.release("1.0.1", tip, [], when="2026-12-20T13:00:00Z")
            run_git(box.root, *push)

        got.land = alone
    if any(pr["number"] == 2 for pr in earlier):
        got.landings[2] = box.main("feat: x (#2)")
    if case == "train":
        box.main("release: v1.0.1-rc.1", f"fr-commit: {first}\nlast-final: v1.0.0", bot=True)
    origin = tmp_path / "origin.git"
    run_git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    run_git(box.root, "remote", "add", "origin", str(origin))
    run_git(box.root, *push)
    return got


def _checked(history: History) -> list[dict[str, Any]]:
    """The records the check before the tag places: each PR the forge merged, and one it closed
    unmerged as `merged_facts` reads it."""
    import release_forge

    from tests.unit.release_fragments_support import gh_reads, place_in_process, run_git

    box, earlier = history.box, history.earlier
    reads = gh_reads(box.moves, earlier)

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["pr", "view"]:
            view = {"number": int(args[2]), "state": "CLOSED", "mergedAt": None,
                    "headRefName": history.heads.get(int(args[2]), "feat/x"),
                    "isCrossRepository": False}  # fmt: skip
            return subprocess.CompletedProcess(args, 0, json.dumps(view), "")
        return reads(args)

    cmds = release_forge.Commands(gh_read=read, place=place_in_process)
    merged = {p["number"]: p for p in earlier["feat/x"]}
    prs: list[dict[str, Any]] = []
    for number, landing in sorted(history.landings.items()):
        date = run_git(box.root, "show", "-s", "--format=%cI", landing)
        record = merged.get(number) or release_forge._closed_unmerged(cmds, number, date)
        assert isinstance(record, dict)
        prs.append({**record, "landing": landing})
    placed: list[dict[str, Any]] = release_forge.placed_prs(box.root, cmds, prs, box.moves[0].after)
    return placed


@pytest.mark.parametrize(
    "case",
    ["edited after", "reused far back", "train", "the previous PR closed unmerged",
     "a clock two seconds slow", "a slow clock dates a later landing first",
     "closed unmerged, then released alone",
     "closed unmerged, then another PR's release"],
)  # fmt: skip
def test_the_driver_and_the_check_place_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import release_forge
    from fr.commands import release_cmd
    from fr.ghclient import branch_moves_of
    from fr.triage.queue_release import slot_facts

    for module in (release_facts, release_cmd):
        monkeypatch.setattr(module, "RELEASE_PAGE_CAP", 2)
    monkeypatch.setattr(release_forge, "FR_PAGE_CAP", 2)
    monkeypatch.setattr(release_facts, "fragment_reader", lambda c: FakeFragments())
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    history = _history(tmp_path, case)
    box = history.box
    pages = box.pages()

    class Forge(FakeClient):
        def branch_moves(self, repo: str, branch: str, pages_: int = 30) -> Iterator[HeadChange]:
            read = iter(pages)
            return branch_moves_of(lambda _c: (lambda p: (p["entries"], p["next"]))(next(read)),
                                   pages_)  # fmt: skip

    heads = {n: history.heads.get(n, "feat/x") for n in (1, 2)}
    client = Forge({n: {**_view([]), "head_ref": head} for n, head in heads.items()})
    client.by_head = history.earlier["feat/x"]

    def driver(slot: list[int]) -> list[tuple[object, ...]]:
        entries = [EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=n, title="t", head=B,
                              head_ref=heads[n], fragment="d") for n in slot]  # fmt: skip
        got = release_facts.release_inputs(
            Checkout(box.root), client, "o/r", "main", entries, placement="quiet", envs=None,
            envs_missing=None,
        )  # fmt: skip
        return keys(slot_facts(got, slot, datetime(2026, 12, 21, tzinfo=UTC))["prs"])

    def keys(prs: Sequence[Any]) -> list[tuple[object, ...]]:
        assert all(("frPreviousCut" in p) is (case == "reused far back" and p["number"] == 2)
                   for p in prs)  # fmt: skip
        return [(p["number"], p["frCommit"], p.get("frPrevious", "-")) for p in prs]

    built = driver(history.slot)
    history.land()
    assert built == keys(_checked(history))
    if history.slot:  # and a later pass, which reads the slot's PRs as landed
        assert driver([]) == built
    tip, first = box.moves[0].after, box.moves[-1].after
    if case == "reused far back":  # the log is cut before that merge
        assert built[-1] == (2, tip, box.moves[3].before)
    else:
        want: dict[str, tuple[object, object]] = {
            "edited after": (first, "-"),
            "train": (first, "-"),
            "the previous PR closed unmerged": (tip, first),
            "a clock two seconds slow": (tip, "-"),
            "a slow clock dates a later landing first": (tip, first),
            "closed unmerged, then released alone": (first, "-"),
            "closed unmerged, then another PR's release": (tip, "-"),
        }
        assert built[-1] == (2, *want[case])
    if history.heads or case == "a slow clock dates a later landing first":
        assert built[0] == (1, first, "-")


# -- a slot is built only on the fragment its approval holds (R11) ------------------------------


@pytest.mark.parametrize(
    ("head_ref", "fragment", "said"),
    [
        ("feat/moved", "d", "is not the one approved"),
        ("feat/unread", "d", "cannot be read, so no slot is built: HTTP 502"),
        ("feat/x", None, "holds no digest of its change fragment yet"),
    ],
)
def test_a_slot_whose_fragment_is_not_the_approved_one_is_not_built(
    monkeypatch: pytest.MonkeyPatch, head_ref: str, fragment: str | None, said: str
) -> None:
    client = FakeClient({42: {**_view([]), "head_ref": head_ref}})
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=42, title="t",
                       head=B, head_ref=head_ref, fragment=fragment)  # fmt: skip
    with pytest.raises(ReleaseProgramError, match=f"PR #42.*{said}") as caught:
        _inputs(monkeypatch, client, placement="quiet", entries=[entry])
    # only the first was read and differs: the others are reads a landing waits for (p1-r11)
    assert isinstance(caught.value, ReleaseMovedError) is (head_ref == "feat/moved")
    # under `repo` the fragment is in the diff: nothing is compared
    _inputs(monkeypatch, client, placement="repo", entries=[entry])
