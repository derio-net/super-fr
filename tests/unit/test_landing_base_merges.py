"""A merge of the base is not the branch's own work (spec
2026-11-29-closeout-across-release R1-R3, #1711).

Real git in `tmp_path`: the fork point is a question about commit topology,
and only git answers it. Each fixture builds the shape it names and its RED
step reproduced the bug it guards against before the fix.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fr.isolation.landing import Landing, branch_changed_paths, branch_changes_present
from fr.isolation.local import LocalWorktreeDevcontainerTarget
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import IsolationError, IsolationState

from tests.unit.test_isolation import _with_origin


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def _commit(repo: Path, msg: str, files: dict[str, str]) -> str:
    """Write each `name: content` and commit; the new commit's sha."""
    for name, content in files.items():
        (repo / name).write_text(content)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", msg)
    return _git(repo, "rev-parse", "HEAD")


def _merge(repo: Path, into: str, what: str, msg: str) -> str:
    """A real merge commit of `what` into `into` (first parent `into`)."""
    _git(repo, "checkout", "-q", into)
    _git(repo, "merge", "-q", "--no-ff", "-m", msg, what)
    return _git(repo, "rev-parse", "HEAD")


def _project(version: str, setting: str = "old") -> dict[str, str]:
    """`project.txt`: a version line the base's releases rewrite, and a setting
    the branch edits, far enough apart that a merge of both never conflicts.
    The branch's own edit makes its merged blob one the base never held, as
    #1711's `pyproject.toml` was, so only line containment can judge it."""
    filler = "".join(f"filler {n}\n" for n in range(5))
    return {"project.txt": f"version={version}\n{filler}setting={setting}\n"}


