"""The proof of a batch's landings (spec 2026-12-batch-prerequisite-ancestry R1-R5, R12).

Over throwaway repositories in tmp_path (an origin, a clone of it, fictional names) and a fake
`pr_view`: nothing reaches a forge. A landing is the merge commit the forge names, never the
PR's head; whatever cannot be read is a hold that names the prerequisite, what was expected,
what was found and the recovery. The recoveries that change a clone are followed here, in the
clone they are printed for, to a proven start.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.isolation.requires import Landing
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import Batch, Facts, Issue, PullRequest
from fr.triage.prerequisites import AGAIN, Reads, StartProof, ensure_start, hold_text, prove

REPO = "example-org/demo"
OTHER = "example-org/other"
DISPATCHED = "2026-12-29T10:00:00Z"


@pytest.fixture(autouse=True)
def _hermetic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@t")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(repo: Path, name: str) -> str:
    (repo / name).write_text(f"{name}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", name)
    return git(repo, "rev-parse", "HEAD")


@dataclass
class Origin:
    """A bare origin, a developer clone that lands PRs on it, and the driver's clone."""

    bare: Path
    dev: Path
    clone: Path

    def land(self, branch: str, *, squash: bool = False) -> tuple[str, str]:
        """Merge a PR of *branch* into main on origin: (its head, its landing)."""
        git(self.dev, "switch", "-q", "-c", branch, "main")
        head = commit(self.dev, branch.replace("/", "-"))
        git(self.dev, "switch", "-q", "main")
        if squash:
            git(self.dev, "merge", "-q", "--squash", branch)
            git(self.dev, "commit", "-qm", f"squash {branch}")
        else:
            git(self.dev, "merge", "-q", "--no-ff", "-m", f"merge {branch}", branch)
        git(self.dev, "push", "-q", "origin", "main", branch)
        return head, git(self.dev, "rev-parse", "HEAD")

    def move(self) -> str:
        """An unrelated commit on origin's main."""
        sha = commit(self.dev, f"unrelated-{git(self.dev, 'rev-list', '--count', 'HEAD')}")
        git(self.dev, "push", "-q", "origin", "main")
        return sha

    def fetched(self) -> Checkout:
        checkout = Checkout(self.clone)
        checkout.fetch()
        return checkout


def origin(tmp_path: Path, name: str = "demo") -> Origin:
    bare = tmp_path / f"{name}.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    dev = tmp_path / f"{name}-dev"
    subprocess.run(["git", "clone", "-q", str(bare), str(dev)], check=True, capture_output=True)
    git(dev, "switch", "-q", "-c", "main")
    commit(dev, "README.md")
    git(dev, "push", "-q", "-u", "origin", "main")
    git(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    clone = tmp_path / f"{name}-clone"
    subprocess.run(["git", "clone", "-q", str(bare), str(clone)], check=True, capture_output=True)
    return Origin(bare, dev, clone)


@dataclass
class Forge:
    """A fake `pr_view`: what a test loaded, every call recorded."""

    prs: dict[tuple[str, int], dict[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, int]] = field(default_factory=list)
    error: Exception | None = None

    def merged(self, repo: str, number: int, landing: str, base: str = "main") -> None:
        self.prs[repo, number] = {"state": "MERGED", "merge_commit": landing, "base_ref": base}

    def view(self, repo: str, number: int) -> Mapping[str, Any]:
        self.calls.append((repo, number))
        if self.error is not None:
            raise self.error
        return self.prs[repo, number]

    pr_view = view

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        return []


def batch(bid: str, n: int, *, repo: str = "demo", **kw: Any) -> Batch:
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"{repo}#{n}"], **kw})


def merged(bid: str, n: int, *, repo: str = "demo") -> Batch:
    event = {
        "kind": "dispatch",
        "at": DISPATCHED,
        "runner": "herdr",
        "handle": bid,
        "branch": f"feat/batch-{bid}",
    }
    return batch(bid, n, repo=repo, events=[event])


