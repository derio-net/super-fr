"""The gate never leaves its own records uncommitted in front of its own next step
(gh#1990, gh#1978), and a stopped stage 3 can run again."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.gate import STAGE_BY_NUMBER, StageFailed, _act, _rebase_unless_pushed, apply_phase
from fr.triage.gitseam import GitError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_ops_gate import HEAD, _gate, _record_stages
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

JOURNAL = f"{ARTIFACT_ROOT}/journals/plans/p.md"


def _commits(tree: Any) -> list[Any]:
    return [arg for kind, arg in tree.calls if kind == "commit"]


def test_records_are_committed_before_each_op_is_applied(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """gh#1990: what an earlier op or the grant recorded is committed when the next runs,
    even when the container could not commit it itself."""
    gate, host, tree, *_ = _gate(ops_root, up=True)
    (ops_root / JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    (ops_root / JOURNAL).write_text("# p\n")
    seen: list[int] = []
    real = host.fr

    def fr(args: Any, *, terminal: bool = False) -> Any:
        if "apply" in args:
            seen.append(len(_commits(tree)))
        return real(args, terminal=terminal)

    monkeypatch.setattr(host, "fr", fr)
    apply_phase(gate, "pre-merge")
    assert seen == list(range(1, len(seen) + 1)) and seen


def test_a_stage_that_stops_under_repo_commits_its_records(ops_root: Path) -> None:  # noqa: F811
    """gh#1978: stage 3 trusts, its `ready:` probe fails, and the records stay committed."""
    _record_stages(ops_root, 1, 2)
    gate, host, tree, *_ = _gate(ops_root, up=True, live_closed=True)
    (ops_root / JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    (ops_root / JOURNAL).write_text("# p\n")

    def stop(_gate: Any) -> None:
        raise StageFailed("a post-merge op's `ready:` does not pass yet")

    import dataclasses

    with pytest.raises(StageFailed, match="does not pass yet"):
        _act(gate, dataclasses.replace(STAGE_BY_NUMBER[3], act=stop))
    assert any("before it stopped" in m for m in _commits(tree))
    assert not [c for c in tree.calls if c[0] == "push"]  # kept locally, never pushed


def test_a_stop_whose_commit_fails_still_reports_the_stop(
    ops_root: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dataclasses

    gate, _, tree, _, _, said = _gate(ops_root, up=True)
    (ops_root / JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    (ops_root / JOURNAL).write_text("# p\n")

    def broken(paths: Any, message: str) -> None:
        raise GitError("index.lock")

    def stop(_gate: Any) -> None:
        raise StageFailed("the stop")

    monkeypatch.setattr(tree, "commit_paths", broken)
    with pytest.raises(StageFailed, match="the stop"):
        _act(gate, dataclasses.replace(STAGE_BY_NUMBER[4], act=stop))
    assert any("index.lock" in line for line in said)


def test_a_commit_made_after_a_recorded_push_does_not_block_stage_3(
    ops_root: Path,  # noqa: F811
) -> None:
    """The pushed commit is still in the branch: nothing is rewritten, so nothing refuses."""
    gate, _, tree, *_ = _gate(ops_root, up=True)
    gate.state.set_pushed("b" * 40)
    tree.head_sha = "c" * 40  # a record committed on top of the push
    tree.contains = {"b" * 40, HEAD}
    assert _rebase_unless_pushed(gate, tree, HEAD, HEAD) is False
    tree.contains = {HEAD}  # the branch no longer holds what was pushed
    with pytest.raises(StageFailed, match="never rewrites a pushed branch"):
        _rebase_unless_pushed(gate, tree, HEAD, HEAD)


@pytest.mark.parametrize("squash", [True, False])
def test_stage_3s_rebase_runs_again_after_the_default_branch_moved(
    tmp_path: Path, squash: bool
) -> None:
    """A stage 3 that stopped after its rebase runs it again from the same cut. By then the
    branch sits on the default branch, whose own commits must not be replayed: one that a
    later commit changed conflicts."""
    from fr.triage.gitseam import Worktree

    repo = make_repo(tmp_path)

    def commit(text: str, subject: str, name: str = "f") -> str:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    commit("1\n", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    cut = commit("2\n", "feature")
    git(repo, "checkout", "-q", "-b", "ops")
    commit("e\n", "evidence", "ev")
    git(repo, "checkout", "-q", "main")
    if squash:
        git(repo, "merge", "-q", "--squash", "feat")
        git(repo, "commit", "-qm", "squash")
    else:
        git(repo, "merge", "-q", "--no-ff", "-m", "merge", "feat")
    commit("3\n", "later")
    git(repo, "checkout", "-q", "ops")
    tree = Worktree(repo)
    tree.rebase_onto("main", cut)
    commit("e\nt\n", "trust", "ev")
    git(repo, "checkout", "-q", "main")
    commit("4\n", "later still")
    git(repo, "checkout", "-q", "ops")
    tree.rebase_onto("main", cut)
    assert git(repo, "log", "--format=%s", "main..ops").split("\n")[:-1] == ["trust", "evidence"]


def test_stage_3s_rebase_never_replays_a_squashed_pr_after_main_was_merged_in(
    tmp_path: Path,
) -> None:
    """Review d-r2: the stage then pushes the branch, so PR commits the squash left out would
    reach the base repo (or conflict, for a file the PR edited twice)."""
    from fr.triage.gitseam import Worktree

    repo = make_repo(tmp_path)

    def commit(text: str, subject: str, name: str = "f") -> str:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    commit("1\n", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    commit("2\n", "pr one")
    cut = commit("3\n", "pr two")
    git(repo, "checkout", "-q", "-b", "ops")
    commit("e\n", "evidence", "ev")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--squash", "feat")
    git(repo, "commit", "-qm", "squash")
    git(repo, "checkout", "-q", "ops")
    git(repo, "merge", "-q", "-m", "main in", "main")
    commit("e\nt\n", "trust", "ev")
    Worktree(repo).rebase_onto("main", cut)
    assert git(repo, "log", "--format=%s", "main..ops").split("\n")[:-1] == ["trust", "evidence"]


def test_stage_3s_rebase_never_brings_back_a_commit_main_reverted(tmp_path: Path) -> None:
    """gh#2012: after a squash merge the cut is not on main, and a hand merge of main puts
    main's own commits after the cut. Main then reverts one: replaying it would put the
    reverted change back in the ops PR."""
    from fr.triage.gitseam import Worktree

    repo = make_repo(tmp_path)

    def commit(text: str, subject: str, name: str = "f") -> str:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    commit("1\n", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    cut = commit("2\n", "feature")
    git(repo, "checkout", "-q", "-b", "ops")
    commit("e\n", "evidence", "ev")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--squash", "feat")
    git(repo, "commit", "-qm", "squash")
    bad = commit("bad\n", "bad", "bad")
    git(repo, "checkout", "-q", "ops")
    git(repo, "merge", "-q", "-m", "main in", "main")
    commit("e\nt\n", "trust", "ev")
    git(repo, "checkout", "-q", "main")
    git(repo, "revert", "--no-edit", bad)
    git(repo, "checkout", "-q", "ops")
    git(repo, "config", "rebase.rebaseMerges", "true")  # the operator's own (review d-r2)
    tree = Worktree(repo)
    for _ in range(2):  # a stage 3 that stopped later runs its rebase again (gh#1978)
        tree.rebase_onto("main", cut)
        assert git(repo, "log", "--format=%s", "main..ops").splitlines() == ["trust", "evidence"]
        assert not (repo / "bad").exists()
        assert (repo / "ev").read_text() == "e\nt\n"


def test_stage_3s_rebase_keeps_evidence_main_once_had_too(tmp_path: Path) -> None:
    """Review d-r1: main picked an evidence commit and took it out again. The commit is the
    ops branch's own, so it stays; git's patch comparison would drop it without a word."""
    from fr.triage.gitseam import Worktree

    repo = make_repo(tmp_path)

    def commit(text: str, subject: str, name: str) -> str:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    cut = commit("1\n", "base", "f")
    git(repo, "checkout", "-q", "-b", "ops")
    evidence = commit("e\n", "evidence", "ev")
    git(repo, "checkout", "-q", "main")
    commit("2\n", "later", "f")
    git(repo, "cherry-pick", evidence)
    git(repo, "revert", "--no-edit", "HEAD")
    git(repo, "checkout", "-q", "ops")
    Worktree(repo).rebase_onto("main", cut)
    assert git(repo, "log", "--format=%s", "main..ops").splitlines() == ["evidence"]
    assert (repo / "ev").read_text() == "e\n"


def _hand_merge(tmp_path: Path, *, edit: dict[str, str | None]) -> tuple[Path, str, str]:
    """An ops branch whose hand merge of main also makes *edit* (path to text, None to delete);
    `(repo, cut, the merge)`."""
    repo = make_repo(tmp_path)

    def commit(text: str, subject: str, name: str) -> str:
        (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    cut = commit("1\n", "base", "f")
    git(repo, "checkout", "-q", "-b", "ops")
    commit("e\n", "evidence", "ev")
    git(repo, "checkout", "-q", "main")
    commit("m\n", "later", "m")
    git(repo, "checkout", "-q", "ops")
    git(repo, "merge", "-q", "--no-commit", "--no-ff", "main")
    for name, text in edit.items():
        (repo / name).unlink() if text is None else (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "hand merge")
    return repo, cut, git(repo, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize(
    "edit",
    [{"proof \u00e9": "only here\n"}, {"ev": "e\nmore\n"}, {"ev": None}],
    ids=["added", "changed", "deleted"],
)
def test_stage_3s_rebase_refuses_evidence_only_a_hand_merge_holds(
    tmp_path: Path, edit: dict[str, str | None]
) -> None:
    """gh#2225: the linear replay drops a merge commit, so what only that commit holds would be
    lost under a success. It refuses, names both, and leaves the branch where it was."""
    from fr.triage.gitseam import Worktree

    repo, cut, merge = _hand_merge(tmp_path, edit=edit)
    (repo / "later").write_text("l\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "later evidence")
    tip = git(repo, "rev-parse", "HEAD")
    with pytest.raises(GitError) as caught:
        Worktree(repo).rebase_onto("main", cut)
    said = str(caught.value)
    assert merge[:12] in said and next(iter(edit)) in said
    assert git(repo, "rev-parse", "HEAD") == tip


def test_the_refusals_recipe_carries_the_evidence_over(tmp_path: Path) -> None:
    from fr.triage.gitseam import Worktree

    repo, cut, merge = _hand_merge(tmp_path, edit={"proof": "only here\n"})
    git(repo, "reset", "-q", "--hard", f"{merge}^1")
    git(repo, "checkout", merge, "--", "proof")
    git(repo, "commit", "-qm", "the merge's evidence")
    Worktree(repo).rebase_onto("main", cut)
    assert (repo / "proof").read_text() == "only here\n" and (repo / "m").exists()


def test_a_hand_merge_that_took_mains_side_loses_nothing(tmp_path: Path) -> None:
    """Main holds what the merge took, so the replay onto main keeps it."""
    from fr.triage.gitseam import Worktree

    repo = make_repo(tmp_path)
    (repo / "f").write_text("1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    cut = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "checkout", "-q", "-b", "ops")
    (repo / "ev").write_text("e\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "evidence")
    git(repo, "checkout", "-q", "main")
    (repo / "f").write_text("2\n")
    git(repo, "commit", "-qam", "later")
    git(repo, "checkout", "-q", "ops")
    tree = git(repo, "rev-parse", "main^{tree}").strip()
    taken = git(repo, "commit-tree", tree, "-p", "HEAD", "-p", "main", "-m", "take main").strip()
    git(repo, "reset", "-q", "--hard", taken)
    Worktree(repo).rebase_onto("main", cut)
    assert (repo / "f").read_text() == "2\n" and (repo / "ev").read_text() == "e\n"


@pytest.mark.parametrize("marker", ["MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD"])
def test_records_are_never_staged_while_a_merge_is_in_progress(
    ops_root: Path,  # noqa: F811
    marker: str,
) -> None:
    """Staging a conflicted journal would mark its conflict resolved."""
    from fr.ops.placement_writes import repo_records

    gate, *_ = _gate(ops_root, up=True)
    (ops_root / JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    (ops_root / JOURNAL).write_text("# p\n")
    assert JOURNAL in repo_records(gate, ops_root)
    if not (ops_root / ".git").exists():
        git(ops_root, "init", "-q")
        git(
            ops_root,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "x",
        )
    git_dir = Path(git(ops_root, "rev-parse", "--absolute-git-dir").strip())
    (git_dir / marker).write_text(git(ops_root, "rev-parse", "HEAD"))  # as git writes it
    assert repo_records(gate, ops_root) == []
