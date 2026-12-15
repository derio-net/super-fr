"""A feature's synthesised head ignores the artifact-root rename (spec
2026-12-09-quiet-cutover R47/R48; rehearse-cutover found it).

`fr placement move` dates each feature moved out of `repo` by its head, the newest
first-parent commit of the default ref that touched its files, and the quiet fold orders
amendments by that head. The rename of `docs/superpowers` to `docs/fr` touched almost every
feature's files without changing them, so it made almost every feature's head the rename
commit and reordered amendments across features. A pure rename from the old root is no
change to a feature; a rename that also edits the file still is."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.placement import move_tree

pytestmark = pytest.mark.s1_open  # writes the old root on purpose (it IS the transition)

SPEC = "specs/2026-01-01-alpha-design.md"


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=fr-test", "-c", "user.email=fr-test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(root: Path, message: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _git(root, "rev-parse", "HEAD")


def _repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    old = root / paths.OLD_ARTIFACT_ROOT / SPEC
    old.parent.mkdir(parents=True)
    old.write_text("# Alpha\n\nThe spec.\n")
    written = _commit(root, "feat: alpha")
    return root, written


def _rename_root(root: Path, *, edit: bool = False) -> str:
    _git(root, "mv", paths.OLD_ARTIFACT_ROOT, paths.ARTIFACT_ROOT)
    if edit:
        new = root / paths.ARTIFACT_ROOT / SPEC
        new.write_text(new.read_text() + "\nA line the rename added.\n")
    return _commit(root, "refactor: rename the artifact root")


def _head_of(root: Path) -> str:
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    source = move_tree.read(root, _git(root, "rev-parse", "origin/main"), "main")
    parts = [part for part in source.parts if "alpha" in part.id]
    assert len(parts) == 1, [part.id for part in source.parts]
    assert parts[0].head is not None
    return parts[0].head


def test_a_pure_root_rename_is_not_a_features_head(tmp_path: Path) -> None:
    root, written = _repo(tmp_path)
    _rename_root(root)
    assert _head_of(root) == written


def test_a_rename_that_also_edits_the_file_is_its_head(tmp_path: Path) -> None:
    root, _ = _repo(tmp_path)
    renamed = _rename_root(root, edit=True)
    assert _head_of(root) == renamed


def test_a_later_edit_after_the_rename_is_its_head(tmp_path: Path) -> None:
    root, _ = _repo(tmp_path)
    _rename_root(root)
    spec = root / paths.ARTIFACT_ROOT / SPEC
    spec.write_text(spec.read_text() + "\nEdited after the rename.\n")
    edited = _commit(root, "docs: edit alpha")
    assert _head_of(root) == edited
