"""Refusals of verify that no other test makes appear (spec 2026-12-12-fr-branch-layout R22;
lens l-tests-r2): a place two source files claim, a mode that changed, and, from one placement
branch to another, a feature that merged or froze otherwise in the copy.

Every repository here is a local sandbox; nothing reaches a network or a forge.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.placement import move, move_write, quiet

from tests.unit import test_placement_move as base
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import make_tracking
from tests.unit.test_placement_move_push_gate import FakePrompt

_home = base._home

SPEC = f"{KIND_DIRS['spec']}/{base.SPEC_A}-design.md"


def _refused(root: Path, says: str, *args: str, **kw: Any) -> None:
    with pytest.raises(move.MoveError, match=f"verify refused.*{says}"):
        base._run(root, *args, **kw)


# --- out of the repo placement ----------------------------------------------------------------


def test_a_mode_that_changed_in_the_copy_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = base.repo_with_artifacts(tmp_path)
    base.break_copy(monkeypatch, lambda at: (at / base.ALPHA / "spec.md").chmod(0o755))
    _refused(root, "alpha-design.md: its mode is another at features/2026-01/alpha/spec.md",
             "quiet")  # fmt: skip
    assert not git(base._origin(root), "branch", "--list", "fr").strip()
    assert quiet.read_switch(root) is None


def test_two_source_files_at_one_place_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The copy has each file at one place; one that two old paths find is told by name."""
    from fr.artifacts.clean_layout import CleanLayout

    root = base.repo_with_artifacts(tmp_path)
    spec_of_beta = f"{KIND_DIRS['spec']}/{base.SPEC_B}-design.md"
    real = CleanLayout.emitted

    def one_place(self: CleanLayout, rel: Any, *args: Any, **kw: Any) -> Any:
        return real(self, SPEC if str(rel) == spec_of_beta else rel, *args, **kw)

    monkeypatch.setattr(CleanLayout, "emitted", one_place)
    _refused(root, r"beta-design\.md: features/2026-01/alpha/spec\.md is the place of .*alpha",
             "quiet")  # fmt: skip
    assert not git(base._origin(root), "branch", "--list", "fr").strip()


# --- from quiet to stealth ------------------------------------------------------------------------


def _quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root = base.repo_with_artifacts(tmp_path)
    base._run(root, "quiet")
    base._land(root, "chore/fr-placement-move-to-quiet")
    return root, make_tracking(tmp_path)


def _rewritten(monkeypatch: pytest.MonkeyPatch, change: Any) -> None:
    """Each commit of the copy that moves features again, as *change* (commit index, number of
    commits, place, tree) makes it, with its own dates."""
    real = move_write.of_features

    def wrong(place: move_write.Place, *args: Any) -> move_write.Written:
        out = real(place, *args)
        made = git(place.repo, "rev-list", "--reverse", out.sha, f"^{place.tip}").split()
        parent = place.tip
        for n, commit in enumerate(made):
            tree = change(n, len(made), place, commit)
            env = dict(os.environ)
            for who in ("AUTHOR", "COMMITTER"):
                when = f"--format=%{who[0].lower()}I"
                env[f"GIT_{who}_DATE"] = git(place.repo, "log", "-1", when, commit).strip()
                env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = "t", "t@example.invalid"
            parent = subprocess.run(
                ["git", "commit-tree", tree, "-m", "x", *(["-p", parent] if parent else [])],
                cwd=place.repo, env=env, check=True, capture_output=True, text=True,
            ).stdout.strip()  # fmt: skip
        return move_write.Written(parent, out.joined)

    monkeypatch.setattr(move_write, "of_features", wrong)


def _with(place: move_write.Place, commit: str, rel: str, edit: Any) -> str:
    """The tree *commit* (a commit or a tree) with the file *rel* below the place changed by
    *edit*."""
    repo, at = place.repo, place.at(rel)
    index = repo / ".git" / f"tmp-index-{os.getpid()}"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}
    try:
        subprocess.run(["git", "read-tree", commit], cwd=repo, env=env, check=True)
        old = git(repo, "show", f"{commit}:{at}")
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"], cwd=repo, check=True, input=edit(old),
            capture_output=True, text=True,
        ).stdout.strip()  # fmt: skip
        subprocess.run(["git", "update-index", "--cacheinfo", f"100644,{blob},{at}"],
                       cwd=repo, env=env, check=True)  # fmt: skip
        return subprocess.run(["git", "write-tree"], cwd=repo, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()  # fmt: skip
    finally:
        index.unlink(missing_ok=True)


def _tree_of(place: move_write.Place, commit: str) -> str:
    return git(place.repo, "rev-parse", f"{commit}^{{tree}}").strip()


def _has(place: move_write.Place, commit: str, rel: str) -> bool:
    return place.at(rel) in git(place.repo, "ls-tree", "-r", "--name-only", commit).split()


def test_a_feature_that_merged_otherwise_in_the_copy_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What merged is git's answer from a feature's heads (its records are a cache): a copy whose
    heads git cannot find merged says that the feature did not."""
    root, bare = _quiet(tmp_path, monkeypatch)
    entry = f"{base.ALPHA}/feature.yaml"
    record = f"{base.ALPHA}/after-merge/merged.yaml"

    def unmerged(n: int, many: int, place: move_write.Place, commit: str) -> str:
        tree = _tree_of(place, commit)
        if _has(place, commit, entry):

            def to_base(text: str) -> str:
                (was,) = re.findall(r"^base: ([0-9a-f]{40})$", text, re.M)
                return re.sub(r"^- [0-9a-f]{40}$", f"- {was}", text, flags=re.M)

            tree = _with(place, commit, entry, to_base)
        if _has(place, commit, record):
            tree = _with(place, tree, record, lambda _: "[]\n")
        return tree

    _rewritten(monkeypatch, unmerged)
    before = git(bare, "rev-parse", "main")
    _refused(root, "2026-01-alpha: it did not merge at the same commit", "stealth",
             tracking=f"{bare}@main")  # fmt: skip
    assert git(bare, "rev-parse", "main") == before


def test_a_feature_that_froze_with_other_files_in_the_copy_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its tip is right, and the commit that it froze at in the copy holds another spec."""
    root, bare = _quiet(tmp_path, monkeypatch)
    spec = f"{base.ALPHA}/spec.md"

    def froze_otherwise(n: int, many: int, place: move_write.Place, commit: str) -> str:
        if n == many - 1 or not _has(place, commit, spec):
            return _tree_of(place, commit)
        return _with(place, commit, spec, lambda text: text + "# not what merged\n")

    _rewritten(monkeypatch, froze_otherwise)
    before = git(bare, "rev-parse", "main")
    _refused(root, "2026-01-alpha: it did not freeze with the same files", "stealth",
             tracking=f"{bare}@main")  # fmt: skip
    assert git(bare, "rev-parse", "main") == before