def facts(*landed: tuple[str, int, str], open_: tuple[int, ...] = ()) -> Facts:
    """Facts where each (owner/repo, n, batch id) is a merged PR #n of `feat/batch-<id>` whose
    member issue #n is closed; *open_* are open issues of REPO."""
    issues = [
        Issue(
            repo=r,
            number=n,
            title=f"i{n}",
            state="closed",
            author_association="OWNER",
            url=f"https://github.com/{r}/issues/{n}",
        )
        for r, n, _ in landed
    ]
    issues += [
        Issue(
            repo=REPO,
            number=n,
            title=f"i{n}",
            state="open",
            author_association="OWNER",
            url=f"https://github.com/{REPO}/issues/{n}",
        )
        for n in open_
    ]
    prs = [
        PullRequest(
            repo=r,
            number=n,
            title=b,
            state="MERGED",
            is_draft=False,
            url=f"https://github.com/{r}/pull/{n}",
            head_ref=f"feat/batch-{b}",
            head_oid="0" * 40,
            author="operator",
            cross_repo=False,
            created_at="2026-12-29T11:00:00Z",
        )
        for r, n, b in landed
    ]
    return Facts(
        viewer="operator",
        schema=3,
        scope="example-org",
        kind="org",
        collected_at="2026-12-30T09:00:00+00:00",
        repos=sorted({REPO, OTHER}),
        issues=issues,
        prs=prs,
        config={},
    )


def proof_of(
    dependent: Batch,
    batches: list[Batch],
    world: Facts,
    forge: Forge,
    clones: Mapping[str, Origin],
    *,
    local: bool = True,
) -> StartProof:
    return prove(
        dependent,
        [*batches, dependent],
        world,
        Reads(forge.view, lambda r: clones[r].fetched(), local, {}, lambda d: ""),
    )