def _init(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    files = {**_project("rc7"), "a.txt": "orig\n", "x.txt": "orig\n"}
    return repo, _commit(repo, "S: base", files)


@dataclass(frozen=True)
class Topology:
    repo: Path
    start: str  # S: where fr cut the branch
    tip: str  # T: the local branch tip
    head: str  # H: the PR head that landed (a later merge of the base into T)


def _issue_1711(tmp_path: Path) -> Topology:
    """The spec's Design-shape topology, the #1711 shape.

    base (first-parent):  S ── B1 ── B2 ─────────── L ── R (release)
                           \\     \\      \\          /
    branch:                 A ── M1=T ── H ────────╯

    L reaches T only through its second parent, so the first-parent landing
    walk from T ends at T and the fork falls back to `start` = S, whose diff to
    T carries B1's `version=rc7b`: gone from the base after R.
    """
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A: the branch's own change", {**_project("rc7", "new"), "a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B1: base moves", _project("rc7b"))
    tip = _merge(repo, "feature", "main", "M1: merge main into feature")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B2: base moves again", _project("rc8"))
    _git(repo, "checkout", "-q", "-b", "pr-head", tip)
    head = _merge(repo, "pr-head", "main", "H: merge main into the PR head")
    _merge(repo, "main", "pr-head", "L: land the PR")
    _commit(repo, "R: release", _project("final", "new"))
    return Topology(repo, s, tip, head)


def test_a_merge_of_the_base_is_not_the_branchs_own_change(tmp_path: Path) -> None:
    t = _issue_1711(tmp_path)
    res = branch_changes_present(subprocess_runner, t.repo, t.tip, "main", start=t.start)
    assert res.missing == []
    assert res.changes_present


def _verdict(repo: Path, tip: str, start: str) -> list[str]:
    return branch_changes_present(subprocess_runner, repo, tip, "main", start=start).missing


def test_a_merged_side_topic_reverted_on_the_base_still_reads_missing(tmp_path: Path) -> None:
    """R2: a side topic X, merged into the branch, is the branch's own work.

    X forks from S itself, so `merge-base(X, M^1)` IS the fork: only the
    first-parent test (X is not on the base's own line) keeps it from being
    taken for a merge of the base, whose diff would no longer hold `x.txt`."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "X: a side topic", {"x.txt": "side\n"})
    _git(repo, "checkout", "-q", "-b", "feature", s)
    _commit(repo, "A: the branch's own change", {"a.txt": "mine\n"})
    tip = _merge(repo, "feature", "side", "M1: merge the side topic")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "revert the side topic", {"x.txt": "orig\n"})
    assert _verdict(repo, tip, s) == ["x.txt"]


def test_an_earlier_landing_reverted_still_reads_missing(tmp_path: Path) -> None:
    """R2: a base commit B that already holds an earlier landing of the branch.

    B is on the base's first-parent line, so only the merge-base test
    (`merge-base(B, M^1)` = A, newer than the fork S) keeps it from being the
    fork, whose diff would hold `b.txt` alone and miss the reverted `a.txt`.
    The second landing goes through a PR head that merged the base again, as
    in #1711, so the landing walk ends at the tip and the fork starts at S."""
    t = _earlier_landing(tmp_path)
    _commit(t.repo, "revert the first landing", {"a.txt": "orig\n"})
    assert _verdict(t.repo, t.tip, t.start) == ["a.txt"]


def _earlier_landing(tmp_path: Path) -> Topology:
    """`test_an_earlier_landing_reverted_still_reads_missing`'s topology, before the
    revert: the walk asks `--is-ancestor` of the merge-base A against the fork S."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A: the branch's own change", {"a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")  # the first landing
    _commit(repo, "B: base moves", _project("rc7b"))
    _merge(repo, "feature", "main", "M1: merge main into feature")
    tip = _commit(repo, "C: more of the branch", {"b.txt": "more\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B': base moves again", {"other.txt": "other\n"})
    _git(repo, "checkout", "-q", "-b", "pr-head", tip)
    head = _merge(repo, "pr-head", "main", "H: merge main into the PR head")
    _merge(repo, "main", "pr-head", "L2: the second landing")
    return Topology(repo, s, tip, head)


def test_a_fast_forward_without_base_merges_keeps_start(tmp_path: Path) -> None:
    """#757 unchanged: no merge on the branch, so the fork stays `start`."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    tip = _commit(repo, "A: the branch's own change", {"a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "revert it", {"a.txt": "orig\n"})
    assert _verdict(repo, tip, s) == ["a.txt"]


def test_several_base_merges_move_the_fork_to_the_newest(tmp_path: Path) -> None:
    """R1: each merge of the base moves the fork, oldest first, so the fork is
    B2 and not B1 (whose diff to T would still carry B2's `version=rc8`)."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A: the branch's own change", {**_project("rc7", "new"), "a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B1", _project("rc7b"))
    _merge(repo, "feature", "main", "M1: merge main")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B2", _project("rc8"))
    tip = _merge(repo, "feature", "main", "M2: merge main again")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B3", _project("rc9"))
    _git(repo, "checkout", "-q", "-b", "pr-head", tip)
    _merge(repo, "pr-head", "main", "H: merge main into the PR head")
    _merge(repo, "main", "pr-head", "L: land the PR")
    _commit(repo, "R: release", _project("final", "new"))
    assert _verdict(repo, tip, s) == []


def test_verify_merge_live_and_reaped_agree_across_a_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: the live path (`start` = the recorded base_sha) and the reaped one
    (no state, `start` = None) give one verdict for the #1711 shape, with the
    PR head on the remote and the older local tip beside it."""
    t = _issue_1711(tmp_path)
    _with_origin(t.repo)
    _git(t.repo, "push", "-q", "origin", f"{t.head}:refs/heads/feature")
    target = LocalWorktreeDevcontainerTarget(t.repo, runner=subprocess_runner)
    monkeypatch.setattr(target, "_pr", lambda state: {"state": "MERGED", "url": "u"})
    monkeypatch.setattr(target, "_pr_from", lambda cwd, b: {"state": "MERGED"})
    state = IsolationState(
        repo_root=t.repo,
        branch="feature",
        worktree=t.repo,
        profile="dev",
        created_at="t",
        base_sha=t.start,
    )
    live = target.verify_merge(state, default_branch="main")
    reaped = target.verify_merge_reaped("feature", default_branch="main")
    assert live["missing"] == reaped["missing"] == []
    assert live["verified"] is reaped["verified"] is True
    assert branch_changed_paths(subprocess_runner, t.repo, "feature", "main", t.start) == [
        "a.txt",
        "project.txt",
    ]


def _walk_call(argv: list[str], *head: str) -> bool:
    """`argv` is `git <head...> <two more args>`: one of the base-merge walk's own calls."""
    return argv[1 : 1 + len(head)] == list(head) and len(argv) == 3 + len(head)


@pytest.mark.parametrize(
    ("topology", "fails", "result", "match"),
    [
        (
            _issue_1711,
            lambda a: "--merges" in a,
            (128, "", "fatal: boom"),
            r"rev-list --merges .*boom",
        ),
        (
            _issue_1711,
            lambda a: a[1:3] == ["rev-list", "--first-parent"] and len(a) == 4,
            (128, "", "fatal: boom"),
            r"rev-list --first-parent .*boom",
        ),
        (
            _issue_1711,
            lambda a: _walk_call(a, "merge-base", "--all"),
            (128, "", "fatal: boom"),
            r"merge-base --all .*boom",
        ),
        (
            _issue_1711,
            lambda a: _walk_call(a, "merge-base", "--all"),
            (0, "", ""),
            r"merge-base --all .* printed no commit",
        ),
        (
            _earlier_landing,
            lambda a: _walk_call(a, "merge-base", "--is-ancestor"),
            (128, "", "fatal: boom"),
            r"is-ancestor .*boom",
        ),
    ],
    ids=["merges", "base-line", "merge-base-all", "merge-base-all-empty", "is-ancestor"],
)
def test_a_failing_git_call_in_the_walk_raises(
    tmp_path: Path,
    topology: Any,
    fails: Any,
    result: tuple[int, str, str],
    match: str,
) -> None:
    """R2: a failed merge walk raises; it never reads as "present" (#705). l-tests-r5:
    every git call of the walk, and `merge-base --all` exiting 0 with no output."""
    t = topology(tmp_path)
    seen: list[list[str]] = []

    def failing(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        # `_fork_point`'s own `--is-ancestor start merge_base` precedes the walk
        if fails(argv) and not (argv[2] == "--is-ancestor" and argv[3] == t.start):
            seen.append(argv)
            return subprocess.CompletedProcess(argv, *result)
        return subprocess_runner(argv, **kw)

    with pytest.raises(IsolationError, match=match):
        branch_changes_present(failing, t.repo, t.tip, "main", start=t.start)
    assert seen, "the failing call was never made"


def _dated_git(repo: Path, clock: list[int], *args: str) -> str:
    """`_git` with a committer and author date that move 100 s per call, so git's
    choice among several merge bases (it goes by date) is the same on every host."""
    import os

    clock[0] += 100
    stamp = f"{clock[0]} +0000"
    env = {**os.environ, "GIT_COMMITTER_DATE": stamp, "GIT_AUTHOR_DATE": stamp}
    res = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return res.stdout.strip()


@pytest.mark.parametrize("order", ["branch-first", "base-first"])
def test_a_criss_cross_landing_reverted_still_reads_missing(tmp_path: Path, order: str) -> None:
    """Review p1-r1: the branch merges base commit F (moving the fork to F), the
    base then lands the branch's A on its own with --no-ff and moves to P, the
    branch merges P and lands again through a PR head that merged the base; the
    base reverts A. `merge-base --all P M0` is {F, A}: plain `merge-base` may print
    F (base-first order), and the fork would move past A. Every base must pass."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    clock = [1_700_000_000]

    def commit(msg: str, files: dict[str, str]) -> str:
        for name, content in files.items():
            (repo / name).write_text(content)
        _dated_git(repo, clock, "add", "-A")
        _dated_git(repo, clock, "commit", "-qm", msg)
        return _dated_git(repo, clock, "rev-parse", "HEAD")

    def merge(into: str, what: str, msg: str) -> str:
        _dated_git(repo, clock, "checkout", "-q", into)
        _dated_git(repo, clock, "merge", "-q", "--no-ff", "-m", msg, what)
        return _dated_git(repo, clock, "rev-parse", "HEAD")

    start = commit("S", {"a.txt": "orig\n", "v.txt": "v1\n", "f.txt": "orig\n"})
    if order == "branch-first":
        _dated_git(repo, clock, "checkout", "-q", "-b", "feature")
        a = commit("A", {"a.txt": "mine\n"})
        _dated_git(repo, clock, "checkout", "-q", "main")
        commit("F", {"f.txt": "F\n"})
    else:
        commit("F", {"f.txt": "F\n"})
        _dated_git(repo, clock, "checkout", "-q", "-b", "feature", start)
        a = commit("A", {"a.txt": "mine\n"})
    merge("feature", "main", "M0: merge F")
    _dated_git(repo, clock, "checkout", "-q", "main")
    _dated_git(repo, clock, "merge", "-q", "--no-ff", "-m", "L1: land A", a)
    commit("P", {"v.txt": "v2\n"})
    merge("feature", "main", "M: merge P")
    tip = commit("C", {"b.txt": "more\n"})
    _dated_git(repo, clock, "checkout", "-q", "main")
    commit("B2", {"o.txt": "o\n"})
    _dated_git(repo, clock, "checkout", "-q", "-b", "pr-head", tip)
    merge("pr-head", "main", "H: merge the base")
    merge("main", "pr-head", "L2: land the PR")
    commit("revert A", {"a.txt": "orig\n"})

    verdict = branch_changes_present(subprocess_runner, repo, tip, "main", start=start)

    assert verdict.missing == ["a.txt"]


# --- l-tests-r4: the callers that reap and archive read the same verdict ---------------


@pytest.mark.parametrize("recorded", [True, False], ids=["live", "reaped"])
def test_the_reap_hazard_and_archives_landed_guard_accept_the_1711_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recorded: bool
) -> None:
    """`fr isolation down`'s reap hazard and `fr archive --branch`'s `_require_landed` both
    call `branch_changes_present`; on #1711 neither may read the release's version line as
    the branch's unlanded work."""
    from fr.commands import archive_cmd

    t = _issue_1711(tmp_path)
    _with_origin(t.repo)
    _git(t.repo, "checkout", "-q", "feature")
    target = LocalWorktreeDevcontainerTarget(t.repo, runner=subprocess_runner)
    monkeypatch.setattr(target, "_resolve_default_branch", lambda: "main")
    state = IsolationState(
        repo_root=t.repo,
        branch="feature",
        worktree=t.repo,
        profile="dev",
        created_at="t",
        base_sha=t.start if recorded else None,
    )

    assert target._reap_hazard(state) is None

    monkeypatch.setattr(archive_cmd, "recorded_start", lambda root, b: state.base_sha)
    archive_cmd._require_landed(t.repo, "feature", [t.tip], "origin/main")  # no Exit


def _ff_after_base_merge(tmp_path: Path) -> Topology:
    """The branch merges its base, then lands by fast-forward, then a release rewrites
    the version line the merged base commit held.

    base:    S ── B1 ─────────── (ff) ── R (release)
              \\     \\               /
    branch:    A ── M1=T ───────────╯
    """
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A: the branch's own change", {**_project("rc7", "new"), "a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B1: base moves", _project("rc7b"))
    tip = _merge(repo, "feature", "main", "M1: merge main into feature")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "R: release", _project("final", "new"))
    return Topology(repo, s, tip, tip)


def test_a_fast_forward_after_a_base_merge_survives_a_release(tmp_path: Path) -> None:
    t = _ff_after_base_merge(tmp_path)
    assert _verdict(t.repo, t.tip, t.start) == []


def test_a_fast_forward_after_a_base_merge_then_reverted_reads_missing(tmp_path: Path) -> None:
    t = _ff_after_base_merge(tmp_path)
    _commit(t.repo, "revert the branch's own change", {"a.txt": "orig\n"})
    assert _verdict(t.repo, t.tip, t.start) == ["a.txt"]


def _relanded(
    tmp_path: Path, first: str, again: str, base_merge: bool = True
) -> tuple[Path, str, str]:
    """#1818: the branch lands, takes its base in (which holds that landing), goes on, and
    lands again directly. (repo, start, tip), with main checked out.

    base:    S ── A (landed) ── B ──────── L2
              \\  /               \\        /
    branch:    A ──────────────── M1 ── C=T

    The walk from T finds L2 and stops at B, which already holds A's change, so `B..T` is
    C's change alone and nobody judged a revert of A."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A: the branch's own change", {"a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", first, "-m", "L1", "feature")
    _commit(repo, "B: base moves", _project("rc8"))
    _git(repo, "checkout", "-q", "feature")
    if base_merge:
        _git(repo, "merge", "-q", "--no-ff", "-m", "M1: merge main into feature", "main")
    tip = _commit(repo, "C: more of the branch", {"b.txt": "more\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", again, "-m", "L2", "feature")
    if again == "--squash":
        _git(repo, "commit", "-qm", "L2")
    return repo, s, tip


@pytest.mark.parametrize("base_merge", [True, False], ids=["base-merged", "went-on"])
@pytest.mark.parametrize("again", ["--no-ff", "--squash"])
@pytest.mark.parametrize("first", ["--ff-only", "--no-ff"])
def test_a_direct_relanding_still_judges_the_first_landing(
    tmp_path: Path, first: str, again: str, base_merge: bool
) -> None:
    repo, s, tip = _relanded(tmp_path, first, again, base_merge)
    # The base's own release rewrites a line B wrote: never the branch's change.
    _commit(repo, "R: release", _project("final"))
    assert _verdict(repo, "feature", s) == []

    _commit(repo, "revert the first landing", {"a.txt": "orig\n"})

    assert _verdict(repo, "feature", s) == ["a.txt"]
    # A caller that judges a commit names the branch whose reflog to read.
    by_sha = branch_changes_present(subprocess_runner, repo, tip, "main", s, made_on="feature")
    assert by_sha.missing == ["a.txt"]


def test_an_undone_first_landing_is_the_branchs_own_choice(tmp_path: Path) -> None:
    repo, s, _tip = _relanded(tmp_path, "--ff-only", "--no-ff")
    _git(repo, "checkout", "-q", "feature")
    _commit(repo, "the branch takes A back", {"a.txt": "orig\n"})
    _merge(repo, "main", "feature", "L3")
    assert _verdict(repo, "feature", s) == []


def test_a_branch_moved_to_a_newer_base_before_its_work_has_no_earlier_landing(
    tmp_path: Path,
) -> None:
    """The same graph as a fast-forward landing; only the reflog tells them apart. Taking
    B1 for the branch's own would read its rewritten version line as missing."""
    repo, s = _init(tmp_path)
    _git(repo, "branch", "feature")
    _commit(repo, "B1", _project("rc8"))
    _git(repo, "checkout", "-q", "feature")
    _git(repo, "merge", "-q", "--ff-only", "main")
    _commit(repo, "A: the branch's own change", {"a.txt": "mine\n"})
    _merge(repo, "main", "feature", "L")
    _commit(repo, "R: release", _project("final"))
    assert _verdict(repo, "feature", s) == []
    assert branch_changed_paths(subprocess_runner, repo, "feature", "main", s) == ["a.txt"]


def test_an_earlier_landing_never_hides_an_unlanded_commit(tmp_path: Path) -> None:
    """d-r1: C landed by squash, then the branch took it back and that never landed. The
    net diff since the fork is empty; only the PR's head says there is work."""
    repo, s, landed = _relanded(tmp_path, "--ff-only", "--squash")
    _git(repo, "checkout", "-q", "feature")
    (repo / "b.txt").unlink()
    _commit(repo, "take C back", {})
    pr = {"state": "MERGED", "headRefOid": landed}
    res = branch_changes_present(
        subprocess_runner, repo, "feature", "main", s, landing=Landing("feature", "main", pr, None)
    )
    assert res.missing == ["b.txt"]


def test_another_prs_revert_in_a_shared_file_is_not_the_branchs(tmp_path: Path) -> None:
    """d-r3: the earlier landing is judged by what it landed, not by the later tip."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A", _project("rc7", "new"))
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "another PR", _project("rc8", "new"))
    _merge(repo, "feature", "main", "M1")
    _commit(repo, "C", {"b.txt": "more\n"})
    _merge(repo, "main", "feature", "L2")
    _commit(repo, "revert the other PR", _project("rc7", "new"))
    assert _verdict(repo, "feature", s) == []
    _commit(repo, "revert A", _project("rc7"))
    assert _verdict(repo, "feature", s) == ["project.txt"]


def test_a_base_commit_landed_through_the_branch_stays_the_bases(tmp_path: Path) -> None:
    """d-r4: the base fast-forwards to the branch's merge of B1, which takes B1 off the
    base's first-parent line."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A", {"a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "B1", {"x.txt": "base\n"})
    _merge(repo, "feature", "main", "M1")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "B2", {"other.txt": "other\n"})
    _git(repo, "checkout", "-q", "feature")
    _commit(repo, "C", {"b.txt": "more\n"})
    _merge(repo, "main", "feature", "L2")
    _commit(repo, "revert B1", {"x.txt": "orig\n"})
    assert _verdict(repo, "feature", s) == []


