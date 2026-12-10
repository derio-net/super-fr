"""`fr usage`'s reads of every feature outside `repo` (spec
2026-12-03-metadata-off-product-branch R5).

Under quiet and stealth a run, its usage file, its plan and its plan journal are in the
feature root that owns the run, on the placement's ref. `every` reads one kind of every
feature through the view, once per commit (a read at a commit never changes), and
`feature_root` is where a write for one feature goes: below that feature's root in the
placement worktree, nowhere else. A ref the view cannot read raises `ViewUnreachable`.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.view import view_for

_memo: dict[tuple[str, str, str], dict[str, dict[str, str]]] = {}


def outside(repo: Path) -> bool:
    """Whether *repo*'s artifacts live off its product branches (quiet or stealth)."""
    return paths.outside_repo(repo) is not None


def every(repo: Path, kind: str) -> dict[str, dict[str, str]]:
    """The files of *kind* per feature id at the view's tip (`ArtifactView.every`)."""
    view = view_for(repo)
    sha = view.tip()
    key = (view.repo.as_posix(), sha, kind)
    if key not in _memo:
        _memo[key] = view.readable(kind, commit=sha)  # a bad file: named, skipped
    return _memo[key]


def find(repo: Path, kinds: tuple[str, ...], name: str) -> tuple[str, str] | None:
    """`(feature id, text)` of file *name* in the first of *kinds* (in order) that any
    feature holds it in."""
    for kind in kinds:
        for fid, texts in every(repo, kind).items():
            if name in texts:
                return fid, texts[name]
    return None


def feature_root(repo: Path, feature: str) -> Path:
    """Feature *feature*'s root in the placement worktree, where the resolver puts it."""
    return paths.feature_root(replace(paths.space_for(repo), feature=feature))
