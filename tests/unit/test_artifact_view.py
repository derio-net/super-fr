"""`fr.artifacts.view`: the one reader of an artifact that is not the caller's own working
copy (spec 2026-12-03-metadata-off-product-branch R1, R3).

Every repo here is a local sandbox with a bare origin, built by the placement tests' own
fixtures (`Product`, `quiet`, `stealthy`); nothing reaches a network.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts import view as view_mod
from fr.artifacts.paths import KIND_DIRS
from fr.placement.quiet import worktree_path

from tests.unit.settings_repo import git
from tests.unit.test_placement_merged import (  # noqa: F401 - fixtures
    _home,
    Product,
    quiet,
    stealthy,
)

RUN_TEXT = "schema_version: 11\nrun: r-a\n"


def _write(product: Product, name: str, rel: str, text: str) -> Path:
    path = product.feature_root(name) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _drop_fr_worktree(root: Path) -> Path:
    wt = worktree_path(root)
    git(root, "worktree", "remove", "--force", str(wt))
    git(root, "worktree", "prune")
    return wt


def test_a_run_of_another_feature_is_read_at_origin_fr_with_no_worktree(quiet: Product) -> None:
    quiet.feature("a")
    _write(quiet, "a", f"{KIND_DIRS['run']}/r-a.yaml", RUN_TEXT)
    quiet.fr_commit("a", push=True)
    wt = _drop_fr_worktree(quiet.root)
    assert not wt.exists()

    text = view_mod.view_for(quiet.root).show("run", "r-a.yaml", branch="feat/a")

    assert text == RUN_TEXT
    assert not wt.exists()