@pytest.mark.parametrize(("content", "missing"), [("new\n", []), ("orig\n", ["x.txt"])])
def test_an_earlier_landed_deletion_is_undone_only_by_the_old_file(
    tmp_path: Path, content: str, missing: list[str]
) -> None:
    """d-r5."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    (repo / "x.txt").unlink()
    _commit(repo, "A: delete", {})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _commit(repo, "B", {"other.txt": "other\n"})
    _merge(repo, "feature", "main", "M1")
    _commit(repo, "C", {"b.txt": "more\n"})
    _merge(repo, "main", "feature", "L2")
    _commit(repo, "the file is back", {"x.txt": content})
    assert _verdict(repo, "feature", s) == missing


def test_a_start_this_repo_does_not_have_is_no_evidence(tmp_path: Path) -> None:
    """d-r7."""
    repo, _s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A", {"a.txt": "mine\n"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "squash", {"a.txt": "mine\n"})
    assert _verdict(repo, "feature", "1" * 40) == []


def _on(repo: Path, branch: str, msg: str, files: dict[str, str]) -> str:
    _git(repo, "checkout", "-q", branch)
    return _commit(repo, msg, files)


def _take_main_and_reland(repo: Path) -> None:
    """The base moves, the branch merges it, changes another file and lands again."""
    _on(repo, "main", "the base moves", {"other.txt": "other\n"})
    _merge(repo, "feature", "main", "take main in")
    _commit(repo, "C: more of the branch", {"b.txt": "more\n"})
    _merge(repo, "main", "feature", "L2: the second landing")


@pytest.mark.parametrize("resolution", ["mine\ntheirs\n", "theirs\n"], ids=["both", "theirs"])
def test_a_conflict_the_branch_resolved_is_not_an_undone_landing(
    tmp_path: Path, resolution: str
) -> None:
    """d-r9: A's own line never reached the base alone; nothing took it back."""
    repo, s = _init(tmp_path)
    _git(repo, "branch", "feature")
    _on(repo, "main", "theirs", {"a.txt": "theirs\n"})
    _on(repo, "feature", "A", {"a.txt": "mine\n"})
    _git(repo, "merge", "-q", "-s", "ours", "--no-commit", "main")
    _commit(repo, "M1: resolved", {"a.txt": resolution})
    _merge(repo, "main", "feature", "L1")
    landed = _git(repo, "rev-parse", "HEAD")
    _take_main_and_reland(repo)
    assert _verdict(repo, "feature", s) == []
    if "mine" in resolution:  # else L1 brought nothing in, and there is nothing to revert
        _git(repo, "revert", "--no-edit", "-m", "1", landed)
        assert _verdict(repo, "feature", s) == ["a.txt"]