def commands(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", text)


# ------------------------------------------------------------------ proven


def test_a_chain_is_proven_on_the_fetched_default_branch(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    a, b = merged("a", 1), batch("b", 2, after=["a"])
    proof = proof_of(b, [a], facts((REPO, 1, "a"), open_=(2,)), forge, {REPO: o})
    assert proof.hold is None
    assert proof.landings == (Landing(landing, "a"),)
    assert proof.default == git(o.dev, "rev-parse", "main") and proof.start is None


def test_a_fan_in_with_one_of_two_landed_is_held_on_the_other(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, one = o.land("feat/batch-a")
    git(o.dev, "switch", "-q", "-c", "elsewhere")
    two = commit(o.dev, "not-on-main")  # the forge names it, but main never got it
    git(o.dev, "push", "-q", "origin", "elsewhere")
    git(o.dev, "switch", "-q", "main")
    forge = Forge()
    forge.merged(REPO, 1, one)
    forge.merged(REPO, 2, two)
    c = batch("c", 3, after=["a", "b"])
    world = facts((REPO, 1, "a"), (REPO, 2, "b"), open_=(3,))
    proof = proof_of(c, [merged("a", 1), merged("b", 2)], world, forge, {REPO: o})
    assert proof.hold is not None and proof.hold.kind == "not-landed"
    assert not proof.hold.yours, "the next pass checks it again by itself"
    assert proof.hold.prerequisite == "b" and two in proof.hold.expected
    assert "lacks it" in proof.hold.found and proof.hold.recovery == AGAIN


def test_a_squash_landing_is_proven_though_the_pr_head_is_not_on_main(tmp_path: Path) -> None:
    o = origin(tmp_path)
    head, landing = o.land("feat/batch-a", squash=True)
    on_main = ["git", "-C", str(o.dev), "merge-base", "--is-ancestor", head, "main"]
    assert subprocess.run(on_main, capture_output=True).returncode == 1  # the head never landed
    forge = Forge()
    forge.merged(REPO, 1, landing)
    proof = proof_of(
        batch("b", 2, after=["a"]),
        [merged("a", 1)],
        facts((REPO, 1, "a"), open_=(2,)),
        forge,
        {REPO: o},
    )
    assert proof.hold is None and proof.landings == (Landing(landing, "a"),)
    assert head not in {ln.sha for ln in proof.landings}


def test_a_later_unrelated_move_of_the_default_branch_holds_nothing(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    world = facts((REPO, 1, "a"), open_=(2,))
    first = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    moved = o.move()
    again = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    assert first.hold is None and again.hold is None and again.default == moved


def test_a_prerequisite_in_another_repository_is_proven_there_and_not_recorded(
    tmp_path: Path,
) -> None:
    here, there = origin(tmp_path), origin(tmp_path, "other")
    _, landing = there.land("feat/batch-a")
    forge = Forge()
    forge.merged(OTHER, 1, landing)
    a = merged("a", 1, repo="other")
    proof = proof_of(
        batch("b", 2, after=["a"]),
        [a],
        facts((OTHER, 1, "a"), open_=(2,)),
        forge,
        {REPO: here, OTHER: there},
    )
    assert proof.hold is None and proof.landings == ()
    assert proof.elsewhere == ((OTHER, Landing(landing, "a")),)


def test_a_waived_prerequisite_is_listed_and_not_proven(tmp_path: Path) -> None:
    o = origin(tmp_path)
    waiver = {"prerequisite": "a", "stage": "obsolete", "reason": "r", "at": DISPATCHED}
    b = batch("b", 2, after=["a"], waivers=[waiver])
    world = facts(open_=(2,)).model_copy(
        update={
            "issues": [
                *facts(open_=(2,)).issues,
                Issue(
                    repo=REPO,
                    number=1,
                    title="i1",
                    state="closed",
                    url=f"https://github.com/{REPO}/issues/1",
                    author_association="OWNER",
                ),
            ]
        }
    )
    forge = Forge()
    proof = proof_of(b, [batch("a", 1)], world, forge, {REPO: o})
    assert proof.hold is None and proof.waived == ("a",) and proof.landings == ()
    assert forge.calls == []


def test_a_remote_runners_proof_never_reads_the_start(tmp_path: Path) -> None:
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-b")  # a stale branch the start would be
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    world = facts((REPO, 1, "a"), open_=(2,))
    local = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    remote = proof_of(
        batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o}, local=False
    )
    assert local.hold is not None and local.hold.kind == "stale-start"
    assert local.hold.yours, "its steps are the operator's"
    assert remote.hold is None and remote.start is None and remote.landings == local.landings


# ------------------------------------------------------------------ holds


def _one(tmp_path: Path, **kw: Any) -> tuple[Origin, Forge, Facts, str]:
    o = origin(tmp_path, **kw)
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    return o, forge, facts((REPO, 1, "a"), open_=(2,)), landing


def _hold(o: Origin, forge: Forge, world: Facts, **kw: Any) -> Any:
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o}, **kw)
    assert proof.hold is not None
    assert proof.hold.prerequisite == "a"
    assert hold_text(proof.hold).startswith("prerequisite a is not proven")
    return proof.hold


def test_fetch_failed(tmp_path: Path) -> None:
    o, forge, world, landing = _one(tmp_path)

    def broken(repo: str) -> Checkout:
        raise GitError("`git fetch` failed: could not read from remote repository")

    proof = prove(
        batch("b", 2, after=["a"]),
        [merged("a", 1), batch("b", 2, after=["a"])],
        world,
        Reads(forge.view, broken, True, {}, lambda d: ""),
    )
    assert proof.hold is not None and proof.hold.kind == "fetch-failed"
    assert landing in proof.hold.expected
    assert "could not read from remote repository" in proof.hold.found
    assert proof.hold.recovery == AGAIN


@pytest.mark.parametrize(
    ("answer", "found"),
    [
        (GhError("HTTP 502"), "the forge read failed: HTTP 502"),
        ({"state": "MERGED", "merge_commit": "", "base_ref": "main"}, "naming no merge commit"),
        ({"state": "OPEN", "merge_commit": "", "base_ref": "main"}, "reads it OPEN"),
        ({}, "with no state"),
    ],
)
def test_landing_unread_whatever_the_forge_says_short_of_a_merge_commit(
    tmp_path: Path, answer: Any, found: str
) -> None:
    o, forge, world, _ = _one(tmp_path)
    if isinstance(answer, Exception):
        forge.error = answer
    else:
        forge.prs[REPO, 1] = answer
    hold = _hold(o, forge, world)
    assert hold.kind == "landing-unread" and found in hold.found
    assert hold.recovery.startswith(AGAIN)
    assert "fr triage batch waive b --after a --reason" in hold.recovery


def test_a_merge_commit_that_is_no_full_id_is_never_a_proof(tmp_path: Path) -> None:
    o, forge, world, landing = _one(tmp_path)
    forge.merged(REPO, 1, landing[:12])
    assert _hold(o, forge, world).kind == "landing-unread"


def test_other_base(tmp_path: Path) -> None:
    o, forge, world, landing = _one(tmp_path)
    forge.merged(REPO, 1, landing, base="release")
    hold = _hold(o, forge, world)
    assert hold.kind == "other-base"
    assert (hold.expected, hold.found) == ("a merge into main", "merged into release")
    assert "else bring release into main, then waive it with `fr triage batch waive b" in (
        hold.recovery
    )


def test_not_landed_when_the_commit_is_not_in_the_clone(tmp_path: Path) -> None:
    o, forge, world, _ = _one(tmp_path)
    forge.merged(REPO, 1, "e" * 40)
    hold = _hold(o, forge, world)
    assert hold.kind == "not-landed" and hold.found == "it is not in the clone"
    assert hold.expected == f"{'e' * 40} on origin/main" and hold.recovery == AGAIN


def test_shallow_is_held_and_its_unshallow_proves_it_in_that_clone(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-a")
    o.move()  # the landing is now below the tip a depth-1 clone brings
    shallow = tmp_path / "shallow-clone"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{o.bare}", str(shallow)],
        check=True,
        capture_output=True,
    )
    o = Origin(o.bare, o.dev, shallow)
    forge = Forge()
    forge.merged(REPO, 1, landing)
    world = facts((REPO, 1, "a"), open_=(2,))
    hold = _hold(o, forge, world)
    assert hold.kind == "shallow" and str(o.clone) in hold.found
    [unshallow] = commands(hold.recovery)
    assert unshallow == f"git -C {o.clone} fetch --unshallow origin"
    subprocess.run(unshallow, shell=True, check=True, capture_output=True)  # as printed
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    assert proof.hold is None


def test_stale_start_is_held_and_its_printed_steps_prove_it(tmp_path: Path) -> None:
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-b")  # made before the landing: it lacks it
    old = git(o.clone, "rev-parse", "feat/batch-b")
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    world = facts((REPO, 1, "a"), open_=(2,))
    hold = _hold(o, forge, world)
    assert hold.kind == "stale-start" and landing in hold.expected
    assert f"feat/batch-b at {old[:12]} lacks it" in hold.found
    assert hold.recovery.endswith(f"Then {AGAIN}.")
    text = hold.recovery
    assert "branch -D" not in text and "push" not in text and "--force" not in text
    for line in commands(text):  # each printed command, as someone who knows only the text
        if line.endswith("commit --no-edit"):
            continue  # the conflict step: the merge did not stop
        subprocess.run(line, shell=True, check=True, capture_output=True)
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    assert proof.hold is None and proof.start is not None and proof.start.kind == "local"
    assert git(o.clone, "merge-base", "--is-ancestor", old, "feat/batch-b") == ""  # kept


def test_start_unread_when_the_record_cannot_be_read(tmp_path: Path) -> None:
    o, forge, world, _ = _one(tmp_path)
    git(o.clone, "config", "--add", "branch.feat/batch-b.fr-requires", "not-a-commit b")
    hold = _hold(o, forge, world)
    assert hold.kind == "start-unread" and "not a full commit id" in hold.found


# ------------------------------------------------------------------ the record


def test_ensure_start_records_then_makes_the_branch_at_the_proven_commit(tmp_path: Path) -> None:
    o, forge, world, landing = _one(tmp_path)
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    made = ensure_start(proof, Checkout(o.clone))
    assert git(o.clone, "rev-parse", "feat/batch-b") == proof.default
    assert git(o.clone, "config", "--get-all", "branch.feat/batch-b.fr-requires") == f"{landing} a"
    assert git(o.clone, "config", "branch.feat/batch-b.fr-start") == proof.default
    assert made.start is not None and made.start.sha == proof.default
    again = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    assert ensure_start(again, Checkout(o.clone)).start == made.start  # left as it is


def test_a_batch_with_no_same_repo_landing_gets_no_branch_and_no_record(tmp_path: Path) -> None:
    o = origin(tmp_path)
    proof = StartProof("b", "feat/batch-b", local=True)
    assert ensure_start(proof, Checkout(o.clone)) == proof
    assert git(o.clone, "branch", "--list", "feat/batch-b") == ""
    assert (
        subprocess.run(
            ["git", "-C", str(o.clone), "config", "--get-regexp", "fr-"], capture_output=True
        ).returncode
        == 1
    )
