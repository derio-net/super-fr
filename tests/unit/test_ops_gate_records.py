"""The gate never leaves its own records uncommitted in front of its own next step
(gh#1990, gh#1978), and a stopped stage 3 can run again."""

from __future__ import annotations

import subprocess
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
    """An ops branch whose hand merge of main also makes *edit* (path to text, None to delete),
    with ordinary evidence before and after it, and main moved on since; `(repo, cut, merge)`.
    Both sides edit `both`, so the merge also resolves a conflict when *edit* names it."""
    repo = make_repo(tmp_path)

    def commit(files: dict[str, str], subject: str) -> str:
        for name, text in files.items():
            (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", subject)
        return git(repo, "rev-parse", "HEAD").strip()

    conflict = "both" in edit
    cut = commit({"f": "1\n", "both": "0\n"}, "base")
    git(repo, "checkout", "-q", "-b", "ops")
    commit({"ev": "e\n", **({"both": "ops\n"} if conflict else {})}, "evidence")
    git(repo, "checkout", "-q", "main")
    commit({"m": "m\n", **({"both": "main\n"} if conflict else {})}, "later")
    git(repo, "checkout", "-q", "ops")
    merging = ["git", "-C", str(repo), "merge", "-q", "--no-commit", "--no-ff", "main"]
    assert subprocess.run(merging, capture_output=True).returncode == int(conflict)
    for name, text in edit.items():
        (repo / name).unlink() if text is None else (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "hand merge")
    merge = git(repo, "rev-parse", "HEAD").strip()
    commit({"after": "a\n"}, "later evidence")
    git(repo, "checkout", "-q", "main")
    commit({"f": "2\n"}, "later still")
    git(repo, "checkout", "-q", "ops")
    return repo, cut, merge


def _follow(said: str) -> int:
    """Paste the refusal's recipe into a shell as one block, exactly as it is printed: every
    line of it is entered, whatever an earlier one did. Its exit code."""
    block = said.split("then re-run:\n", 1)[1]
    assert "git -C" in block
    return subprocess.run(["sh"], input=block, text=True, capture_output=True).returncode


@pytest.mark.parametrize(
    "edit",
    [
        {"proof \u00e9": "only here\n"},
        {"ev": "e\nmore\n"},
        {"ev": None},
        {"m": "m\nedited\n"},
        {"m": None},
        {"both": "resolved\n"},
    ],
    ids=["added", "changed", "deleted", "mains-changed", "mains-deleted", "conflict"],
)
def test_stage_3s_rebase_refuses_what_only_a_hand_merge_holds(
    tmp_path: Path, edit: dict[str, str | None]
) -> None:
    """gh#2225: the linear replay drops a merge commit, so what only that commit holds would be
    lost under a success. It refuses, names both, and leaves the branch where it was; its
    recipe, followed to the letter, carries every change over."""
    from fr.triage.gitseam import Worktree

    repo, cut, merge = _hand_merge(tmp_path, edit=edit)
    tip = git(repo, "rev-parse", "HEAD")
    with pytest.raises(GitError) as caught:
        Worktree(repo).rebase_onto("main", cut)
    said = str(caught.value)
    assert merge[:12] in said and repr(next(iter(edit))) in said
    assert git(repo, "rev-parse", "HEAD") == tip

    assert _follow(said) == 0
    Worktree(repo).rebase_onto("main", cut)
    want = {"f": "2\n", "both": "0\n", "m": "m\n", "ev": "e\n", "after": "a\n", **edit}
    for name, text in want.items():
        file = repo / name
        assert (file.read_text() if file.exists() else None) == text, name
    assert git(repo, "rev-list", "--merges", "main..ops") == ""


def _commit(repo: Path, files: dict[str, str | None], subject: str = "c") -> str:
    for name, text in files.items():
        (repo / name).unlink() if text is None else (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", subject)
    return git(repo, "rev-parse", "HEAD").strip()


def _evil_merge(repo: Path, other: str, files: dict[str, str | None]) -> str:
    git(repo, "merge", "-q", "--no-commit", "--no-ff", other)
    return _commit(repo, files, f"hand merge of {other}")


def _refused_then_followed(repo: Path, cut: str) -> set[str]:
    """The refusal, its recipe to the letter, and the replay that then works; the files left."""
    from fr.triage.gitseam import Worktree

    with pytest.raises(GitError) as caught:
        Worktree(repo).rebase_onto("main", cut)
    assert _follow(str(caught.value)) == 0
    Worktree(repo).rebase_onto("main", cut)
    assert git(repo, "rev-list", "--merges", "main..ops") == ""
    return {p.name for p in repo.iterdir()}


def test_the_recipe_keeps_the_change_of_every_hand_merge(tmp_path: Path) -> None:
    """Two lines each hand-merge main with a change of their own, and an octopus joins them to
    a third; a clean merge, an empty commit and an edit of main's newer file follow."""
    repo = make_repo(tmp_path)
    cut = _commit(repo, {"f": "1\n"})
    git(repo, "checkout", "-q", "-b", "ops")
    _commit(repo, {"ev": "e\n"})
    git(repo, "branch", "line")
    git(repo, "checkout", "-q", "-b", "side", cut)
    _commit(repo, {"side": "s\n"})
    git(repo, "checkout", "-q", "main")
    _commit(repo, {"m": "m\n"})
    git(repo, "checkout", "-q", "line")
    _evil_merge(repo, "main", {"two": "2\n"})
    git(repo, "checkout", "-q", "ops")
    _evil_merge(repo, "main", {"one": "1\n"})
    git(repo, "merge", "-q", "-m", "octopus", "line", "side")
    assert len(git(repo, "rev-list", "--parents", "-1", "HEAD").split()) == 4
    git(repo, "checkout", "-q", "main")
    _commit(repo, {"late": "l\n"})
    git(repo, "checkout", "-q", "ops")
    git(repo, "merge", "-q", "-m", "clean", "main")
    _commit(repo, {})
    _commit(repo, {"late": "l\nedited\n"})
    assert {"ev", "one", "two", "side", "m"} <= _refused_then_followed(repo, cut)
    assert (repo / "late").read_text() == "l\nedited\n"


def test_the_recipe_brings_back_nothing_main_reverted(tmp_path: Path) -> None:
    """gh#2012 through the recipe: a hand merge is the ops branch's first commit, and main then
    reverts a commit that merge brought in and one the squashed PR had."""
    repo = make_repo(tmp_path)
    _commit(repo, {"f": "1\n"})
    git(repo, "checkout", "-q", "-b", "feat")
    cut = _commit(repo, {"pr": "p\n", "pr-bad": "p\n"})
    git(repo, "checkout", "-q", "-b", "ops")
    git(repo, "checkout", "-q", "main")
    _commit(repo, {"bad": "b\n"})
    git(repo, "checkout", "-q", "ops")
    _evil_merge(repo, "main", {"proof": "only here\n"})
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--squash", "feat")
    git(repo, "commit", "-qm", "squash")
    _commit(repo, {"bad": None, "pr-bad": None}, "revert")
    git(repo, "checkout", "-q", "ops")
    left = _refused_then_followed(repo, cut)
    assert {"proof", "pr"} <= left and not {"bad", "pr-bad"} & left
    assert git(repo, "diff", "--name-only", "main", "ops").split() == ["proof"]


@pytest.mark.parametrize("state", ["unstaged", "staged", "untracked"])
def test_the_recipe_stops_at_a_merge_git_refuses(tmp_path: Path, state: str) -> None:
    """Pasted whole over a change git will not merge over, it neither drops that change nor
    commits the ops branch's old files on top of main."""
    from fr.triage.gitseam import Worktree

    repo, cut, _ = _hand_merge(tmp_path, edit={"proof": "only here\n"})
    if state == "untracked":
        git(repo, "checkout", "-q", "main")
        _commit(repo, {"new": "main's\n"})
        git(repo, "checkout", "-q", "ops")
    name = {"unstaged": "f", "staged": "ev", "untracked": "new"}[state]
    (repo / name).write_text("mine\n")
    if state == "staged":
        git(repo, "add", name)
    tip = git(repo, "rev-parse", "HEAD")
    with pytest.raises(GitError) as caught:
        Worktree(repo).rebase_onto("main", cut)
    assert _follow(str(caught.value)) != 0
    assert git(repo, "rev-parse", "HEAD") == tip and (repo / name).read_text() == "mine\n"


def test_the_recipe_works_where_merges_must_fast_forward(tmp_path: Path) -> None:
    repo, cut, _ = _hand_merge(tmp_path, edit={"proof": "only here\n"})
    git(repo, "config", "merge.ff", "only")
    assert "proof" in _refused_then_followed(repo, cut)


def test_a_clean_signed_merge_is_no_change_of_its_own(tmp_path: Path) -> None:
    """`log.showSignature` makes git print its signature check where the paths are read."""
    from fr.triage.gitseam import Worktree

    signer = tmp_path / "signer"
    signer.write_text(
        "#!/bin/sh\ncat >/dev/null\necho '-----BEGIN PGP SIGNATURE-----'\necho\necho x\n"
        "echo '-----END PGP SIGNATURE-----'\necho '[GNUPG:] SIG_CREATED ' >&2\n"
    )
    signer.chmod(0o755)
    (tmp_path / "w").mkdir()
    repo = make_repo(tmp_path / "w")
    cut = _commit(repo, {"f": "1\n"})
    git(repo, "checkout", "-q", "-b", "ops")
    _commit(repo, {"ev": "e\n"})
    git(repo, "checkout", "-q", "main")
    _commit(repo, {"m": "m\n"})
    git(repo, "checkout", "-q", "ops")
    git(repo, "config", "gpg.program", str(signer))
    git(repo, "merge", "-q", "--no-ff", "-S", "-m", "signed", "main")
    git(repo, "config", "log.showSignature", "true")
    assert "gpgsig" in git(repo, "cat-file", "-p", "HEAD")
    assert git(repo, "show", "--format=", "--remerge-diff", "--name-only", "HEAD").strip()
    Worktree(repo).rebase_onto("main", cut)
    assert (repo / "ev").exists() and (repo / "m").exists()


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