@pytest.mark.parametrize("base_edit", [False, True], ids=["alone", "beside-a-base-edit"])
def test_a_base_line_between_two_own_edits_stays_the_bases(tmp_path: Path, base_edit: bool) -> None:
    """d-r10: a release rewriting the base's version line is not the branch's work undone."""
    repo, s = _init(tmp_path)

    def text(version: str, one: str, two: str, tail: str = "t") -> dict[str, str]:
        gap = "".join(f"filler {n}\n" for n in range(4))
        return {"p.txt": gap.join(f"{x}\n" for x in (version, one, two, tail))}

    _commit(repo, "p", text("v1", "one", "two"))
    s = _git(repo, "rev-parse", "HEAD")
    _git(repo, "branch", "feature")
    _on(repo, "feature", "A1", text("v1", "ONE", "two"))
    _on(repo, "main", "B1", text("v2", "one", "two"))
    _merge(repo, "feature", "main", "M1")
    _commit(repo, "A2", text("v2", "ONE", "TWO"))
    tail = "T" if base_edit else "t"
    if base_edit:
        _on(repo, "main", "B2", text("v2", "one", "two", tail))
    _merge(repo, "main", "feature", "L1")
    landed = _git(repo, "rev-parse", "HEAD")
    _take_main_and_reland(repo)
    _commit(repo, "R: release", text("v3", "ONE", "TWO", tail))
    assert _verdict(repo, "feature", s) == []
    _git(repo, "revert", "--no-edit", "-m", "1", landed)
    assert _verdict(repo, "feature", s) == ["p.txt"]


def test_a_landed_removal_is_undone_only_when_the_line_is_back(tmp_path: Path) -> None:
    """d-r11."""
    repo, s = _init(tmp_path)
    fill = "".join(f"filler {n}\n" for n in range(6))
    s = _commit(repo, "p", {"p.txt": f"gone\n{fill}tail\n"})
    _git(repo, "branch", "feature")
    _on(repo, "feature", "A: remove a line", {"p.txt": f"{fill}tail\n"})
    _on(repo, "main", "B1", {"p.txt": f"gone\n{fill}TAIL\n"})
    _merge(repo, "main", "feature", "L1")
    _take_main_and_reland(repo)
    assert _verdict(repo, "feature", s) == []
    _commit(repo, "put it back", {"p.txt": f"gone\n{fill}TAIL\n"})
    assert _verdict(repo, "feature", s) == ["p.txt"]
    _commit(repo, "and remove it again", {"p.txt": f"{fill}TAIL\n"})
    assert _verdict(repo, "feature", s) == []


@pytest.mark.parametrize("first", ["--ff-only", "--no-ff"])
def test_a_revert_shows_in_a_file_both_landings_edited(tmp_path: Path, first: str) -> None:
    """d-r12: `fork..branch` holds C's line of the file, never A's."""
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    own = _commit(repo, "A", _project("rc7", "new"))
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", first, "-m", "L1", "feature")
    _on(repo, "main", "B", {"other.txt": "other\n"})
    _merge(repo, "feature", "main", "M1")
    _commit(repo, "C", _project("mine", "new"))
    _merge(repo, "main", "feature", "L2")
    assert _verdict(repo, "feature", s) == []
    _git(repo, "revert", "--no-edit", own)
    assert _verdict(repo, "feature", s) == ["project.txt"]


def test_one_revert_of_several_fast_forwarded_commits_is_seen(tmp_path: Path) -> None:
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A1", {"a.txt": "first\n"})
    _commit(repo, "A2", {"a.txt": "second\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _take_main_and_reland(repo)
    assert _verdict(repo, "feature", s) == []
    _commit(repo, "revert both", {"a.txt": "orig\n"})
    assert _verdict(repo, "feature", s) == ["a.txt"]


def test_a_fragment_the_release_consumed_is_not_undone(tmp_path: Path) -> None:
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, "A", {"change.yaml": "bump: patch\n"})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _take_main_and_reland(repo)
    (repo / "change.yaml").unlink()
    _commit(repo, "release", {})
    assert _verdict(repo, "feature", s) == []


def test_a_file_that_is_not_utf8_is_no_evidence(tmp_path: Path) -> None:
    repo, s = _init(tmp_path)
    _git(repo, "checkout", "-q", "-b", "feature")
    (repo / "latin.txt").write_bytes(b"caf\xe9\n")
    _commit(repo, "A", {})
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--ff-only", "feature")
    _take_main_and_reland(repo)
    _commit(repo, "rewrite it", {"latin.txt": "tea\n"})
    assert _verdict(repo, "feature", s) == []
